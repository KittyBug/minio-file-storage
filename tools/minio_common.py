import base64
import json
import os
import urllib.request
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from minio import Minio


def _endpoint_config(value: str, default_secure: bool) -> tuple[str, bool]:
    value = value.strip()
    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        if not parsed.hostname:
            raise ValueError("MinIO endpoint URL must include a hostname")
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError("MinIO endpoint URL must not include a path, query, or fragment")
        endpoint = parsed.hostname + (f":{parsed.port}" if parsed.port else "")
        return endpoint, parsed.scheme == "https"
    return value, default_secure


def get_client(credentials: dict[str, Any]) -> tuple[Minio, str]:
    endpoint_value = str(credentials.get("endpoint") or credentials.get("url") or "").strip()
    if not endpoint_value:
        raise ValueError("MinIO endpoint is required")
    endpoint, secure = _endpoint_config(
        endpoint_value, str(credentials.get("secure", "true")).lower() == "true"
    )
    bucket = str(credentials.get("bucket", "")).strip()
    if not bucket:
        raise ValueError("MinIO bucket is required")
    client = Minio(
        endpoint,
        access_key=credentials.get("access_key") or credentials.get("accessKey"),
        secret_key=credentials.get("secret_key") or credentials.get("secretKey"),
        secure=secure,
    )
    return client, bucket


def get_public_endpoint(credentials: dict[str, Any]) -> str:
    endpoint = str(credentials.get("endpoint") or credentials.get("url") or "").strip()
    if not endpoint:
        raise ValueError("MinIO endpoint is required")
    if not endpoint.startswith(("http://", "https://")):
        secure = str(credentials.get("secure", "true")).lower() == "true"
        endpoint = ("https://" if secure else "http://") + endpoint
    return endpoint.rstrip("/")


def get_public_url(public_endpoint: str, bucket: str, object_name: str) -> str:
    endpoint = public_endpoint.strip().rstrip("/")
    if not endpoint.startswith(("http://", "https://")):
        endpoint = "http://" + endpoint
    parsed = urlparse(endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("Public access URL must be an http(s) origin such as http://host:9000")
    return f"{endpoint}/{quote(bucket, safe='')}/{quote(object_name, safe='/')}"


def _decode_file_parameter(value: Any) -> Any:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, (dict, list)):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
    return value


def load_file(value: Any, max_size: int = 100 * 1024 * 1024) -> tuple[BytesIO, str, str | None]:
    """Read common Dify file parameter forms into a bounded in-memory stream."""
    value = _decode_file_parameter(value)
    filename = ""
    content_type = None
    source = value

    if isinstance(value, dict):
        filename = str(value.get("filename") or value.get("name") or "")
        content_type = value.get("mime_type") or value.get("content_type")
        source = next(
            (value[key] for key in ("local_file_path", "file_path", "filepath", "path") if value.get(key)),
            None,
        )
        if source is None and value.get("content") is not None:
            source = value["content"]
        if source is None and value.get("data") is not None:
            source = value["data"]
        if source is None and value.get("base64") is not None:
            source = base64.b64decode(value["base64"], validate=True)
        if source is None:
            source = value.get("remote_url") or value.get("download_url") or value.get("url")

    if hasattr(source, "read"):
        raw = source.read(max_size + 1)
        filename = filename or str(getattr(source, "name", ""))
    elif isinstance(source, (bytes, bytearray, memoryview)):
        raw = bytes(source)
    elif isinstance(source, os.PathLike):
        path = Path(source)
        filename = filename or path.name
        if path.stat().st_size > max_size:
            raise ValueError(f"File exceeds the {max_size // (1024 * 1024)} MiB upload limit")
        raw = path.read_bytes()
    elif isinstance(source, str):
        if source.startswith(("http://", "https://")):
            request = urllib.request.Request(source, headers={"User-Agent": "Dify-MinIO-Plugin/0.0.1"})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read(max_size + 1)
                content_type = content_type or response.headers.get_content_type()
            filename = filename or Path(urlparse(source).path).name
        else:
            path = Path(source)
            if not path.is_file():
                raise ValueError("File input must include readable file content, a local file path, or a Dify file URL")
            filename = filename or path.name
            if path.stat().st_size > max_size:
                raise ValueError(f"File exceeds the {max_size // (1024 * 1024)} MiB upload limit")
            raw = path.read_bytes()
    else:
        raise ValueError("Unsupported file input. Pass a Dify file, file URL, local path, bytes, or file object")

    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("File content must be binary")
    if len(raw) > max_size:
        raise ValueError(f"File exceeds the {max_size // (1024 * 1024)} MiB upload limit")
    filename = Path(filename.replace("\\", "/")).name or "upload.bin"
    if not content_type:
        content_type = "application/octet-stream"
    return BytesIO(bytes(raw)), filename, str(content_type)


def normalize_object_name(name: str) -> str:
    name = name.replace("\\", "/").strip("/")
    parts = name.split("/")
    if not name or any(part in ("", ".", "..") for part in parts):
        raise ValueError("Object name must be a non-empty relative path without '.' or '..' segments")
    return name


def stat_to_dict(bucket: str, object_name: str, stat: Any) -> dict[str, Any]:
    modified = stat.last_modified
    if isinstance(modified, datetime):
        modified = modified.astimezone(timezone.utc).isoformat()
    return {
        "bucket": bucket,
        "object_name": object_name,
        "size": stat.size,
        "etag": stat.etag,
        "content_type": stat.content_type,
        "last_modified": modified,
        "version_id": stat.version_id,
        "metadata": stat.metadata or {},
    }
