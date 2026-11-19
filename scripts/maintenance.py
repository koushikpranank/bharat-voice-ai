"""Run periodically: expires generated media/context; retries partially completed voice purges."""
import time
from types import SimpleNamespace

from sqlalchemy import delete, select

from apps.api.db import Consent, Conversation, Media, Ticket, Voice, make_database
from apps.api.enrollment import purge_voice
from apps.api.settings import Settings
from services.storage import MediaStore

settings = Settings()
settings.validate_runtime()
engine, factory = make_database(settings.database_url)
storage = MediaStore(settings)
request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(storage=storage)))
with factory() as db:
    for media in db.scalars(select(Media).where(Media.expires_at < time.time())).all():
        storage.delete(media.object_key)
        db.delete(media)
    for session in db.scalars(select(Conversation).where(Conversation.expires_at < time.time())).all():
        session.history, session.status = [], "closed"
    db.execute(delete(Ticket).where(Ticket.expires_at < time.time()))
    for voice in db.scalars(select(Voice).where(Voice.status.in_(["revoked", "deleted"]))):
        purge_voice(request, db, voice)
        if voice.status == "deleted":
            voice.name, voice.speaker_id = "Deleted voice", "deleted"
            db.execute(delete(Consent).where(Consent.voice_id == voice.id))
    db.commit()
engine.dispose()
print("Maintenance completed. No speech content logged.")
