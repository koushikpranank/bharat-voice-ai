import asyncio
import base64
import io
import json
import subprocess
import time
from collections import OrderedDict
from uuid import uuid4

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from services.audio import wav_bytes
from services.realtime_tts.client import interrupt, stream_events
from services.speech_platform.schema import VoiceProfile, merge_controls
from services.speech_platform.store import fingerprint, get_profile
from services.speech_types import Speech
from services.standard_voice.delivery import deep_clear
from services.standard_voice.pronunciation import apply_pronunciations
from services.standard_voice.tuning import SpeechTuning, add_fillers, tune_audio


class SynthesisRuntime:
    def __init__(self, max_bytes=8 * 1024 * 1024, ttl=600, max_active=2):
        self.items = OrderedDict()
        self.bytes = 0
        self.max_bytes, self.ttl, self.max_active = max_bytes, ttl, max_active
        self.active = self.hits = self.misses = 0

    def get(self, key):
        value = self.items.pop(key, None)
        if value:
            self.bytes -= len(value[1])
            if time.monotonic() - value[0] < self.ttl:
                self.items[key] = value
                self.bytes += len(value[1])
                self.hits += 1
                return value[1], value[2]
        self.misses += 1
        return None

    def put(self, key, audio, headers):
        if len(audio) > self.max_bytes:
            return
        old = self.items.pop(key, None)
        if old:
            self.bytes -= len(old[1])
        while self.items and (self.bytes + len(audio) > self.max_bytes or len(self.items) >= 128):
            _, item = self.items.popitem(last=False)
            self.bytes -= len(item[1])
        self.items[key] = (time.monotonic(), audio, headers)
        self.bytes += len(audio)

    def acquire(self):
        if self.active >= self.max_active:
            raise HTTPException(429, "Synthesis is busy; retry shortly", headers={"Retry-After": "1"})
        self.active += 1


def effective_profile(app, tenant, identity, overrides=None, version=None):
    with app.state.db() as db:
        profile = get_profile(db, app.state.settings, app.state.providers.standard_tts, tenant, identity, version)
    if not profile.available:
        raise HTTPException(409, "The profile's pinned model or speaker is unavailable")
    if overrides:
        profile = VoiceProfile.model_validate(merge_controls(profile.model_dump(), overrides.model_dump(exclude_unset=True)))
    return profile


def spoken_text(text, profile):
    rules = {item.word: item for item in profile.pronunciation_rules}
    from services.standard_voice.phonetic_hints import InputPronunciation
    rules.update({word: InputPronunciation(word=word, say_as=value)
                  for word, value in profile.vocabulary_overrides.items()})
    text = apply_pronunciations(text, list(rules.values()))
    if profile.pacing.breath_fillers:
        from services.sentiment import split_sentences
        sentences, _ = add_fillers(split_sentences(text), profile.pacing.breath_fillers)
        text = " ".join(sentences)
    return text


def call_filters(style, volume, target):
    filters = [
        "highpass=f=90:p=2",
        f"equalizer=f=460:t=q:w=1.1:g={style.warmth}",
        f"equalizer=f=1850:t=q:w=1.05:g={style.emphasis}",
        f"equalizer=f=2950:t=q:w=1.65:g={style.brightness}",
        f"volume={volume}dB",
    ]
    if target == 8000:
        filters.append("aresample=8000:filter_size=96:cutoff=0.94")
    return filters


