import asyncio
import logging

from app.services.analyzer import run_repository_analysis
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="repository_analysis.run")
def run_repository_analysis_task(analysis_id: str) -> None:
    logger.info("Worker received analysis %s", analysis_id)
    try:
        asyncio.run(run_repository_analysis(analysis_id=analysis_id))
    except Exception:
        logger.exception("Worker could not complete analysis %s", analysis_id)
        raise
