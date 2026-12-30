"""Update default email quotas

Revision ID: yeslek_client_v3
Revises: yeslek_admin_v2
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op


# ---------------------------
# Migration identifiers
# ---------------------------

revision = "yeslek_client_v3"

down_revision = "yeslek_admin_v2"

branch_labels = None

depends_on = None


# ---------------------------
# Upgrade quota defaults
# ---------------------------

def upgrade() -> None:

    op.alter_column(

        "email_quotas",

        "daily_limit",

        existing_type=sa.Integer(),

        existing_nullable=False,

        server_default=sa.text("500"),

    )

    op.alter_column(

        "email_quotas",

        "monthly_limit",

        existing_type=sa.Integer(),

        existing_nullable=False,

        server_default=sa.text("10000"),

    )


# ---------------------------
# Restore previous defaults
# ---------------------------

def downgrade() -> None:

    op.alter_column(

        "email_quotas",

        "daily_limit",

        existing_type=sa.Integer(),

        existing_nullable=False,

        server_default=sa.text("100"),

    )

    op.alter_column(

        "email_quotas",

        "monthly_limit",

        existing_type=sa.Integer(),

        existing_nullable=False,

        server_default=sa.text("3000"),

    )