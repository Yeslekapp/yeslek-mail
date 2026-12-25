from __future__ import annotations

import uuid

from sqlalchemy.dialects.postgresql import UUID

from extensions import db


# ---------------------------
# Contact list model
# ---------------------------

class ContactList(db.Model):

    __tablename__ = "contact_lists"

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "name",
            name="uq_contact_lists_user_name",
        ),
        db.UniqueConstraint(
            "user_id",
            "id",
            name="uq_contact_lists_user_id",
        ),
    )

    id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name = db.Column(db.String(120), nullable=False)

    description = db.Column(db.String(500), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
        onupdate=db.func.now(),
    )