def output_audio(raw, profile, phone_preview=False):
    style, prosody = profile.style, profile.prosody
    call_tone = style.tone == "sweet_call"
    if not call_tone or style.compression:
        tuning = SpeechTuning(compression=style.compression)
        if not call_tone:
            tuning.gain_db, tuning.body_db = prosody.volume, style.warmth
            tuning.clarity_db, tuning.air_db = style.emphasis, style.brightness
        raw = tune_audio(Speech(raw, 24000, profile.model_version), tuning, 0).audio
    samples, rate = sf.read(io.BytesIO(raw), dtype="float32")
    if profile.engine == "hima" and style.tone == "deep_clear":
        samples = deep_clear(samples, rate)
    target = profile.audio.sample_rate
    if call_tone or prosody.pitch or target != rate:
        filters = []
        if prosody.pitch:
            factor = 2 ** (prosody.pitch / 12)
            filters = [f"asetrate={rate * factor:.6f}", f"aresample={rate}", f"atempo={1 / factor:.6f}"]
        if call_tone:
            filters.extend(call_filters(style, prosody.volume, target))
            if profile.engine == "hima" and prosody.pace != 1:
                filters.append(f"atempo={prosody.pace:.6f}")
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                   "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0"]
        if filters:
            command += ["-af", ",".join(filters)]
        command += ["-ar", str(target), "-ac", "1", "-f", "f32le", "pipe:1"]
        try:
            result = subprocess.run(command, input=samples.astype("<f4").tobytes(),
                                    capture_output=True, check=True, timeout=20)
            samples = np.frombuffer(result.stdout, dtype="<f4").copy()
        except (OSError, subprocess.SubprocessError):
            raise HTTPException(503, "Audio conversion failed") from None
    if not len(samples) or not np.isfinite(samples).all():
        raise HTTPException(503, "Invalid generated audio")
    if call_tone:
        loud = np.abs(samples) > .78
        peaks = samples[loud]
        samples[loud] = np.sign(peaks) * (.78 + .14 * np.tanh((np.abs(peaks) - .78) / .14))
    fade = min(round(target * .004), len(samples) // 2)
    if fade > 1:
        ramp = (.5 - .5 * np.cos(np.linspace(0, np.pi, fade))).astype(np.float32)
        samples[:fade] *= ramp
        samples[-fade:] *= ramp[::-1]
    if profile.audio.output_format == "pcm_s16le":
        audio = np.clip(np.rint(samples * 32768), -32768, 32767).astype("<i2").tobytes()
    else:
        if phone_preview:
            encoded = io.BytesIO()
            pcm = np.clip(np.rint(samples * 32768), -32768, 32767).astype("<i2")
            sf.write(encoded, pcm, target, format="WAV", subtype="ULAW")
            encoded.seek(0)
            samples, _ = sf.read(encoded, dtype="int16")
        audio = wav_bytes(samples, target)
    return audio, len(samples) / target


def response_headers(profile, duration):
    return {"X-Profile-ID": profile.id, "X-Profile-Version": str(profile.version),
            "X-Model-Version": profile.model_version, "X-Sentiment-Status": "off",
            "X-Standard-Voice": profile.source_voice, "X-Delivery-Profile": "natural",
            "X-Speech-Tone": profile.style.tone, "X-Speech-Pace": str(profile.prosody.pace),
            "X-Synthesis-Seed": str(profile.seed) if profile.seed is not None else "frozen",
            "X-Audio-Sample-Rate": str(profile.audio.sample_rate), "X-Audio-Channels": "1",
            "X-Audio-Bits": "16", "X-Audio-Duration-Seconds": f"{duration:.3f}"}


async def synthesize_profile(body, request, principal):
    profile = await run_in_threadpool(effective_profile, request.app, principal.tenant_id, body.profile_id,
                                      body.overrides, body.profile_version)
    if body.language_code != profile.locale or body.mood != "off":
        raise HTTPException(422, "Use the profile's locale with emotions off")
    incompatible = body.model_fields_set & {"voice", "preset_id", "tuning", "pace", "tone", "pronunciations",
                                           "delivery", "reading_mode", "seed"}
    if incompatible:
        raise HTTPException(422, "Use categorized overrides with profile_id")
    if body.phone_preview and (profile.audio.sample_rate != 8000 or profile.audio.output_format != "wav"):
        raise HTTPException(422, "Phone preview requires an 8 kHz WAV")
    runtime = request.app.state.profile_runtime
    text = spoken_text(body.text, profile)
    key = fingerprint({"tenant": principal.tenant_id, "text": text, "phone_preview": body.phone_preview,
                       "profile": profile.model_dump(exclude={"available", "is_default", "sample_ready",
                                                             "sample_audio_url", "call_demo_seconds"})})
    cached = runtime.get(key)
    media_type = "audio/wav" if profile.audio.output_format == "wav" else "audio/pcm"
    if cached and not body.stream:
        audio, headers = cached
        return Response(audio, media_type=media_type, headers={**headers, "X-Cache": "HIT"})
    if body.stream:
        if not cached and (profile.engine != "hima" or (profile.prosody.pace != 1 and profile.style.tone != "sweet_call") or
                           profile.prosody.pitch or profile.style.compression):
            raise HTTPException(422, "Streaming requires Hima, native pace or Sweet and clear tone, zero pitch shift and compression off")
        if not cached:
            runtime.acquire()

        async def events():
            started = time.perf_counter()
            duration_total = 0.0
            terminal = False
            call = {"tenant_id": principal.tenant_id, "call_id": uuid4().hex, "turn_id": 1,
                    "voice": profile.source_voice, "text": text, "delivery": "natural",
                    "phrase_mode": "reading" if profile.use_case in {"promotional", "narration"} else "conversation"}
            if profile.seed is not None:
                call["seed"] = profile.seed
            if profile.pacing.pause_ms is not None:
                call["pause_ms"] = profile.pacing.pause_ms
            if profile.pacing.sentence_gap_ms is not None:
                call["sentence_gap_ms"] = profile.pacing.sentence_gap_ms
            try:
                if cached:
                    yield json.dumps({"type": "start", "sample_rate": profile.audio.sample_rate,
                                      "output_format": profile.audio.output_format, "profile_id": profile.id,
                                      "profile_version": profile.version, "emotions": "off"}) + "\n"
                    if profile.audio.output_format == "wav":
                        samples, rate = await run_in_threadpool(sf.read, io.BytesIO(cached[0]), dtype="float32")
                        chunks = (wav_bytes(samples[i:i + rate], rate) for i in range(0, len(samples), rate))
                    else:
                        width = profile.audio.sample_rate * 2
                        chunks = (cached[0][i:i + width] for i in range(0, len(cached[0]), width))
                    for sequence, audio in enumerate(chunks):
                        yield json.dumps({"type": "audio", "sequence": sequence, "audio_base64": base64.b64encode(audio).decode(),
                                          "cached": True, "sample_rate": profile.audio.sample_rate,
                                          "output_format": profile.audio.output_format, "profile_id": profile.id}) + "\n"
                    yield json.dumps({"type": "done", "audio_seconds": float(cached[1]["X-Audio-Duration-Seconds"])}) + "\n"
                    return
                async for event in stream_events(request.app.state.settings, call):
                    if event["type"] == "start":
                        event.update(sample_rate=profile.audio.sample_rate, output_format=profile.audio.output_format,
                                     profile_id=profile.id, profile_version=profile.version, emotions="off")
                    if event["type"] == "audio":
                        raw = base64.b64decode(event.pop("audio_base64"), validate=True)
                        audio, duration = await run_in_threadpool(output_audio, raw, profile, body.phone_preview)
                        duration_total += duration
                        event.update(audio_base64=base64.b64encode(audio).decode(), duration_seconds=duration,
                                     sample_rate=profile.audio.sample_rate, output_format=profile.audio.output_format,
                                     profile_id=profile.id, elapsed_ms=round((time.perf_counter() - started) * 1000, 2))
                    if event["type"] == "done":
                        event["audio_seconds"] = round(duration_total, 6)
                    terminal = event["type"] in {"done", "error"}
                    yield json.dumps(event, ensure_ascii=False) + "\n"
                    if terminal:
                        return
                yield '{"type":"error","code":"incomplete_stream"}\n'
            except HTTPException as error:
                yield json.dumps({"type": "error", "code": "busy" if error.status_code == 429 else "worker_unavailable"}) + "\n"
            finally:
                if not cached:
                    runtime.active -= 1
                    if not terminal:
                        try:
                            await asyncio.shield(interrupt(request.app.state.settings, {k: call[k] for k in ("tenant_id", "call_id", "turn_id")}))
                        except (HTTPException, asyncio.CancelledError):
                            pass

        return StreamingResponse(events(), media_type="application/x-ndjson", headers={
            "X-Accel-Buffering": "no", "X-Profile-ID": profile.id, "X-Profile-Version": str(profile.version),
            "X-Audio-Sample-Rate": str(profile.audio.sample_rate),
        })
    runtime.acquire()
    started = time.perf_counter()
    try:
        local_tempo = profile.engine == "hima" and profile.style.tone == "sweet_call"
        options = {"voice": profile.source_voice, "delivery": "natural", "pace": 1 if local_tempo else profile.prosody.pace,
                   "tone": "original" if profile.engine == "hima" or profile.style.tone == "sweet_call" else profile.style.tone,
                   "phrase_mode": "reading" if profile.use_case in {"promotional", "narration"} else "conversation"}
        if profile.seed is not None:
            options["seed"] = profile.seed
        if profile.engine == "hima":
            if profile.pacing.pause_ms is not None:
                options["phrase_pause_ms"] = profile.pacing.pause_ms
            if profile.pacing.sentence_gap_ms is not None:
                options["sentence_gap_ms"] = profile.pacing.sentence_gap_ms
        elif profile.pacing.sentence_gap_ms is not None or profile.pacing.pause_ms is not None:
            options["pause_ms"] = profile.pacing.sentence_gap_ms or profile.pacing.pause_ms
        speech = await request.app.state.providers.standard_tts.synthesize(text, profile.locale, **options)
        audio, duration = await run_in_threadpool(output_audio, speech.audio, profile, body.phone_preview)
        headers = response_headers(profile, duration)
        runtime.put(key, audio, headers)
        return Response(audio, media_type=media_type, headers={**headers, "X-Cache": "MISS",
                        "X-Generation-Ms": f"{(time.perf_counter() - started) * 1000:.2f}"})
    finally:
        runtime.active -= 1
