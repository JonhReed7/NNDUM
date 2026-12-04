"""Associate repository analyses with a sprint."""

from alembic import op
import sqlalchemy as sa

revision = "0004_analysis_sprint"
down_revision = "0003_cascade_team_project_delete"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("sprint_id", sa.String(), nullable=True))
    op.create_index("ix_analyses_sprint_id", "analyses", ["sprint_id"])
    op.create_foreign_key(
        "fk_analyses_sprint_id_sprints",
        "analyses",
        "sprints",
        ["sprint_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_analyses_sprint_id_sprints", "analyses", type_="foreignkey")
    op.drop_index("ix_analyses_sprint_id", table_name="analyses")
    op.drop_column("analyses", "sprint_id")
