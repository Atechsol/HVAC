import boto3
from botocore.config import Config
from core.config import settings


def _client():
    kwargs = dict(
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )
    if settings.S3_ENDPOINT:
        kwargs["endpoint_url"] = settings.S3_ENDPOINT
    return boto3.client("s3", **kwargs)


def upload_file(file_bytes: bytes, key: str, content_type: str = "application/octet-stream") -> str:
    _client().put_object(
        Bucket=settings.S3_BUCKET,
        Key=key,
        Body=file_bytes,
        ContentType=content_type,
    )
    return key


def presigned_url(s3_key: str, expires: int = 3600) -> str:
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.S3_BUCKET, "Key": s3_key},
        ExpiresIn=expires,
    )


def project_daily_key(project_id: str, date: str, filename: str) -> str:
    return f"projects/{project_id}/daily/{date}/{filename}"
