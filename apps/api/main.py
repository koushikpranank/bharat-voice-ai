import asyncio
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from apps.api.db import make_database
from apps.api.security import RateLimiter, authenticate
from apps.api.settings import get_settings
from apps.api.validation import validation_errors
from packages.telemetry import REQUESTS
from services.language import LANGUAGES
from services.storage import MediaStore


def create_app(settings=None, providers=None):
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app):
        settings.validate_runtime()
        settings.media_root.parent.mkdir(parents=True, exist_ok=True)
        engine, factory = make_database(settings.database_url)
        app.state.db = factory
        app.state.engine = engine
        app.state.storage = MediaStore(settings)
        app.state.settings = settings
        from services.providers import Providers
        app.state.providers = providers or Providers(settings)
        from services.speech_platform.synthesis import SynthesisRuntime
        app.state.profile_runtime = SynthesisRuntime(settings.profile_cache_bytes, settings.profile_cache_ttl,
                                                    settings.profile_max_inflight)
        if settings.prepare_profile_samples:
            from services.speech_platform.bootstrap import prepare_samples
            await asyncio.to_thread(prepare_samples, app)
        from services.spoken_pipeline import AssistantTurns
        app.state.assistant_turns = AssistantTurns()
        app.state.limiter = RateLimiter(settings.rate_limit_per_minute, settings.redis_url)
        yield
        engine.dispose()

    app = FastAPI(title="Bharat Voice AI", version="0.1.0", lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, validation_errors)
    from apps.api.limits import BodyLimitMiddleware
    app.add_middleware(BodyLimitMiddleware, maximum=settings.max_upload_bytes + 65536)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["X-Request-ID", "X-Delivery-Profile", "X-Text-Sentiment", "X-Sentiment-Status", "X-Mood-Method",
                                       "X-Profile-ID", "X-Profile-Version", "X-Cache", "X-Audio-Sample-Rate", "X-Generation-Ms"])

    @app.middleware("http")
    async def envelope(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        if request.url.path not in {"/healthz", "/livez"}:
            key = request.headers.get("authorization", request.client.host if request.client else "unknown")
            try:
                if not await asyncio.to_thread(app.state.limiter.allowed, key):
                    return JSONResponse({"detail": "Request quota exceeded"}, status_code=429, headers={
                        "Retry-After": str(60 - int(time.time()) % 60), "X-Request-ID": request.state.request_id,
                        "Cache-Control": "no-store",
                    })
            except Exception:
                return JSONResponse({"detail": "Rate-limit service unavailable"}, status_code=503,
                                    headers={"X-Request-ID": request.state.request_id, "Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        route = request.scope.get("route")
        REQUESTS.labels(request.method, route.path if route else "unmatched", response.status_code).inc()
        return response

    @app.get("/livez")
    def live():
        return {"status": "alive"}

    @app.get("/healthz")
    def health():
        from sqlalchemy import text
        try:
            with app.state.db() as db:
                db.execute(text("SELECT 1 FROM voice_profiles LIMIT 1"))
                db.execute(text("SELECT 1 FROM speech_platform_records LIMIT 1"))
            return {"status": "ready", "model_readiness": "see_authenticated_capabilities"}
        except Exception:
            return JSONResponse({"status": "not_ready", "detail": "Database/migrations unavailable"}, 503)

    @app.get("/v1/me")
    def me(principal=Depends(authenticate)):
        return principal

    @app.get("/v1/languages")
    def languages(principal=Depends(authenticate)):
        return [{"language_code": code, **value} for code, value in LANGUAGES.items()]

    @app.get("/metrics")
    def metrics(principal=Depends(authenticate)):
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    from apps.api.enrollment import router as enrollment_router
    app.include_router(enrollment_router)
    from apps.api.synthesis import router as synthesis_router
    app.include_router(synthesis_router)
    from apps.api.pronunciations import router as pronunciations_router
    app.include_router(pronunciations_router)
    from apps.api.saved_voice_presets import router as saved_presets_router
    app.include_router(saved_presets_router)
    from apps.api.profiles import router as profiles_router
    app.include_router(profiles_router)
    from apps.api.learning import router as learning_router
    app.include_router(learning_router)
    from apps.api.sessions import router as sessions_router
    app.include_router(sessions_router)
    from apps.api.research_lab import router as research_router
    app.include_router(research_router)
    from apps.api.sentiment import router as sentiment_router
    app.include_router(sentiment_router)
    from apps.api.realtime_tts import router as realtime_router
    app.include_router(realtime_router)
    from apps.api.spoken_assistant import router as assistant_router
    app.include_router(assistant_router)
    return app


app = create_app()
