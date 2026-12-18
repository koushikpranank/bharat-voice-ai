import time
import uuid

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def uid():
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Voice(Base):
    __tablename__ = "voice_profiles"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(100))
    speaker_id: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Consent(Base):
    __tablename__ = "speaker_consents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    voice_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True, unique=True)
    version: Mapped[str] = mapped_column(String(30))
    scope: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    attested_by: Mapped[str] = mapped_column(String(100))
    verified_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    granted_at: Mapped[float] = mapped_column(Float, default=time.time)
    revoked_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class Recording(Base):
    __tablename__ = "recordings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    voice_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True)
    language_code: Mapped[str] = mapped_column(String(10))
    style: Mapped[str] = mapped_column(String(20))
    transcript: Mapped[str] = mapped_column(Text)
    transcript_verified: Mapped[bool] = mapped_column(default=False)
    master_key: Mapped[str] = mapped_column(String(200))
    reference_key: Mapped[str] = mapped_column(String(200))
    sample_rate: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    qc_status: Mapped[str] = mapped_column(String(20), default="pending")
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Media(Base):
    __tablename__ = "generated_media"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    voice_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True)
    object_key: Mapped[str] = mapped_column(String(200))
    language_code: Mapped[str] = mapped_column(String(10))
    model_version: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[float] = mapped_column(Float)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Trial(Base):
    __tablename__ = "voice_trials"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    voice_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True)
    recording_id: Mapped[str] = mapped_column(String(32))
    media_id: Mapped[str] = mapped_column(String(32))
    language_code: Mapped[str] = mapped_column(String(10))
    text_hash: Mapped[str] = mapped_column(String(64))
    text_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    naturalness: Mapped[float | None] = mapped_column(Float, nullable=True)
    identity_approved: Mapped[bool] = mapped_column(default=False)
    pronunciation_approved: Mapped[bool] = mapped_column(default=False)
    reviewer: Mapped[str | None] = mapped_column(String(100), nullable=True)


class Conversation(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    voice_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True)
    input_language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    output_language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    history: Mapped[list] = mapped_column(JSON, default=list)
    generation: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    expires_at: Mapped[float] = mapped_column(Float)


class Ticket(Base):
    __tablename__ = "websocket_tickets"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    actor_id: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[float] = mapped_column(Float)


class Audit(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    actor_id: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[str] = mapped_column(String(100))
    request_id: Mapped[str] = mapped_column(String(100))
    timestamp: Mapped[float] = mapped_column(Float, default=time.time)


class SpeechRecord(Base):
    __tablename__ = "speech_platform_records"
    tenant_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    state: Mapped[str] = mapped_column(String(30), default="active", index=True)
    available_at: Mapped[float] = mapped_column(Float, default=0, index=True)
    lease_until: Mapped[float] = mapped_column(Float, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


def make_database(url):
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {},
                           pool_pre_ping=True)
    return engine, sessionmaker(engine, expire_on_commit=False)


def tenant_write_lock(db, tenant_id):
    """Serialize quota admission, including across gateway processes on PostgreSQL."""
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:tenant))"), {"tenant": tenant_id})
    elif db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
