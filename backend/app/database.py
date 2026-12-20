import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

# Vercel serverless: only /tmp is writable (ephemeral demo DB); local dev: ./lifeos.db
import tempfile as _tempfile
_default_sqlite = f"sqlite:///{_tempfile.gettempdir()}/lifeos.db" if os.environ.get("VERCEL") else "sqlite:///./lifeos.db"
DATABASE_URL = os.environ.get("DATABASE_URL", _default_sqlite)
# Neon/Vercel marketplace URLs may use postgresql+psycopg:// (v3) or plain
# postgresql:// — unify on psycopg v3 (installed via requirements).
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

if DATABASE_URL.startswith("sqlite"):
    _engine_kwargs = {"connect_args": {"check_same_thread": False}}
else:
    # Postgres (Neon): small pool like SVGI ERP (serverless/container scaling),
    # pre-ping so stale pooled connections don't surface as 500s.
    _engine_kwargs = {
        "pool_pre_ping": True,
        "pool_size": int(os.environ.get("LIFEOS_PG_POOL_SIZE", "2")),
        "max_overflow": int(os.environ.get("LIFEOS_PG_MAX_OVERFLOW", "2")),
    }
engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_notifications_dedupe_key():
    """Startup migration: add notifications.dedupe_key TEXT if missing.
    sqlite: PRAGMA table_info(notifications) + ALTER TABLE ADD COLUMN.
    Other DBs: try/except pass. Fresh DBs already get the column from the
    model via create_all (call this AFTER create_all)."""
    try:
        with engine.begin() as conn:
            if DATABASE_URL.startswith("sqlite"):
                rows = conn.execute(text("PRAGMA table_info(notifications)")).fetchall()
                if not rows:
                    return  # table does not exist yet
                names = [r[1] for r in rows]
                if "dedupe_key" not in names:
                    conn.execute(text("ALTER TABLE notifications ADD COLUMN dedupe_key TEXT"))
            else:
                from sqlalchemy import inspect
                insp = inspect(engine)
                if not insp.has_table("notifications"):
                    return
                cols = [c["name"] for c in insp.get_columns("notifications")]
                if "dedupe_key" not in cols:
                    conn.execute(text("ALTER TABLE notifications ADD COLUMN dedupe_key TEXT"))
    except Exception:
        pass
