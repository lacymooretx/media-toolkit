"""
S3-compatible storage service for MinIO.

Handles file uploads, downloads, and chunked uploads for large files.
"""

import hashlib
from datetime import timedelta
from typing import AsyncGenerator

import aioboto3
from botocore.config import Config as BotoConfig
from minio import Minio

from app.core.config import get_settings


class StorageService:
    """S3-compatible storage service using MinIO."""

    def __init__(self):
        self.settings = get_settings()
        self._session = aioboto3.Session()
        # MinIO client for presigned URLs (boto3 has signature compatibility issues with MinIO)
        self._minio_client = Minio(
            self.settings.minio_endpoint,
            access_key=self.settings.minio_access_key,
            secret_key=self.settings.minio_secret_key,
            secure=self.settings.minio_secure,
        )

    def _get_client_config(self):
        """Get boto client configuration."""
        return {
            "endpoint_url": f"http{'s' if self.settings.minio_secure else ''}://{self.settings.minio_endpoint}",
            "aws_access_key_id": self.settings.minio_access_key,
            "aws_secret_access_key": self.settings.minio_secret_key,
            "config": BotoConfig(signature_version="s3v4"),
        }

    async def ensure_bucket_exists(self) -> None:
        """Create the bucket if it doesn't exist."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            try:
                await s3.head_bucket(Bucket=self.settings.minio_bucket)
            except Exception:
                await s3.create_bucket(Bucket=self.settings.minio_bucket)

    async def upload_file(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload a complete file to storage."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            await s3.put_object(
                Bucket=self.settings.minio_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
            return {"key": key, "size": len(data)}

    async def start_multipart_upload(
        self,
        key: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Start a multipart upload and return the upload ID."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            response = await s3.create_multipart_upload(
                Bucket=self.settings.minio_bucket,
                Key=key,
                ContentType=content_type,
            )
            return response["UploadId"]

    async def upload_part(
        self,
        key: str,
        upload_id: str,
        part_number: int,
        data: bytes,
    ) -> dict:
        """Upload a single part of a multipart upload."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            response = await s3.upload_part(
                Bucket=self.settings.minio_bucket,
                Key=key,
                UploadId=upload_id,
                PartNumber=part_number,
                Body=data,
            )
            return {
                "part_number": part_number,
                "etag": response["ETag"],
                "size": len(data),
            }

    async def complete_multipart_upload(
        self,
        key: str,
        upload_id: str,
        parts: list[dict],
    ) -> dict:
        """Complete a multipart upload."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            multipart_upload = {
                "Parts": [
                    {"PartNumber": p["part_number"], "ETag": p["etag"]}
                    for p in sorted(parts, key=lambda x: x["part_number"])
                ]
            }
            response = await s3.complete_multipart_upload(
                Bucket=self.settings.minio_bucket,
                Key=key,
                UploadId=upload_id,
                MultipartUpload=multipart_upload,
            )
            return {"key": key, "etag": response.get("ETag")}

    async def abort_multipart_upload(self, key: str, upload_id: str) -> None:
        """Abort a multipart upload."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            await s3.abort_multipart_upload(
                Bucket=self.settings.minio_bucket,
                Key=key,
                UploadId=upload_id,
            )

    async def get_presigned_download_url(
        self,
        key: str,
        expires_in: int = 3600,
        filename: str | None = None,
    ) -> str:
        """Generate a presigned URL for downloading a file.

        Uses MinIO SDK for presigned URL generation due to signature
        compatibility issues between boto3 and MinIO.
        """
        # Build response headers if filename specified
        response_headers = None
        if filename:
            from urllib3._collections import HTTPHeaderDict
            response_headers = HTTPHeaderDict()
            response_headers["response-content-disposition"] = f'attachment; filename="{filename}"'

        # Use MinIO client for presigned URL (synchronous but fast)
        url = self._minio_client.presigned_get_object(
            self.settings.minio_bucket,
            key,
            expires=timedelta(seconds=expires_in),
            response_headers=response_headers,
        )

        # Replace internal MinIO URL with public URL if configured
        if self.settings.minio_public_url:
            internal_url = f"http{'s' if self.settings.minio_secure else ''}://{self.settings.minio_endpoint}"
            url = url.replace(internal_url, self.settings.minio_public_url)
        return url

    async def get_presigned_upload_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in: int = 3600,
    ) -> str:
        """Generate a presigned URL for uploading a file directly."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            url = await s3.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.settings.minio_bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in,
            )
            return url

    async def download_file(self, key: str) -> bytes:
        """Download a file's contents from storage."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            response = await s3.get_object(
                Bucket=self.settings.minio_bucket,
                Key=key,
            )
            async with response["Body"] as stream:
                return await stream.read()

    async def delete_file(self, key: str) -> None:
        """Delete a file from storage."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            await s3.delete_object(
                Bucket=self.settings.minio_bucket,
                Key=key,
            )

    async def file_exists(self, key: str) -> bool:
        """Check if a file exists in storage."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            try:
                await s3.head_object(
                    Bucket=self.settings.minio_bucket,
                    Key=key,
                )
                return True
            except Exception:
                return False

    async def get_file_info(self, key: str) -> dict | None:
        """Get file metadata."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            try:
                response = await s3.head_object(
                    Bucket=self.settings.minio_bucket,
                    Key=key,
                )
                return {
                    "key": key,
                    "size": response["ContentLength"],
                    "content_type": response.get("ContentType"),
                    "last_modified": response.get("LastModified"),
                    "etag": response.get("ETag"),
                }
            except Exception:
                return None

    async def list_files(self, prefix: str = "") -> list[dict]:
        """List files with optional prefix filter."""
        async with self._session.client("s3", **self._get_client_config()) as s3:
            response = await s3.list_objects_v2(
                Bucket=self.settings.minio_bucket,
                Prefix=prefix,
            )
            files = []
            for obj in response.get("Contents", []):
                files.append({
                    "key": obj["Key"],
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"],
                })
            return files


def calculate_md5(data: bytes) -> str:
    """Calculate MD5 hash of data."""
    return hashlib.md5(data).hexdigest()


def calculate_sha256_base64(data: bytes) -> str:
    """Calculate SHA256 hash of data, returned as base64 string."""
    import base64
    return base64.b64encode(hashlib.sha256(data).digest()).decode('ascii')


# Singleton instance
storage_service = StorageService()
