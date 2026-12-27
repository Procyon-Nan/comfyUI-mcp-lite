# 项目协作规范与文档索引

## 代码结构

```text
comfyUI-mcp-lite/
├── AGENTS.md                          # 文件布局、全项目规则与文档入口
├── README.md                          # 项目介绍、配置、工具协议、接入与部署
├── CHANGELOG.md                       # 项目版本与历史变更
├── LICENSE                            # MIT 许可证
├── pyproject.toml                     # Python 依赖、版本、命令入口与 pytest 配置
├── .gitignore                         # 构建产物、虚拟环境与缓存忽略规则
├── doc/
│   ├── architecture.md                # 模块边界、工具流程与图片生命周期
│   └── development.md                 # 环境准备、验证、部署与临时文件
├── deploy/
│   └── comfy-mcp-lite.service          # systemd 部署模板与环境文件说明
├── src/
│   └── comfy_mcp_lite/
│       ├── __init__.py                # 包说明与服务版本
│       ├── __main__.py                # python -m comfy_mcp_lite 入口
│       ├── server.py                  # ASGI 应用装配、MCP 注册与 Uvicorn 启动
│       ├── config.py                  # 环境变量读取、令牌与端口校验
│       ├── auth.py                    # HTTP Bearer 鉴权中间件
│       ├── tools.py                   # 列出工作流与同步生图两个 MCP 工具
│       ├── comfy.py                   # ComfyUI REST 客户端与节点定义缓存
│       ├── converter.py               # UI → API 转换、子图控件和种子处理
│       ├── workflow.py                # Note 声明、参数标记、名称筛选和输入绑定
│       ├── images.py                  # 参考图 data URL 解析、HTTP 下载与上传
│       └── progress.py                # WS 建连、任务提交和最终 PNG 收集
├── tests/
│   ├── conftest.py                    # 真实工作流与节点信息夹具加载
│   ├── fake_comfy.py                  # 用于离线测试的 ComfyUI HTTP/WS 服务
│   ├── test_auth.py                   # Bearer 鉴权与非 HTTP scope 透传
│   ├── test_config.py                 # 配置默认值、覆盖与非法输入
│   ├── test_workflow.py               # 参数声明与工作流转换
│   ├── test_service.py                # 工具协议、列表过滤、参考图和并发隔离
│   ├── test_ws_images.py              # 帧解析、连接失败、超时与中断
│   └── fixtures/
│       ├── simple.ui.json             # 从实际 ComfyUI 导出的 UI 工作流
│       └── object_info.json           # 对应节点 schema 快照
└── .venv/                             # 本地 Python 虚拟环境（Git 忽略）
```

## 全项目规则

### 代码与设计

- 拒绝防御性编程和防御性设计。围绕已确认的需求、类型和接口契约实现，不为假设中的异常叠加判空、兜底、重试、兼容分支或抽象层。
- 在实际输入边界处理明确的校验和失败场景；内部代码遵循已建立的契约，不重复检查同一条件。契约被破坏时暴露具体错误，修复问题来源，不用默认值、空结果或静默捕获掩盖问题。
- 禁止大块、多重嵌套的三元表达式，尤其是 JSX 中连续嵌套的条件渲染。多分支使用清晰的 `if`、提前返回、具名函数或职责明确的组件；简单二选一可以使用单层三元表达式。
- 优先保证代码可读性。变量、分支和组件应直接表达业务含义，不为压缩行数将多个判断和操作挤在一起。

### 说明与表达

- 本节适用于用户沟通、项目文档、代码注释和界面文案。
- 直接陈述实现、行为、结果和依据。禁止使用“这不是……”“这不代表……”等防御性、甩锅式说明，不添加与当前问题无关的免责声明。
- 需要说明能力范围时，用具体事实表达，例如“任务在当前页面内计时，关闭页面后暂停”，避免用免责式否定句代替行为说明。
- 不使用“可能”“大概”“也许”“未必”等模糊措辞替代核实。技术结论应以源码、文档、运行记录或实际验证为依据。
- 尚未核实的内容明确写“尚未核实”，说明待核实的具体事项并继续核实；需要用户决定的需求直接提出问题。不得把推测写成确定结论。

## 专项文档索引

| 工作内容 | 对应文档或实现入口 |
| --- | --- |
| 了解模块边界、执行流程、字段规则与图片生命周期 | [项目架构](doc/architecture.md) |
| 准备环境、选择验证方式、核对部署与存放临时文件 | [开发与部署](doc/development.md) |
| 了解项目用途、安装与启动方式 | [README：快速开始](README.md#快速开始) |
| 配置 ComfyUI 地址、HTTP 监听、执行超时和 Bearer 令牌 | [README：环境变量](README.md#环境变量)、[配置实现](src/comfy_mcp_lite/config.py) |
| 查看两个工具的输入与图片返回约定 | [README：工具](README.md#工具)、[工具实现](src/comfy_mcp_lite/tools.py) |
| 接入 MCP 客户端、按请求头筛选工作流 | [客户端接入](README.md#客户端接入)、[工作流过滤](README.md#按客户端过滤工作流) |
| 理解工作流声明、参数标记和 UI 转换 | [标记示例](README.md#参数标记)、[转换实现](src/comfy_mcp_lite/converter.py)、[工作流实现](src/comfy_mcp_lite/workflow.py) |
| 修改执行等待和 WS 取图 | [等待与帧收集](src/comfy_mcp_lite/progress.py)、[相关测试](tests/test_ws_images.py) |
| 核对工具协议与并发图片隔离 | [服务级测试](tests/test_service.py)、[假 ComfyUI](tests/fake_comfy.py) |
| 运行开发验证与部署 systemd 服务 | [开发与部署](doc/development.md)、[项目配置](pyproject.toml)、[服务单元模板](deploy/comfy-mcp-lite.service) |
| 查阅版本和历史行为变更 | [CHANGELOG](CHANGELOG.md) |

全项目适用的项目规则直接维护在本文件；仅适用于特定领域的说明与规范放入 `doc/`，按当前任务阅读对应文档。已有全局规范不在此重复。
所有临时方案文件、脚本等不应该提交到远端仓库的内容放入`tmp/`。
