"""组装带 Bearer 鉴权的 Streamable HTTP 服务。"""

from __future__ import annotations

import logging
import sys
from contextlib import aclosing

import uvicorn
from mcp.server.mcpserver import MCPServer

from . import __version__, tools
from .auth import BearerAuthMiddleware
from .comfy import ComfyClient
from .config import Config, ConfigError


def build_app(config: Config) -> BearerAuthMiddleware:
    mcp = MCPServer(
        "comfy-mcp-lite",
        version=__version__,
        lifespan=lambda _: aclosing(ComfyClient(config.comfyui_url)),
    )
    tools.register(mcp, config)
    # 内联图片使用 JSON 响应，避免大图触发客户端的 SSE 单事件限制。
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/mcp", host=config.mcp_host, json_response=True
    )
    return BearerAuthMiddleware(mcp_app, config.auth_token)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f"拒绝启动：{exc}", file=sys.stderr)
        raise SystemExit(2)
    app = build_app(config)
    logging.getLogger(__name__).info(
        "comfy-mcp-lite 启动：%s:%s/mcp → %s", config.mcp_host, config.mcp_port, config.comfyui_url
    )
    uvicorn.run(
        app, host=config.mcp_host, port=config.mcp_port, log_level="warning", access_log=False
    )
