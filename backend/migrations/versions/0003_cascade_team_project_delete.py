"""Cascade team and project deletion to dependent rows."""

from alembic import op

revision = "0003_cascade_team_project_delete"
down_revision = "0002_analysis_project"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("sprints_project_id_fkey", "sprints", type_="foreignkey")
    op.create_foreign_key(
        "fk_sprints_project_id_projects",
        "sprints",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("projects_team_id_fkey", "projects", type_="foreignkey")
    op.create_foreign_key(
        "fk_projects_team_id_teams",
        "projects",
        "teams",
        ["team_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("team_members_team_id_fkey", "team_members", type_="foreignkey")
    op.create_foreign_key(
        "fk_team_members_team_id_teams",
        "team_members",
        "teams",
        ["team_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_team_members_team_id_teams", "team_members", type_="foreignkey")
    op.create_foreign_key("team_members_team_id_fkey", "team_members", "teams", ["team_id"], ["id"])
    op.drop_constraint("fk_projects_team_id_teams", "projects", type_="foreignkey")
    op.create_foreign_key("projects_team_id_fkey", "projects", "teams", ["team_id"], ["id"])
    op.drop_constraint("fk_sprints_project_id_projects", "sprints", type_="foreignkey")
    op.create_foreign_key("sprints_project_id_fkey", "sprints", "projects", ["project_id"], ["id"])
