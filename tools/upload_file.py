from typing import Any, Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.minio_common import get_client, get_public_url, load_file, normalize_object_name, stat_to_dict


class UploadFileTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        uploaded = []
        try:
            max_size_mb = int(tool_parameters.get("max_file_size_mb") or 100)
            if max_size_mb < 1 or max_size_mb > 1024:
                raise ValueError("Maximum file size must be between 1 and 1024 MiB")

            files = tool_parameters.get("files")
            if files is None:
                files = tool_parameters.get("file")
            if isinstance(files, str):
                files = [files]
            if not isinstance(files, (list, tuple)) or not files:
                raise ValueError("Provide at least one file using the Dify array[file] input")

            client, bucket = get_client(self.runtime.credentials)
            prefix = str(tool_parameters.get("object_prefix") or "").strip()
            if prefix:
                prefix = normalize_object_name(prefix)
            public_endpoint = str(
                self.runtime.credentials.get("public_endpoint") or "http://10.200.16.24:9000"
            )

            for file_value in files:
                stream, filename, content_type = load_file(
                    file_value, max_size=max_size_mb * 1024 * 1024
                )
                object_name = normalize_object_name(f"{prefix}/{filename}" if prefix else filename)
                result = client.put_object(
                    bucket,
                    object_name,
                    stream,
                    length=stream.getbuffer().nbytes,
                    content_type=content_type,
                )
                stat = client.stat_object(bucket, object_name)
                item = stat_to_dict(bucket, object_name, stat)
                item["etag"] = result.etag or item["etag"]
                item["url"] = get_public_url(public_endpoint, bucket, object_name)
                uploaded.append(item)

            yield self.create_json_message({"success": True, "count": len(uploaded), "files": uploaded})
        except Exception as exc:
            yield self.create_json_message(
                {"success": False, "error": str(exc), "uploaded_count": len(uploaded), "uploaded": uploaded}
            )
