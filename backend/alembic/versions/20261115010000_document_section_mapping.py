"""Store AI mapping results on document_sections: status, confidence, evidence.

Revision ID: 20261115010000
Revises: 20261115000000
Create Date: 2026-11-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261115010000"
down_revision = "20261115000000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("document_sections") as batch:
        # mapped | missing | filled | skipped
        batch.add_column(sa.Column("status", sa.String(length=30), nullable=False, server_default="missing"))
        batch.add_column(sa.Column("confidence", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("evidence", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("evidence_verified", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("document_sections") as batch:
        batch.drop_column("evidence_verified")
        batch.drop_column("evidence")
        batch.drop_column("confidence")
        batch.drop_column("status")
