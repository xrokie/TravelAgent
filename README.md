# Travel Assistant

这个项目已经整理为更适合持续开发和后续前端对接的结构：

```text
.
├── src/travel_assistant/    # 核心业务包
├── rag-system/              # RAG 检索服务
├── eval/                    # 评估脚本
├── SFT/                     # 训练、旧兼容入口、本地模型与数据构造脚本
├── frontend/                # 工业化 Web 前端（React + TS + Vite）
└── run_api.py               # 启动主业务 API
```

## 快速启动

```bash
python -m pip install -r requirements.txt
python run_api.py
```

默认会启动主业务 API：`http://127.0.0.1:8008`。

如果已构建前端静态资源（见下文），访问 `http://127.0.0.1:8008` 即可看到 Web 界面。

主业务默认使用本地 LoRA 合并后的 Qwen3-0.6B 模型：

`/root/autodl-tmp/Agent+SFT/SFT/qwen3-0_6b_lora_v2_merged`

## 前端（工业化 Web 界面）

前端位于 `frontend/` 目录，使用 **React + TypeScript + Vite** 实现，包含：

- 登录 / 注册页（当前为 Mock 鉴权，**任意邮箱/密码**均可登录，仅用于前端联调；后续可接入真实用户系统）
- 多会话聊天界面（左侧会话列表 + 中间对话流 + 右侧模型选择与会话信息）
- 模型选择（当前默认本地微调模型 `qwen3-0_6b_lora_v2_merged`）

### 前端开发与构建

> 注意：需要本机安装 Node.js（推荐 18+）与 npm 或 pnpm。

进入前端目录安装依赖并构建：

```bash
cd frontend
npm install          # 或 pnpm install
npm run build        # 生成 dist/ 静态资源
```

构建完成后，`run_api.py` 会自动检测 `frontend/dist` 目录并通过 FastAPI 统一对外提供前端静态文件。

### 本地开发（可选）

如需前后端分离调试，也可以单独启动前端开发服务器：

```bash
cd frontend
npm install
npm run dev          # 默认 http://127.0.0.1:5173
```

此时前端通过 `VITE_API_BASE_URL` 环境变量调用后端 API（默认指向 `http://127.0.0.1:8008`），可按需在 `frontend/.env` 中覆盖。

如需启动 RAG 服务：

```bash
python rag-system/rag_api.py
```

默认 RAG 服务地址：`http://127.0.0.1:8010`。

## 新旧结构说明

- 新代码统一收敛到 `src/travel_assistant/`，便于后续增加前端 API、鉴权、会话管理和部署脚本。
- 旧项目入口、训练脚本和数据构造脚本已经迁移到 `SFT/`。
- 如果需要运行旧版入口，请使用 `SFT/travel_assistant_funcall.py` 或 `SFT/travel_assistant_funcall_fixed.py`。
- 当前主工程不再依赖外部 LLM API 作为核心推理链，默认走本地 `transformers` 加载的 LoRA 合并模型。

## 推荐环境变量

建议把模型和外部服务配置放到环境变量，而不是继续写死在脚本里：

- `DASHSCOPE_API_KEY`
- `QWEATHER_API_KEY`
- `TRAVEL_ASSISTANT_LOCAL_MODEL_PATH`
- `RAG_API_URL`
- `AMAP_KEY`
