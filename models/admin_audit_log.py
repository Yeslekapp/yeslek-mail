from __future__ import annotations

import uuid

from extensions import db

from models.user import utc_now


# ---------------------------
# Administrator audit log
# ---------------------------

class AdminAuditLog(db.Model):

    __tablename__ = "admin_audit_logs"

    id = db.Column(

        db.UUID(as_uuid=True),

        primary_key=True,

        default=uuid.uuid4,

    )

    actor_id = db.Column(

        db.UUID(as_uuid=True),

        nullable=False,

        index=True,

    )

    target_id = db.Column(

        db.UUID(as_uuid=True),

        nullable=True,

        index=True,

    )

    action = db.Column(

        db.String(50),

        nullable=False,

    )

    before_value = db.Column(

        db.String(50),

        nullable=True,

    )

    after_value = db.Column(

        db.String(50),

        nullable=True,

    )

    created_at = db.Column(

        db.DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        server_default=db.func.now(),

        index=True,

    )