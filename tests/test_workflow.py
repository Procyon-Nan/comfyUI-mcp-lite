"""标记、类型、随机种子和子图转换。"""

from copy import deepcopy

import pytest

from comfy_mcp_lite.comfy import ComfyError
from comfy_mcp_lite.converter import convert_workflow
from comfy_mcp_lite.workflow import prepare_workflow


def node(ui, key):
    return next(n for n in ui["nodes"] if n["id"] == key)


@pytest.mark.parametrize(
    "title, message",
    [
        ("[MCP:prompt=steps]", "参数名重复"),
        ("[MCP:mode=unknown]", "不存在"),
        ("[MCP:content=positive]", "已有连线"),
        ("[MCP:steps,]", "格式错误"),
        ("[MCP:steps", "缺少"),
    ],
)
def test_invalid_markers(simple_ui, object_info, title, message):
    node(simple_ui, 77)["title"] = title
    with pytest.raises(ComfyError, match=message):
        prepare_workflow(simple_ui, object_info)


def test_single_websocket_output(simple_ui, object_info):
    output = node(simple_ui, 87)
    output["type"] = "SaveImage"
    with pytest.raises(ComfyError, match="SaveImageWebsocket"):
        prepare_workflow(simple_ui, object_info)
    output["type"] = "SaveImageWebsocket"
    simple_ui["nodes"].append(output | {"id": 90})
    with pytest.raises(ComfyError, match="SaveImageWebsocket"):
        prepare_workflow(simple_ui, object_info)


async def test_sampler_options_and_random_seed(simple_ui, object_info, monkeypatch):
    sampler = node(simple_ui, 77)
    sampler["title"] = "[MCP:steps,cfg,seed,sampler=sampler_name]"
    monkeypatch.setattr("comfy_mcp_lite.converter.randint", lambda lo, hi: 42)
    workflow = prepare_workflow(deepcopy(simple_ui), object_info, randomize=True)
    inputs = workflow.prompt["77"]["inputs"]
    assert inputs["seed"] == 42
    assert workflow.parameters["cfg"].kind == "number"
    assert "euler" in workflow.parameters["sampler"].kind
    await workflow.fill(None, {"sampler": "euler", "steps": 20, "cfg": 3.5, "seed": 0})
    assert [inputs[k] for k in ("sampler_name", "steps", "cfg", "seed")] == ["euler", 20, 3.5, 0]
    sampler["widgets_values"][1] = "fixed"
    fixed = prepare_workflow(simple_ui, object_info, randomize=True)
    assert fixed.prompt["77"]["inputs"]["seed"] == sampler["widgets_values"][0]


def test_reroute_does_not_consume_switch_value(object_info):
    # 复现 MOSS 子图：前一个输入接 Reroute，只有后面的模式开关占用实例值。
    subgraph = {
        "id": "11111111-1111-4111-8111-111111111111",
        "inputs": [
            {"name": "prompt", "linkIds": [1]},
            {"name": "50 steps", "linkIds": [2]},
        ],
        "nodes": [
            {
                "id": 23,
                "type": "Reroute",
                "inputs": [{"name": "", "widget": {"name": "value"}, "link": 1}],
            },
            {
                "id": 104,
                "type": "ComfySwitchNode",
                "widgets_values": [False],
                "inputs": [{"name": "switch", "widget": {"name": "switch"}, "link": 2}],
            },
        ],
        "links": [
            {
                "id": 1,
                "origin_id": -10,
                "origin_slot": 0,
                "target_id": 23,
                "target_slot": 0,
                "type": "STRING",
            },
            {
                "id": 2,
                "origin_id": -10,
                "origin_slot": 1,
                "target_id": 104,
                "target_slot": 0,
                "type": "BOOLEAN",
            },
        ],
    }
    ui = {
        "nodes": [{"id": 39, "type": subgraph["id"], "widgets_values": [True]}],
        "links": [],
        "definitions": {"subgraphs": [subgraph]},
    }
    prompt = convert_workflow(ui, object_info)
    assert prompt["39:104"]["inputs"]["switch"] is True
