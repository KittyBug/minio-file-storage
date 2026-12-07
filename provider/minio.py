from urllib.parse import urlparse

from dify_plugin import ToolProvider
from minio import Minio


class MinioProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict) -> None:
        endpoint, secure = _endpoint_config(str(credentials.get("endpoint", "")), credentials)

        client = Minio(
            endpoint,
            access_key=credentials.get("access_key"),
            secret_key=credentials.get("secret_key"),
            secure=secure,
        )
        bucket = str(credentials.get("bucket", "")).strip()
        if not bucket:
            raise ValueError("MinIO bucket is required")
        if not client.bucket_exists(bucket):
            raise ValueError(f"MinIO bucket does not exist: {bucket}")

        public_endpoint = str(credentials.get("public_endpoint", "")).strip()
        if public_endpoint:
            if not public_endpoint.startswith(("http://", "https://")):
                public_endpoint = "http://" + public_endpoint
            parsed = urlparse(public_endpoint)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("Public access URL must be an http(s) origin")


def _endpoint_config(value: str, credentials: dict) -> tuple[str, bool]:
    value = value.strip()
    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        if not parsed.hostname or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError("MinIO endpoint must be a URL containing only scheme, hostname, and optional port")
        return parsed.hostname + (f":{parsed.port}" if parsed.port else ""), parsed.scheme == "https"
    return value, str(credentials.get("secure", "true")).lower() == "true"
