"""
PostgreSQL Database Engine & Session Management Stub.
Sets up async SQLAlchemy session maker and base declarative model.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from app.config import settings

# Async SQLAlchemy engine placeholder
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()


async def get_db_session():
    """Dependency helper providing async database session."""
    async with AsyncSessionLocal() as session:
        yield session
