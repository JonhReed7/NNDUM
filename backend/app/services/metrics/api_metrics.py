import asyncio
import re
from datetime import datetime, timezone
from statistics import median
from urllib.parse import urlparse
import httpx
from pydriller import Commit
from app.schemas.metrics_schemas import (
    MutualPullRequestReview, PullRequestResponseTimes, StaleBranches,
    TeamEngagement, GitHubIssuesContribution, PullRequestFlow, GitHubActionsCI,
)



async def _github_get(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict | None = None,
    attempts: int = 3,
) -> httpx.Response:
    """Retry transient network failures without hiding GitHub HTTP responses."""
    for attempt in range(attempts):
        try:
            return await client.get(url, params=params)
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt + 1 == attempts:
                raise
            await asyncio.sleep(0.5 * (2 ** attempt))
    raise RuntimeError("GitHub request retries exhausted")

def _parse_repo_owner_and_name(repo_url: str) -> tuple[str, str]:
    """Извлекает owner и repo из URL вида https://github.com/owner/repo.git"""
    path = urlparse(str(repo_url)).path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) < 2:
        raise ValueError(f"Некорректный URL репозитория: {repo_url}")
    return parts[-2], parts[-1]


def _is_within_sprint(
    dt_str: str | None,
    sprint_start: datetime | None,
    sprint_end: datetime | None,
) -> bool:
    """Проверяет, попадает ли ISO-дата из API в границы спринта."""
    if not dt_str:
        return False
    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    if sprint_start and dt < sprint_start:
        return False
    if sprint_end and dt > sprint_end:
        return False
    return True


async def fetch_github_activity_logins(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
) -> dict:
    """
    Собирает через GitHub API:
    - список всех коллабораторов (если команда не задана вручную)
    - логины тех, кто создавал PR за спринт
    - логины тех, кто оставлял комментарии в PR/Issues или делал ревью за спринт
    """
    owner, repo = _parse_repo_owner_and_name(repo_url)
    base_url = f"https://api.github.com/repos/{owner}/{repo}"

    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    pr_authors: set[str] = set()
    commenters: set[str] = set()
    collaborators: list[str] = []

    async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
        # 1. Получаем коллабораторов репозитория (резервный список команды)
        collab_resp = await _github_get(client, f"{base_url}/collaborators")
        if collab_resp.status_code == 200:
            collaborators = [
                user["login"].lower()
                for user in collab_resp.json()
                if user.get("type") == "User"
            ]

        # 2. Получаем Pull Requests за период
        prs_resp = await _github_get(client,
            f"{base_url}/pulls",
            params={"state": "all", "sort": "updated", "direction": "desc", "per_page": 100},
        )
        if prs_resp.status_code == 200:
            for pr in prs_resp.json():
                if _is_within_sprint(pr.get("created_at"), sprint_start, sprint_end):
                    login = pr.get("user", {}).get("login")
                    if login:
                        pr_authors.add(login.lower())

                # Проверяем ревью по каждому свежему PR
                if _is_within_sprint(pr.get("updated_at"), sprint_start, sprint_end):
                    pr_number = pr["number"]
                    reviews_resp = await _github_get(client, f"{base_url}/pulls/{pr_number}/reviews")
                    if reviews_resp.status_code == 200:
                        for rev in reviews_resp.json():
                            if _is_within_sprint(rev.get("submitted_at"), sprint_start, sprint_end):
                                rev_login = rev.get("user", {}).get("login")
                                if rev_login:
                                    commenters.add(rev_login.lower())

        # 3. Получаем комментарии в Issues и Pull Requests
        comments_params = {"per_page": 100}
        if sprint_start:
            comments_params["since"] = sprint_start.isoformat()

        comments_resp = await _github_get(client, f"{base_url}/issues/comments", params=comments_params)
        if comments_resp.status_code == 200:
            for comment in comments_resp.json():
                if _is_within_sprint(comment.get("created_at"), sprint_start, sprint_end):
                    c_login = comment.get("user", {}).get("login")
                    if c_login:
                        commenters.add(c_login.lower())

    return {
        "collaborators": collaborators,
        "pr_authors": pr_authors,
        "commenters": commenters,
    }


