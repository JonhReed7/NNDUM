import asyncio
import logging

from app.core.config import settings
from app.services.analyzer import run_repository_analysis
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True, name="repository_analysis.run",
    time_limit=settings.ANALYSIS_TIME_LIMIT, reject_on_worker_lost=True,
)
def run_repository_analysis_task(self, analysis_id: str) -> None:
    logger.info("Worker received analysis %s", analysis_id)
    try:
        asyncio.run(run_repository_analysis(
            analysis_id=analysis_id,
            task_id=self.request.id,
            redelivered=bool((self.request.delivery_info or {}).get("redelivered")),
        ))
    except Exception:
        logger.exception("Worker could not complete analysis %s", analysis_id)
        raise
