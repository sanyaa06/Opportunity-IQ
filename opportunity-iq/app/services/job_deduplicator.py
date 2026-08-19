import logging
from typing import List, Any
from urllib.parse import urlparse

from app.models.job import JobPosting

logger = logging.getLogger(__name__)


class JobDeduplicationError(Exception):
    """Base exception for job deduplication errors."""
    pass


def _normalize_string(s: Any) -> str:
    """Normalize strings by lowercasing and trimming whitespace."""
    if not s:
        return ""
    return str(s).strip().lower()


def _normalize_url_for_dedup(url: Any) -> str:
    """
    Normalize URLs for comparison by:
    - lowercasing
    - trimming whitespace
    - ignoring protocol (http vs https)
    - removing trailing slashes
    - removing query/tracking parameters
    """
    if not url:
        return ""
    
    url_str = str(url).strip().lower()
    if not url_str:
        return ""
        
    try:
        # Ignore protocol
        if url_str.startswith("http://"):
            url_str = url_str[7:]
        elif url_str.startswith("https://"):
            url_str = url_str[8:]
            
        # Parse the remaining url (adding // makes it parse netloc properly)
        parsed = urlparse(f"//{url_str}")
        
        path = parsed.path
        if path.endswith('/'):
            path = path[:-1]
            
        # Reconstruct without query parameters
        return parsed.netloc + path
    except Exception:
        # Fallback to naive string if parsing fails
        return url_str


def _job_debug_summary(job: JobPosting) -> dict[str, Any]:
    """Return a compact summary of the fields relevant to duplicate detection."""
    source_info = job.source_info
    return {
        "job_id": job.job_id,
        "provider": getattr(source_info, "platform", None),
        "external_job_id": getattr(source_info, "external_job_id", None),
        "title": job.title,
        "company": job.company_name,
        "location": job.location,
        "canonical_application_url": job.application_url,
        "source_original_url": getattr(source_info, "original_url", None),
        "source": getattr(job, "source", None),
    }


def _describe_duplicate_match(job_a: JobPosting, job_b: JobPosting, rule_name: str) -> str:
    """Render a compact log message describing a duplicate match."""
    left = _job_debug_summary(job_a)
    right = _job_debug_summary(job_b)
    return (
        "duplicate_match rule=%s "
        "job_a=%s | job_b=%s | "
        "job_a_source=%s | job_b_source=%s | "
        "job_a_external_job_id=%s | job_b_external_job_id=%s | "
        "job_a_title=%s | job_b_title=%s | "
        "job_a_company=%s | job_b_company=%s | "
        "job_a_location=%s | job_b_location=%s | "
        "job_a_canonical_url=%s | job_b_canonical_url=%s | "
        "job_a_original_url=%s | job_b_original_url=%s"
    ) % (
        rule_name,
        left["job_id"],
        right["job_id"],
        left["provider"],
        right["provider"],
        left["external_job_id"],
        right["external_job_id"],
        left["title"],
        right["title"],
        left["company"],
        right["company"],
        left["location"],
        right["location"],
        left["canonical_application_url"],
        right["canonical_application_url"],
        left["source_original_url"],
        right["source_original_url"],
    )