def calculate_team_engagement(
    commits: list[Commit],
    github_activity: dict,
    team_members: list[dict] | None = None,
) -> TeamEngagement:
    """
    Метрика №1: Вовлечённость участников.
    Считает долю участников команды, у которых за спринт был хотя бы 1 коммит, PR или комментарий/ревью.
    """
    # Собираем все email и имена авторов из коммитов спринта
    active_commit_emails: set[str] = set()
    for commit in commits:
        if commit.merge:
            continue
        if commit.author.email:
            active_commit_emails.add(commit.author.email.lower())

    pr_authors: set[str] = github_activity.get("pr_authors", set())
    commenters: set[str] = github_activity.get("commenters", set())

    # Если состав команды не передан явно — формируем его из коллабораторов репозитория
    if not team_members:
        logins = set(github_activity.get("collaborators", [])) | pr_authors | commenters
        team_members = [
            {"name": login, "github_login": login, "emails": []}
            for login in sorted(logins)
        ]

    members_report = []
    active_members_count = 0

    for member in team_members:
        login = (member.get("github_login") or "").lower()
        emails = {e.lower() for e in member.get("emails", [])}

        has_commit = bool(emails & active_commit_emails)
        has_pr = login in pr_authors
        has_comment = login in commenters

        is_active = has_commit or has_pr or has_comment
        if is_active:
            active_members_count += 1

        members_report.append({
            "name": member.get("name") or login,
            "github_login": login or None,
            "is_active": is_active,
            "has_commit": has_commit,
            "has_pr": has_pr,
            "has_comment_or_review": has_comment,
        })

    total_members = len(team_members)
    engagement_percent = (
        round((active_members_count / total_members) * 100, 2)
        if total_members > 0
        else 0.0
    )

    return TeamEngagement.model_validate({
        "total_team_members": total_members,
        "active_members_count": active_members_count,
        "engagement_percent": engagement_percent,
        "members": members_report,
    })



async def calculate_stale_branches(
    repo_url: str,
    github_token: str | None = None,
    stale_days_threshold: int = 7,
    ignore_branches: set[str] | None = None,
) -> StaleBranches:
    """
    Метрика №10: Ветки без активности.
    Возвращает количество и список открытых веток, в которых не было новых коммитов
    дольше `stale_days_threshold` дней (по умолчанию 7).
    """
    if ignore_branches is None:
        ignore_branches = {"main", "master", "develop", "dev"}

    owner, repo = _parse_repo_owner_and_name(repo_url)
    base_url = f"https://api.github.com/repos/{owner}/{repo}"

    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    now = datetime.now(timezone.utc)

    async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
        # 1. Получаем все открытые ветки
        branches_resp = await _github_get(client,
            f"{base_url}/branches",
            params={"per_page": 100},
        )
        if branches_resp.status_code != 200:
            raise RuntimeError(
                f"Не удалось получить ветки репозитория (HTTP {branches_resp.status_code})"
            )

        raw_branches = branches_resp.json()

        target_branches = [
            b for b in raw_branches
            if b.get("name") not in ignore_branches
        ]

        # 2. Вспомогательная корутина для получения даты последнего коммита конкретной ветки
        async def _get_branch_activity(branch_obj: dict) -> dict | None:
            branch_name = branch_obj["name"]
            commit_sha = branch_obj["commit"]["sha"]

            commit_resp = await _github_get(client, f"{base_url}/commits/{commit_sha}")
            if commit_resp.status_code != 200:
                return None

            commit_data = commit_resp.json()
            commit_info = commit_data.get("commit", {})

            date_str = (
                commit_info.get("committer", {}).get("date")
                or commit_info.get("author", {}).get("date")
            )
            if not date_str:
                return None

            last_commit_dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            days_inactive = round((now - last_commit_dt).total_seconds() / 86400, 1)

            author_login = (
                (commit_data.get("author") or {}).get("login")
                or commit_info.get("author", {}).get("name")
            )

            return {
                "branch_name": branch_name,
                "last_commit_sha": commit_sha[:7],
                "last_commit_date": last_commit_dt.isoformat(),
                "last_author": author_login,
                "days_inactive": days_inactive,
                "is_stale": days_inactive >= stale_days_threshold,
            }

        # 3. Запрашиваем детали по всем веткам параллельно
        results = await asyncio.gather(
            *(_get_branch_activity(b) for b in target_branches)
        )

    evaluated_branches = [r for r in results if r is not None]
    stale_branches = sorted(
        [b for b in evaluated_branches if b["is_stale"]],
        key=lambda x: x["days_inactive"],
        reverse=True,
    )

    total_feature_branches = len(evaluated_branches)
    stale_count = len(stale_branches)
    stale_share_percent = (
        round((stale_count / total_feature_branches) * 100, 2)
        if total_feature_branches > 0
        else 0.0
    )

    return StaleBranches.model_validate({
        "stale_days_threshold": stale_days_threshold,
        "total_open_feature_branches": total_feature_branches,
        "stale_branches_count": stale_count,
        "stale_branches_share_percent": stale_share_percent,
        "stale_branches": stale_branches,
    })


