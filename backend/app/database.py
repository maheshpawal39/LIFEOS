import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./lifeos.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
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
