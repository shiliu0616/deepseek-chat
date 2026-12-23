# 提交与演示指南

本文档对应考试评分项，说明需要提交哪些材料、如何截图、如何录制演示视频。

---

## 0. 演示账号

本地已创建（Docker 新数据库可执行 `docker compose exec backend python -m scripts.seed_demo` 创建）：

| 项目 | 值 |
|---|---|
| 邮箱 | `demo@example.com` |
| 密码 | `Demo1234` |
| 昵称 | 演示用户 |

录「登录注册」片段时，建议现场注册一个新账号（例如 `demo2@example.com` / `Demo1234`），
其余片段统一使用 `demo@example.com` 登录，避免每次从注册开始录。

---

## 1. 当前服务

- 前端：<http://127.0.0.1:5173>
- 后端接口文档：<http://127.0.0.1:8000/docs>
- 本地测试账号：见上表
- 本地 `backend/.env` 已配置真实 DeepSeek API Key、`LLM_PROVIDER=deepseek`、`SEARCH_PROVIDER=bing`

> 注意：`backend/.env`、根目录 `.env` 均被 `.gitignore` 忽略，不会提交到 Git。
> 录屏和截图前关闭通知，不要展示 `.env`、终端里的 Key 或 DeepSeek 平台密钥页面。

---

## 2. 还需要你手工完成的前置事项

### 2.1 GitHub 初始化 main 与分支保护

远程仓库目前是空的。由于要求 `main` 不允许直接推送，需要先在 GitHub 网页操作：

1. 打开 <https://github.com/shiliu0616/deepseek-chat>
2. 点击 **Add a README**，在网页上创建初始 `main` 分支；
3. **Settings → Branches → Add branch protection rule**：
   - Branch name pattern：`main`
   - 勾选 **Require a pull request before merging**
   - 勾选 **Require approvals**（1 人即可）
   - 勾选 **Restrict deletions**
   - 勾选 **Block force pushes**
   - 保存
4. 完成后告诉 Agent，Agent 会把本地 `dev` 与 feature 分支整理并推送到远程；
5. 打开 Agent 提供的 PR 链接（或 <https://github.com/shiliu0616/deepseek-chat/compare/main...dev>），创建 `dev → main` PR；
6. 等待检查后点击 **Merge pull request** 合并。

### 2.2 安装 Docker Desktop（Windows）

当前机器尚未安装 Docker，需要：

1. 以管理员身份打开 PowerShell，执行 `wsl --install`，按提示重启电脑；
2. 安装 Docker Desktop for Windows（官网下载），启动后确认 Engine running；
3. 在项目根目录执行：

```bash
cp .env.example .env
# 编辑根目录 .env，填入 LLM_API_KEY；本地 http 访问保持 COOKIE_SECURE=false
docker compose up -d --build
docker compose ps
```

4. 浏览器访问 <http://localhost:8080>；
5. 如需演示账号，执行：

```bash
docker compose exec backend python -m scripts.seed_demo
```

---

## 3. 需要提交的截图

| 文件名建议 | 内容 | 获取方法 |
|---|---|---|
| `01-git-graph.png` | GitFlow 分支与合并记录 | VS Code 安装 **Git Graph** 插件，执行 `Git: View Git Graph`，最大化窗口截图；确保能看到 `main`、`dev`、所有 `feature/*` 及合并到 `dev` 的连线，以及最后的 `dev → main` 合并。也可以截 `git log --graph --oneline --all --decorate` 终端输出 |
| `02-pr-before-merge.png` | PR 页面（合并前） | GitHub 上 `dev → main` 的 PR 页面，包含标题、分支方向、Commits/Files changed 和绿色 Merge 按钮 |
| `03-pr-after-merge.png` | PR 已合并 | 合并后同一 PR 页面，显示紫红色 `Merged` 与 Merge commit |
| `04-main-protection.png` | main 分支保护规则 | GitHub 仓库 **Settings → Branches**，截 `main` 规则，能看到 Require PR、Require approvals、Restrict deletions、Block force pushes |
| `05-docker-ps.png` | 三个容器运行状态 | 终端执行 `docker compose ps`，截到 `deepseek-mysql`、`deepseek-backend`、`deepseek-frontend` 均为 Up / healthy |
| `06-docker-app.png` | Docker 部署后的页面 | 浏览器打开 <http://localhost:8080> 登录后进入聊天页的截图 |

> 顺序很重要：**先在 GitHub 创建 PR 并合并，再截 Git Graph 和 PR 截图**，这样图中包含最终状态。

