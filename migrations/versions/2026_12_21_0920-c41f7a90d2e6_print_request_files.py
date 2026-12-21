"""print request files.

Revision ID: c41f7a90d2e6
Revises: b7d2c1f4aa21
Create Date: 2026-12-21 09:20:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c41f7a90d2e6"
down_revision = "b7d2c1f4aa21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Perform the upgrade."""
    op.create_table(
        "print_request_file",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("stored_name", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["print_request.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_print_request_file_id"), "print_request_file", ["id"], unique=False)
    op.create_index(op.f("ix_print_request_file_request_id"), "print_request_file", ["request_id"], unique=False)


def downgrade() -> None:
    """Perform the downgrade."""
    op.drop_table("print_request_file")
