"""
Database session management.
"""
import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy.orm import Session

from app.db.database import SessionLocal

logger = logging.getLogger(__name__)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Context manager that yields a database session and safely closes it on exit.
    """
    session = SessionLocal()
    try:
        logger.debug("session opened")
        yield session
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()
        logger.debug("session closed")
