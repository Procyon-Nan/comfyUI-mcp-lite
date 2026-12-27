"""从环境变量读取服务启动配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


class ConfigError(ValueError):
    """启动配置错误。"""


def _positive_int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    if not value.isdecimal() or int(value) < 1:
        raise ConfigError(f"{name} 必须为正整数")
    return int(value)


@dataclass
class Config:
    auth_token: str = field(repr=False)
    comfyui_url: str = "http://127.0.0.1:8188"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 9101
    execution_timeout: int = 600

    @classmethod
    def from_env(cls) -> Config:
        token = os.environ.get("MCP_AUTH_TOKEN", "").strip()
        if not token:
            raise ConfigError("请设置 MCP_AUTH_TOKEN")
        port = _positive_int("MCP_PORT", cls.mcp_port)
        if port > 65535:
            raise ConfigError("MCP_PORT 应在 1 到 65535 之间")
        return cls(
            auth_token=token,
            comfyui_url=os.environ.get("COMFYUI_URL", "").strip() or cls.comfyui_url,
            mcp_host=os.environ.get("MCP_HOST", "").strip() or cls.mcp_host,
            mcp_port=port,
            execution_timeout=_positive_int("MCP_EXECUTION_TIMEOUT", cls.execution_timeout),
        )
