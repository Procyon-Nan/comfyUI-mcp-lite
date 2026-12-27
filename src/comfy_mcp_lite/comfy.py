"""ComfyUI 的工作流、节点信息、参考图上传和任务提交接口。"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import httpx
from mcp.server.mcpserver.exceptions import ToolError


class ComfyError(ToolError):
    """向 MCP 调用方返回可读的工具错误。"""


class ComfyClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(base_url=self.base_url, timeout=60)
        self._object_info: dict[str, Any] | None = None
        self._expires_at = 0.0

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ComfyError(f"ComfyUI 请求失败（{path}）：{exc}") from exc
        if not response.is_success:
            detail = response.text[:400].strip()
            if path == "/prompt" and response.status_code == 400:
                detail = _prompt_error(response)
            raise ComfyError(f"ComfyUI {path} 请求失败（HTTP {response.status_code}）：{detail}")
        try:
            return response.json()
        except ValueError:
            raise ComfyError(f"ComfyUI {path} 返回了无效 JSON") from None

    async def list_workflow_paths(self) -> list[str]:
        entries = await self._request(
            "GET", "/userdata", params={"dir": "workflows", "recurse": "true"}
        )
        return sorted(path for path in entries if path.endswith(".json"))

    async def get_workflow(self, rel_path: str) -> dict[str, Any]:
        path = quote(f"workflows/{rel_path}", safe="")
        return await self._request("GET", f"/userdata/{path}")

    async def get_object_info(self) -> dict[str, Any]:
        """只有节点定义跨调用复用，工作流每次从 ComfyUI 读取。"""
        if self._object_info is None or time.monotonic() >= self._expires_at:
            self._object_info = await self._request("GET", "/object_info")
            self._expires_at = time.monotonic() + 300
        return self._object_info

    async def upload_image(self, filename: str, data: bytes, content_type: str) -> str:
        result = await self._request(
            "POST", "/upload/image", files={"image": (filename, data, content_type)}
        )
        folder = result.get("subfolder")
        return f"{folder}/{result['name']}" if folder else result["name"]

    async def queue_prompt(self, prompt: dict, client_id: str, output_id: str) -> str:
        result = await self._request(
            "POST",
            "/prompt",
            json={
                "prompt": prompt,
                "client_id": client_id,
                "partial_execution_targets": [output_id],
            },
        )
        return result["prompt_id"]


def _prompt_error(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:400]
    details = []
    for node in body.get("node_errors", {}).values():
        for error in node["errors"]:
            details.append(f"{error['message']} {error.get('details', '')}".strip())
    if details:
        return "；".join(details)
    reason = body.get("error", "任务校验失败")
    return reason["message"] if isinstance(reason, dict) else reason
