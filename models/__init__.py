# ---------------------------
# Model registration
# ---------------------------

from models.user import User
from models.otp import LoginOTP
from models.domain import Domain
from models.api_key import APIKey
from models.email_message import EmailMessage
from models.email_attachment import EmailAttachment
from models.email_template import EmailTemplate
from models.contact import Contact
from models.contact_list import ContactList
from models.contact_list_member import ContactListMember

from models.user_settings import UserSettings
from models.user_session import UserSession
from models.security_event import SecurityEvent
from models.admin_audit_log import AdminAuditLog
from models.email_quota import (
    EmailQuota,
    EmailQuotaUsage,
)
from models.account_deletion_request import (
    AccountDeletionRequest,
)


__all__ = [
    "User",
    "LoginOTP",
    "Domain",
    "APIKey",
    "EmailMessage",
    "EmailAttachment",
    "EmailTemplate",
    "Contact",
    "ContactList",
    "ContactListMember",
    "UserSettings",
    "UserSession",
    "SecurityEvent",
    "AdminAuditLog",
    "EmailQuota",
    "EmailQuotaUsage",
    "AccountDeletionRequest",
]