def _parse_iso_dt(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))


def _is_valid_colleague(user_obj: dict | None, pr_author_login: str) -> bool:
    """Проверяет, что событие оставил коллега, а не сам автор PR и не бот."""
    if not user_obj:
        return False
    login = (user_obj.get("login") or "").lower()
    user_type = user_obj.get("type") or ""
    if not login or login == pr_author_login:
        return False
    if user_type == "Bot" or login.endswith("[bot]"):
        return False
    return True


async def calculate_pr_first_response_time(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
) -> PullRequestResponseTimes:
    """
    Метрика №7: Время до первого отклика на PR.
    Считает время (в часах и минутах) от создания PR до первого ревью или комментария от коллеги.
    """
    owner, repo = _parse_repo_owner_and_name(repo_url)
    base_url = f"https://api.github.com/repos/{owner}/{repo}"

    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
        # 1. Получаем список всех PR (открытых и закрытых/смерженных)
        prs_resp = await _github_get(client,
            f"{base_url}/pulls",
            params={"state": "all", "sort": "created", "direction": "desc", "per_page": 100},
        )
        if prs_resp.status_code != 200:
            raise RuntimeError(
                f"Не удалось получить список PR (HTTP {prs_resp.status_code})"
            )

        # Отбираем PR, созданные в рамках спринта
        sprint_prs = [
            pr for pr in prs_resp.json()
            if _is_within_sprint(pr.get("created_at"), sprint_start, sprint_end)
        ]

        # 2. Вспомогательная корутина для анализа откликов по одному PR
        async def _analyze_single_pr(pr: dict) -> dict:
            pr_number = pr["number"]
            pr_title = pr.get("title", "")
            pr_author = (pr.get("user", {}).get("login") or "").lower()
            created_at = _parse_iso_dt(pr.get("created_at"))

            # Параллельно запрашиваем все 3 типа активности в PR:
            # 1) ревью, 2) общие комментарии в PR, 3) комментарии к строкам кода
            reviews_req = _github_get(client, f"{base_url}/pulls/{pr_number}/reviews")
            issue_comments_req = _github_get(client, f"{base_url}/issues/{pr_number}/comments")
            review_comments_req = _github_get(client, f"{base_url}/pulls/{pr_number}/comments")

            reviews_resp, issue_comments_resp, review_comments_resp = await asyncio.gather(
                reviews_req, issue_comments_req, review_comments_req
            )

            colleague_responses: list[tuple[datetime, str, str]] = []

            # А) Проверяем reviews (submitted_at)
            if reviews_resp.status_code == 200:
                for rev in reviews_resp.json():
                    if rev.get("state") == "PENDING":
                        continue
                    user = rev.get("user")
                    dt = _parse_iso_dt(rev.get("submitted_at"))
                    if dt and created_at and dt >= created_at and _is_valid_colleague(user, pr_author):
                        colleague_responses.append((dt, user["login"], f"review:{rev.get('state')}"))

            # Б) Проверяем общие комментарии в PR (created_at)
            if issue_comments_resp.status_code == 200:
                for comment in issue_comments_resp.json():
                    user = comment.get("user")
                    dt = _parse_iso_dt(comment.get("created_at"))
                    if dt and created_at and dt >= created_at and _is_valid_colleague(user, pr_author):
                        colleague_responses.append((dt, user["login"], "comment"))

            # В) Проверяем комментарии к строкам кода (created_at)
            if review_comments_resp.status_code == 200:
                for r_comment in review_comments_resp.json():
                    user = r_comment.get("user")
                    dt = _parse_iso_dt(r_comment.get("created_at"))
                    if dt and created_at and dt >= created_at and _is_valid_colleague(user, pr_author):
                        colleague_responses.append((dt, user["login"], "inline_comment"))

            if not colleague_responses or not created_at:
                return {
                    "pr_number": pr_number,
                    "title": pr_title,
                    "author": pr_author,
                    "state": pr.get("state"),
                    "has_response": False,
                    "responder": None,
                    "response_type": None,
                    "response_time_hours": None,
                    "response_time_minutes": None,
                }

            # Находим самый первый отклик от коллеги
            first_dt, responder_login, resp_type = min(colleague_responses, key=lambda x: x[0])
            delta_seconds = max((first_dt - created_at).total_seconds(), 0.0)

            return {
                "pr_number": pr_number,
                "title": pr_title,
                "author": pr_author,
                "state": pr.get("state"),
                "has_response": True,
                "responder": responder_login,
                "response_type": resp_type,
                "response_time_hours": round(delta_seconds / 3600, 2),
                "response_time_minutes": round(delta_seconds / 60, 1),
            }

        # 3. Обрабатываем все PR спринта конкурентно
        pr_results = await asyncio.gather(*(_analyze_single_pr(pr) for pr in sprint_prs))

    answered_prs = [p for p in pr_results if p["has_response"]]
    unanswered_prs = [p for p in pr_results if not p["has_response"]]

    response_hours_list = [p["response_time_hours"] for p in answered_prs]
    avg_hours = round(sum(response_hours_list) / len(response_hours_list), 2) if response_hours_list else None
    med_hours = round(median(response_hours_list), 2) if response_hours_list else None

    return PullRequestResponseTimes.model_validate({
        "total_prs_in_sprint": len(pr_results),
        "answered_prs_count": len(answered_prs),
        "unanswered_prs_count": len(unanswered_prs),
        "average_response_time_hours": avg_hours,
        "median_response_time_hours": med_hours,
        "prs": pr_results,
    })


