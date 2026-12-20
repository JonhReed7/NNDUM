import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

import httpx
from pydriller import Commit, Repository
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.repository_checkout import (
    build_authenticated_url,
    with_cloned_repository,
)
from app.models.analyse_model import AnalysisStatus
from app.models.notification_model import Notification
from app.models.sprint_model import Sprint
from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.metrics_schemas import RepositoryMetrics
from app.services.metrics.api_metrics import (
    calculate_mutual_pr_review,
    calculate_stale_branches,
    calculate_team_engagement,
    fetch_github_activity_logins,
    calculate_pr_first_response_time,
    calculate_github_issues_contribution,
    calculate_pull_request_flow,
    calculate_github_actions_ci,
)
from app.services.metrics.contribution_rating import build_developer_ratings
from app.services.metrics.git_metrics import (
    calculate_changes_volume_distribution,
    calculate_commit_messages_quality,
    calculate_deadline_activity,
    calculate_repository_cleanliness,
    calculate_work_regularity,
    calculate_git_history_signals,
)
from app.services.metrics.repo_files_metrics import calculate_readme_completeness

logger = logging.getLogger(__name__)


class RepositoryAnalysisService:
    def __init__(self, session: AsyncSession) -> None:
        self._analyses = AnalysisRepository(session)

    async def run(
        self,
        analysis_id: str,
        github_token: str | None = None,
        sprint_start: datetime | None = None,
        sprint_end: datetime | None = None,
        team_members: list[dict] | None = None,
    ) -> None:
        claimed = await self._analyses.claim_for_processing(analysis_id)
        if not claimed:
            logger.info(
                "Skipping analysis %s: missing or status is not pending", analysis_id
            )
            return

        analysis = await self._analyses.get(analysis_id)
        if analysis is None:
            logger.error("Claimed analysis %s could not be loaded", analysis_id)
            return

        if github_token is None and analysis.user_id:
            github_token = await self._analyses.get_user_github_token(analysis.user_id)
        timezone_name = analysis.timezone or await self._analyses.get_project_timezone(
            analysis.project_id
        ) or "UTC"
        if analysis.sprint_id:
            sprint = await self._analyses.get_sprint(analysis.sprint_id)
            if sprint is not None:
                sprint_start, sprint_end = sprint.start_date, sprint.end_date

        if team_members is None and analysis.project_id:
            team_members = await self._analyses.get_project_team_members(analysis.project_id)

        logger.info("Analysis %s started", analysis_id)
        try:
            metrics = await self._collect_metrics(
                analysis.repo_url,
                github_token,
                sprint_start,
                sprint_end,
                team_members,
                timezone_name,
            )
            analysis.metrics_result = metrics.model_dump(mode="json")
            analysis.status = AnalysisStatus.COMPLETED
            analysis.error_message = None
            logger.info("Analysis %s completed", analysis_id)
        except Exception as exc:
            logger.exception(
                "Analysis %s failed with %s", analysis_id, type(exc).__name__
            )
            analysis.status = AnalysisStatus.FAILED
            analysis.error_message = _user_facing_error(exc)
        finally:
            analysis.completed_at = datetime.now(timezone.utc)
            if analysis.user_id:
                self._analyses.add_notification(Notification(
                    user_id=analysis.user_id,
                    analysis_id=analysis.id,
                    message="Анализ завершён" if analysis.status == AnalysisStatus.COMPLETED else "Анализ завершился с ошибкой",
                ))
            await self._analyses.save()
            await self._analyses.commit()

    async def _collect_metrics(
        self,
        repo_url: str,
        github_token: str | None,
        sprint_start: datetime | None,
        sprint_end: datetime | None,
        team_members: list[dict] | None,
        timezone_name: str,
    ) -> RepositoryMetrics:
        clone_url = build_authenticated_url(repo_url, github_token)
        local_task = asyncio.to_thread(
            with_cloned_repository,
            clone_url,
            lambda path: _analyze_local_repository(
                path, sprint_start, sprint_end, timezone_name
            ),
        )
        activity_task = fetch_github_activity_logins(
            repo_url, github_token, sprint_start, sprint_end
        )
        stale_task = calculate_stale_branches(repo_url, github_token, 14)
        response_task = calculate_pr_first_response_time(
            repo_url, github_token, sprint_start, sprint_end
        )
        review_task = calculate_mutual_pr_review(
            repo_url, github_token, sprint_start, sprint_end, team_members
        )
        issues_task = calculate_github_issues_contribution(
            repo_url, github_token, sprint_start, sprint_end
        )
        pr_flow_task = calculate_pull_request_flow(
            repo_url, github_token, sprint_start, sprint_end
        )
        ci_task = calculate_github_actions_ci(
            repo_url, github_token, sprint_start, sprint_end
        )

        outcomes = await asyncio.gather(
            local_task,
            activity_task,
            stale_task,
            response_task,
            review_task,
            issues_task,
            pr_flow_task,
            ci_task,
            return_exceptions=True,
        )
        git_result, activity, stale, response, reviews, issues, pr_flow, ci = outcomes
        if isinstance(git_result, BaseException):
            raise git_result

        git_metrics, commits = git_result
        optional_results = {
            "GitHub activity/engagement": activity,
            "stale branches": stale,
            "PR first response time": response,
            "mutual PR review": reviews,
            "GitHub Issues contribution": issues,
            "PR flow": pr_flow,
            "GitHub Actions CI": ci,
        }
        for metric_name, result in optional_results.items():
            if isinstance(result, BaseException):
                logger.warning(
                    "Analysis GitHub metric unavailable (%s): %s",
                    metric_name,
                    type(result).__name__,
                    exc_info=(type(result), result, result.__traceback__),
                )

        engagement = (
            calculate_team_engagement(commits, activity, team_members)
            if not isinstance(activity, BaseException)
            else None
        )
        issues_result = None if isinstance(issues, BaseException) else issues
        pr_flow_result = None if isinstance(pr_flow, BaseException) else pr_flow
        reviews_result = None if isinstance(reviews, BaseException) else reviews
        developer_ratings = build_developer_ratings(
            issues_result,
            pr_flow_result,
            reviews_result,
            sprint_start,
            sprint_end,
            team_members,
        )

        return RepositoryMetrics.model_validate(
            {
                "team_engagement": engagement,
                "stale_branches": None if isinstance(stale, BaseException) else stale,
                "pr_first_response_time": None if isinstance(response, BaseException) else response,
                "mutual_pr_review": reviews_result,
                "github_issues_contribution": issues_result,
                "pull_request_flow": pr_flow_result,
                "github_actions_ci": None if isinstance(ci, BaseException) else ci,
                "developer_ratings": developer_ratings,
                **git_metrics,
            }
        )


