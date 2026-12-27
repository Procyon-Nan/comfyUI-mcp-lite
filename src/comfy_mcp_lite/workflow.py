"""读取 Note 声明，并将节点标题中的公开参数绑定到本次调用的输入。"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .comfy import ComfyClient, ComfyError
from .converter import convert_workflow
from .images import resolve_image_source

_TYPES = {"STRING": "string", "INT": "integer", "FLOAT": "number", "BOOLEAN": "boolean"}


@dataclass
class Declaration:
    description: str
    ui: dict


async def read_catalog(
    client: ComfyClient, names: set[str] | None = None
) -> dict[str, Declaration]:
    """列表与运行共用同一开放规则。名称来自 Note，需要读取目录中的 UI 文件。"""
    catalog = {}
    paths = await client.list_workflow_paths()
    workflows = await asyncio.gather(*(client.get_workflow(path) for path in paths))
    for path, ui in zip(paths, workflows):
        notes = [
            node
            for node in ui.get("nodes", [])
            if node["type"] == "Note" and node.get("title", "").startswith("[MCP]")
        ]
        if not notes:
            continue
        if len(notes) > 1:
            raise ComfyError(f"{path} 只能声明一个 [MCP] Note")
        note = notes[0]
        name = note["title"].removeprefix("[MCP]").strip() or path.removesuffix(".json")
        if names is not None and name not in names:
            continue
        if name in catalog:
            raise ComfyError(f"工作流名称重复：{name}")
        values = note.get("widgets_values", [])
        catalog[name] = Declaration(values[0].strip() if values else "", ui)
    return catalog


@dataclass
class Parameter:
    inputs: dict
    field: str
    kind: str | list


def _parameter_type(node_type: str, field: str, info: dict) -> str | list:
    schema = info.get(node_type, {}).get("input", {})
    spec = schema.get("required", {}).get(field) or schema.get("optional", {}).get(field)
    if not spec:
        raise ComfyError(f"找不到 {node_type}.{field} 的输入定义")
    kind = spec[0]
    options = spec[1] if len(spec) > 1 else {}
    if options.get("image_upload"):
        return "image"
    if isinstance(kind, list):
        return kind
    if kind == "COMBO" and "options" in options:
        return options["options"]
    if kind not in _TYPES:
        raise ComfyError(f"{node_type}.{field} 的输入类型 {kind} 无法直接填写")
    return _TYPES[kind]


def _bindings(title: str) -> Iterator[tuple[str, str]]:
    marker, end, _ = title.removeprefix("[MCP:").partition("]")
    if not end:
        raise ComfyError(f"参数标记缺少 ]：{title}")
    for item in marker.split(","):
        name, separator, field = item.partition("=")
        name = name.strip()
        field = field.strip() if separator else name
        if not name or not field or "=" in field:
            raise ComfyError(f"参数标记格式错误：{title}")
        yield name, field


@dataclass
class Workflow:
    prompt: dict
    output_id: str
    parameters: dict[str, Parameter]

    async def fill(self, client: ComfyClient, values: dict[str, Any]) -> None:
        unknown = values.keys() - self.parameters.keys()
        if unknown:
            available = ", ".join(self.parameters) or "无"
            raise ComfyError(f"不支持参数 {', '.join(sorted(unknown))}。可用参数：{available}")
        for name, value in values.items():
            parameter = self.parameters[name]
            if parameter.kind == "image":
                value = await resolve_image_source(client, value)
            parameter.inputs[parameter.field] = value


def prepare_workflow(ui: dict, info: dict, *, randomize: bool = False) -> Workflow:
    prompt = convert_workflow(ui, info, randomize=randomize)
    outputs = [key for key, node in prompt.items() if node["class_type"] == "SaveImageWebsocket"]
    if len(outputs) != 1:
        raise ComfyError("工作流必须包含且仅包含一个启用的 SaveImageWebsocket 节点")

    parameters: dict[str, Parameter] = {}
    for node in prompt.values():
        title = node["_meta"]["title"]
        if not title.startswith("[MCP:"):
            continue
        inputs = node["inputs"]
        for name, field in _bindings(title):
            if name in parameters:
                raise ComfyError(f"参数名重复：{name}")
            if field not in inputs:
                raise ComfyError(f"参数 {name} 绑定的字段 {field} 不存在")
            if isinstance(inputs[field], list):
                raise ComfyError(f"参数 {name} 绑定的字段 {field} 已有连线，请标记上游输入")
            kind = _parameter_type(node["class_type"], field, info)
            parameters[name] = Parameter(inputs, field, kind)
    return Workflow(prompt, outputs[0], parameters)
