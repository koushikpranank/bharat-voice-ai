from apps.api.db import tenant_write_lock
from services.speech_platform.store import decorate, queue_job, stock_profiles


def prepare_samples(app):
    settings = app.state.settings
    provider = getattr(app.state.providers, "standard_tts", None)
    tenants = {p["tenant_id"] for p in settings.api_keys.values() if p["role"] in {"admin", "operator"}}
    for tenant in tenants:
        with app.state.db() as db:
            tenant_write_lock(db, tenant)
            for profile in stock_profiles(settings, provider, tenant):
                profile = decorate(db, settings, tenant, profile)
                if profile.available and not profile.sample_ready:
                    queue_job(db, tenant, "sample", profile.id)
            db.commit()
