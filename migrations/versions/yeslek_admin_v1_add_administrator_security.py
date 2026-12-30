"""Add administrator security.

Revision ID: yeslek_admin_v1
Revises: 20261227_initial_yeslek_mail
"""

from alembic import op

import sqlalchemy as sa


# ---------------------------
# Migration identifiers
# ---------------------------

revision = "yeslek_admin_v1"

down_revision = "20261227_initial_yeslek_mail"

branch_labels = None

depends_on = None


# ---------------------------
# Upgrade database
# ---------------------------

def upgrade() -> None:

    # ---------------------------
    # User roles
    # ---------------------------

    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'user'"),
        ),
    )

    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('user', 'admin', 'super_admin')",
    )

    # ---------------------------
    # Administrator TOTP
    # ---------------------------

    op.add_column(
        "users",
        sa.Column(
            "admin_totp_secret",
            sa.Text(),
            nullable=True,
        ),
    )

    op.add_column(
        "users",
        sa.Column(
            "admin_totp_last_counter",
            sa.BigInteger(),
            nullable=True,
        ),
    )

    op.add_column(
        "users",
        sa.Column(
            "admin_mfa_failures",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.add_column(
        "users",
        sa.Column(
            "admin_mfa_window_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # ---------------------------
    # Administrator sessions
    # ---------------------------

    op.add_column(
        "user_sessions",
        sa.Column(
            "admin_mfa_verified_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "user_sessions",
        sa.Column(
            "admin_last_activity_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # ---------------------------
    # Administrator audit logs
    # ---------------------------

    op.create_table(

        "admin_audit_logs",

        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "actor_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "target_id",
            sa.Uuid(as_uuid=True),
            nullable=True,
        ),

        sa.Column(
            "action",
            sa.String(length=50),
            nullable=False,
        ),

        sa.Column(
            "before_value",
            sa.String(length=50),
            nullable=True,
        ),

        sa.Column(
            "after_value",
            sa.String(length=50),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),

    )

    # ---------------------------
    # Audit indexes
    # ---------------------------

    op.create_index(
        "ix_admin_audit_logs_actor_id",
        "admin_audit_logs",
        ["actor_id"],
        unique=False,
    )

    op.create_index(
        "ix_admin_audit_logs_target_id",
        "admin_audit_logs",
        ["target_id"],
        unique=False,
    )

    op.create_index(
        "ix_admin_audit_logs_created_at",
        "admin_audit_logs",
        ["created_at"],
        unique=False,
    )


# ---------------------------
# Downgrade database
# ---------------------------

def downgrade() -> None:

    op.drop_index(
        "ix_admin_audit_logs_created_at",
        table_name="admin_audit_logs",
    )

    op.drop_index(
        "ix_admin_audit_logs_target_id",
        table_name="admin_audit_logs",
    )

    op.drop_index(
        "ix_admin_audit_logs_actor_id",
        table_name="admin_audit_logs",
    )

    op.drop_table("admin_audit_logs")

    op.drop_column(
        "user_sessions",
        "admin_last_activity_at",
    )

    op.drop_column(
        "user_sessions",
        "admin_mfa_verified_at",
    )

    op.drop_column(
        "users",
        "admin_mfa_window_at",
    )

    op.drop_column(
        "users",
        "admin_mfa_failures",
    )

    op.drop_column(
        "users",
        "admin_totp_last_counter",
    )

    op.drop_column(
        "users",
        "admin_totp_secret",
    )

    op.drop_constraint(
        "ck_users_role",
        "users",
        type_="check",
    )

    op.drop_column(
        "users",
        "role",
    )