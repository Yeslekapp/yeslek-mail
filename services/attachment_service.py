from __future__ import annotations

import hashlib

from dataclasses import dataclass, field

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


# ---------------------------
# Attachment error
# ---------------------------

class AttachmentError(Exception):
    pass


# ---------------------------
# Prepared attachment
# ---------------------------

@dataclass(frozen=True, slots=True)
class PreparedAttachment:

    filename: str
    content_type: str
    size: int
    sha256: str

    content: bytes = field(repr=False)


# ---------------------------
# Attachment service
# ---------------------------

class AttachmentService:

    MAX_FILES = 5

    MAX_FILE_SIZE = 5 * 1024 * 1024

    MAX_TOTAL_SIZE = 10 * 1024 * 1024

    ALLOWED_TYPES = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "txt": "text/plain",
    }

    @classmethod
    def prepare(
        cls,
        files: list[FileStorage],
    ) -> list[PreparedAttachment]:

        files = [
            file for file in files
            if file and file.filename
        ]

        if len(files) > cls.MAX_FILES:
            raise AttachmentError("too_many_attachments")

        attachments = []
        total_size = 0

        for file in files:

            filename = secure_filename(
                file.filename or ""
            )

            if not filename or len(filename) > 255:
                raise AttachmentError("invalid_attachment")

            extension = filename.rsplit(".", 1)[-1].lower()

            content_type = cls.ALLOWED_TYPES.get(extension)

            if content_type is None:
                raise AttachmentError("invalid_attachment_type")

            content = file.stream.read(
                cls.MAX_FILE_SIZE + 1
            )

            size = len(content)

            if not size or size > cls.MAX_FILE_SIZE:
                raise AttachmentError("attachment_size")

            total_size += size

            if total_size > cls.MAX_TOTAL_SIZE:
                raise AttachmentError("attachments_total_size")

            cls.validate_content(
                extension,
                content,
            )

            attachments.append(
                PreparedAttachment(
                    filename=filename,
                    content_type=content_type,
                    size=size,
                    sha256=hashlib.sha256(content).hexdigest(),
                    content=content,
                )
            )

        return attachments

    @staticmethod
    def validate_content(
        extension: str,
        content: bytes,
    ) -> None:

        if extension == "pdf":

            valid = content.startswith(b"%PDF-")

        elif extension == "png":

            valid = content.startswith(
                b"\x89PNG\r\n\x1a\n"
            )

        elif extension in ("jpg", "jpeg"):

            valid = content.startswith(b"\xff\xd8\xff")

        elif extension == "txt":

            try:
                content.decode("utf-8")
                valid = b"\x00" not in content

            except UnicodeDecodeError:
                valid = False

        else:

            valid = False

        if not valid:
            raise AttachmentError("invalid_attachment")