def _user_facing_error(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "GitHub не ответил вовремя. Повторите анализ позднее."
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        if status_code in (401, 403):
            return "Нет доступа к репозиторию или данным GitHub. Проверьте URL и права доступа."
        if status_code == 404:
            return "Репозиторий или данные GitHub не найдены. Проверьте URL и доступ."
        if status_code == 429:
            return "GitHub ограничил число запросов. Повторите анализ позднее."
    if isinstance(exc, ValueError):
        return "Не удалось обработать URL репозитория или данные GitHub. Проверьте URL и повторите анализ."
    return "Не удалось проанализировать репозиторий. Проверьте доступ и попробуйте запустить анализ повторно."


def _analyze_local_repository(
    repo_path: Path,
    sprint_start: datetime | None,
    sprint_end: datetime | None,
    timezone_name: str = "UTC",
) -> tuple[dict, list[Commit]]:
    commits = list(
        Repository(
            path_to_repo=str(repo_path),
            since=sprint_start,
            to=sprint_end,
        ).traverse_commits()
    )
    return (
        {
            "sprint_commits_counts": len(commits),
            "changes_volume_distribution": calculate_changes_volume_distribution(commits),
            "commits_quality": calculate_commit_messages_quality(commits),
            "repository_cleanliness": calculate_repository_cleanliness(commits),
            "readme_analyse": calculate_readme_completeness(repo_path),
            "regularity_heatmap": calculate_work_regularity(
                commits, timezone_name=timezone_name
            ),
            "deadline_activity": calculate_deadline_activity(
                commits, sprint_end, timezone_name=timezone_name
            ),
            "git_history_signals": calculate_git_history_signals(commits, repo_path),
        },
        commits,
    )
