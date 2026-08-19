"""
Tests for database initialization and session lifecycle.
"""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.session import get_session
import app.db.session as session_module


@pytest.fixture
def memory_engine():
    """Create an in-memory SQLite engine."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def memory_session_factory(memory_engine):
    """Session factory bound to in-memory engine."""
    return sessionmaker(autocommit=False, autoflush=False, bind=memory_engine)


def test_database_initialization(memory_engine):
    """Test that the database initializes and Base metadata creates tables."""
    with memory_engine.connect() as conn:
        result = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table';"))
        tables = [row[0] for row in result]
        assert "jobs" in tables


def test_get_session_lifecycle(monkeypatch):
    """Test that the get_session context manager yields a session and closes it."""
    from unittest.mock import MagicMock
    mock_session = MagicMock()
    mock_session_factory = MagicMock(return_value=mock_session)
    
    monkeypatch.setattr(session_module, "SessionLocal", mock_session_factory)
    
    with get_session() as s:
        assert s is mock_session
        assert not mock_session.close.called
        
    mock_session.close.assert_called_once()
