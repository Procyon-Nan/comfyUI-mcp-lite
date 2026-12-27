"""只接收本次任务最终节点的 PNG。失败时不返回已收到的部分图片。"""

import asyncio
import struct

from conftest import mcp_session
from fake_comfy import make_png


async def test_failed_handshake_never_queues(env):
    env.fake.accept_ws = False
    async with mcp_session(env) as client:
        result = await client.call_tool("run_workflow", {"workflow": "simple"})
        assert result.is_error and "WebSocket" in result.content[0].text
    assert not env.fake.jobs


async def test_preview_and_non_png_frames_cannot_complete(env):
    fake = env.fake
    fake.auto = False
    async with mcp_session(env) as client:
        task = asyncio.create_task(client.call_tool("run_workflow", {"workflow": "simple"}))
        key = await asyncio.wait_for(fake.submitted.get(), 3)
        ws = fake.clients[fake.jobs[key]["client_id"]]
        await ws.send_json({"type": "executing", "data": {"node": "87", "prompt_id": key}})
        await ws.send_bytes(struct.pack(">II", 2, 2) + make_png())
        await ws.send_bytes(struct.pack(">II", 1, 1) + make_png())
        await ws.send_bytes(struct.pack(">II", 1, 2) + b"bad")
        await fake.complete(key, [])
        result = await task
        assert result.is_error and "未收到" in result.content[0].text


async def test_failure_discards_partial_images(env):
    fake = env.fake
    fake.auto = False
    async with mcp_session(env) as client:
        env.config.execution_timeout = 1
        for mode, expected in [
            ("execution_error", "boom"),
            ("execution_interrupted", "中断"),
            ("close", "WebSocket"),
            ("timeout", "超时"),
        ]:
            task = asyncio.create_task(client.call_tool("run_workflow", {"workflow": "simple"}))
            key = await asyncio.wait_for(fake.submitted.get(), 3)
            ws = fake.clients[fake.jobs[key]["client_id"]]
            await ws.send_json({"type": "executing", "data": {"node": "87", "prompt_id": key}})
            await ws.send_bytes(struct.pack(">II", 1, 2) + make_png())
            if mode == "close":
                await ws.close()
            elif mode == "timeout":
                await ws.send_json({"type": "executing", "data": {"node": None, "prompt_id": key}})
            else:
                await ws.send_json(
                    {"type": mode, "data": {"prompt_id": key, "exception_message": "boom"}}
                )
            result = await asyncio.wait_for(task, 3)
            assert result.is_error and expected in result.content[0].text
            assert all(block.type != "image" for block in result.content)
    assert not fake.clients
