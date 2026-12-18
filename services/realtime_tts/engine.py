"""Pinned one-thread ONNX runtime with cancellation between graph invocations."""
import hashlib
import importlib.util
import io
import json
import os
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from services.audio import wav_bytes
from services.standard_voice.delivery import DELIVERIES, express_emotion


class InferenceCancelled(Exception):
    pass


class PhraseBudgetExceeded(Exception):
    pass


@dataclass(frozen=True)
class Audio:
    wav: bytes
    duration: float


class VoiceEngine:
    def __init__(self, root, lock_path):
        root = Path(root)
        self.profile = json.loads(Path(lock_path).read_text())
        for name, expected in self.profile["assets"].items():
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
                raise RuntimeError(f"Voice asset differs from frozen profile: {name}")
        if {k: asdict(v) for k, v in DELIVERIES.items()} != self.profile["deliveries"]:
            raise RuntimeError("Delivery settings differ from frozen profile")
        pronunciation = Path(__file__).resolve().parents[1] / "standard_voice/pronunciation.py"
        if hashlib.sha256(pronunciation.read_bytes()).hexdigest() != self.profile["pronunciation_source_sha256"]:
            raise RuntimeError("Pronunciation rules differ from frozen profile")
        self.profiles = {self.profile["voice"].lower(): self.profile}
        female_lock = Path(lock_path).with_name("bilingual-voice-bhavana-lock.json")
        if female_lock.is_file():
            female = json.loads(female_lock.read_text())
            shared = ("repository", "revision", "runtime_sha256", "assets", "deliveries", "seed", "sample_rate",
                      "pace", "tone", "pause_seconds", "pronunciation_source_sha256")
            if female["voice"] != "Bhavana" or any(female[key] != self.profile[key] for key in shared):
                raise RuntimeError("Female voice must share the frozen model and delivery settings")
            self.profiles["bhavana"] = female
        from services.bilingual_voice.reference import reference_profile
        reference = reference_profile(root)
        if reference:
            self.profiles["promotion_reference"] = {**self.profile, **reference}
        self.root = root
        spec = importlib.util.spec_from_file_location("frozen_call_voice", root / "hima_onnx/__init__.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.cancel = threading.Event()
        self.generated_steps = 0
        owner = self

        class CheckedSession:
            def __init__(self, session, path):
                self.session = session
                self.is_frame = Path(path).name.startswith("frame_")

            def run(self, *args, **kwargs):
                owner.check_cancelled()
                if self.is_frame:
                    owner.generated_steps += 1
                    if owner.generated_steps > 100:
                        # Reject runaway phrases before the large codec allocation.
                        # Never emit a truncated spoken word as a successful phrase.
                        raise PhraseBudgetExceeded()
                result = self.session.run(*args, **kwargs)
                owner.check_cancelled()
                return result

        class Runtime(module.OnnxTTS):
            def _session(self, path):
                import onnxruntime as ort
                options = ort.SessionOptions()
                options.intra_op_num_threads = 1
                options.inter_op_num_threads = 1
                options.enable_cpu_mem_arena = os.environ.get("TTS_CPU_ARENA", "0") == "1"
                options.enable_mem_pattern = False
                options.add_session_config_entry("session.intra_op.allow_spinning", "0")
                options.add_session_config_entry("session.inter_op.allow_spinning", "0")
                return CheckedSession(ort.InferenceSession(path, options, providers=["CPUExecutionProvider"]), path)

        self.model = Runtime(str(root), precision="int8", threads=1)
        # Materialize both voice graphs before readiness, on the same inference thread.
        self.model._graphs("voices")
        self.render("సరే, చెప్పండి.", "calm", threading.Event())

    def check_cancelled(self):
        if self.cancel.is_set():
            raise InferenceCancelled()

    def render(self, text, delivery, cancel, previous=None, voice=None, seed=None):
        selected = self.profiles[(voice or self.profile["voice"]).lower()]
        self.cancel = cancel
        self.generated_steps = 0
        self.check_cancelled()
        normalized = self.model._normalize(text, language=self.model.language)
        if len(normalized) > 600 or len(self.model.sp.encode(normalized)) > 192:
            raise ValueError("Normalized phrase exceeds the inference budget")
        speaker = {"voice_file": str(self.root / selected["voice_file"])} if selected.get("voice_file") else {"voice": selected["voice"]}
        if selected.get("voice_file") and hashlib.sha256((self.root / selected["voice_file"]).read_bytes()).hexdigest() != selected["voice_sha256"]:
            raise ValueError("Reference speaker changed; restart the voice worker")
        raw = self.model.say(text, **speaker, seed=selected["seed"] if seed is None else seed,
                             pause=selected["pause_seconds"])
        self.check_cancelled()
        if not raw.size or not np.isfinite(raw).all():
            raise ValueError("Invalid voice output")
        samples = raw if delivery == "natural" else express_emotion(raw, 24000, DELIVERIES[delivery])
        if delivery != "natural" and previous and previous != delivery:
            # Ease into the requested expression without pitch shifts or speech overlap.
            earlier = express_emotion(raw, 24000, DELIVERIES[previous])
            n = min(len(samples), 5760)
            curve = (.5 - .5 * np.cos(np.linspace(0, np.pi, n))).astype(np.float32)
            samples = samples.copy()
            samples[:n] = earlier[:n] * (1 - curve) + samples[:n] * curve
        self.check_cancelled()
        return Audio(wav_bytes(samples, 24000), len(samples) / 24000)


def audio_from_wav(raw):
    return Audio(raw, sf.info(io.BytesIO(raw)).duration)
