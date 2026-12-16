import logging
from functools import lru_cache

import boto3
from botocore.exceptions import ClientError
from mypy_boto3_s3 import S3Client

from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_s3_client() -> S3Client:
    """
    Get an S3 client.
    Returns:

    """
    s3_client = boto3.client(
        service_name="s3",
        endpoint_url=settings.s3.endpoint,
        aws_access_key_id=settings.s3.access_key,
        aws_secret_access_key=settings.s3.secret_key.get_secret_value(),
    )
    return s3_client


def ensure_bucket(client: S3Client, bucket: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError as e:
        # 404: Bucket does not exist.
        # 403: Bucket exists, but access is forbidden
        error_code = e.response["Error"]["Code"]
        if error_code != "404":
            raise

        # Create bucket
        try:
            client.create_bucket(Bucket=bucket)
            logger.info(f"Bucket {bucket} created.")
        except (
            client.exceptions.BucketAlreadyExists,
            client.exceptions.BucketAlreadyOwnedByYou,
        ):
            # Race condition: may be another thread/worker create this bucket already
            pass
