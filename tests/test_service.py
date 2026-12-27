"""真实 MCP 请求与本地 HTTP/WS 联调。"""

import asyncio
import base64
import json
from copy import deepcopy
from urllib.parse import quote

import httpx2
from conftest import mcp_session
from fake_comfy import make_png


def images(result):
    assert not result.is_error, result.content
    assert all(block.type == "image" and block.mime_type == "image/png" for block in result.content)
    return [base64.b64decode(block.data) for block in result.content]


async def test_tools_and_immediate_batch(env):
    async with mcp_session(env) as session:
        async with httpx2.AsyncClient() as http:
            assert (await http.post(env.url)).status_code == 401
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert tools.keys() == {"list_workflows", "run_workflow"}
        assert set(tools["run_workflow"].input_schema["properties"]) == {"workflow", "parameters"}
        env.fake.images = [make_png(), make_png(b"\xff\x00\x00")]
        result = await session.call_tool(
            "run_workflow",
            {
                "workflow": "simple",
                "parameters": {"prompt": "a cat", "width": 768, "count": 2},
            },
        )
        assert images(result) == env.fake.images
        (submitted,) = env.fake.jobs.values()
        assert submitted["partial_execution_targets"] == ["87"]
        prompt = submitted["prompt"]
        assert prompt["78"]["inputs"]["text"] == "a cat"
        assert prompt["80"]["inputs"] == {"width": 768, "height": 1920, "batch_size": 2}


async def test_catalog_and_access(env):
    async with mcp_session(env) as session:
        ui = env.fake.workflows["simple.json"]
        hidden = deepcopy(ui)
        hidden["nodes"].pop()
        env.fake.workflows["private.json"] = hidden
        ui["nodes"][-1]["title"] = "[MCP] 我的工作流"
        result = await session.call_tool("list_workflows", {})
        assert json.loads(result.content[0].text) == {
            "我的工作流": {
                "description": "测试绘图",
                "parameters": {
                    "prompt": "string",
                    "negative_prompt": "string",
                    "width": "integer",
                    "height": "integer",
                    "count": "integer",
                },
            }
        }
        for name in ["simple", "private"]:
            result = await session.call_tool("run_workflow", {"workflow": name})
            assert result.is_error and "无此工作流" in result.content[0].text
        assert not env.fake.jobs
        result = await session.call_tool("run_workflow", {"workflow": "我的工作流"})
        assert images(result) == env.fake.images


async def test_header_uses_public_name_and_only_filters_listing(env):
    second = deepcopy(env.fake.workflows["simple.json"])
    second["nodes"][-1]["title"] = "[MCP] 水彩 (Copy)"
    env.fake.workflows["folder/other.json"] = second
    header = quote("水彩 (Copy)")
    async with mcp_session(env, {"X-Comfy-Workflows": f"{header},,missing,{header}"}) as client:
        result = await client.call_tool("list_workflows", {})
        assert list(json.loads(result.content[0].text)) == ["水彩 (Copy)"]
        assert images(await client.call_tool("run_workflow", {"workflow": "simple"}))


async def test_invalid_arguments_do_not_queue(env):
    async with mcp_session(env) as session:
        for params in [{"78.text": "x"}, {"prompt": ["77", 0]}]:
            result = await session.call_tool(
                "run_workflow", {"workflow": "simple", "parameters": params}
            )
            assert result.is_error
        assert not env.fake.jobs


async def test_concurrent_calls_return_their_own_images(env):
    async with mcp_session(env) as session:
        fake = env.fake
        fake.auto = False

        async def submit(client, text):
            task = asyncio.create_task(
                client.call_tool(
                    "run_workflow", {"workflow": "simple", "parameters": {"prompt": text}}
                )
            )
            return await asyncio.wait_for(fake.submitted.get(), 3), task

        async with mcp_session(env) as second:
            a, first_result = await submit(session, "A")
            b, second_result = await submit(second, "B")
            assert fake.jobs[a]["client_id"] != fake.jobs[b]["client_id"]
            red, blue = make_png(b"\xff\x00\x00"), make_png(b"\x00\x00\xff")
            await fake.complete(b, [blue])
            await fake.complete(a, [red])
            assert images(await first_result) == [red]
            assert images(await second_result) == [blue]


async def test_reference_images_use_declared_field(env, monkeypatch):
    ui = env.fake.workflows["simple.json"]
    ui["nodes"].append(
        {
            "id": 90,
            "type": "LoadImage",
            "title": "[MCP:ref=image]",
            "widgets_values": ["example.png", "image"],
        }
    )
    async with mcp_session(env) as client:
        listed = await client.call_tool("list_workflows", {})
        assert json.loads(listed.content[0].text)["simple"]["parameters"]["ref"] == "image"
        for source in (
            "data:image/png;base64," + base64.b64encode(make_png()).decode(),
            env.config.comfyui_url + "/static/ref.png",
        ):
            result = await client.call_tool(
                "run_workflow",
                {
                    "workflow": "simple",
                    "parameters": {"ref": source},
                },
            )
            assert images(result) == env.fake.images
            job = list(env.fake.jobs.values())[-1]
            name = job["prompt"]["90"]["inputs"]["image"]
            assert name.startswith("refs/")
            assert env.fake.uploads[name.removeprefix("refs/")] == make_png()
        monkeypatch.setattr("comfy_mcp_lite.images._MAX_DOWNLOAD_BYTES", 1)
        for invalid in ["/private/file.png", env.config.comfyui_url + "/static/ref.png"]:
            bad = await client.call_tool(
                "run_workflow", {"workflow": "simple", "parameters": {"ref": invalid}}
            )
            assert bad.is_error
        assert len(env.fake.jobs) == len(env.fake.uploads) == 2
