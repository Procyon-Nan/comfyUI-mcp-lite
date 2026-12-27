# 开发与部署

## 环境准备

使用 Linux Shell 和 Python 3.10 及以上版本。在项目根目录执行：

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

依赖、版本和 pytest 配置见 [pyproject.toml](../pyproject.toml)。工作流转换和控件顺序解析使用 comfy-cli 1.22.0。

## 本地运行

通过隐藏输入设置令牌后启动：

```bash
read -rsp 'MCP_AUTH_TOKEN: ' MCP_AUTH_TOKEN
export MCP_AUTH_TOKEN
printf '\n'
.venv/bin/comfy-mcp-lite
```

也可运行 `.venv/bin/python -m comfy_mcp_lite`。默认连接 `http://127.0.0.1:8188`，监听 `0.0.0.0:9101/mcp`；环境变量完整说明见 [README](../README.md#环境变量)。未配置令牌时拒绝启动。

## 验证

按修改范围选择已有测试：

```bash
# 工作流转换与字段发现
.venv/bin/pytest -q tests/test_workflow.py

# 工具协议、WS 图片与并发隔离
.venv/bin/pytest -q tests/test_ws_images.py tests/test_service.py

# 完整离线测试
.venv/bin/pytest

# 差异格式检查
git diff --check
```

离线测试基于真实 UI 导出，在内存中加入声明并连接测试用 HTTP/WS 服务。真实生图验收还需连接实际 ComfyUI，核对成图内容、尺寸和输出目录。

上线前按 [接入说明](../README.md#在-comfyui-中开放工作流) 在 ComfyUI 中完成标记，确认最终输出接到 SaveImageWebsocket。客户端和代理需为同步生图留足等待时间。

## 部署

[systemd 单元](../deploy/comfy-mcp-lite.service) 是系统级部署模板，默认工作目录为 `/opt/comfy-mcp-lite`，用户和组为 `baigong`，环境文件为 `/etc/comfy-mcp-lite.env`。实际部署前核对路径、解释器、运行用户及服务管理方式。

使用该模板的系统级部署命令：

```bash
sudo cp deploy/comfy-mcp-lite.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now comfy-mcp-lite
```

环境文件中设置 `MCP_AUTH_TOKEN` 及所需配置，限制文件访问权限。账号、密码和令牌不得进入仓库。

### 远端部署

以下为 2026-12-27 核对的 `192.168.111.98` 部署配置。

- 项目目录为 `/home/baigong/workspaces/comfy-mcp-lite`，部署副本没有 Git 元数据。
- 使用 `/home/baigong/workspaces/ComfyUI/.venv/bin/comfy-mcp-lite` 启动，共用 ComfyUI 的虚拟环境。
- `comfy-mcp-lite.service` 和 `comfyui.service` 由用户级 systemd 管理。
- 远端 MCP 版本为 0.3.1，监听 9101。ComfyUI 版本为 0.42.0，监听 8188。

使用 `systemctl --user status comfy-mcp-lite` 查看状态。更新前核实路径和运行队列，单独同步部署副本并重启对应的用户服务。

### 现有工作流接入

检查时三份工作流均需添加顶层原生 Note，标题写 `[MCP]` 即可沿用文件名。以下节点编号对应本次检查的画布，仅供作者定位。

| 工作流 | 节点 | 操作 |
| --- | --- | --- |
| `Moss 生图` | 顶层 3 | 标题前加 `[MCP:prompt=text]`，保留提示词扩写和排版开关 |
| 同上 | 子图 39 内的 77 | 标题前加 `[MCP:negative_prompt=text]`，保留到 78 的连线 |
| 同上 | 顶层 5 | 标题前加 `[MCP:width,height]`，控制放大前的基础尺寸 |
| 同上 | 顶层 162 | 已接入 `SaveImageWebsocket`，原 13 号保存节点已旁路 |
| 两份 Anime 工作流 | 顶层 78、79 | 标题前分别加 `[MCP:prompt=text]`、`[MCP:negative_prompt=text]` |
| 同上 | 顶层 80 | 标题前加 `[MCP:width,height]` |
| 同上 | 顶层 92 | 按需在标题前加 `[MCP:lora=text]` |
| 同上 | 顶层 89 | 已接入 `SaveImageWebsocket`，保留现有连线 |

MOSS 的 11 号节点使用行编辑器管理整组 LoRA，`loras` 保存序列化的编辑器数据。建议在画布中设置这组 LoRA，模型只填写提示词和尺寸。

## 临时文件

临时方案、检查脚本和输出文件放入已忽略的 `tmp/` 目录。
