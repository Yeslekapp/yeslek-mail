from __future__ import annotations

import ipaddress
import uuid

from datetime import datetime, timezone

import idna

from flask import current_app

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from extensions import db

from models.user import User
from models.domain import Domain

from repositories.domain_repository import DomainRepository

from services.dns_service import (
    DNSService,
    DNSUnavailable,
)


# ---------------------------
# Domain exceptions
# ---------------------------

class DomainError(Exception):

    pass


# ---------------------------
# Domain service
# ---------------------------

class DomainService:

    MAX_DOMAINS = 20

    # ---------------------------
    # Normalize domain
    # ---------------------------

    @staticmethod
    def normalize_name(
        value: str,
    ) -> str:

        name = (value or "").strip().lower().rstrip(".")

        if not name or len(name) > 253:

            raise DomainError("invalid_domain")

        try:

            ipaddress.ip_address(name)

        except ValueError:

            pass

        else:

            raise DomainError("invalid_domain")

        try:

            name = idna.encode(

                name,

                uts46=True,

                std3_rules=True,

            ).decode("ascii")

        except idna.IDNAError:

            raise DomainError(
                "invalid_domain"
            ) from None

        if "." not in name or len(name) > 253:

            raise DomainError("invalid_domain")

        if name.endswith(
            (".localhost", ".local", ".internal", ".invalid")
        ):

            raise DomainError("invalid_domain")

        return name

    # ---------------------------
    # List domains
    # ---------------------------

    @staticmethod
    def list_domains(
        user_id: uuid.UUID,
    ) -> list[Domain]:

        return DomainRepository.list_by_user(
            user_id
        )

    # ---------------------------
    # Get domain
    # ---------------------------

    @staticmethod
    def get_domain(
        domain_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Domain:

        domain = DomainRepository.get_by_id(

            domain_id,

            user_id,

        )

        if domain is None:

            raise DomainError("domain_not_found")

        return domain

    # ---------------------------
    # Create domain
    # ---------------------------

    @classmethod
    def create_domain(
        cls,
        *,
        user_id: uuid.UUID,
        name: str,
    ) -> Domain:

        normalized_name = cls.normalize_name(name)

        try:

            user = db.session.scalar(

                select(User)

                .where(User.id == user_id)

                .with_for_update()

            )

            if (

                user is None

                or not user.is_active

                or not user.is_email_verified

            ):

                raise DomainError("permission_denied")

            if (

                DomainRepository.count_by_user(user_id)

                >= cls.MAX_DOMAINS

            ):

                raise DomainError("domain_limit")

            domain = DomainRepository.create(

                user_id=user_id,

                name=normalized_name,

            )

            db.session.commit()

            return domain

        except DomainError:

            db.session.rollback()

            raise

        except IntegrityError:

            db.session.rollback()

            raise DomainError(
                "domain_exists"
            ) from None

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.exception(
                "Domain creation failed"
            )

            raise DomainError(
                "operation_failed"
            ) from None

    # ---------------------------
    # Verify domain DNS
    # ---------------------------

    @classmethod
    def verify_domain(
        cls,
        *,
        domain_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Domain:

        domain = cls.get_domain(
            domain_id,
            user_id,
        )

        snapshot = {

            "domain_name": domain.name,

            "verification_name": domain.verification_name,

            "verification_value": domain.verification_value,

            "dkim_name": domain.dkim_name,

            "dkim_public_key": domain.dkim_public_key,

            "dmarc_name": domain.dmarc_name,

            "spf_include": current_app.config.get(
                "DOMAIN_SPF_INCLUDE"
            ),

        }

        # Release database transaction before DNS queries.

        db.session.rollback()

        try:

            result = DNSService.verify_domain(
                **snapshot
            )

        except DNSUnavailable:

            raise DomainError(
                "dns_unavailable"
            ) from None

        try:

            domain = DomainRepository.get_by_id(

                domain_id,

                user_id,

                for_update=True,

            )

            if domain is None:

                raise DomainError("domain_not_found")

            if (

                domain.verification_value

                != snapshot["verification_value"]

                or domain.dkim_public_key

                != snapshot["dkim_public_key"]

                or domain.dkim_name

                != snapshot["dkim_name"]

            ):

                raise DomainError("operation_failed")

            now = datetime.now(timezone.utc)

            domain.is_verified = result.ownership

            domain.spf_verified = result.spf

            domain.dkim_verified = result.dkim

            domain.dmarc_verified = result.dmarc

            domain.last_checked_at = now

            if result.ownership:

                if domain.verified_at is None:

                    domain.verified_at = now

            else:

                domain.verified_at = None

            db.session.commit()

            return domain

        except DomainError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.exception(
                "Domain verification failed"
            )

            raise DomainError(
                "operation_failed"
            ) from None

    # ---------------------------
    # Delete domain
    # ---------------------------

    @staticmethod
    def delete_domain(
        *,
        domain_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:

        try:

            domain = DomainRepository.get_by_id(

                domain_id,

                user_id,

                for_update=True,

            )

            if domain is None:

                raise DomainError("domain_not_found")

            DomainRepository.delete(domain)

            db.session.commit()

        except DomainError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.exception(
                "Domain deletion failed"
            )

            raise DomainError(
                "operation_failed"
            ) from None