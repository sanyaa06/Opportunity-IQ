"""
Tests for IngestionPipeline orchestration.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.ingestion.base import JobProvider, JobProviderError
from app.models.job import JobPosting, IngestionResult
from app.services.ingestion_pipeline import IngestionPipeline, IngestionPipelineError
from app.services.job_storage import JobStorageService, JobStorageError
from app.services.job_normalizer import JobNormalizationError


@pytest.fixture
def mock_provider():
    provider = MagicMock(spec=JobProvider)
    provider.fetch_jobs = AsyncMock()
    provider.fetch_job_details = AsyncMock()
    return provider


@pytest.fixture
def mock_storage():
    storage = MagicMock(spec=JobStorageService)
    return storage


@pytest.fixture
def pipeline(mock_provider, mock_storage):
    return IngestionPipeline(provider=mock_provider, storage_service=mock_storage)


@pytest.mark.asyncio
async def test_successful_ingestion(pipeline, mock_provider, mock_storage):
    # Setup provider responses
    mock_provider.fetch_jobs.return_value = [
        {"job_id": "1", "title": "Dev", "company": "Tech", "url": "http://1"},
        {"job_id": "2", "title": "QA", "company": "Tech", "url": "http://2"}
    ]
    mock_provider.fetch_job_details.side_effect = [
        {"job_id": "1", "title": "Dev", "company": "Tech", "url": "http://1", "source": "naukri"},
        {"job_id": "2", "title": "QA", "company": "Tech", "url": "http://2", "source": "naukri"}
    ]
    
    # Setup storage responses
    mock_storage.store_job.side_effect = ["NEW", "EXISTING"]
    
    result = await pipeline.run(keywords="python", provider_name="naukri")
    
    assert isinstance(result, IngestionResult)
    assert result.jobs_fetched == 2
    assert result.jobs_normalized == 2
    assert result.jobs_deduplicated == 2
    assert result.jobs_inserted == 1
    assert result.jobs_updated == 1
    assert result.jobs_failed == 0
    assert result.processing_time_ms >= 0


@pytest.mark.asyncio
async def test_partial_failures_continue_processing(pipeline, mock_provider, mock_storage):
    # Setup 3 jobs
    mock_provider.fetch_jobs.return_value = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    
    # Job 1 fails at fetch_details
    # Job 2 succeeds but fails at normalization (mocked indirectly by returning invalid data)
    # Job 3 succeeds end-to-end
    
    async def fetch_details_side_effect(summary):
        if summary["id"] == "1":
            raise JobProviderError("Failed to fetch")
        elif summary["id"] == "2":
            return {}  # Empty dict will fail normalization
        else:
            return {"job_id": "3", "title": "Data", "company": "A", "url": "http://3"}
            
    mock_provider.fetch_job_details.side_effect = fetch_details_side_effect
    mock_storage.store_job.return_value = "NEW"
    
    result = await pipeline.run()
    
    assert result.jobs_fetched == 3
    assert result.jobs_normalized == 1  # Only Job 3 normalizes
    assert result.jobs_deduplicated == 1
    assert result.jobs_inserted == 1
    assert result.jobs_failed == 2  # Job 1 (fetch), Job 2 (normalize)


@pytest.mark.asyncio
async def test_storage_failure_handled(pipeline, mock_provider, mock_storage):
    mock_provider.fetch_jobs.return_value = [{"id": "1"}]
    mock_provider.fetch_job_details.return_value = {"job_id": "1", "title": "Dev", "company": "T", "url": "u"}
    
    mock_storage.store_job.side_effect = JobStorageError("DB Down")
    
    result = await pipeline.run()
    
    assert result.jobs_fetched == 1
    assert result.jobs_normalized == 1
    assert result.jobs_deduplicated == 1
    assert result.jobs_inserted == 0
    assert result.jobs_updated == 0
    assert result.jobs_failed == 1


@pytest.mark.asyncio
async def test_deduplication_in_pipeline(pipeline, mock_provider, mock_storage):
    # Provide exactly duplicate jobs from the provider
    mock_provider.fetch_jobs.return_value = [{"id": "1"}, {"id": "2"}]
    mock_provider.fetch_job_details.side_effect = [
        {"job_id": "1", "title": "Dev", "company": "Tech", "url": "http://same"},
        {"job_id": "2", "title": "Dev", "company": "Tech", "url": "http://same"}
    ]
    mock_storage.store_job.return_value = "NEW"
    
    result = await pipeline.run()
    
    assert result.jobs_fetched == 2
    assert result.jobs_normalized == 2
    assert result.jobs_deduplicated == 1  # Deduplicator should drop one
    assert result.jobs_inserted == 1
    assert result.jobs_failed == 0
    assert mock_storage.store_job.call_count == 1
