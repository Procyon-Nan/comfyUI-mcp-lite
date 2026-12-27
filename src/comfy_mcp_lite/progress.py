"""每次调用独占一条 ComfyUI WebSocket，在同一连接内等待终态并收取成图。"""

from __future__ import annotations

import asyncio
import json
import struct
import uuid

import websockets

from .comfy import ComfyClient, ComfyError

_MAX_IMAGE_BYTES = 32 * 1024 * 1024
# ComfyUI 在 PNG 前写入两个大端整数，分别表示 PREVIEW_IMAGE 事件和 PNG 格式。
_PNG_FRAME = struct.pack(">II", 1, 2) + b"\x89PNG\r\n\x1a\n"


async def execute(client: ComfyClient, prompt: dict, output_id: str) -> list[bytes]:
    client_id = uuid.uuid4().hex
    url = client.base_url.replace("http", "ws", 1)
    try:
        async with websockets.connect(
            f"{url}/ws?clientId={client_id}",
            close_timeout=1,
            max_size=_MAX_IMAGE_BYTES + 8,
        ) as ws:
            # ComfyUI 在完成 HTTP 升级后才注册 clientId，首个 status 确认注册完成。
            await ws.recv()
            prompt_id = await client.queue_prompt(prompt, client_id, output_id)
            images = []
            collecting = False
            async for message in ws:
                if isinstance(message, bytes):
                    if collecting and message.startswith(_PNG_FRAME):
                        images.append(message[8:])
                    continue

                event = json.loads(message)
                kind = event["type"]
                data = event["data"]
                if data.get("prompt_id") != prompt_id:
                    continue
                if kind == "execution_error":
                    raise ComfyError(f"任务执行失败：{data['exception_message']}")
                if kind == "execution_interrupted":
                    raise ComfyError("任务被中断")
                if kind == "execution_success":
                    if not images:
                        raise ComfyError("任务已完成，未收到最终输出节点的 PNG 图片")
                    return images
                # 二进制帧不含节点 ID，必须按前面的执行或进度事件区分成图与预览。
                if kind in ("executing", "progress"):
                    collecting = data["node"] == output_id

            raise ComfyError("ComfyUI WebSocket 在任务完成前关闭")
    except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
        raise ComfyError(f"ComfyUI WebSocket 连接失败或中断：{exc}") from exc
