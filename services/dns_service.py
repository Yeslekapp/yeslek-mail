from __future__ import annotations

import hmac

from dataclasses import dataclass

import dns.exception
import dns.resolver


# ---------------------------
# DNS exceptions
# ---------------------------

class DNSUnavailable(Exception):

    pass


# ---------------------------
# DNS verification result
# ---------------------------

@dataclass(frozen=True, slots=True)
class DNSVerificationResult:

    ownership: bool

    spf: bool

    dkim: bool

    dmarc: bool


# ---------------------------
# DNS service
# ---------------------------

class DNSService:

    # ---------------------------
    # Read TXT records
    # ---------------------------

    @staticmethod
    def get_txt_records(
        name: str,
    ) -> list[str]:

        resolver = dns.resolver.Resolver()

        resolver.timeout = 2.0

        resolver.lifetime = 4.0

        try:

            answers = resolver.resolve(

                name.rstrip(".") + ".",

                "TXT",

                search=False,

            )

        except (
            dns.resolver.NXDOMAIN,
            dns.resolver.NoAnswer,
        ):

            return []

        except (
            dns.exception.DNSException,
            OSError,
        ) as exc:

            raise DNSUnavailable() from exc

        records: list[str] = []

        for answer in answers:

            value = b"".join(
                answer.strings
            ).decode(
                "utf-8",
                errors="replace",
            )

            records.append(value.strip())

        return records

    # ---------------------------
    # Verify ownership
    # ---------------------------

    @classmethod
    def verify_ownership(
        cls,
        name: str,
        expected_value: str,
    ) -> bool:

        records = cls.get_txt_records(name)

        return any(

            hmac.compare_digest(

                record.encode("utf-8"),

                expected_value.encode("utf-8"),

            )

            for record in records

        )

    # ---------------------------
    # Check SPF configuration
    # ---------------------------

    @classmethod
    def verify_spf(
        cls,
        domain_name: str,
        expected_include: str | None,
    ) -> bool:

        if not expected_include:

            return False

        records = [

            record

            for record in cls.get_txt_records(
                domain_name
            )

            if record.lower().split()[:1] == [
                "v=spf1"
            ]

        ]

        if len(records) != 1:

            return False

        mechanisms = records[0].lower().split()[1:]

        expected = (
            f"include:{expected_include}"
        ).lower()

        return (

            expected in mechanisms

            or f"+{expected}" in mechanisms

        )

    # ---------------------------
    # Parse DNS tags
    # ---------------------------

    @staticmethod
    def parse_tags(
        record: str,
    ) -> dict[str, str]:

        tags: dict[str, str] = {}

        for item in record.split(";"):

            key, separator, value = item.partition("=")

            if not separator:

                continue

            key = key.strip().lower()

            if key in tags:

                return {}

            tags[key] = value.strip()

        return tags

    # ---------------------------
    # Check DKIM public key
    # ---------------------------

    @classmethod
    def verify_dkim(
        cls,
        name: str,
        expected_public_key: str | None,
    ) -> bool:

        if not expected_public_key:

            return False

        records = cls.get_txt_records(name)

        if len(records) != 1:

            return False

        tags = cls.parse_tags(records[0])

        public_key = "".join(
            tags.get("p", "").split()
        )

        expected_key = "".join(
            expected_public_key.split()
        )

        if not public_key:

            return False

        if tags.get("v", "DKIM1") != "DKIM1":

            return False

        return hmac.compare_digest(

            public_key.encode("utf-8"),

            expected_key.encode("utf-8"),

        )

    # ---------------------------
    # Check DMARC configuration
    # ---------------------------

    @classmethod
    def verify_dmarc(
        cls,
        name: str,
    ) -> bool:

        records = [

            record

            for record in cls.get_txt_records(name)

            if record.startswith("v=DMARC1;")

        ]

        if len(records) != 1:

            return False

        tags = cls.parse_tags(records[0])

        return (

            tags.get("v") == "DMARC1"

            and tags.get("p") in {

                "none",

                "quarantine",

                "reject",

            }

        )

    # ---------------------------
    # Verify domain records
    # ---------------------------

    @classmethod
    def verify_domain(
        cls,
        *,
        domain_name: str,
        verification_name: str,
        verification_value: str,
        dkim_name: str,
        dkim_public_key: str | None,
        dmarc_name: str,
        spf_include: str | None,
    ) -> DNSVerificationResult:

        ownership = cls.verify_ownership(

            verification_name,

            verification_value,

        )

        if not ownership:

            return DNSVerificationResult(

                ownership=False,

                spf=False,

                dkim=False,

                dmarc=False,

            )

        return DNSVerificationResult(

            ownership=True,

            spf=cls.verify_spf(

                domain_name,

                spf_include,

            ),

            dkim=cls.verify_dkim(

                dkim_name,

                dkim_public_key,

            ),

            dmarc=cls.verify_dmarc(

                dmarc_name,

            ),

        )