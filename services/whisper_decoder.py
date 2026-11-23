"""Whisper decoder context and support for shorter encoder windows."""

from contextvars import ContextVar

encoder_frame_limit: ContextVar[int | None] = ContextVar("encoder_frame_limit", default=None)


class FullContextDecoder:
    def __init__(self, engine, context_length=448):
        self.engine = engine
        self.context_length = context_length

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def generate(self, features, prompts, **options):
        # CTranslate2 Whisper uses min(max_length // 2, max_length - start_step).
        # Restore the available output budget without exceeding Whisper's actual
        # 448-position context, including language/task tokens and spelling hints.
        # Do not simply double 448: a long prompt would then overflow the context.
        context = min(options.get("max_length", self.context_length), self.context_length)
        prompt_length = max(map(len, prompts))
        remaining = context - prompt_length
        if remaining <= 0:
            raise ValueError("Whisper prompt exceeds the decoder context")
        options["max_length"] = max(context, 2 * remaining)
        return self.engine.generate(features, prompts, **options)


def load_whisper(path, device, compute_type, *, cpu_threads=0):
    from faster_whisper import WhisperModel

    class WindowedWhisper(WhisperModel):
        def encode(self, features):
            frames = encoder_frame_limit.get()
            if frames is not None:
                features = features[..., :frames].copy()
            return super().encode(features)

    model = WindowedWhisper(
        str(path), device=device, compute_type=compute_type, cpu_threads=cpu_threads, local_files_only=True,
    )
    model.model = FullContextDecoder(model.model, model.max_length)
    return model
