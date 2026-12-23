# DeepSeek Chat

基于 **React + FastAPI + MySQL** 的 DeepSeek 风格聊天应用，支持：

- 用户注册 / 登录 / 登录保持 / 退出
- 会话列表、新建会话、重命名、删除
- SSE 流式对话输出
- Markdown 流式渲染（GFM、表格、代码高亮、代码复制）
- DeepSeek Flash / DeepSeek V4 Pro 模型切换
- 深度思考（展示思考过程）
- 联网搜索（展示搜索状态与来源）
- Docker Compose 一键部署（前端 / 后端 / MySQL）

设计文档见 [SPEC.md](./SPEC.md)，开发计划见 [PLAN.md](./PLAN.md)，提交与演示说明见 [SUBMISSION_GUIDE.md](./SUBMISSION_GUIDE.md)。

## 目录结构

```text
.
├── frontend/       # React + TypeScript + Vite
├── backend/        # FastAPI + SQLAlchemy + Alembic
├── deploy/         # Nginx 配置等部署文件
├── docker-compose.yml
├── SPEC.md
└── PLAN.md
```

## 本地开发

### 1. 数据库

准备一个 MySQL 数据库（本地开发可使用 MySQL 5.7+ / 8.0）：

```sql
CREATE DATABASE deepseek_chat CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  /  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 修改 DATABASE_URL、LLM_API_KEY 等
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

接口文档：<http://localhost:8000/docs>

> 没有 DeepSeek API Key 时，可在 `.env` 中设置 `LLM_PROVIDER=fake`，后端会使用内置的模拟流式模型，方便本地联调 UI。

### 3. 前端

```bash
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>，Vite 已代理 `/api` 到 `http://localhost:8000`。

## Docker Compose 部署

1. 复制环境变量文件：

```bash
cp .env.example .env
```

2. 在根目录 `.env` 中填入 `LLM_API_KEY` 等配置。

   - 没有 DeepSeek Key 时可以临时设置 `LLM_PROVIDER=fake` 进行演示；
   - 联网搜索默认 `SEARCH_PROVIDER=bing`（免 Key，RSS）；也可改为 `tavily` 并填写 `SEARCH_API_KEY`；
   - 通过 `http://localhost:8080` 访问时保持 `COOKIE_SECURE=false`；配置 HTTPS 后改为 `true`。

3. 构建并启动：

```bash
docker compose up -d --build
```

4. 访问 <http://localhost:8080>。

查看日志：

```bash
docker compose logs -f backend
```

## 环境变量

见根目录 `.env.example` 与 `backend/.env.example`。

## 测试

```bash
cd backend
pytest -q
```

## GitFlow

- `main`：生产分支，受保护，仅通过 PR 合并
- `dev`：集成分支
- `feature/*`：功能分支，从 `dev` 创建并合并回 `dev`
