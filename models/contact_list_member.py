from __future__ import annotations

from sqlalchemy.dialects.postgresql import UUID

from extensions import db


# ---------------------------
# Contact list membership
# ---------------------------

class ContactListMember(db.Model):

    __tablename__ = "contact_list_members"

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["user_id", "contact_id"],
            ["contacts.user_id", "contacts.id"],
            ondelete="CASCADE",
            name="fk_members_contact_owner",
        ),
        db.ForeignKeyConstraint(
            ["user_id", "list_id"],
            ["contact_lists.user_id", "contact_lists.id"],
            ondelete="CASCADE",
            name="fk_members_list_owner",
        ),
        db.Index(
            "ix_members_user_list",
            "user_id",
            "list_id",
        ),
    )

    user_id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
    )

    contact_id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
    )

    list_id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
    )