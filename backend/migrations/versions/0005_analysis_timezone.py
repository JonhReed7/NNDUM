"""Allow an analysis to override its project's timezone."""

from alembic import op
import sqlalchemy as sa


revision = "0005_analysis_timezone"
down_revision = "0004_analysis_sprint"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("timezone", sa.String(), nullable=True))
    op.execute("UPDATE projects SET timezone = 'UTC' WHERE upper(timezone) = 'UTC+0'")
    op.execute(
        "UPDATE projects SET timezone = 'Europe/Moscow' WHERE upper(timezone) = 'UTC+3'"
    )
    op.execute(
        "UPDATE projects SET timezone = 'Asia/Yekaterinburg' WHERE upper(timezone) = 'UTC+5'"
    )


def downgrade() -> None:
    op.drop_column("analyses", "timezone")
