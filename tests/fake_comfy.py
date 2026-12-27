"""仅提供 MCP 使用的 ComfyUI 接口。允许在 POST /prompt 返回前推送全部图片。"""

from __future__ import annotations

import asyncio
import struct
import zlib

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket


def make_png(color: bytes = b"\x00\x00\x00") -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00" + color))
        + chunk(b"IEND", b"")
    )


class FakeComfy:
    def __init__(self, workflows: dict, info: dict) -> None:
        self.workflows = workflows
        self.info = info
        self.clients: dict[str, WebSocket] = {}
        self.jobs: dict[str, dict] = {}
        self.submitted: asyncio.Queue[str] = asyncio.Queue()
        self.uploads: dict[str, bytes] = {}
        self.auto = True
        self.accept_ws = True
        self.images = [make_png()]

    async def websocket(self, ws: WebSocket) -> None:
        if not self.accept_ws:
            await ws.close()
            return
        await ws.accept()
        sid = ws.query_params["clientId"]
        self.clients[sid] = ws
        try:
            await ws.send_json({"type": "status", "data": {"sid": sid}})
            await ws.receive()
        finally:
            self.clients.pop(sid, None)

    async def queue(self, request: Request) -> Response:
        job = await request.json()
        key = str(len(self.jobs) + 1)
        self.jobs[key] = job
        assert job["client_id"] in self.clients
        self.submitted.put_nowait(key)
        if self.auto:
            await self.complete(key, self.images)
        return JSONResponse({"prompt_id": key})

    async def complete(self, key: str, images: list[bytes]) -> None:
        job = self.jobs[key]
        ws = self.clients[job["client_id"]]
        (output,) = job["partial_execution_targets"]
        assert job["prompt"][output]["class_type"] == "SaveImageWebsocket"
        await ws.send_json({"type": "execution_success", "data": {"prompt_id": "other"}})
        await ws.send_json({"type": "executing", "data": {"prompt_id": key, "node": "77"}})
        await ws.send_bytes(struct.pack(">II", 1, 2) + make_png(b"\x00\xff\x00"))
        await ws.send_json({"type": "executing", "data": {"prompt_id": key, "node": output}})
        for index, png in enumerate(images):
            await ws.send_json(
                {
                    "type": "progress",
                    "data": {"node": output, "prompt_id": key, "value": index, "max": len(images)},
                }
            )
            await ws.send_bytes(struct.pack(">II", 1, 2) + png)
        await ws.send_json({"type": "execution_success", "data": {"prompt_id": key}})

    async def upload(self, request: Request) -> Response:
        async with request.form() as form:
            file = form["image"]
            self.uploads[file.filename] = await file.read()
            return JSONResponse({"name": file.filename, "subfolder": "refs"})

    def build(self) -> Starlette:
        async def workflow(request: Request) -> Response:
            return JSONResponse(self.workflows[request.path_params["path"]])

        return Starlette(
            routes=[
                Route("/userdata", lambda _: JSONResponse(sorted(self.workflows))),
                Route("/userdata/workflows/{path:path}", workflow),
                Route("/object_info", lambda _: JSONResponse(self.info)),
                Route("/upload/image", self.upload, methods=["POST"]),
                Route("/static/ref.png", lambda _: Response(make_png(), media_type="image/png")),
                Route("/prompt", self.queue, methods=["POST"]),
                WebSocketRoute("/ws", self.websocket),
            ]
        )
