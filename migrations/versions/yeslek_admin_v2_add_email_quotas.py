"""Add email quotas

Revision ID: yeslek_admin_v2
Revises: yeslek_admin_v1
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op


# ---------------------------
# Migration identifiers
# ---------------------------

revision = "yeslek_admin_v2"

down_revision = "yeslek_admin_v1"

branch_labels = None

depends_on = None


# ---------------------------
# Upgrade
# ---------------------------

def upgrade() -> None:

    op.create_table(

        "email_quotas",

        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "daily_limit",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("100"),
        ),

        sa.Column(
            "monthly_limit",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3000"),
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),

        sa.PrimaryKeyConstraint(
            "user_id",
        ),

        sa.CheckConstraint(
            "daily_limit >= 0 AND daily_limit <= 1000000",
            name="ck_email_quotas_daily_limit",
        ),

        sa.CheckConstraint(
            "monthly_limit >= 0 AND monthly_limit <= 30000000",
            name="ck_email_quotas_monthly_limit",
        ),

        sa.CheckConstraint(
            "daily_limit <= monthly_limit",
            name="ck_email_quotas_limits_order",
        ),

    )

    op.create_table(

        "email_quota_usage",

        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "period",
            sa.String(length=10),
            nullable=False,
        ),

        sa.Column(
            "period_start",
            sa.Date(),
            nullable=False,
        ),

        sa.Column(
            "used",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),

        sa.PrimaryKeyConstraint(
            "user_id",
            "period",
            "period_start",
        ),

        sa.CheckConstraint(
            "period IN ('day', 'month')",
            name="ck_email_quota_usage_period",
        ),

        sa.CheckConstraint(
            "used >= 0",
            name="ck_email_quota_usage_used",
        ),

    )


# ---------------------------
# Downgrade
# ---------------------------

def downgrade() -> None:

    op.drop_table(
        "email_quota_usage"
    )

    op.drop_table(
        "email_quotas"
    )
