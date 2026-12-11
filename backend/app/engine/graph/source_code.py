"""Source files stored in S3.

Every file the parsing stage saves is uploaded once, under a key derived from the SHA-256 of
its content, and its ``FileNodeModel.source_code_key`` points at it. Code that only needs a
file's content reads it from here, not from the checked-out repository.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterable

from neomodel import db

from app.core.config import settings
from app.infra.s3 import get_s3_client

SOURCE_CODE_CONTENT_TYPE = "text/plain; charset=utf-8"

_SOURCE_CODE_KEYS_QUERY = """
MATCH (f:File) WHERE f.uid IN $file_uids
RETURN f.uid, f.source_code_key
"""


def source_code_key(source_bytes: bytes) -> str:
    """Return the S3 key ``source_code_file/sha256/<hex>`` of the source bytes."""

    return f"source_code_file/sha256/{hashlib.sha256(source_bytes).hexdigest()}"


def upload_source_code(source_bytes: bytes) -> str:
    """Upload a file's source and return its S3 key.

    Identical files share one object. The object is uploaded every time, even if it
    exists, to refresh its ``LastModified``: garbage collection keeps recently modified
    objects.

    Args:
        source_bytes: The file content.

    Returns:
        The S3 key of the object.
    """

    key = source_code_key(source_bytes)
    get_s3_client().upload_fileobj(
        Fileobj=io.BytesIO(source_bytes),
        Bucket=settings.s3.bucket,
        Key=key,
        ExtraArgs={"ContentType": SOURCE_CODE_CONTENT_TYPE},
    )
    return key


def read_source_code(key: str) -> bytes:
    """Download a file's source from S3.

    Args:
        key: S3 key, as stored in ``FileNodeModel.source_code_key``.

    Returns:
        The file content.

    Raises:
        botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError: when the
            download fails, e.g. the object does not exist.
    """

    response = get_s3_client().get_object(Bucket=settings.s3.bucket, Key=key)
    return response["Body"].read()


def source_code_keys(file_uids: Iterable[str]) -> dict[str, str | None]:
    """Look up the S3 keys of many files in one query.

    Args:
        file_uids: ``FileNodeModel.uid`` of the files.

    Returns:
        File uid -> its ``source_code_key``; ``None`` for a file with no stored source
        (empty files are never uploaded). Uids with no File node are left out.
    """

    rows, _ = db.cypher_query(_SOURCE_CODE_KEYS_QUERY, {"file_uids": list(file_uids)})
    return {uid: key for uid, key in rows}
