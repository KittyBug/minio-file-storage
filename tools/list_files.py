from typing import Any, Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.minio_common import get_client, get_public_url


class ListFilesTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            limit = int(tool_parameters.get("limit") or 1000)
            if limit < 1 or limit > 5000:
                raise ValueError("Maximum objects must be between 1 and 5000")

            prefix = str(tool_parameters.get("prefix") or "")
            recursive = str(tool_parameters.get("recursive", "true")).lower() != "false"
            client, bucket = get_client(self.runtime.credentials)
            public_endpoint = str(
                self.runtime.credentials.get("public_endpoint") or "http://10.200.16.24:9000"
            )

            objects = []
            truncated = False
            for obj in client.list_objects(bucket, prefix=prefix or None, recursive=recursive):
                if obj.is_dir:
                    continue
                if len(objects) >= limit:
                    truncated = True
                    break
                objects.append(
                    {
                        "object_name": obj.object_name,
                        "size": obj.size,
                        "etag": obj.etag,
                        "last_modified": obj.last_modified.isoformat() if obj.last_modified else None,
                        "url": get_public_url(public_endpoint, bucket, obj.object_name),
                    }
                )

            yield self.create_json_message(
                {
                    "success": True,
                    "bucket": bucket,
                    "count": len(objects),
                    "truncated": truncated,
                    "files": objects,
                }
            )
        except Exception as exc:
            yield self.create_json_message({"success": False, "error": str(exc)})
