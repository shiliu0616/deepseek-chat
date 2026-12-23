 # PLAN.md — DeepSeek Chat 开发计划

  | 项目 | 内容 |
  |---|---|
  | 对应规格 | `SPEC.md` v1.0 |
  | 分支模型 | GitFlow |
  | 预估规模 | 约 16–18 人日（单人约 11 个工作日；前后端两人可压缩到 7–8
  个工作日） |
  | 目标版本 | v1.0.0 |

  ---

  ## 1. 计划原则

  1. **纵向切片交付**：每个里程碑都产出可运行、可演示的端到端功能，而不是长
  时间只交付后端或只交付前端。
  2. **先打通风险最高的链路**：模型 ID / 深度思考参数、SSE
  穿透代理、断线保存部分内容是最大不确定性，优先做技术验证。
  3. **契约先行**：`SPEC.md` 中的接口与 SSE
  事件表是前后端共同契约；实现中如需变更，先改 `SPEC.md` 再改代码。
  4. **Fake 驱动测试**：所有自动化测试使用 Fake LLM / Fake
  Search，不依赖真实 API Key 与配额；真实上游只做手工冒烟。
  5. **小步合并**：功能分支短生命周期，按任务拆 PR，单个 PR 尽量 ≤ 400
  行有效改动。

  ---

  ## 2. GitFlow 分支策略

  ### 2.1 长期分支

  | 分支 | 来源 | 用途 | 保护规则 |
  |---|---|---|---|
  | `main` | — | 生产代码，每次合并打版本标签 | 禁止直接推送；仅允许
  `release/*`、`hotfix/*` 经 PR 合并；要求 CI 通过 + 1 人
  Review；禁止强推与删除 |
  | `develop` | `main` 初始化 |
  集成分支，所有功能在此汇合，可随时部署测试环境 | 禁止直接推送；仅允许功能
  PR 合并；要求 CI 通过；合并后自动部署测试环境（可选） |

  ### 2.2 临时分支

  | 分支 | 从哪来 | 合并回 | 命名示例 | 说明 |
  |---|---|---|---|---|
  | `feature/*` | `develop` | `develop`（Squash） |
  `feature/auth`、`feature/chat-sse-api`、`feature/markdown-stream` |
  新功能；合并后删除 |
  | `fix/*` | `develop` | `develop`（Squash） | `fix/rename-empty-title` |
  非紧急缺陷修复；合并后删除 |
  | `release/*` | `develop` | `main`（Merge commit）并回合 `develop` |
  `release/v1.0.0` | 只允许版本号、文档、缺陷修复；禁止加新功能 |
  | `hotfix/*` | `main` | `main`（Merge commit）并回合 `develop` |
  `hotfix/v1.0.1` | 线上紧急修复；合并后在 `main` 打标签 |
  | `docs/*`、`chore/*` | `develop` | `develop`（Squash） |
  `docs/api-readme` | 纯文档/工程杂务，可归入 `feature/*` |

  ### 2.3 分支流转示意

  ```text
  main      ──●──────────────────●(v0.3.0)────────●(v1.0.0)────●(v1.0.1)
              │                  │  ╲              │  ╲           │
              │                  │   ╲             │   ╲          │
  develop   ──●──●──●──●──●──●───●────●──●──●──●───●────●──●──●───●──
                    ╲    ╱             ╲       ╱          ╲    ╱
  feature/auth       ●──●               ●──────●            ●──●
  feature/chat-sse     ...        feature/web-search   hotfix/v1.0.1
  ```

  说明：实际流程中 `release/*` 从 `develop` 拉出，经测试和版本冻结后合并到
  `main` 并打标签，再回合 `develop`；上图将 release 分支简化为 `develop →
  main` 的合并箭头。

  ### 2.4 提交规范（Conventional Commits）

  格式：`<type>(<scope>): <subject>`

  | type | 用途 |
  |---|---|
  | feat | 新功能 |
  | fix | 缺陷修复 |
  | docs | 文档 |
  | refactor | 不改变行为的重构 |
  | test | 测试相关 |
  | chore | 构建、依赖、配置 |
  | perf | 性能优化 |

  示例：

  ```text
  feat(auth): add register and login endpoints
  feat(chat): stream reasoning and content deltas over SSE
  fix(chat): persist partial content when client disconnects
  test(conversations): cover cursor pagination and ownership checks
  docs(spec): document stop-generation endpoint
  chore(ci): add mysql service to backend test job
  ```

  `scope` 建议：`auth`、`conversations`、`chat`、`llm`、`search`、`markdown`
  、`ui`、`infra`、`ci`、`docs`。

  ### 2.5 日常开发流程

  ```bash
  # 1. 从最新 develop 拉功能分支
  git switch develop
  git pull --ff-only origin develop
  git switch -c feature/auth

  # 2. 小步提交
  git add backend/app/services/auth_service.py backend/tests/test_auth.py
  git commit -m "feat(auth): add password hashing and session creation"

  # 3. 推送前变基并自测
  git fetch origin
  git rebase origin/develop
  # 运行本地检查：lint / typecheck / test

  # 4. 推送并创建 PR 到 develop
  git push -u origin feature/auth
  # 在托管平台创建 PR：目标 develop，填写变更说明与测试结果，等待 CI 与
  Review

  # 5. Squash merge 后删除远程与本地分支
  git switch develop
  git pull --ff-only origin develop
  git branch -d feature/auth
  ```

  变基后如已推送过旧分支，使用 `git push --force-with-lease`（只允许在个人
  `feature/*` 分支使用）。

  ### 2.6 PR 规则

  - 标题遵循 Conventional Commits。
  - 描述包含：改动内容、关联任务编号（如 `T3.4`）、自测方式、截图（UI
  改动）、对 `SPEC.md` 的变更（如有）。
  - 必须通过全部 CI：后端 lint + 测试，前端 lint + 类型检查 + 测试 + 构建。
  - 至少 1 人 Approve；作者不能自审合入。
  - 不提交 `.env`、密钥、本地数据库文件、构建产物。
  - 数据库迁移 PR 需说明 `upgrade` 与 `downgrade` 均验证通过。
  - 接口或事件变更必须同步更新 `SPEC.md`。

  ### 2.7 发布与热修复

  **发布（Release）**

  ```bash
  # 1. 功能冻结，从 develop 切 release 分支
  git switch -c release/v1.0.0 develop

  # 2. 仅提交版本号、CHANGELOG、文档与缺陷修复
  git commit -m "chore(release): prepare v1.0.0"

  # 3. PR: release/v1.0.0 -> main（Merge commit，保留发布记录），CI
  全绿后合并

  # 4. 在 main 上打附注标签并推送
  git switch main
  git pull --ff-only origin main
  git tag -a v1.0.0 -m "release: v1.0.0"
  git push origin v1.0.0

  # 5. 回合到 develop，删除 release 分支
  git switch develop
  git merge --no-ff main
  git push origin develop
  git branch -d release/v1.0.0
  ```

  **热修复（Hotfix）**

  ```bash
  git switch -c hotfix/v1.0.1 main
  # 修复并补充测试
  git commit -m "fix(chat): handle upstream 429 before first token"
  # PR: hotfix/v1.0.1 -> main，合并后打 v1.0.1 标签
  git switch main && git pull --ff-only origin main
  git tag -a v1.0.1 -m "hotfix: v1.0.1"
  git push origin v1.0.1
  # 回合到 develop
  git switch develop
  git merge --no-ff main
  git push origin develop
  git branch -d hotfix/v1.0.1
  ```

  规则：`main` 的合并只来自 `release/*` 与 `hotfix/*`；标签只打在
  `main`；每次发布后必须回合 `develop`，避免版本分叉。

  ---

  ## 3. 版本里程碑

  | 版本 | 里程碑 | 交付内容 | 退出条件 |
  |---|---|---|---|
  | v0.1.0 | M0 + M1 | 工程骨架、CI、MySQL 迁移、注册/登录/刷新/退出 |
  登录注册全流程可用，后端认证测试通过 |
  | v0.2.0 | M2 | 会话列表、新建、重命名、删除 | 会话 CRUD
  与归属校验通过，侧栏 UI 可用 |
  | v0.3.0 | M3 | SSE 流式对话、停止生成、历史恢复、Markdown
  流式渲染、模型切换 | 两种模型可切换并流式输出；断线保存部分内容 |
  | v0.4.0 | M4 | 深度思考展示、联网搜索与来源 |
  两种开关独立生效；搜索失败可降级 |
  | v1.0.0 | M5 | 安全、性能、部署、E2E、文档 | 9.1 验收清单全部通过，生产
  Compose 可启动 |

  建议在每个版本节点执行一次简化 Release 流程（切 `release/vX.Y.Z`、PR 到
  `main`、打标签、回合 `develop`），用真实节奏演练
  GitFlow；若时间紧，至少保证 v1.0.0 完整执行。

  ---

  ## 4. 任务拆分

  > 预估单位：人日。分支为建议分支名；一个里程碑内可拆多个
  PR，但共享同一功能分支或按子任务切短分支后依次合入 `develop`。

  ### M0 工程初始化与技术验证（约 2 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T0.1 | 初始化仓库结构 | `feature/project-init` | `frontend/`、`backend/`
  、`deploy/`、`docs/`；`.gitignore`、`.editorconfig`、README；初始化
  `develop` 并设置分支保护 | — | 0.25 |
  | T0.2 | 后端骨架 | `feature/project-init` | FastAPI 工厂、Pydantic
  Settings、异步数据库会话、Alembic 初始化、统一错误结构与 request_id
  中间件、结构化日志、`GET /health` | T0.1 | 0.5 |
  | T0.3 | 前端骨架 | `feature/project-init` | Vite + React + TS +
  Tailwind；Router；API 客户端与基础类型；Vite 代理 `/api` | T0.1 | 0.25 |
  | T0.4 | 本地基础设施 | `feature/project-init` | `docker-compose.yml` 启动
  MySQL 8；`.env.example` 完整；后端可连接数据库并跑通空迁移 | T0.2 | 0.25
  |
  | T0.5 | CI 流水线 | `feature/project-init` | 后端 ruff + pytest（MySQL
  service）；前端 eslint + tsc + vitest + build；PR 必须全绿 | T0.2、T0.3 |
  0.5 |
  | T0.6 | 上游接口技术验证（Spike） |
  `feature/llm-spike`（验证后不保留业务代码，仅保留结论与录制样例） | 用
  curl/Python 实测 DeepSeek：确认 Flash/V4 Pro 实际模型
  ID、深度思考开关方式、`reasoning_content` 字段、usage 字段、错误码；录制
  SSE 样例到 `backend/tests/fixtures/`；更新 `.env.example` 与 `SPEC.md`
  模型表 | T0.4 | 0.5 |

  **M0 完成标准**：`docker compose up` 后 `GET /api/v1/health` 返回
  `database: "ok"`；空前端页面可访问；CI 在 PR 上运行通过；Spike
  结论写入文档。

  ### M1 用户认证（约 2.5 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T1.1 | 用户与会话表迁移 | `feature/auth` | Alembic 创建
  `users`、`auth_sessions`；验证 upgrade/downgrade | M0 | 0.25 |
  | T1.2 | 认证核心组件 | `feature/auth` | Argon2id 哈希/校验；Access
  JWT（sub/sid/type/exp）；随机 Refresh Token + SHA-256 存储；Cookie
  设置；`get_current_user` 依赖校验会话未撤销 | T1.1 | 0.5 |
  | T1.3 | 认证接口 | `feature/auth` | 实现 register / login / refresh /
  logout /
  me；刷新轮换；登录失败统一错误；登录注册限流；接口测试覆盖正常与异常路径 |
  T1.2 | 0.75 |
  | T1.4 | 前端认证页与守卫 | `feature/auth-ui` |
  登录/注册页表单校验与错误提示；Auth Store 仅内存保存 access token；启动时
  refresh 恢复登录；API 401 自动刷新一次并重放；受保护路由与退出登录 |
  T1.3、T0.3 | 0.75 |
  | T1.5 | 认证测试 | `feature/auth-ui` |
  后端集成测试（注册重复、错误密码、刷新轮换、退出后 401）；前端组件测试与
  E2E 注册登录冒烟 | T1.4 | 0.25 |

  **M1
  完成标准**：从注册到进入聊天占位页全流程可用；刷新页面仍登录；退出后旧
  access token 立即失效；`v0.1.0` 可发布。

  ### M2 会话管理（约 2 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T2.1 | 会话表迁移 | `feature/conversations` | Alembic 创建
  `conversations` 及索引；验证 upgrade/downgrade | M1 | 0.25 |
  | T2.2 | 会话 CRUD 接口 | `feature/conversations` | GET
  列表（游标、排序）、POST 创建、GET 详情、PATCH 重命名、DELETE
  级联；统一归属校验返回 404；游标单测；接口集成测试 | T2.1 | 0.75 |
  | T2.3 | 聊天页布局与侧栏 | `feature/conversations-ui` | ChatPage
  两栏布局；会话列表无限滚动；新建会话进入 `/chat/new`
  草稿态；当前会话高亮；移动端抽屉 | T2.2 | 0.5 |
  | T2.4 | 重命名与删除交互 | `feature/conversations-ui` | 行内重命名（Enter
  保存、Esc
  取消、空值禁止）；乐观更新与失败回滚；删除确认框；删除当前会话后回到草稿页
  | T2.3 | 0.5 |

  **M2 完成标准**：会话增删改查与归属校验全部通过；侧栏支持分页、重命名、删
  除与移动端抽屉；`v0.2.0` 可发布。

  ### M3 流式对话核心（约 4.5 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T3.1 | 消息表迁移 | `feature/chat-stream-api` | Alembic 创建 `messages`
  及全部索引、约束；验证 upgrade/downgrade | M2 | 0.25 |
  | T3.2 | LLM 适配器 | `feature/llm-adapter` | `LLMProvider` 接口与
  `StreamChunk`；`DeepSeekAdapter`（httpx
  流式解析、reasoning/content/usage/finish、超时、首包前重试、错误映射）；`F
  akeLLM`；模型注册表（flash/v4pro）；基于 T0.6 录制样例的解析测试 |
  M0、T0.6 | 1.0 |
  | T3.3 | 对话领域服务 | `feature/chat-stream-api` | 事务写入 user +
  assistant(streaming)；重复 request_id
  与忙会话检查；上下文构造与裁剪；自动标题；活动流注册表与取消；2 秒
  checkpoint；断线保存 partial；僵死流清理任务；单元测试 | T3.1、T3.2 | 1.0
  |
  | T3.4 | SSE 接口 | `feature/chat-stream-api` | `POST .../messages/stream`
  与停止接口；`meta` 立即发送；队列 + 15
  秒心跳；事件序列化；错误事件；集成测试（Fake LLM
  可控分片：正常完成、停止、断开、上游错误、重复请求） | T3.3 | 0.75 |
  | T3.5 | 前端 SSE 客户端 | `feature/chat-ui` | `lib/sse.ts`：fetch
  POST、Authorization、AbortSignal、TextDecoder 流式解码、跨 chunk
  行缓冲、多行 data、注释心跳、CRLF；纯函数解析器单测 | T3.4 | 0.5 |
  | T3.6 | 聊天状态与发送流程 | `feature/chat-ui` | chatStore
  按会话保存流状态；草稿会话首条消息先建会话再流式发送；事件归约；停止（接口
  + abort 兜底）；错误重试；切换会话不中断后台流 | T3.5 | 0.75 |
  | T3.7 | 聊天界面 | `feature/chat-ui` |
  MessageList、Composer（自适应高度、IME 保护、Enter/Shift+Enter）、模型选择
  器（本地记住）、发送/停止按钮、空态/加载态/错误态、顶部栏 | T3.6 | 0.5 |
  | T3.8 | Markdown 流式渲染 | `feature/markdown-stream` |
  `MarkdownRenderer` 集成 GFM
  与代码高亮；未闭合围栏补齐；代码复制按钮；安全链接与图片；rAF
  节流；已完成消息 memo；自动滚动与「回到底部」 | T3.7 | 0.75 |
  | T3.9 | 历史消息加载 | `feature/chat-ui` | 进入会话加载最近 30
  条；上滑加载更早；刷新后恢复 stopped 部分内容；恢复状态与流状态不冲突 |
  T3.7、T3.4 | 0.5 |
  | T3.10 | M3 测试 | 各功能分支 | 后端流式集成测试全套；前端 SSE
  解析、store 归约、Markdown 补齐测试；E2E 快乐路径（新建 → 发送 → 流式 →
  停止 → 刷新） | T3.8、T3.9 | 0.5 |

  **M3 完成标准**：两种模型均可流式对话；停止、断线、刷新恢复、重复请求、忙
  会话、错误重试均有自动化测试；Markdown 各种语法流式渲染稳定；`v0.3.0`
  可发布。

  ### M4 深度思考与联网搜索（约 2.5 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T4.1 | 深度思考端到端 | `feature/deep-thinking` | 适配器按 `(model_key,
  thinking)` 映射上游；`reasoning` 事件与 `reasoning_content`
  落库；上下文构造排除思考内容；两种模型开关测试 | M3 | 0.5 |
  | T4.2 | 思考过程 UI | `feature/deep-thinking` | 消息区思考折叠面板（思考
  中计时、流式更新、完成后保留可折叠、历史回看）；消息元信息标签 | T4.1 |
  0.5 |
  | T4.3 | 搜索适配器 | `feature/web-search` | `SearchProvider` 接口与
  `TavilySearchProvider`（超时、Top K、摘要截断、http/https
  过滤、错误分类）；未配置时 `none` 提供方；单元测试与 Mock 集成测试 | T3.2
  | 0.5 |
  | T4.4 | 搜索编排与注入 | `feature/web-search` | `web_search=true`
  时的校验与降级；`search_status`/`search_results`
  事件；系统提示词资料段与不可信声明；`sources`
  落库；搜索失败继续对话；测试覆盖成功、超时、限流、未配置 | T4.3、T3.3 |
  0.5 |
  | T4.5 | 搜索前端交互 | `feature/web-search-ui` |
  两个开关（默认关闭、每次请求携带并显示在消息元信息）；搜索中状态；来源列表
  （标题、域名、安全外链）；`[n]` 引用可点击（P1）；搜索失败提示不阻塞正文 |
  T4.4 | 0.5 |
  | T4.6 | M4 测试与回归 | `feature/web-search-ui` | 开关组合矩阵测试（模型
  × 思考 × 搜索）；搜索失败降级 E2E；确认 XSS
  链接不执行、提示词注入样例被声明为资料 | T4.5 | 0.25 |

  **M4 完成标准**：深度思考与联网搜索可独立开关并正确落库、回看；搜索异常不
  影响回答；所有事件与 SPEC 一致；`v0.4.0` 可发布。

  ### M5 加固、部署与发布（约 3 人日）

  | 编号 | 任务 | 分支 | 交付与验收 | 依赖 | 人日 |
  |---|---|---|---|---|---|
  | T5.1 | 容器化与 Nginx | `feature/deploy` | 后端与前端 Dockerfile；完整
  docker-compose（mysql、backend、frontend/nginx）；Nginx SSE
  配置（`proxy_buffering off`、超时、gzip off）；生产 Cookie `Secure` 与
  CORS；容器内执行迁移；部署文档 | M4 | 0.75 |
  | T5.2 | 安全加固 | `feature/security-hardening` | 登录/注册/对话限流；请
  求体大小限制；日志脱敏检查；归属越权测试全覆盖；Markdown
  协议白名单测试；启动时校验弱密钥并拒绝生产环境默认值 | T5.1、M4 | 0.5 |
  | T5.3 | 可靠性与性能检查 | `feature/security-hardening` |
  验证列表与消息查询执行计划命中索引；连接池参数；上游超时与重试配置；心跳、
  僵死流清理、优雅关闭保存部分内容；长思考（>120 秒）手工测试 | T5.1 | 0.5 |
  | T5.4 | 全量回归与验收 | `release/v1.0.0` | 自动化全量通过；按 `SPEC.md`
  9.1 手工验收矩阵逐项勾选；记录问题并修复；完成 CHANGELOG | T5.2、T5.3 |
  0.5 |
  | T5.5 | 文档与最终发布 | `release/v1.0.0` |
  README（本地启动、环境变量、测试、部署）；`.env.example` 与 SPEC 一致；PR
  合入 `main`，打 `v1.0.0`，回合
  `develop`；部署后冒烟（健康检查、注册登录、真实 LLM 两种模型、思考、搜索）
  | T5.4 | 0.5 |

  **M5 完成标准**：`docker compose up -d`
  可从零启动完整系统；验收清单全部通过；`v1.0.0` 标签存在且已部署验证。

  ---

  ## 5. 进度排期（单人参考）

  | 迭代 | 工作日 | 里程碑 | 主要分支 | 退出评审 |
  |---|---|---|---|---|
  | Iteration 0 | Day 1 | M0 初始化与 Spike |
  `feature/project-init`、`feature/llm-spike` | 骨架可运行、CI
  通过、上游结论确认 |
  | Iteration 1 | Day 2–3 | M1 认证 | `feature/auth`、`feature/auth-ui` |
  发布 v0.1.0 |
  | Iteration 2 | Day 4 | M2 会话管理 |
  `feature/conversations`、`feature/conversations-ui` | 发布 v0.2.0 |
  | Iteration 3 | Day 5–7 | M3 流式对话 | `feature/llm-adapter`、`feature/ch
  at-stream-api`、`feature/chat-ui`、`feature/markdown-stream` | 发布 v0.3.0
  |
  | Iteration 4 | Day 8–9 | M4 思考与搜索 |
  `feature/deep-thinking`、`feature/web-search`、`feature/web-search-ui` |
  发布 v0.4.0 |
  | Iteration 5 | Day 10–11 | M5 加固与发布 |
  `feature/deploy`、`feature/security-hardening`、`release/v1.0.0` | 发布
  v1.0.0 |

  并行建议（两人）：M3 中后端 `T3.2–T3.4` 与前端 `T3.5–T3.8` 可按 SPEC
  的事件契约并行；前端先用 MSW/Fake SSE 开发 UI，后端 SSE 就绪后联调。M4
  同理。

  ---

  ## 6. 测试与 CI 策略

  ### 6.1 测试金字塔

  | 层级 | 工具 | 范围 | 运行时机 |
  |---|---|---|---|
  | 后端单元测试 | pytest |
  安全工具、上下文裁剪、提示词构造、标题生成、游标、SSE 格式化、适配器解析 |
  每次 push / PR |
  | 后端集成测试 | pytest + MySQL service + Fake LLM/Search |
  API、权限、事务、流完成/停止/断开/错误、级联删除、僵死恢复 | 每次 PR |
  | 前端单元/组件测试 | Vitest + React Testing Library | SSE
  解析器、Markdown 补齐、Store 归约、表单与交互组件 | 每次 PR |
  | 端到端测试 | Playwright + docker compose（Fake LLM） | 注册 → 聊天 →
  重命名/删除 → 思考/搜索 → 刷新恢复 | PR 到 `main`/`release/*` 及本地按需 |
  | 上游冒烟 | 手工脚本 | 真实 DeepSeek 两种模型、思考、搜索 |
  版本发布前手工执行，不入 CI |

  ### 6.2 CI 流水线

  ```text
  PR 检查（所有目标分支）
  ├── backend
  │   ├── ruff check . && ruff format --check .
  │   ├── alembic upgrade head（临时 MySQL）
  │   ├── pytest -q（含 MySQL service，Fake 上游）
  │   └── 检查迁移可 downgrade 到 base 再 upgrade
  ├── frontend
  │   ├── eslint .
  │   ├── tsc --noEmit
  │   ├── vitest run
  │   └── vite build
  └── 敏感信息扫描（gitleaks 或同类）

  PR 到 main / release 分支额外执行
  └── docker compose 构建 + Playwright E2E（Fake 上游容器）

  push main（标签）
  └── 构建带版本号的镜像并推送镜像仓库（部署步骤按实际环境补充）
  ```

  ### 6.3 关键测试场景清单

  - **认证**：注册成功/重复邮箱/弱密码；登录成功/错误密码/不存在邮箱；刷新轮
  换后旧 refresh 失效；退出后 access 与 refresh 均失效；过期 access
  触发刷新。
  - **会话**：游标翻页无重复无遗漏；他人会话 404；重命名边界（0、1、100、101
  字符）；删除级联；排序随消息更新。
  - **对话**：事件顺序 `meta → reasoning/content* → [title] →
  done`；两路增量交错；停止后 `done(stopped)` 且内容落库；客户端断开保存
  partial；重复 `client_request_id` 409；忙会话
  409；上游首包前失败重试成功；首包后失败 `error` 且保留 partial；上游 429
  映射；僵死流标记失败。
  - **搜索**：未配置返回 503 且不落库；成功注入资料并产生
  `sources`；超时/限流降级继续；非法 URL 被过滤。
  - **前端**：SSE 帧被任意拆包（1 字节/随机切分）仍正确解析；多行 data
  与心跳注释；未闭合代码围栏补齐；错误事件结束流；切换会话时后台流继续；删除
  正在生成的会话先取消流。

  ---

  ## 7. 完成定义（DoD）

  一个任务只有同时满足以下条件才算完成：

  1. 代码已合并到 `develop`，PR 通过 CI 且已 Review；
  2. 新增行为有对应自动化测试，且未降低既有测试通过率；
  3. 涉及表结构时有 Alembic 迁移并验证升级与降级；
  4. 接口/SSE 事件与 `SPEC.md` 一致，变更已同步文档；
  5. 日志无敏感信息，错误使用规范错误码；
  6. 在本机或测试环境按验收要点手工验证通过；
  7. 无新增未处理告警、无明显性能回退；
  8. UI 任务附桌面与 360px 宽度截图或录屏。

  ---

  ## 8. 风险与应对

  | 风险 | 影响 | 概率 | 应对 |
  |---|---|---|---|
  | DeepSeek 实际模型 ID、深度思考参数与文档假设不一致 | 适配器返工，阻塞
  M3/M4 | 中 | M0 先做 T0.6 实测并录制样例；模型 ID
  全部走环境变量；业务层只认 `flash`/`v4pro` 与 `thinking`，上游差异封装在
  `DeepSeekAdapter` |
  | 上游没有原生联网搜索或配额受限 | 功能无法按预期实现 | 中 | 采用独立
  `SearchProvider`，搜索失败自动降级；未配置时明确返回
  503；保留未来切换官方工具的接口 |
  | 反向代理缓冲 SSE 导致一次性吐出或超时断流 | 流式体验失效 | 中 | M0 即在
  Docker Compose 的 Nginx 配置中关闭缓冲并验证；15 秒心跳；读超时 300
  秒；部署后冒烟必测真实流式 |
  | 深度思考耗时长，触发上游或代理超时 | 回答中断 | 中 |
  独立读超时可配置（默认 300 秒）；心跳保活；停止按钮；超时映射
  `UPSTREAM_TIMEOUT` 并保留部分内容 |
  | 客户端断开或进程崩溃导致部分内容丢失 | 用户看到空白或内容不全 | 中 | 2
  秒 checkpoint + `finally` 定稿 + 启动/定时清理僵死流；刷新后展示 stopped
  部分内容 |
  | 多 worker 部署时停止接口失效 | 停止无响应 | 低（v1 单 worker） | SPEC
  明确单实例约束；扩展路径为 Redis Pub/Sub；部署文档固定 `--workers 1` |
  | 长 Markdown 流式渲染卡顿或闪烁 | 交互体验差 | 中 | rAF
  批量提交；未闭合围栏补齐；未闭合代码块不高亮；已完成消息
  memo；必要时限制单次渲染频率为 50ms |
  | 搜索内容含提示词注入或恶意链接 | 输出被操纵、XSS | 低–中 |
  不抓取全文；资料放入系统消息并声明不可信；URL 仅 http/https；Markdown
  禁原始 HTML；外链 `noopener noreferrer` |
  | 数据库删除会话时流仍在写入 | 外键错误或脏写 | 低 |
  删除前先取消活动流并等待其短时间结束（或捕获并忽略已删除消息的
  checkpoint）；前端先取消再删除 |
  | 时间不足导致 M4/M5 被压缩 | 发布质量下降 | 中 | P0 优先：先完成 M3
  可演示版本；M4 的 `[n]` 可点击引用为 P1 可后置；M5
  的限流与容器化可在功能稳定后集中处理 |