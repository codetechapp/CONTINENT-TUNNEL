"""Database engine/session. PostgreSQL in production, SQLite fallback for tests."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from .config import get_settings

settings = get_settings()
url = settings.database_url
# SQLite fallback for local tests (no PG server): CT_DATABASE_URL=sqlite:///./test.db
if url.startswith("sqlite"):
    engine = create_engine(url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def ensure_columns():
    """Lightweight, honest auto-migration: adds columns introduced by new validated
    features to EXISTING databases (PostgreSQL and SQLite). create_all() only
    creates missing TABLES, never missing columns — without this, upgrading a
    production database would crash on the first query using a new column."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    if "clients" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("clients")}
        if "connection_type" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE clients ADD COLUMN connection_type VARCHAR(16)"))

ensure_columns()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
