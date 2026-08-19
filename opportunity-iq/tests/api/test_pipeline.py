"""Focused API tests for the development manual pipeline trigger."""

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.services.scheduler import PipelineRunSummary

client = TestClient(app)


def _configured_scheduler() -> MagicMock:
    scheduler = MagicMock()
    scheduler.is_active = False
    scheduler.run_once = AsyncMock(return_value=True)
    scheduler.last_run_summary = PipelineRunSummary(
        status="completed",
        message="Pipeline completed.",
        fetched=20,
        normalized=19,
        deduplicated=18,
        inserted=5,
        updated=13,
        evaluated=5,
        deferred=13,
        failed=1,
    )
    return scheduler


def test_manual_pipeline_run_delegates_to_shared_run_once_and_returns_summary():
    scheduler = _configured_scheduler()
    app.state.scheduler = scheduler

    response = client.post("/pipeline/run")

    assert response.status_code == 200
    scheduler.run_once.assert_awaited_once_with()
    assert response.json() == {
        "status": "completed",
        "message": "Pipeline completed.",
        "fetched": 20,
        "normalized": 19,
        "deduplicated": 18,
        "inserted": 5,
        "updated": 13,
        "evaluated": 5,
        "deferred": 13,
        "failed": 1,
    }


def test_manual_pipeline_run_returns_conflict_without_starting_second_run():
    scheduler = _configured_scheduler()
    scheduler.is_active = True
    app.state.scheduler = scheduler

    response = client.post("/pipeline/run")

    assert response.status_code == 409
    assert response.json() == {"detail": "Pipeline run already in progress"}
    scheduler.run_once.assert_not_awaited()


def test_manual_pipeline_failure_returns_safe_server_error():
    scheduler = _configured_scheduler()
    scheduler.run_once.return_value = False
    scheduler.last_run_summary = PipelineRunSummary(
        status="failed",
        message="Pipeline run failed.",
    )
    app.state.scheduler = scheduler

    response = client.post("/pipeline/run")

    assert response.status_code == 500
    assert response.json() == {"detail": "Pipeline run failed"}


def test_pipeline_status_uses_shared_active_state():
    scheduler = _configured_scheduler()
    scheduler.is_active = True
    app.state.scheduler = scheduler

    response = client.get("/pipeline/status")

    assert response.status_code == 200
    assert response.json() == {"is_running": True}


def test_pipeline_status_reports_idle_shared_state():
    scheduler = _configured_scheduler()
    app.state.scheduler = scheduler

    response = client.get("/pipeline/status")

    assert response.status_code == 200
    assert response.json() == {"is_running": False}
