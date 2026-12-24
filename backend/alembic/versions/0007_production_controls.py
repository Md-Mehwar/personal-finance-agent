"""Add explicit external AI consent, execution leases and persistent authentication limits."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_preferences", sa.Column("external_consent", sa.Boolean(), nullable=False,
                                                 server_default=sa.false()))
    op.create_table(
        "agent_slots",
        sa.Column("slot", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("lease", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "auth_limits",
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_index("ix_auth_limits_expires_at", "auth_limits", ["expires_at"])


def downgrade():
    op.drop_table("auth_limits")
    op.drop_table("agent_slots")
    op.drop_column("agent_preferences", "external_consent")
