"""读取参考图，上传到 ComfyUI 并返回工作流所需的文件名。"""

from __future__ import annotations

import base64
import mimetypes
import uuid

import httpx

from .comfy import ComfyClient, ComfyError

_MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024


async def _download(url: str) -> tuple[str, bytes]:
    try:
        async with (
            httpx.AsyncClient(timeout=60, follow_redirects=True) as http,
            http.stream("GET", url) as response,
        ):
            response.raise_for_status()
            mime = response.headers.get("content-type", "").partition(";")[0].strip().lower()
            if not mime or mime == "application/octet-stream":
                mime = mimetypes.guess_type(response.url.path)[0] or ""
            if not mime.startswith("image/"):
                raise ComfyError("参考图地址未返回图片")
            data = bytearray()
            async for chunk in response.aiter_bytes():
                if len(data) + len(chunk) > _MAX_DOWNLOAD_BYTES:
                    raise ComfyError("参考图不能超过 64 MiB")
                data.extend(chunk)
            return mime, bytes(data)
    except httpx.HTTPError as exc:
        raise ComfyError(f"参考图下载失败：{exc}") from exc


async def resolve_image_source(client: ComfyClient, source: str) -> str:
    if not isinstance(source, str):
        raise ComfyError("参考图需要 data URL 或 HTTP(S) URL")
    if source.startswith("data:image/"):
        header, _, payload = source.partition(",")
        if not header.endswith(";base64"):
            raise ComfyError("参考图 data URL 需要 base64 编码")
        mime = header[5:].split(";", 1)[0]
        try:
            data = base64.b64decode(payload, validate=True)
        except ValueError as exc:
            raise ComfyError("参考图 base64 解码失败") from exc
    elif source.startswith(("http://", "https://")):
        mime, data = await _download(source)
    else:
        raise ComfyError("参考图需要 data URL 或 HTTP(S) URL")

    if not data:
        raise ComfyError("参考图不能为空")
    extension = mimetypes.guess_extension(mime) or ".png"
    return await client.upload_image(f"mcp_{uuid.uuid4().hex}{extension}", data, mime)
