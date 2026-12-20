"""Map team members to GitHub logins."""

from alembic import op
import sqlalchemy as sa

revision = "0009_team_member_github_login"
down_revision = "0008_password_resets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("team_members", sa.Column("github_login", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("team_members", "github_login")