async def calculate_mutual_pr_review(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
    team_members: list[dict] | None = None,
) -> MutualPullRequestReview:
    """
    Метрика №9: Взаимное ревью PR.
    Считает долю участников команды, которые за спринт оставили хотя бы один
    комментарий или провели ревью чужого PR до его слияния/закрытия.
    """
    owner, repo = _parse_repo_owner_and_name(repo_url)
    base_url = f"https://api.github.com/repos/{owner}/{repo}"

    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
        # 1. Получаем коллабораторов (на случай если team_members не передан)
        collaborators: set[str] = set()
        if not team_members:
            collab_resp = await _github_get(client, f"{base_url}/collaborators")
            if collab_resp.status_code == 200:
                collaborators = {
                    u["login"].lower()
                    for u in collab_resp.json()
                    if u.get("type") == "User"
                }

        # 2. Получаем все PR репозитория и фильтруем по границам спринта
        prs_resp = await _github_get(client,
            f"{base_url}/pulls",
            params={"state": "all", "sort": "updated", "direction": "desc", "per_page": 100},
        )
        if prs_resp.status_code != 200:
            raise RuntimeError(
                f"Не удалось получить список PR (HTTP {prs_resp.status_code})"
            )

        sprint_prs = [
            pr for pr in prs_resp.json()
            if _is_within_sprint(pr.get("created_at"), sprint_start, sprint_end)
            or _is_within_sprint(pr.get("merged_at"), sprint_start, sprint_end)
        ]

        # 3. Проверяем каждый PR на наличие ревью/комментариев от коллег ДО слияния
        async def _collect_pr_reviewers(pr: dict) -> dict:
            pr_number = pr["number"]
            pr_author = (pr.get("user", {}).get("login") or "").lower()
            created_at = _parse_iso_dt(pr.get("created_at"))
            # Граница ревью: момент мержа (или закрытия), если PR уже закрыт
            cutoff_dt = _parse_iso_dt(pr.get("merged_at")) or _parse_iso_dt(pr.get("closed_at"))

            reviews_resp, issue_comments_resp, review_comments_resp = await asyncio.gather(
                _github_get(client, f"{base_url}/pulls/{pr_number}/reviews"),
                _github_get(client, f"{base_url}/issues/{pr_number}/comments"),
                _github_get(client, f"{base_url}/pulls/{pr_number}/comments"),
            )

            reviewers_for_pr: set[str] = set()

            def _is_before_merge(dt: datetime | None) -> bool:
                if not dt:
                    return False
                if created_at and dt < created_at:
                    return False
                if cutoff_dt and dt > cutoff_dt:
                    return False
                if sprint_start and dt < sprint_start:
                    return False
                if sprint_end and dt > sprint_end:
                    return False
                return True

            if reviews_resp.status_code == 200:
                for rev in reviews_resp.json():
                    if rev.get("state") == "PENDING":
                        continue
                    user = rev.get("user")
                    dt = _parse_iso_dt(rev.get("submitted_at"))
                    if _is_before_merge(dt) and _is_valid_colleague(user, pr_author):
                        reviewers_for_pr.add(user["login"].lower())

            if issue_comments_resp.status_code == 200:
                for comment in issue_comments_resp.json():
                    user = comment.get("user")
                    dt = _parse_iso_dt(comment.get("created_at"))
                    if _is_before_merge(dt) and _is_valid_colleague(user, pr_author):
                        reviewers_for_pr.add(user["login"].lower())

            if review_comments_resp.status_code == 200:
                for r_comment in review_comments_resp.json():
                    user = r_comment.get("user")
                    dt = _parse_iso_dt(r_comment.get("created_at"))
                    if _is_before_merge(dt) and _is_valid_colleague(user, pr_author):
                        reviewers_for_pr.add(user["login"].lower())

            return {
                "pr_number": pr_number,
                "author": pr_author,
                "reviewers": sorted(reviewers_for_pr),
                "has_peer_review": len(reviewers_for_pr) > 0,
            }

        pr_reviews_data = await asyncio.gather(*(_collect_pr_reviewers(pr) for pr in sprint_prs))

    # Собираем множество всех уникальных участников, ревьюивших чужие PR
    all_peer_reviewers: set[str] = set()
    reviewed_prs_count = 0
    for item in pr_reviews_data:
        all_peer_reviewers.update(item["reviewers"])
        if item["has_peer_review"]:
            reviewed_prs_count += 1

    # Формируем список команды для расчёта доли
    if team_members:
        roster = [
            {
                "name": m.get("name") or m.get("github_login"),
                "github_login": (m.get("github_login") or "").lower(),
            }
            for m in team_members
            if m.get("github_login")
        ]
    else:
        all_logins = collaborators | all_peer_reviewers | {p["author"] for p in pr_reviews_data if p["author"]}
        roster = [{"name": login, "github_login": login} for login in sorted(all_logins)]

    members_breakdown = []
    reviewers_in_team_count = 0
    for member in roster:
        login = member["github_login"]
        did_review = login in all_peer_reviewers
        if did_review:
            reviewers_in_team_count += 1
        members_breakdown.append({
            "name": member["name"],
            "github_login": login,
            "reviewed_others_prs": did_review,
            "reviewed_prs_count": sum(1 for p in pr_reviews_data if login in p["reviewers"]),
        })

    total_members = len(roster)
    mutual_review_share = (
        round((reviewers_in_team_count / total_members) * 100, 2)
        if total_members > 0
        else 0.0
    )
    total_prs = len(pr_reviews_data)
    reviewed_prs_share = (
        round((reviewed_prs_count / total_prs) * 100, 2)
        if total_prs > 0
        else 0.0
    )

    return MutualPullRequestReview.model_validate({
        "total_team_members": total_members,
        "reviewers_count": reviewers_in_team_count,
        "mutual_review_share_percent": mutual_review_share,
        "total_prs_checked": total_prs,
        "reviewed_prs_count": reviewed_prs_count,
        "reviewed_prs_share_percent": reviewed_prs_share,
        "members": members_breakdown,
    })


