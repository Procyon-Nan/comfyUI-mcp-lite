# comfy-mcp-lite

让模型通过 HTTP MCP 选择已有的 ComfyUI 工作流，填写作者开放的参数，直接收到最终图片。服务只提供 `list_workflows` 和 `run_workflow` 两个工具。

## 在 ComfyUI 中开放工作流

1. 在画布顶层添加原生 **Note**，标题填 `[MCP] 水彩插画`。正文写明工作流用途、参数含义和推荐值。只写 `[MCP]` 时，使用工作流相对路径去掉 `.json` 作为名称。
2. 在允许模型填写的节点标题开头添加参数标记。其他设置由工作流管理。
3. 将最后一阶段的图片接到唯一启用的 **保存图片（网络接口）**（`SaveImageWebsocket`），移除或禁用其他会写入图片的节点。
4. 在 ComfyUI 中保存工作流。下次调用即可读取新配置，无需重启服务。

每个工作流使用一个声明 Note，公开名称在整个目录中唯一。没有声明的工作流不会出现在列表里，也不能按文件名执行。

### 参数标记

| 节点标题 | 允许模型填写的参数 |
| --- | --- |
| `[MCP:prompt=text] 正向提示词` | `prompt` 写入 `text` |
| `[MCP:negative_prompt=text] 负向提示词` | `negative_prompt` 写入 `text` |
| `[MCP:width,height] 基础尺寸` | `width`、`height` 分别写入同名字段 |
| `[MCP:steps,cfg] 采样设置` | `steps`、`cfg` |
| `[MCP:lora=lora_name] LoRA 加载器` | `lora` 从原生 `LoraLoader` 的模型列表中选择 |
| `[MCP:lora=text] LoRA 标签` | `lora` 填写 `AnimaLoRARemapTagLoader` 的标签文本，如 `<lora:example:0.8>` |
| `[MCP:width,height,count=batch_size] 尺寸与数量` | `width`、`height`、`count` |
| `[MCP:reference=image] 参考图` | `reference` 写入图片上传字段 `image` |

参数名由作者指定，在同一工作流内唯一。标记直接填写值的节点。若提示词由上游文本节点经过扩写、开关再进入 CLIP，就标记上游文本节点，保留中间连线。子图中的节点也可以标记。

服务从 ComfyUI 节点定义读取参数类型。列表中的 `string`、`integer`、`number`、`boolean`、`image` 分别表示文本、整数、数值、布尔值和参考图。数组表示可选值，调用时传入其中一项。使用标签文本时，在 Note 正文中写明格式和可用名称。需要固定 LoRA 时，保留节点原标题即可。

## 快速开始

需要 Python 3.10 或更高版本和运行中的 ComfyUI。在 Linux Shell 中执行以下命令。

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
read -rsp 'MCP_AUTH_TOKEN: ' MCP_AUTH_TOKEN
export MCP_AUTH_TOKEN
printf '\n'
.venv/bin/comfy-mcp-lite
```

### 环境变量

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `COMFYUI_URL` | `http://127.0.0.1:8188` | ComfyUI 服务地址 |
| `MCP_HOST` | `0.0.0.0` | HTTP 监听地址 |
| `MCP_PORT` | `9101` | HTTP 端口 |
| `MCP_AUTH_TOKEN` | 必填 | 共享 Bearer 令牌 |
| `MCP_EXECUTION_TIMEOUT` | `600` | 从连接 WS 到收图完成的超时秒数，含排队时间 |

## 客户端接入

使用 Streamable HTTP 连接 `http://<服务地址>:9101/mcp`，发送请求头 `Authorization: Bearer <MCP_AUTH_TOKEN>`。客户端和反向代理的超时应长于服务端执行超时，并为工作流读取、参考图上传及图片传输留出时间。

### 按客户端过滤工作流

可选请求头 `X-Comfy-Workflows` 只筛选列表。每项使用公开名称并分别进行 URL 编码，以英文逗号分隔。缺省或空白时列出全部公开工作流。持有共享令牌的客户端仍可按名称运行任一公开工作流。

## 工具

### list_workflows

无参。以下示例中，作者只标记了正向提示词和尺寸。

```json
{
  "水彩插画": {
    "description": "适合风景插画。填写基础尺寸，工作流会将图片放大两倍。",
    "parameters": {
      "prompt": "string",
      "width": "integer",
      "height": "integer"
    }
  }
}
```

### run_workflow

```json
{
  "workflow": "水彩插画",
  "parameters": {
    "prompt": "清晨的海边小镇，淡蓝色的雾",
    "width": 960,
    "height": 640
  }
}
```

只需指定 `workflow`。`parameters` 中省略的字段沿用工作流设置，包括随机种子模式。

参考图接受 Base64 图片 data URL 或 HTTP(S) URL，服务会上传到 ComfyUI 的 `input/`。内联参考图计入 MCP 的 4 MiB 请求体上限。较大的参考图可提供 HTTP(S) 地址，单张下载上限为 64 MiB。

一次调用等待执行完成，按生成顺序内联返回全部最终 PNG，每张对应一个 MCP `ImageContent`。MCP 服务不落盘、不缓存成图。执行失败、超时或 WS 中断会返回工具错误。关闭连接后已入队的任务仍可继续执行，图片无法补取。

## 开发与部署

参阅 [开发与部署](doc/development.md)、[架构与执行流程](doc/architecture.md) 和 [systemd 模板](deploy/comfy-mcp-lite.service)。
