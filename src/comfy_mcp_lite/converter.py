"""转换本次请求读取的 UI 工作流。"""

from __future__ import annotations

from random import randint

from comfy_cli.cql.engine import Graph
from comfy_cli.workflow_to_api import WorkflowConversionError, convert_ui_to_api

from .comfy import ComfyError


def convert_workflow(ui: dict, info: dict, *, randomize: bool = False) -> dict:
    graphs = [ui, *ui.get("definitions", {}).get("subgraphs", [])]
    for graph in graphs:
        for node in graph["nodes"]:
            # comfy-cli 1.22 会让 Reroute 的虚拟控件占用子图实例的参数位置，
            # 导致后续开关依次错位。保留实际连线，只移除虚拟控件标记。
            if node["type"] == "Reroute":
                for socket in node.get("inputs", []):
                    socket.pop("widget", None)
            if randomize:
                _randomize_seed(node, info)

    try:
        return convert_ui_to_api(ui, info)
    except WorkflowConversionError as exc:
        raise ComfyError(f"工作流转换失败：{exc}") from exc


def _randomize_seed(node: dict, info: dict) -> None:
    """还原前端在提交前更新种子的行为，调用方提供的显式参数最后写入。"""
    values = node.get("widgets_values", [])
    if not isinstance(values, list) or "randomize" not in values:
        return
    kind = node["type"]
    if kind not in info:
        return
    # 用转换库的控件顺序区分种子模式与碰巧也叫 randomize 的文本或枚举。
    graph = Graph.from_object_info({kind: info[kind]})
    order = graph.widget_order_for_node(kind, values)
    schema = info[kind]["input"]
    fields = schema.get("required", {}) | schema.get("optional", {})
    for index, (slot, value) in enumerate(zip(order, values)):
        if slot != "control_after_generate" or value != "randomize":
            continue
        spec = fields.get(order[index - 1])
        if spec and spec[0] == "INT":
            limits = spec[1] if len(spec) > 1 else {}
            values[index - 1] = randint(limits.get("min", 0), limits.get("max", 2**64 - 1))
