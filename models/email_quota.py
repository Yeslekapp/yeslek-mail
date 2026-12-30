from __future__ import annotations

from extensions import db

from models.user import utc_now


# ---------------------------
# Individual email limits
# ---------------------------

class EmailQuota(db.Model):

    __tablename__ = "email_quotas"

    __table_args__ = (

        db.CheckConstraint(
            "daily_limit >= 0 AND daily_limit <= 1000000",
            name="ck_email_quotas_daily_limit",
        ),

        db.CheckConstraint(
            "monthly_limit >= 0 AND monthly_limit <= 30000000",
            name="ck_email_quotas_monthly_limit",
        ),

        db.CheckConstraint(
            "daily_limit <= monthly_limit",
            name="ck_email_quotas_limits_order",
        ),

    )

    user_id = db.Column(

        db.UUID(as_uuid=True),

        db.ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),

        primary_key=True,

    )

    daily_limit = db.Column(

        db.Integer,

        nullable=False,

        default=100,

        server_default=db.text("100"),

    )

    monthly_limit = db.Column(

        db.Integer,

        nullable=False,

        default=3000,

        server_default=db.text("3000"),

    )

    created_at = db.Column(

        db.DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        server_default=db.func.now(),

    )

    updated_at = db.Column(

        db.DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        onupdate=utc_now,

        server_default=db.func.now(),

    )


# ---------------------------
# Email quota consumption
# ---------------------------

class EmailQuotaUsage(db.Model):

    __tablename__ = "email_quota_usage"

    __table_args__ = (

        db.CheckConstraint(
            "period IN ('day', 'month')",
            name="ck_email_quota_usage_period",
        ),

        db.CheckConstraint(
            "used >= 0",
            name="ck_email_quota_usage_used",
        ),

    )

    user_id = db.Column(

        db.UUID(as_uuid=True),

        db.ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),

        primary_key=True,

    )

    period = db.Column(

        db.String(10),

        primary_key=True,

    )

    period_start = db.Column(

        db.Date,

        primary_key=True,

    )

    used = db.Column(

        db.BigInteger,

        nullable=False,

        default=0,

        server_default=db.text("0"),

    )

    updated_at = db.Column(

        db.DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        onupdate=utc_now,

        server_default=db.func.now(),

    )