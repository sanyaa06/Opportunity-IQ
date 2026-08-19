"""
Database initialization and core setup for OpportunityIQ.
"""
import logging
from typing import Optional

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)


def _get_database_url() -> str:
    """Retrieve the configured database URL or fallback to local SQLite."""
    if settings.DATABASE_URL:
        return settings.DATABASE_URL
    
    # Fallback to local SQLite
    sqlite_path = settings.DATA_DIRECTORY / "opportunity_iq.db"
    return f"sqlite:///{sqlite_path}"


DATABASE_URL = _get_database_url()

# For SQLite, we need connect_args={"check_same_thread": False} to avoid thread issues
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

class Base(DeclarativeBase):
    """Base class for all SQLAlchemy declarative models."""
    pass

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    # echo=True could be enabled in debug mode, but left off for production
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Import models so declarative metadata is registered before schema creation.
from app.db import models  # noqa: F401

# Ensure the schema exists before serving requests.
Base.metadata.create_all(bind=engine)


def _apply_additive_job_schema_migrations() -> None:
    """Apply additive schema changes for deployments without Alembic history."""
    inspector = inspect(engine)
    if "jobs" not in inspector.get_table_names():
        return

    column_names = {column["name"] for column in inspector.get_columns("jobs")}
    if "normalized_payload" not in column_names:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE jobs ADD COLUMN normalized_payload JSON")
            )


_apply_additive_job_schema_migrations()


logger.info(f"database initialized with URL: {DATABASE_URL.split('://')[0]}://***")