async def calculate_github_issues_contribution(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
) -> GitHubIssuesContribution:
    """Report issue delivery using estimate:<points> labels and explicit PR closing refs."""
    owner, repo = _parse_repo_owner_and_name(repo_url)
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    issues_by_number: dict[int, dict] = {}
    linked_issue_numbers: set[int] = set()
    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        for page in range(1, 6):
            response = await _github_get(
                client,
                f"https://api.github.com/repos/{owner}/{repo}/issues",
                params={"state": "all", "per_page": 100, "page": page, "sort": "updated", "direction": "desc"},
            )
            if response.status_code != 200:
                raise RuntimeError(f"GitHub Issues API returned HTTP {response.status_code}")
            rows = response.json()
            if not rows:
                break
            for issue in rows:
                if "pull_request" in issue:
                    continue
                if not (
                    _is_within_sprint(issue.get("created_at"), sprint_start, sprint_end)
                    or _is_within_sprint(issue.get("closed_at"), sprint_start, sprint_end)
                    or _is_within_sprint(issue.get("updated_at"), sprint_start, sprint_end)
                ):
                    continue
                points = None
                for label in issue.get("labels", []):
                    label_name = label.get("name", "")
                    if label_name.lower().startswith("estimate:"):
                        try:
                            points = float(label_name.split(":", 1)[1])
                        except ValueError:
                            pass
                issues_by_number[issue["number"]] = {
                    "assignees": sorted({a["login"].lower() for a in issue.get("assignees", []) if a.get("login")}),
                    "points": points,
                    "created_at": _parse_iso_dt(issue.get("created_at")),
                    "closed_at": _parse_iso_dt(issue.get("closed_at")),
                    "due_on": _parse_iso_dt((issue.get("milestone") or {}).get("due_on")),
                }
            if len(rows) < 100:
                break

        # A PR is linked only when its body explicitly closes/fixes/resolves an issue.
        for page in range(1, 6):
            response = await _github_get(
                client,
                f"https://api.github.com/repos/{owner}/{repo}/pulls",
                params={"state": "all", "per_page": 100, "page": page, "sort": "updated", "direction": "desc"},
            )
            if response.status_code != 200:
                raise RuntimeError(f"GitHub Pull Requests API returned HTTP {response.status_code}")
            prs = response.json()
            if not prs:
                break
            for pr in prs:
                if not (
                    _is_within_sprint(pr.get("created_at"), sprint_start, sprint_end)
                    or _is_within_sprint(pr.get("merged_at"), sprint_start, sprint_end)
                ):
                    continue
                body = f"{pr.get('title') or ''}\n{pr.get('body') or ''}"
                for match in re.finditer(r"(?i)\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s+#(\d+)\b", body):
                    number = int(match.group(1))
                    if number in issues_by_number:
                        linked_issue_numbers.add(number)
            if len(prs) < 100:
                break

    period_end = sprint_end or datetime.now(timezone.utc)
    by_login: dict[str, dict] = {}
    unestimated = 0
    overdue_total = 0
    for number, issue in issues_by_number.items():
        assignees = issue["assignees"]
        closed_in_period = issue["closed_at"] is not None and _is_within_sprint(
            issue["closed_at"].isoformat(), sprint_start, sprint_end
        )
        due = issue["due_on"]
        overdue = bool(
            issue["closed_at"] is None
            and due is not None
            and due < period_end
        )
        if overdue:
            overdue_total += 1
        if issue["points"] is None:
            unestimated += 1
        lifetime = None
        if issue["created_at"] is not None:
            lifetime_end = issue["closed_at"] or period_end
            lifetime = max(0.0, (lifetime_end - issue["created_at"]).total_seconds() / 3600)
        for login in assignees:
            row = by_login.setdefault(login, {"assigned": 0, "completed": 0, "points_assigned": 0.0, "points_completed": 0.0, "estimated": 0, "linked": 0, "overdue": 0, "lifetimes": []})
            row["assigned"] += 1
            row["completed"] += int(closed_in_period)
            row["linked"] += int(number in linked_issue_numbers)
            row["overdue"] += int(overdue)
            if lifetime is not None:
                row["lifetimes"].append(lifetime)
            if issue["points"] is not None:
                share = issue["points"] / max(1, len(assignees))
                row["points_assigned"] += share
                row["estimated"] += 1
                if closed_in_period:
                    row["points_completed"] += share

    members = []
    for login, row in sorted(by_login.items()):
        assigned_points = row["points_assigned"]
        lifetimes = row["lifetimes"]
        members.append({
            "github_login": login,
            "assigned_issues_count": row["assigned"],
            "completed_issues_count": row["completed"],
            "estimated_points_assigned": round(assigned_points, 2) if row["estimated"] else None,
            "estimated_points_completed": round(row["points_completed"], 2) if row["estimated"] else None,
            "completion_percent": round(row["points_completed"] / assigned_points * 100, 2) if assigned_points else None,
            "linked_pr_issues_count": row["linked"],
            "overdue_open_issues_count": row["overdue"],
            "average_lifetime_hours": round(sum(lifetimes) / len(lifetimes), 2) if lifetimes else None,
        })
    return GitHubIssuesContribution.model_validate({
        "period_start": sprint_start,
        "period_end": sprint_end,
        "issues_in_period_count": len(issues_by_number),
        "unestimated_issues_count": unestimated,
        "linked_issues_count": len(linked_issue_numbers),
        "overdue_open_issues_count": overdue_total,
        "members": members,
    })



