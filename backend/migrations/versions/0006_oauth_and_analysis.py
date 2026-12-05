"""Persist provider identities and analysis execution metadata."""

from alembic import op
import sqlalchemy as sa

revision = "0006_oauth_and_analysis"
down_revision = "0005_analysis_timezone"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("github_user_id", sa.String(), nullable=True))
    op.add_column("users", sa.Column("google_subject", sa.String(), nullable=True))
    op.create_unique_constraint("uq_users_github_user_id", "users", ["github_user_id"])
    op.create_unique_constraint("uq_users_google_subject", "users", ["google_subject"])
    op.add_column("analyses", sa.Column("branch", sa.String(), nullable=True))
    op.add_column("analyses", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("analyses", sa.Column("task_id", sa.String(), nullable=True))
    op.create_index("ix_analyses_user_id", "analyses", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_analyses_user_id", table_name="analyses")
    op.drop_column("analyses", "task_id")
    op.drop_column("analyses", "started_at")
    op.drop_column("analyses", "branch")
    op.drop_constraint("uq_users_google_subject", "users", type_="unique")
    op.drop_constraint("uq_users_github_user_id", "users", type_="unique")
    op.drop_column("users", "google_subject")
    op.drop_column("users", "github_user_id")
