import asyncio

from app.services.analyzer import run_repository_analysis
from app.tasks.celery_app import celery_app


@celery_app.task(
    name="repository_analysis.run",
)
def run_repository_analysis_task(analysis_id: str) -> None:
    asyncio.run(run_repository_analysis(analysis_id=analysis_id))