async def calculate_pull_request_flow(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
) -> PullRequestFlow:
    """Measure PR cycle time, size, commit count and submitted review events."""
    owner, repo = _parse_repo_owner_and_name(repo_url)
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        response = await _github_get(
            client,
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            params={"state": "all", "per_page": 100, "sort": "updated", "direction": "desc"},
        )
        if response.status_code != 200:
            raise RuntimeError(f"GitHub Pull Requests API returned HTTP {response.status_code}")
        selected = [
            pr for pr in response.json()
            if _is_within_sprint(pr.get("created_at"), sprint_start, sprint_end)
            or _is_within_sprint(pr.get("merged_at"), sprint_start, sprint_end)
        ]
        semaphore = asyncio.Semaphore(8)
        async def details_and_review_count(pr: dict) -> tuple[dict, int]:
            async with semaphore:
                details, reviews = await asyncio.gather(
                    _github_get(client, f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr['number']}"),
                    _github_get(client, f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr['number']}/reviews"),
                )
            if details.status_code != 200:
                raise RuntimeError(f"GitHub PR details API returned HTTP {details.status_code}")
            if reviews.status_code != 200:
                raise RuntimeError(f"GitHub PR review API returned HTTP {reviews.status_code}")
            return details.json(), sum(1 for item in reviews.json() if item.get("submitted_at") and item.get("state") != "PENDING")
        details = await asyncio.gather(*(details_and_review_count(pr) for pr in selected))

    items = []
    cycle_values = []
    for pr, review_submissions in details:
        created = _parse_iso_dt(pr.get("created_at"))
        merged = _parse_iso_dt(pr.get("merged_at"))
        cycle_hours = max(0.0, (merged-created).total_seconds()/3600) if created and merged else None
        if cycle_hours is not None:
            cycle_values.append(cycle_hours)
        items.append({
            "pr_number": pr["number"],
            "title": pr.get("title") or "",
            "author": (pr.get("user") or {}).get("login", "unknown"),
            "state": "merged" if merged else pr.get("state", "unknown"),
            "created_at": created,
            "merged_at": merged,
            "cycle_time_hours": round(cycle_hours, 2) if cycle_hours is not None else None,
            "additions": pr.get("additions", 0),
            "deletions": pr.get("deletions", 0),
            "changed_files": pr.get("changed_files", 0),
            "commits_count": pr.get("commits", 0),
            "review_submissions_count": review_submissions,
        })
    merged_count = sum(1 for item in items if item["state"] == "merged")
    return PullRequestFlow.model_validate({
        "pull_requests_count": len(items),
        "merged_count": merged_count,
        "closed_without_merge_count": sum(1 for item in items if item["state"] == "closed"),
        "average_cycle_time_hours": round(sum(cycle_values)/len(cycle_values),2) if cycle_values else None,
        "median_cycle_time_hours": round(median(cycle_values),2) if cycle_values else None,
        "average_changed_files": round(sum(i["changed_files"] for i in items)/len(items),2) if items else None,
        "average_additions": round(sum(i["additions"] for i in items)/len(items),2) if items else None,
        "pull_requests": items,
    })


