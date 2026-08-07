from functools import lru_cache

import boto3
from botocore.client import BaseClient
from botocore.exceptions import ClientError

from app.core.config import get_settings


class ObjectStorage:
    def __init__(
        self,
        client: BaseClient,
        bucket: str,
        server_side_encryption: str | None = None,
    ) -> None:
        self.client = client
        self.bucket = bucket
        self.server_side_encryption = server_side_encryption

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)

    def put_private(self, key: str, content: bytes, content_type: str) -> None:
        self.ensure_bucket()
        options: dict[str, object] = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": content,
            "ContentType": content_type,
        }
        if self.server_side_encryption:
            options["ServerSideEncryption"] = self.server_side_encryption
        self.client.put_object(**options)

    def get(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        return bytes(response["Body"].read())

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


@lru_cache
def get_object_storage() -> ObjectStorage:
    settings = get_settings()
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name="us-east-1",
    )
    return ObjectStorage(
        client,
        settings.s3_bucket,
        settings.s3_server_side_encryption,
    )
