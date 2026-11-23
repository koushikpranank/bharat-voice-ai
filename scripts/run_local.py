"""Run the studio on macOS/Windows; stop only child processes from this launch."""
import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from apps.api.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def listening(port):
    with socket.socket() as client:
        client.settimeout(.25)
        return client.connect_ex(("127.0.0.1", port)) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-ollama", action="store_true")
    parser.add_argument("--without-clone", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    settings = Settings()
    settings.validate_runtime()
    if listening(8000) or listening(5173):
        raise SystemExit("Port 8000 or 5173 is in use. No existing process was stopped.")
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
        start("api",[sys.executable,"-m","uvicorn","apps.api.main:app","--host","127.0.0.1","--port","8000","--no-access-log","--ws-max-size","20971520"])
        start("web",[node,"node_modules/vite/bin/vite.js","--host","127.0.0.1","--port","5173","--strictPort"],cwd=ROOT/"apps/web")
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
