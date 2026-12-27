"""Bearer 鉴权与 ASGI 生命周期透传。"""

from unittest.mock import AsyncMock

import httpx
import pytest
from starlette.responses import Response

from comfy_mcp_lite.auth import BearerAuthMiddleware


@pytest.mark.parametrize("auth", [None, "Bearer wrong", "Basic dG9r", "Bearer tok"])
async def test_bearer_auth(auth):
    app = BearerAuthMiddleware(Response(status_code=204), "tok")
    headers = {"Authorization": auth} if auth else {}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        response = await client.post("http://localhost/mcp", headers=headers)
    if auth == "Bearer tok":
        assert response.status_code == 204
    else:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert "error" in response.json()


async def test_lifespan_passthrough():
    app, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
    scope = {"type": "lifespan"}
    await BearerAuthMiddleware(app, "tok")(scope, receive, send)
    app.assert_awaited_once_with(scope, receive, send)
