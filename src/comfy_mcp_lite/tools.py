"""公开工作流目录和同步生图两个 MCP 工具。"""

from __future__ import annotations

import asyncio
import base64
from typing import Any
from urllib.parse import unquote

from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ImageContent
from starlette.requests import Request

from .comfy import ComfyClient, ComfyError
from .config import Config
from .progress import execute
from .workflow import prepare_workflow, read_catalog


def register(mcp: MCPServer[ComfyClient], config: Config) -> None:
    @mcp.tool()
    async def list_workflows(ctx: Context[ComfyClient, Request]) -> dict[str, Any]:
        """List available image workflows, their descriptions and optional parameters.

        A list of values denotes a choice. Image parameters take a base64 data URL or an HTTP(S) URL.
        """
        client = ctx.request_context.lifespan_context
        header = ctx.request_context.request.headers.get("x-comfy-workflows", "").strip()
        names = {unquote(value.strip()) for value in header.split(",")} if header else None
        catalog = await read_catalog(client, names)
        if not catalog:
            return {}
        info = await client.get_object_info()
        result = {}
        for name, entry in catalog.items():
            try:
                workflow = prepare_workflow(entry.ui, info)
            except ComfyError as exc:
                result[name] = {"error": str(exc)}
                continue
            result[name] = {
                "description": entry.description,
                "parameters": {key: param.kind for key, param in workflow.parameters.items()},
            }
        return result

    @mcp.tool()
    async def run_workflow(
        ctx: Context[ComfyClient, Request],
        workflow: str,
        parameters: dict[str, str | int | float | bool] | None = None,
    ) -> list[ImageContent]:
        """Generate images and return the final images inline.

        Use a workflow name and parameter names from list_workflows. Omit parameters to keep
        the workflow's own settings. Image inputs accept base64 data URLs and HTTP(S) URLs.
        """
        client = ctx.request_context.lifespan_context
        entry = (await read_catalog(client)).get(workflow)
        if entry is None:
            raise ComfyError(f"无此工作流：{workflow}，请使用 list_workflows 查看可用工作流")
        job = prepare_workflow(entry.ui, await client.get_object_info(), randomize=True)
        await job.fill(client, parameters or {})
        try:
            images = await asyncio.wait_for(
                execute(client, job.prompt, job.output_id), config.execution_timeout
            )
        except asyncio.TimeoutError:
            raise ComfyError(
                f"等待生图超时（{config.execution_timeout} 秒），本次收图已结束"
            ) from None
        return [
            ImageContent(
                type="image", data=base64.b64encode(image).decode("ascii"), mime_type="image/png"
            )
            for image in images
        ]
