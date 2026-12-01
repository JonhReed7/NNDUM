"""Add project ownership to repository analyses."""

from alembic import op
import sqlalchemy as sa

revision = "0002_analysis_project"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("project_id", sa.String(), nullable=True))
    op.create_index("ix_analyses_project_id", "analyses", ["project_id"])
    op.create_foreign_key(
        "fk_analyses_project_id_projects",
        "analyses",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_analyses_project_id_projects", "analyses", type_="foreignkey")
    op.drop_index("ix_analyses_project_id", table_name="analyses")
    op.drop_column("analyses", "project_id")