def _are_duplicates(j1: JobPosting, j2: JobPosting) -> bool:
    """Determine if two jobs are duplicates based on strong identity first."""
    # 1. Same canonical application URL.
    url1 = _normalize_url_for_dedup(j1.application_url)
    url2 = _normalize_url_for_dedup(j2.application_url)
    if url1 and url2 and url1 == url2:
        logger.info(_describe_duplicate_match(j1, j2, "canonical_application_url"))
        return True

    # 2. Same provider/source job URL.
    source_url1 = _normalize_url_for_dedup(j1.source_info.original_url if j1.source_info else None)
    source_url2 = _normalize_url_for_dedup(j2.source_info.original_url if j2.source_info else None)
    if source_url1 and source_url2 and source_url1 == source_url2:
        logger.info(_describe_duplicate_match(j1, j2, "provider_source_original_url"))
        return True

    # 3. Same provider/source job ID within the same platform.
    id1 = _normalize_string(j1.source_info.external_job_id) if j1.source_info else ""
    id2 = _normalize_string(j2.source_info.external_job_id) if j2.source_info else ""
    p1 = j1.source_info.platform if j1.source_info else None
    p2 = j2.source_info.platform if j2.source_info else None
    if id1 and id2 and id1 == id2 and p1 == p2:
        logger.info(_describe_duplicate_match(j1, j2, "provider_source_job_id"))
        return True

    # 4. Same normalized internal ID, when present.
    if j1.job_id and j2.job_id and j1.job_id == j2.job_id:
        logger.info(_describe_duplicate_match(j1, j2, "internal_job_id"))
        return True

    # Only use semantic fallback when we do not have reliable provider identity.
    if (url1 or url2 or source_url1 or source_url2 or id1 or id2):
        return False

    c1 = _normalize_string(j1.company_name)
    c2 = _normalize_string(j2.company_name)
    t1 = _normalize_string(j1.title)
    t2 = _normalize_string(j2.title)
    l1 = _normalize_string(j1.location)
    l2 = _normalize_string(j2.location)

    if c1 and t1 and c1 == c2 and t1 == t2:
        # Missing location alone must not be treated as a duplicate.
        if l1 and l2 and l1 == l2:
            logger.info(_describe_duplicate_match(j1, j2, "semantic_title_company_location"))
            return True

    return False


def _calculate_richness(job: JobPosting) -> tuple:
    """
    Calculate a score to determine the richest version of a job.
    Prioritizes:
    - longer description (most weight)
    - salary present
    - posted date present
    - application URL present
    """
    desc_len = len(job.raw_description) if job.raw_description else 0
    has_salary = 1 if job.salary_range is not None else 0
    has_posted_date = 1 if job.posted_date is not None else 0
    has_app_url = 1 if job.application_url is not None else 0
    
    return (desc_len, has_salary, has_posted_date, has_app_url)


def deduplicate_jobs(jobs: List[JobPosting]) -> List[JobPosting]:
    """
    Deduplicate a list of JobPosting objects in memory.
    
    Returns a list of unique JobPosting objects, preserving original 
    ordering where possible, and keeping the richest version of duplicates.
    """
    logger.info("Deduplication started")
    logger.info("Jobs before deduplication: %d", len(jobs))
    
    if not jobs:
        logger.info("Jobs after deduplication: 0")
        return []
    
    try:
        clusters = []

        # Group jobs that are duplicates of each other
        for job in jobs:
            found_cluster = False
            for cluster in clusters:
                if any(_are_duplicates(job, member) for member in cluster):
                    cluster.append(job)
                    found_cluster = True
                    logger.info(
                        "duplicate_cluster_summary kept_job_id=%s rejected_job_id=%s matched_against=%s",
                        cluster[0].job_id if cluster else None,
                        job.job_id,
                        [member.job_id for member in cluster],
                    )
                    break
            if not found_cluster:
                clusters.append([job])

        # Identify which instances to keep and their original position (using the first seen member's index)
        jobs_to_keep = {}
        for cluster in clusters:
            if len(cluster) > 1:
                logger.info("Duplicate detected")
                logger.info(
                    "duplicate_cluster_summary cluster_job_ids=%s kept_job_id=%s",
                    [member.job_id for member in cluster],
                    max(cluster, key=_calculate_richness).job_id,
                )
            richest_job = max(cluster, key=_calculate_richness)
            # Find the original index of the first member of this cluster
            first_member_idx = min(jobs.index(member) for member in cluster)
            jobs_to_keep[first_member_idx] = richest_job

        # Preserve original order based on the first occurrence of any duplicate in the cluster
        sorted_indices = sorted(jobs_to_keep.keys())
        result = [jobs_to_keep[idx] for idx in sorted_indices]

        logger.info("Jobs after deduplication: %d", len(result))
        return result
        
    except Exception as e:
        raise JobDeduplicationError(f"Error during job deduplication: {e}") from e
