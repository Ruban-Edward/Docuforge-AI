"""Add template_sections columns missing from the initial migration, plus description.

The TemplateSection model declared content_type, status, skip_permission,
not_applicable_permission and validation_rules, but the initial migration never
created them, so inserting a section into a freshly migrated database failed.

`description` holds the instructions for a section: shown to the user when they
fill it in, and sent to the AI so it knows what content belongs under it.

Revision ID: 20261115000000
Revises: 20241001000000
Create Date: 2026-11-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261115000000"
down_revision = "20241001000000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("template_sections") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch.add_column(sa.Column("content_type", sa.String(length=50), nullable=False, server_default="text"))
        batch.add_column(sa.Column("status", sa.String(length=50), nullable=False, server_default="active"))
        batch.add_column(sa.Column("skip_permission", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("not_applicable_permission", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("validation_rules", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("template_sections") as batch:
        batch.drop_column("validation_rules")
        batch.drop_column("not_applicable_permission")
        batch.drop_column("skip_permission")
        batch.drop_column("status")
        batch.drop_column("content_type")
        batch.drop_column("description")
