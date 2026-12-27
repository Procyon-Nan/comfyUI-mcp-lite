# 项目架构

## 服务边界

ComfyUI 负责模型、采样、队列和后处理。工作流作者在原生 Note 中声明名称和用途，通过节点标题开放参数。MCP 服务读取声明，提交本次调用的工作流并内联返回最终图片。

| 模块 | 职责 |
| --- | --- |
| `server.py`、`config.py`、`auth.py` | HTTP 应用、环境变量、Bearer 鉴权与连接池生命周期 |
| `tools.py` | 注册两个 MCP 工具并构造返回内容 |
| `comfy.py` | ComfyUI REST 请求、节点定义缓存和提交错误解析 |
| `converter.py` | UI 子图控件修正、种子随机化和 comfy-cli 转换 |
| `workflow.py` | 读取声明、筛选名称、解析节点标题、绑定及填写参数 |
| `images.py` | 解析、下载及上传参考图 |
| `progress.py` | WS 会话、任务执行事件和最终 PNG 收集 |

## 从声明到执行

1. 两个工具都通过 `/userdata` 并发读取 `workflows/` 中的 UI 工作流。Note 属于界面节点，必须在转换前提取。目录按公开名称查找，执行时重新读取，删除声明后立即停止开放。
2. `list_workflows` 根据 `X-Comfy-Workflows` 筛选公开名称后再转换。`run_workflow` 只转换选中的工作流。两者共用 `/object_info`，缓存时间为 300 秒。
3. comfy-cli 1.22.0 会将子图 Reroute 的虚拟控件计入实例值位置。转换前移除该标记，保留连线。执行时按实际控件顺序识别整数的 `randomize` 模式，调用方显式提供的种子最后写入。
4. 从展开后节点的 `_meta.title` 解析参数声明。绑定直接指向本次 API prompt 的输入字段，拒绝覆盖已有连线。参考图上传后填入 ComfyUI 返回的文件名。
5. 每次执行使用独立 `client_id`。收到 `/ws` 的初始状态后才提交 `/prompt`，通过 `partial_execution_targets` 指定唯一的 `SaveImageWebsocket` 输出。
6. 按 `prompt_id` 关联执行事件。二进制帧自身没有节点 ID，按 `executing` 和 `progress` 事件识别当前节点，只收取目标节点的 PNG 帧。单帧上限为 32 MiB。
7. 收到 `execution_success` 后按帧序返回 MCP 图片块。HTTP POST 使用 JSON 响应承载内联图片。超时、断连或执行错误结束本次调用并关闭 WS，部分帧随调用释放。

## 图片生命周期

MCP 不保存成图、不在调用结束后继续监听。参考图仍会上传至 ComfyUI 的输入目录。工作流作者负责检查自定义节点的写盘行为，调用端负责管理接收后的图片。
