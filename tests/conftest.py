"""真实 UI 导出夹具、ComfyUI 测试服务及 Streamable HTTP 会话。"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
import uvicorn
from fake_comfy import FakeComfy
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from comfy_mcp_lite.config import Config
from comfy_mcp_lite.server import build_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def simple_ui() -> dict:
    ui = json.loads((FIXTURES / "simple.ui.json").read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in ui["nodes"]}
    nodes[78]["title"] = "[MCP:prompt=text] 正面"
    nodes[79]["title"] = "[MCP:negative_prompt=text] 负面"
    nodes[80]["title"] = "[MCP:width,height,count=batch_size] 尺寸"
    nodes[87].update(type="SaveImageWebsocket", widgets_values=[], properties={})
    ui["nodes"].append({"id": 88, "type": "Note", "title": "[MCP]", "widgets_values": ["测试绘图"]})
    return ui


@pytest.fixture
def object_info() -> dict:
    return json.loads((FIXTURES / "object_info.json").read_text(encoding="utf-8"))


@asynccontextmanager
async def serve(app):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("测试服务启动失败")
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 5)


@pytest.fixture
async def env(simple_ui, object_info):
    fake = FakeComfy({"simple.json": simple_ui}, object_info)
    async with serve(fake.build()) as url:
        config = Config(comfyui_url=url, mcp_host="127.0.0.1", auth_token="test-token")
        async with serve(build_app(config)) as host:
            yield SimpleNamespace(fake=fake, config=config, url=host + "/mcp")


@asynccontextmanager
async def mcp_session(env, headers=None):
    auth = {"Authorization": f"Bearer {env.config.auth_token}"}
    async with (
        httpx2.AsyncClient(headers=auth | (headers or {}), timeout=5, trust_env=False) as http,
        streamable_http_client(env.url, http_client=http) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield session