---

## 4. 演示视频录制脚本

推荐工具：Windows `Win + G` 录屏，或 OBS。分辨率 1920×1080，浏览器 100% 缩放。
录制 **6 个按评分项命名的短片段**，再录一条完整流程备用。

### 视频 1：登录注册（10分）—— `01-登录注册.mp4`

1. 打开登录页，点击「立即注册」；
2. 昵称填 `演示二号`，邮箱填 `demo2@example.com`，密码填 `Demo1234`；
3. 点击「注册并登录」，自动进入聊天页；
4. 点击左下角退出按钮，回到登录页；
5. 输入刚才的邮箱密码重新登录，进入聊天页。

### 视频 2：会话管理（5分）—— `02-会话管理.mp4`

使用 `demo@example.com` 登录：

1. 点击「新建会话」，发送「你好」，等待回答完成；
2. 再次点击「新建会话」，发送「介绍一下 FastAPI」，等待回答完成；
3. 在左侧会话列表切换两个会话；
4. 鼠标悬停第一个会话，点击铅笔图标重命名，输入「我的第一个会话」按回车；
5. 点击垃圾桶图标，出现删除确认弹窗，点击「确认删除」。

### 视频 3：Markdown 流式渲染（5分）—— `03-Markdown流式渲染.mp4`

新建会话，发送以下提示词：

```text
请用 Markdown 输出一个包含标题、列表、表格和 Python 代码块的示例，介绍 Python 装饰器。回答控制在 400 字以内。
```

录制时展示：文字逐字流式出现；标题、列表、表格、代码块高亮；点击代码块右上角「复制」按钮变为「已复制」。

### 视频 4：深度思考（10分）—— `04-深度思考.mp4`

新建会话，先点击输入框下方的「深度思考」开关使其高亮，发送：

```text
一个笼子里有鸡和兔共10只，脚共28只，鸡兔各几只？请推理。
```

录制时展示：

- 出现「正在深度思考…」与思考过程面板，内容逐字输出；
- 正文开始输出后可以折叠/展开思考过程；
- 回答完成后，消息顶部有「深度思考」标签。

### 视频 5：联网搜索（10分）—— `05-联网搜索.mp4`

新建会话，点击「联网搜索」开关使其高亮，发送：

```text
北京今天天气怎么样？
```

录制时展示：

- 先出现「正在联网搜索…」；
- 回答下方出现「参考来源（5）」，包含编号、标题、域名；
- 点击某条来源可以打开对应网页；
- 回答正文结合来源并标注编号（如 `[1]`）。

> 也可以问「DeepSeek V4 有什么特点？」，同样能得到相关来源。

### 视频 6：模型切换（5分）—— `06-模型切换.mp4`

新建会话：

1. 模型下拉选择 `DeepSeek Flash`，发送「用一句话解释什么是 API」；
2. 回答完成后，将下拉框切换为 `DeepSeek V4 Pro`，发送同样的问题；
3. 展示两条助手消息顶部的模型标签分别为 Flash / V4 Pro。

### 视频 7：完整流程（无报错 5分）—— `00-完整演示.mp4`

按「注册 → 会话 → 流式回答 → 深度思考 → 联网搜索 → 模型切换 → 重命名/删除 → Docker 页面」连续录一遍，时长约 3–5 分钟。结尾可以打开浏览器 F12 Console，展示没有红色报错。

---

## 5. 提交材料目录建议

```text
提交材料/
├── 01-文档/
│   ├── SPEC.md
│   └── PLAN.md
├── 02-GitFlow/
│   ├── 01-git-graph.png
│   ├── 02-pr-before-merge.png
│   ├── 03-pr-after-merge.png
│   └── 04-main-protection.png
├── 03-Docker/
│   ├── 05-docker-ps.png
│   └── 06-docker-app.png
├── 04-演示视频/
│   ├── 01-登录注册.mp4
│   ├── 02-会话管理.mp4
│   ├── 03-Markdown流式渲染.mp4
│   ├── 04-深度思考.mp4
│   ├── 05-联网搜索.mp4
│   ├── 06-模型切换.mp4
│   └── 00-完整演示.mp4
└── 提交说明.md
```

源码以 GitHub 仓库为准：<https://github.com/shiliu0616/deepseek-chat>
若需额外压缩源码，排除 `node_modules`、`.venv`、`dist`、`__pycache__`、`.env`、`*.png`（临时截图）。
