"""Run the studio on macOS/Windows; stop only child processes from this launch."""
import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from apps.api.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 1 and 65535")
    return port


def listening(port):
    with socket.socket() as client:
        client.settimeout(.25)
        return client.connect_ex(("127.0.0.1", port)) == 0


def wait_ready(port, processes):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if any(process.poll() is not None for _, process in processes):
            raise SystemExit("A model worker exited during startup; check .local/logs")
        try:
            with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(.2)
    raise SystemExit(f"Model worker on port {port} did not become ready; check .local/logs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-ollama", action="store_true")
    parser.add_argument("--without-clone", action="store_true")
    parser.add_argument("--api-port", type=port_number, default=8000,
                        help="API port; choose another unused port when 8000 belongs to another app")
    parser.add_argument("--in-process-models", action="store_true", help="Use the legacy model path for comparison")
    parser.add_argument("--tts-workers", type=int, choices=range(1, 5), default=1,
                        help="Independent one-thread TTS processes; each additional model uses RAM and CPU")
    args = parser.parse_args()
    os.chdir(ROOT)
    settings = Settings()
    settings.validate_runtime()
    if args.api_port in {5173, 8001, 8002, 8003, 8004, 8005, 8006, 8007, 11434}:
        raise SystemExit("Choose an API port separate from the web and model worker ports")
    if listening(args.api_port) or listening(5173):
        raise SystemExit(f"Port {args.api_port} or 5173 is in use. No existing process was stopped.")
    node = shutil.which("node")
    if not node or not (ROOT/"apps/web/node_modules/vite/bin/vite.js").is_file():
        raise SystemExit("Install Node and run npm ci in apps/web first")
    subprocess.run([sys.executable,"-m","alembic","upgrade","head"],check=True)
    logs = ROOT/".local/logs"
    logs.mkdir(parents=True,exist_ok=True)
    processes, handles = [], []

    def start(name, command, *, cwd=ROOT, env=None):
        output = (logs/f"{name}.out.log").open("ab")
        error = (logs/f"{name}.err.log").open("ab")
        handles.extend([output,error])
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        process = subprocess.Popen(command,cwd=cwd,env=env,stdout=output,stderr=error,creationflags=flags)
        processes.append((name,process))

    try:
        api_environment = dict(os.environ)
        worker_ports = []
        if not args.in_process_models:
            worker_environment = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                                  "MKL_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}
            if not settings.piper_service_url and any(Path(path).is_file() for path in (
                    settings.standard_male_voice_model_path, settings.standard_female_voice_model_path)):
                if listening(8007):
                    raise SystemExit("Piper port 8007 is in use; no existing worker was stopped")
                key = secrets.token_urlsafe(32)
                start("piper", [sys.executable, "-m", "uvicorn", "services.piper_worker.main:app",
                               "--host", "127.0.0.1", "--port", "8007", "--no-access-log"],
                      env={**worker_environment, "PIPER_SERVICE_KEY": key})
                api_environment.update(PIPER_SERVICE_URL="http://127.0.0.1:8007", PIPER_SERVICE_KEY=key)
                worker_ports.append(8007)
            if settings.bilingual_voice_model_path and not settings.realtime_tts_url:
                key = secrets.token_urlsafe(32)
                reference_environment = {}
                from services.standard_voice.saved_presets import default_preset_id, load_preset
                tenant = next((p["tenant_id"] for p in settings.api_keys.values() if p["role"] in {"admin", "operator"}), None)
                preferred = default_preset_id(settings, tenant) if tenant else None
                if preferred:
                    try:
                        saved = load_preset(settings, tenant, preferred)
                        seed = saved.parameters.seed if saved.parameters.seed is not None else 1729
                        reference_environment["TTS_WARM_REFERENCE_SEED"] = str(seed)
                    except (FileNotFoundError, ValueError):
                        pass
                tts_python = ROOT / ".local" / ("tts-venv/Scripts/python.exe" if sys.platform == "win32" else "tts-venv/bin/python")
                if not tts_python.is_file():
                    raise SystemExit("Create .local/tts-venv and install services/realtime_tts/requirements.txt first")
                ports = [8002, 8004, 8005, 8006][:args.tts_workers]
                for index, port in enumerate(ports):
                    if listening(port):
                        raise SystemExit(f"TTS port {port} is in use; no existing worker was stopped")
                    start("realtime-tts" if index == 0 else f"realtime-tts-{index+1}",
                          [str(tts_python), "-m", "uvicorn", "services.realtime_tts.main:app",
                           "--host", "127.0.0.1", "--port", str(port), "--workers", "1", "--no-access-log"],
                          env={**worker_environment, "REALTIME_TTS_KEY": key,
                               **reference_environment,
                               "BILINGUAL_VOICE_MODEL_PATH": settings.bilingual_voice_model_path})
                    worker_ports.append(port)
                import json
                api_environment.update(REALTIME_TTS_URL=f"http://127.0.0.1:{ports[0]}", REALTIME_TTS_KEY=key,
                                       REALTIME_TTS_URLS=json.dumps([f"http://127.0.0.1:{port}" for port in ports]))
            if settings.stt_backend == "faster-whisper" and not settings.stt_service_url:
                if listening(8003):
                    raise SystemExit("STT port 8003 is in use; no existing worker was stopped")
                key = secrets.token_urlsafe(32)
                start("stt", [sys.executable, "-m", "uvicorn", "services.stt_worker.main:app", "--host",
                              "127.0.0.1", "--port", "8003", "--no-access-log"],
                      env={**worker_environment, "STT_SERVICE_KEY": key})
                api_environment.update(STT_SERVICE_URL="http://127.0.0.1:8003", STT_SERVICE_KEY=key)
                worker_ports.append(8003)
        if args.with_ollama and not listening(11434):
            ollama = shutil.which("ollama")
            if not ollama:
                raise SystemExit("Install Ollama for Mac first, or omit --with-ollama")
            environment = {**os.environ,"OLLAMA_MODELS":str(ROOT/"data/models/ollama"),"OLLAMA_HOST":"127.0.0.1:11434"}
            if settings.ollama_cpu_only:
                environment["OLLAMA_LLM_LIBRARY"] = "cpu"
            start("ollama",[ollama,"serve"],env=environment)
        if not args.without_clone and settings.tts_worker_backend == "f5_openbible_telugu" and settings.tts_worker_url == "http://127.0.0.1:8001" and not listening(8001):
            clone_python = ROOT/".local"/("gpu-venv/Scripts/python.exe" if sys.platform == "win32" else "clone-venv/bin/python")
            if clone_python.is_file():
                start("clone",[str(clone_python),"-m","scripts.serve_clone"])
            else:
                print("Optional clone worker not started. On Mac run bash scripts/setup_macos.sh --clone.",flush=True)
        for port in worker_ports:
            wait_ready(port, processes)
        start("api",[sys.executable,"-m","uvicorn","apps.api.main:app","--host","127.0.0.1","--port",str(args.api_port),"--no-access-log","--ws-max-size","20971520"],env=api_environment)
        start("web",[node,"node_modules/vite/bin/vite.js","--host","127.0.0.1","--port","5173","--strictPort"],cwd=ROOT/"apps/web",
              env={**os.environ, "STUDIO_API_PORT": str(args.api_port)})
        start("speech-learning", [sys.executable, "-m", "services.speech_platform.worker",
                                  "--api-url", f"http://127.0.0.1:{args.api_port}"], env=api_environment)
        print("Studio: http://127.0.0.1:5173 — Ctrl+C stops only this launch's processes.",flush=True)
        while True:
            for name, process in processes:
                if process.poll() is not None:
                    raise SystemExit(f"{name} exited; check .local/logs/{name}.err.log")
            time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        for _,process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        for handle in handles:
            handle.close()


if __name__ == "__main__":
    main()
