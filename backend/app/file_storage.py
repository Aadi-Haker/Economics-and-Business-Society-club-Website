import os
from pathlib import Path
from urllib.parse import quote


MAX_UPLOAD_BYTES = int(os.getenv("FILE_UPLOAD_MAX_BYTES", str(10 * 1024 * 1024)))
ALLOWED_FILE_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf", "text/plain"}
STORAGE_BACKEND = os.getenv("FILE_STORAGE_BACKEND", "local").strip().lower()
STORAGE_ROOT = Path(os.getenv("MEDIA_DIRECTORY", "../ccrc-media")).resolve() / "user-files"

if not 1 <= MAX_UPLOAD_BYTES <= 100 * 1024 * 1024:
    raise RuntimeError("FILE_UPLOAD_MAX_BYTES must be between 1 byte and 100 MiB")
if STORAGE_BACKEND not in {"local", "s3"}:
    raise RuntimeError("FILE_STORAGE_BACKEND must be either local or s3")


def detect_content_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if b"\x00" not in data[:4096]:
        try:
            data[:4096].decode("utf-8")
            return "text/plain"
        except UnicodeDecodeError:
            return None
    return None


class ObjectStorage:
    def __init__(self):
        self.backend = STORAGE_BACKEND
        self.bucket = os.getenv("S3_BUCKET", "").strip()
        if self.backend == "s3" and not self.bucket:
            raise RuntimeError("S3_BUCKET is required when FILE_STORAGE_BACKEND=s3")
        if self.backend == "s3" and bool(os.getenv("S3_ACCESS_KEY_ID", "").strip()) != bool(os.getenv("S3_SECRET_ACCESS_KEY", "")):
            raise RuntimeError("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be configured together")

    def _client(self):
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("Install the configured boto3 dependency to use S3 storage") from exc
        options = {"region_name": os.getenv("S3_REGION") or None}
        endpoint = os.getenv("S3_ENDPOINT_URL", "").strip()
        if endpoint:
            options["endpoint_url"] = endpoint
        access_key = os.getenv("S3_ACCESS_KEY_ID", "").strip()
        secret_key = os.getenv("S3_SECRET_ACCESS_KEY", "")
        if access_key:
            options.update(aws_access_key_id=access_key, aws_secret_access_key=secret_key)
        return boto3.client("s3", **options)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        if self.backend == "s3":
            self._client().put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
            return
        path = self._local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        if self.backend == "s3":
            response = self._client().get_object(Bucket=self.bucket, Key=key)
            try:
                return response["Body"].read(MAX_UPLOAD_BYTES + 1)
            finally:
                response["Body"].close()
        return self._local_path(key).read_bytes()

    def delete(self, key: str) -> None:
        if self.backend == "s3":
            self._client().delete_object(Bucket=self.bucket, Key=key)
            return
        self._local_path(key).unlink(missing_ok=True)

    def _local_path(self, key: str) -> Path:
        path = (STORAGE_ROOT / key).resolve()
        if not path.is_relative_to(STORAGE_ROOT):
            raise ValueError("Invalid storage object key")
        return path


def inline_content_disposition(filename: str) -> str:
    safe_name = filename.replace("\r", "").replace("\n", "")[:255]
    return f"inline; filename*=UTF-8''{quote(safe_name, safe='')}"