async def calculate_github_actions_ci(
    repo_url: str,
    github_token: str | None = None,
    sprint_start: datetime | None = None,
    sprint_end: datetime | None = None,
) -> GitHubActionsCI:
    """Summarize workflow runs in the selected sprint (or latest API page)."""
    owner, repo = _parse_repo_owner_and_name(repo_url)
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    params = {"per_page": 100, "page": 1}
    if sprint_start and sprint_end:
        params["created"] = f"{sprint_start.date().isoformat()}..{sprint_end.date().isoformat()}"
    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        response = await _github_get(
            client, f"https://api.github.com/repos/{owner}/{repo}/actions/runs", params=params
        )
    if response.status_code != 200:
        raise RuntimeError(f"GitHub Actions API returned HTTP {response.status_code}")
    runs = response.json().get("workflow_runs", [])
    included = [
        run for run in runs
        if (sprint_start is None or _is_within_sprint(run.get("created_at"), sprint_start, sprint_end))
    ]
    workflow_groups: dict[str, list[dict]] = {}
    durations: list[float] = []
    successful = failed = completed = 0
    for run in included:
        name = run.get("name") or "(unnamed workflow)"
        workflow_groups.setdefault(name, []).append(run)
        if run.get("status") != "completed":
            continue
        completed += 1
        if run.get("conclusion") == "success":
            successful += 1
        elif run.get("conclusion") in {"failure", "timed_out", "action_required"}:
            failed += 1
        started = _parse_iso_dt(run.get("run_started_at"))
        ended = _parse_iso_dt(run.get("updated_at"))
        if started and ended and ended >= started:
            durations.append((ended-started).total_seconds()/60)
    per_workflow = []
    for name, group in sorted(workflow_groups.items()):
        finished = [r for r in group if r.get("status") == "completed"]
        ok = sum(r.get("conclusion") == "success" for r in finished)
        bad = sum(r.get("conclusion") in {"failure", "timed_out", "action_required"} for r in finished)
        group_durations = []
        for run in finished:
            started, ended = _parse_iso_dt(run.get("run_started_at")), _parse_iso_dt(run.get("updated_at"))
            if started and ended and ended >= started:
                group_durations.append((ended-started).total_seconds()/60)
        per_workflow.append({
            "workflow_name": name, "runs_count": len(group), "success_count": ok,
            "failure_count": bad,
            "success_rate_percent": round(ok/len(finished)*100,2) if finished else None,
            "average_duration_minutes": round(sum(group_durations)/len(group_durations),2) if group_durations else None,
        })
    return GitHubActionsCI.model_validate({
        "runs_count": len(included), "completed_runs_count": completed,
        "successful_runs_count": successful, "failed_runs_count": failed,
        "success_rate_percent": round(successful/completed*100,2) if completed else None,
        "average_duration_minutes": round(sum(durations)/len(durations),2) if durations else None,
        "workflows": per_workflow,
    })
