import boto3

from mypy_boto3_s3 import S3Client
from app.core.config import settings
from functools import lru_cache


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


def create_default_bucket_if_not_exists(s3_client: S3Client) -> None:
    try:
        s3_client.create_bucket(Bucket=settings.s3.bucket)
    except s3_client.exceptions.BucketAlreadyExists:
        return
