from __future__ import annotations

from datetime import datetime
from typing import Any

from app.schemas.metrics_schemas import DeveloperRatingsDashboard

WEIGHTS = {
    "issue_delivery": 0.60,
    "pr_merge_rate": 0.25,
    "peer_review": 0.15,
}

def build_developer_ratings(
    issues: Any,
    pr_flow: Any,
    reviews: Any,
    period_start: datetime | None,
    period_end: datetime | None,
    team_members: list[dict] | None = None,
) -> DeveloperRatingsDashboard | None:
    if issues is None and pr_flow is None and reviews is None:
        return None

    per_person: dict[str, dict[str, Any]] = {}
    def person(login: str) -> dict[str, Any]:
        return per_person.setdefault(login.lower(), {})

    for member in team_members or []:
        login = member.get("github_login")
        if login:
            person(login)

    if issues is not None:
        for member in issues.members:
            row = person(member.github_login)
            row["issue_delivery"] = (
                member.estimated_points_completed / member.estimated_points_assigned
                if member.estimated_points_assigned and member.estimated_points_completed is not None
                else None
            )
            row["issue_numerator"] = member.estimated_points_completed
            row["issue_denominator"] = member.estimated_points_assigned

    if pr_flow is not None:
        prs_by_author: dict[str, list[Any]] = {}
        for pr in pr_flow.pull_requests:
            prs_by_author.setdefault(pr.author.lower(), []).append(pr)
        for login, prs in prs_by_author.items():
            closed = [pr for pr in prs if pr.state in {"merged", "closed"}]
            merged = sum(pr.state == "merged" for pr in closed)
            row = person(login)
            row["pr_merge_rate"] = merged / len(closed) if closed else None
            row["pr_numerator"] = merged
            row["pr_denominator"] = len(closed)

    if reviews is not None and reviews.total_prs_checked > 0:
        review_counts = {m.github_login.lower(): m.reviewed_prs_count for m in reviews.members}
        logins = set(per_person) | set(review_counts)
        for login in logins:
            count = review_counts.get(login, 0)
            row = person(login)
            row["peer_review"] = min(count / reviews.total_prs_checked, 1.0)
            row["review_numerator"] = count
            row["review_denominator"] = reviews.total_prs_checked

    developers = []
    for login, values in per_person.items():
        components = []
        weighted_sum = available_weight = 0.0
        for key, weight in WEIGHTS.items():
            fraction = values.get(key)
            available = fraction is not None
            score = round(max(0.0, min(1.0, fraction)) * 100, 2) if available else None
            if available:
                weighted_sum += score * weight
                available_weight += weight
            prefix = {"issue_delivery": "issue", "pr_merge_rate": "pr", "peer_review": "review"}[key]
            components.append({
                "key": key,
                "score_100": score,
                "weight": weight,
                "available": available,
                "numerator": values.get(f"{prefix}_numerator"),
                "denominator": values.get(f"{prefix}_denominator"),
            })
        coverage = round(available_weight * 100, 2)
        rating = round(weighted_sum / available_weight, 2) if available_weight else None
        developers.append({
            "rank": None,
            "github_login": login,
            "rating_100": rating,
            "rating_status": "insufficient_data" if rating is None else ("complete" if coverage == 100 else "provisional"),
            "data_coverage_percent": coverage,
            "components": components,
        })
    developers.sort(key=lambda d: (d["rating_100"] is None, -(d["rating_100"] or 0), d["github_login"]))
    rank = 0
    previous_score = None
    for developer in developers:
        score = developer["rating_100"]
        if score is not None:
            if score != previous_score:
                rank += 1
                previous_score = score
            developer["rank"] = rank
    return DeveloperRatingsDashboard.model_validate({
        "score_scale": 100,
        "formula_version": "1.0",
        "period_start": period_start,
        "period_end": period_end,
        "weights": WEIGHTS,
        "developers": developers,
    })
