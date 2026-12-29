# 项目环境与操作边界

## 编辑截图的多环境共享

- 标注、笔译、口译、招聘等业务输入框通过 `/editor-screenshots` 上传的截图，实际图片二进制保存在共享数据库 `editor_screenshot_blob.content` 中；`editor_screenshot` 保存引用及保留策略，`editor_screenshot_grant` 保存按账号隔离的短期读取授权。它们不依赖各部署机器的本地上传目录。
- 当前日常服务连接 `43.132.156.72:15432/xinshi_system`，因此这类截图实际存储在云服务器数据库中。前端保存 `screenshot://...` 引用，通过当前环境的后端读取图片；浏览器的临时 `blob:` 预览地址不是持久化存储地址，不应写入业务记录。
- 多套后端共享截图时，必须连接同一个数据库及相同 schema，使用兼容的截图服务代码，并配置一致、稳定的 `SECRET_KEY`（当前用于 JWT 及截图引用签名）。仅共享数据库而签名密钥不同，会导致另一实例无法为历史引用生成读取授权；不得通过取消签名校验或公开图片接口来规避。
- 日常服务继续关闭 `LOCAL_SCHEMA_MIGRATIONS_ENABLED`。已有截图表时不需要新增迁移或同步本地文件；本轮核查不授权创建表、修改密钥、重签历史引用或生产发布。密钥通过现有受保护的环境配置传递，不写入文档、仓库或测试记录。
- 业务截图长期保留，聊天截图自上传起保留 90 天，聊天内另按消息创建时间限制 90 天。旧记录需另行授权执行 data/migrations/20261218_extend_chat_screenshots.sql，已清除的图片不会恢复；业务引用提升和清理继续由现有截图服务处理。数据库备份需要覆盖上述三张表。其他附件类型应分别检查其存储实现，不能将此规则推断为所有附件均已云端化。
- 隔离回归使用 `tests/test_editor_screenshots.py`，覆盖实例 A 上传、实例 B 授权读取、B 生成的授权在 A 使用、不同账号拒绝访问和不同签名密钥拒绝授权。测试只使用内存数据库，不向云端写测试数据。

## 环境清单

| 环境 | 地址 | SSH 端口 | 登录用户 | 用途 |
| --- | --- | --- | --- | --- |
| 本机开发、部署与验收环境 | 主机名 `PC`；项目 `E:\xinshi_system` | 不需要 SSH | 本机已登录桌面用户 | 源码编辑、项目运行、完整构建、数据库迁移、自动化测试和浏览器验收 |
| 旧局域网服务器 | `192.168.31.144` | `22` | `Administrator` | 不再作为默认部署或验收机器；原有服务仅按明确的维护需求操作 |
| 云端生产环境 | `43.132.156.72` | `22` | 以云端实际账号为准 | 线上正式服务，仅执行经过确认的发布、回滚和运维操作 |

## 统一业务时区

本机、旧服务器与云端的业务记录、时间标记和项目日志统一采用 UTC+8（香港时间），按 [项目时间与日志时区规范](时间与日志时区规范.md) 处理。代码必须显式指定时区；机器系统时区、数据库会话时区和容器时区不能替代业务时间约定。检查或修改日志、定时任务及日期查询时，应同步核对生成、存储、传输和展示的时区语义。

规范确立不授权变更生产环境配置、重启服务、数据库迁移或修复历史数据，相关操作仍遵循本文件的执行边界。

## 默认工作流

1. 在本机 `PC` 的 `E:\xinshi_system` 修改代码，并核对主机名、项目目录和 Git 提交。
2. 直接在本机配置依赖、部署运行、完整构建、自动化测试和浏览器验收，不再要求先同步到旧服务器或通过 SSH 执行。
3. 后端直接使用根目录现有 `.venv\Scripts\python.exe`，前端使用本机 Node.js/npm；缺少依赖时安装到该 `.venv`，不要求创建 Conda 环境，不能回退到旧服务器或其他 Python。数据库迁移前核对目标并备份，自动化回归继续使用隔离测试库。
4. 本机验证通过后形成待发布版本；没有用户明确的发布指令时，不得连接或修改云端生产环境。
5. 发布到 `43.132.156.72` 前必须备份数据库，核对环境变量和迁移清单，并保留可回滚版本。

## Coding Agent 执行约束

- 当前 PC 性能已升级，源码编辑、项目运行、完整构建、完整测试和浏览器联调均默认在本机执行，不再适用“开发机只做源码编辑与轻量检查”的限制。
- 本机采用根目录 Python 虚拟环境 `.venv` 和原生 Node.js/npm，不使用 Docker，不得使用 `docker compose` 启停或验证本机环境。
- 后端运行、迁移及 Python 测试固定使用 `E:\xinshi_system\.venv\Scripts\python.exe`，不得误用系统 Python 或其他虚拟环境。
- 后端依赖交互式 Windows 登录会话中的 SMB 凭据读取 `\\Win-server` 共享目录。本机在已登录桌面会话中可以直接启动，必须验证进程 SessionId 和同一上下文的实际 UNC 目录枚举；非桌面上下文须检查并使用本机 Interactive 计划任务。禁止使用 WMI/CIM、Windows 服务或其他 Session 0 启动方式。
- 本机和远程变更命令都必须先确认主机名、项目目录、Git 提交及目标数据库，避免在错误环境执行。工具脚本的默认允许主机为 `PC`，项目路径、隔离目录、测试库名及专用端口限制继续保留；迁移和结构克隆入口只允许连接 `localhost` 或 `127.0.0.1` 数据库。
- 本机调试入口为 `http://localhost:3000/`，后端为 `http://127.0.0.1:8000/`；同一轮验收保持同一前端来源，避免混用 localhost、IP 与域名。
- 生产构建验收使用本机构建后的静态资源及同源 `/api` 代理；HTTPS、证书、安全响应头、Cookie 和 `wss` 的部署验收仍需本机 HTTPS 入口，Vite 开发页面不能替代这些检查。
- 旧服务器的员工入口、DNS、证书、计划任务和业务数据库不会因默认执行机调整而自动迁移；仅在明确维护旧服务器时使用下方保留的远程步骤。
- 云端 `43.132.156.72` 是生产环境。除非用户明确要求发布或运维，否则只能进行必要的只读核查，不得部署、迁移、重启或修改数据。

## 个人思考 AI 算力接入

- 本机工作台“我的思考与发散”通过受限 SSH 连接 `106.75.1.149:23`，复用算力机回环地址上的 `Qwen/Qwen3-8B`。模型端口不向公网开放；生产应用服务器不在本次部署范围。
- 算力机入口为 `/root/xinshi_thoughts/gateway.py`，源码为 `deploy/thoughts_compute_gateway.py`。PC 用户目录现有 SSH 密钥的公钥在算力机 `authorized_keys` 中设置 `restrict` 与固定 `command`，只能调用该入口；主机公钥固定在 `deploy/compute_known_hosts`。私钥和密码不进入仓库。
- 本机 `.env` 设置 `THOUGHTS_AI_ENABLED=true` 后，按统一入口重新加载后端；可用 `THOUGHTS_AI_SSH_KEY` 指定用户目录内的密钥。其他环境默认关闭，缺失密钥时直接报错，不回退到密码或其他模型。
- 原简历任务保持四路并发及冻结代码，未重启 vLLM。新增交互在远端以 `flock` 限制为一路，短时可能形成四路批处理加一路交互，不能视为预留了独立 GPU。出现等待请求、运行请求超过四路或 KV 缓存达到 65% 时，新交互暂缓提交；允许提交时关闭 thinking，最多输出 768 tokens，用户文字最多 6000 字，模板化输入最多 6500 tokens。
- 任务与结果保存在本机 `data/thoughts_ai/jobs.sqlite3`，按用户隔离，与业务数据库结构无关。最多 20 条活动任务、每人一条、每分钟最多六次；总任务期限五分钟，SSH 单次期限 110 秒。任务完成后清除输入，结果在完成 24 小时后清理；需要长期保留的结果由用户追加到笔记，再沿用原笔记云端保存链路。运行中取消会等待当前有界短请求结束，丢弃结果，不强行中断原批处理。
- 后端重启不自动重发已领取的请求，原任务在期限到达后显示失败；排队任务可由后续请求唤起处理。队列是本机数据，部署到其他机器不会自动同步；需要保留最近结果时应备份队列文件及 SQLite WAL，或先追加到笔记。
- 验收：`.venv\\Scripts\\python.exe -m pytest tests/test_thoughts_ai.py -q` 使用临时 SQLite 和模拟算力；`tools/verify_thoughts_ai_ui.py` 在 `http://localhost:3000/` 中挂载实际组件，隔离所有笔记 API，只向算力机提交合成测试文字，不写业务数据库。前端执行 `npm.cmd --prefix frontend run build`。
- 回退时关闭 `THOUGHTS_AI_ENABLED` 并按统一入口重新加载本机后端，普通笔记自动保存仍可用。远端入口没有常驻进程，不需要重启模型；如需撤销接入，仅移除 `authorized_keys` 中标记 `xinshi-thoughts-PC` 的那条受限公钥。

### 后续同步到云端和局域网

2026-11-11 云端曾因常规更新遗漏 `docker-compose.thoughts-ai.yml` 而丢失 AI 开关、密钥与队列挂载，页面显示“AI 服务尚未启用”。现已将这三项配置并入部署机未入库的 `deploy/docker-compose.cloud.local.yml`，常规两文件发布即可保留 AI 配置。后续发布不得覆盖或重新生成该本地文件而丢弃这些设置；发布前应校验合并后的配置，发布后核对运行容器的开关与两个挂载，并执行一次有界推理验收。新环境仍可用下述独立 AI 覆盖文件启用。

以下为发布准备，不代表已发布。各环境使用相同代码、各自的受限 SSH 密钥和持久化队列；算力机 `flock` 对所有环境统一限制为最多一路交互。笔记仍沿用共享业务数据库保存；尚未追加到笔记的 AI 结果只保留在生成它的环境，不能跨环境查看或取消。

- 云端 `43.132.156.72`：镜像通过 `Dockerfile` 安装 `openssh-client`。在宿主机仓库外生成专用密钥 `/etc/xinshi/thoughts-ai/id_ed25519`，私钥权限 `600`；仅把公钥加入算力机 `authorized_keys`，沿用 `restrict,command="/usr/bin/python3 /root/xinshi_thoughts/gateway.py"`，以 `xinshi-thoughts-cloud` 标识。不复制 PC、生产运维或局域网私钥。
- 云端启用时，在现有 Compose 文件组合后叠加 `-f docker-compose.thoughts-ai.yml`。该文件只读挂载上述专用密钥并使用独立命名卷持久化队列；缺失密钥文件时报错，不创建空目录代替密钥。先执行 `config --quiet`，再按发布流程更新前后端及 HTTPS 网关；不得单独遗漏已有 `docker-compose.cloud.local.yml` 等环境覆盖文件，不重建 PostgreSQL。数据库备份、旧镜像保留及生产发布授权继续遵循本规范。
- 局域网 `192.168.31.144`：在实际运行后端的 Administrator 用户目录生成另一把专用密钥，例如 `C:/Users/Administrator/.ssh/xinshi_thoughts_ed25519`，公钥以 `xinshi-thoughts-lan` 加入同一算力机受限入口。局域网受保护 `.env` 设置 `THOUGHTS_AI_ENABLED=true` 和 `THOUGHTS_AI_SSH_KEY` 的该绝对路径；不能照搬云端容器路径。
- 局域网后端依照 Interactive 任务、活动桌面会话和实际 UNC 只读枚举规则重新加载；前端使用 `frontend/tools/publish-lan-frontend.ps1` 两阶段发布。同步 `deploy/nginx-lan.conf` 时必须保留部署机器已确认的只读分流开关与环境配置，并添加 `/api/thoughts-ai` 本地路由例外，防止 AI 提交到局域网而轮询到云端。修改 Nginx 后按既有计划任务方式校验并加载。
- 两处均验证未登录请求拒绝访问、登录后手动生成/取消/追加、刷新恢复和队列持久化；同时从两处提交时，应观察到算力机交互锁生效，其他请求等待。确认 vLLM 原四路任务正常、无额外模型实例或公网模型端口。生产验收只使用获准账号及可清理的合成文字，不覆盖原笔记。

## 数据库连接预算

- 云端 PostgreSQL 的 `max_connections` 配置为 `150`，通过云端 `.env` 的 `POSTGRES_MAX_CONNECTIONS` 与 `deploy/docker-compose.cloud.yml` 中的启动参数持久化；修改后需要重新创建数据库容器使其生效。
- 云端正式后端保持 `DB_POOL_SIZE=20`、`DB_MAX_OVERFLOW=10`，单进程最多 30 个连接；开发机使用 `DB_POOL_SIZE=10`、`DB_MAX_OVERFLOW=10`，单进程最多 20 个连接。等待连接超时继续为 10 秒。
- 一套云端后端与三台各运行一个后端进程的开发机，应用连接上限合计为 90；局域网后端另配置 `DB_POOL_SIZE=30`、`DB_MAX_OVERFLOW=10`、`DB_POOL_TIMEOUT_SECONDS=10`，最多 40 个连接。五套后端的总峰值为 130，剩余 20 个槽位供脚本、管理工具及突发使用（含数据库保留槽）。每增加进程、实例或独立 Engine 都必须重新核算，不能只按机器数量计算。
- 开发机拉取代码后检查本机受保护 `.env` 的覆盖值，并按统一入口重启后端；旧进程不会自动采用新参数。不要把开发机 `.env` 复制到云端，云端池大小单独保持为 20 + 10。
- 2026-10-27 已备份云端数据库及原配置、仅重建 PostgreSQL 容器，验证 `max_connections=150` 与公网数据库健康接口正常；PC 后端同步采用 10 + 10。其他开发机仍需分别核实配置与重启状态。
- 2026-10-27 局域网服务器另已备份原环境配置，通过 Administrator 的 Interactive 计划任务重启后端；在同一桌面任务上下文核对连接池为 30 + 10、等待 10 秒，并只读枚举实际配置的两个 UNC 共享目录，后端进程属于 Session 1。
- 扩容效果须结合连接池等待、连接来源、长事务和锁等待判断，不能通过放大连接池掩盖连接泄漏或事务占用。

## 2026-11-18 云端聊天目录拥堵修复

- 18:27（UTC+8）在基础提交 `7eb14bb` 上发布聊天目录查询热修复：未读统计以 `VALUES` 基线表关联各会话的已读序号，替代数百个 `OR` 条件；不修改表结构、业务数据或连接池大小，保持 `LOCAL_SCHEMA_MIGRATIONS_ENABLED=false`。
- 同一只读、可重复读事务对比 465 个会话，完整返回结果一致，目录耗时从约 6368ms 降至 684ms。隔离回归 49 项通过，另有 11 项环境条件不满足而跳过。
- 聊天目录支持 `GET /api/chat/sessions?sync=blocks1`。首次发送 32 个分组及目录元数据，后续通过 `versions` 校准，只替换变化的组（空数组代表清空）。版本绑定账号，前端只在内存保留快照。实时事件继续按会话调用 `sessions/updates`。定期校准仍查询完整可见范围，跨节点不依赖共享缓存。旧客户端不传同步参数时仍获取原格式。
- 局域网网关使用 `deploy/nginx-lan.conf` 的访问日志记录上游字节数、上下游编码和分流结果，不记录查询串。将日志复制到本机后运行 `.\.venv\Scripts\python.exe tools/chat_transfer.py <日志文件路径> --min-body-ms 1000`，也可通过管道持续输入日志。去掉阈值可查看含失败、重试、回退在内的全部目录和增量请求。输出时间为 UTC+8，按 `request_id` 关联后端日志。JSON 中 `body_ms` 是最后一次上游响应总耗时减去该次响应头耗时，包含等待上游继续输出和代理缓冲等因素，不能直接解释为网络传输耗时。缺少响应头时为 null。
- 云端实际网关配置 `deploy/nginx-gateway.cloud.local.conf` 对 `/api/chat/sessions` 及其尾斜杠形式单独限制最多 4 个并发，超额返回 429 与 `Retry-After: 3`，不限制消息发送。调整或撤销前先观察真实排队、429 和 503，不能直接取消全局请求保护。
- 发布目录为云端 `backups/releases/chat-recovery-20261118-182640`，含原代码、候选代码和 `manifest.json`；旧后端镜像保留为 `xinshi_prod-backend:before-chat-20261118-182640`，新镜像为 `xinshi_prod-backend:chat-recovery-20261118-182640`。网关原配置保存在 `backups/config/chat-load-20261118-182133+0800`。
- 回滚时先核对当前主机、提交、数据库及镜像，再恢复目录内原代码和原镜像标签，使用现有两个 Compose 配置仅重建后端；后端健康后校验并平滑加载前端 Nginx，更新其后端地址解析。无需重建 PostgreSQL，也不要覆盖云端本地 Compose 配置或清理其他服务。
- 18:55（UTC+8）继续发布目录按需加载：`GET /chat/sessions` 默认只返回最近 30 天有消息或仍有未读、置顶、特别关注的会话；未读判断保留原权限与已读口径。历史目录由 `GET /chat/sessions/history` 搜索及分页加载，每页默认 30 条，只为当前页补充人数与分类，不读取历史消息正文。
- 大目录账号只读对比从 465 条收敛至 163 条，未读及提及未读总数一致，历史目录仍可检索全部 465 条。隔离回归 52 项通过、11 项跳过，相关前端测试 95 项通过；真实组件使用合成 API 完成历史分页、搜索防抖、清空返回、打开聊天和手机视口验收，未向业务后端发送测试写请求。
- 此轮前后端回滚镜像、代码及清单保存在云端 `backups/releases/chat-window-20261118-185504`；前端基于原镜像叠加新资源，保留旧哈希资源与云端自定义文件。发布使用隔离工作区，未包含开发目录中其他未提交的业务改动。
- 后续目录提速使用 `chat_catalog_read.py`，仅在一次目录/历史目录读取中复用表能力探测、部门权限、会话目录及标题映射；退出调用时清理，不跨请求或账号保留结果，权限撤销在下次读取重新生效。未读统计改为按账号关联确认记录与已读通知，避免相关子查询组合触发 JIT，不修改数据库参数或表结构。
- 两个真实账号只读、可重复读对比的完整结果一致，SQL 从 169/159 条降至 60/64 条，耗时从约 637/532ms 降至 151/160ms；未读统计执行计划从约 295ms（含约 266ms JIT）降至约 35ms，不再触发 JIT。
- 前端目录兜底轮询改为 30～35 秒，最近 25 秒刚刷新成功则跳过；隐藏页面不轮询，恢复前台补查，实时聊天事件仍沿用 400ms 合并与至少 3 秒间隔。普通业务通知不再刷新聊天目录，主题目录不随每次消息刷新重复请求；副本窗口按真实会话键复用项目状态。
- 聊天相关隔离测试 57 项通过、相关前端测试 88 项通过；浏览器时钟验收覆盖低频轮询、近期更新跳过、隐藏暂停及前台恢复。扩大回归为 114 项通过、11 项跳过，另有笔译财务多币种通知断言在优化前版本同样失败（`tests/test_translation_chat_delivery.py::test_notification_uses_child_rollup_and_separates_currencies`），本轮不修改该财务逻辑。
- 本轮回滚镜像、原代码及发布清单保存在云端 `backups/releases/chat-refine-20261118-202833`，继续保留前端旧哈希资源与云端自定义配置。

## 本机启动与验收

当前 PC 日常服务连接已确认的 `43.132.156.72:15432/xinshi_system`；后端运行在 PC，数据库位于云端。启动不会重建数据库或执行结构迁移；生产部署、数据库迁移及维护性数据修改仍需要单独明确指令。

### 只读检查

在已登录桌面的 PowerShell 中执行统一检查入口：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\start_local.ps1 -CheckOnly
```

入口核对主机 `PC`、固定项目目录、Git 提交、项目 Python、数据库地址/端口/库名、基础依赖、当前进程与 `explorer.exe` 的非零 SessionId、实际 UNC 目录只读枚举、Node/npm、前端依赖和端口。检查不连接数据库，不启动或停止服务；已有监听会显示 PID。数据库配置中进程环境变量优先于根目录 `.env`，`DATABASE_URL` 优先于 `DB_*`，输出不含用户名或密码。常驻服务必须关闭 `LOCAL_SCHEMA_MIGRATIONS_ENABLED`。

2026-10-09 已核实 Python 3.13.7、Node.js 22.22.0 和 npm 10.9.4。缺少依赖时安装一次，依赖变更后重新安装，不必每次启动都运行：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
# 需要 Python 测试依赖时：
& '.\.venv\Scripts\python.exe' -m pip install -r requirements-dev.txt
Set-Location -LiteralPath 'E:\xinshi_system\frontend'
npm.cmd ci
```

不得自动创建或改用其他 Python 环境。凭据使用受保护的 `.env`，不纳入 Git，不能直接使用 `.env.example` 的示例凭据。

UNC 检查优先读取有效配置中的 `OPENPATH_ALLOWED_ROOTS`；未配置时检查 `\\Win-server\服务器资料7` 和 `\\Win-server\服务器资料4`。这是权限检查，不自动修改业务白名单。其他业务目录可在分终端启动后端时通过 `-SharePath '\\server\share'` 指定。手工复核命令如下：

```powershell
(Get-Process -Id $PID).SessionId
Get-Process -Name explorer | Select-Object Id, SessionId
Get-Item -LiteralPath '\\Win-server\服务器资料7' -ErrorAction Stop
Get-ChildItem -LiteralPath '\\Win-server\服务器资料7' -ErrorAction Stop | Select-Object -First 1
Get-Item -LiteralPath '\\Win-server\服务器资料4' -ErrorAction Stop
Get-ChildItem -LiteralPath '\\Win-server\服务器资料4' -ErrorAction Stop | Select-Object -First 1
```

### 一键启动

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\start_local.ps1
# 后端需要热重载时，可在上述命令末尾加 -Reload
```

也可双击根目录 `start_local.bat`。入口检查通过后，在同一桌面会话通过 `Start-Process -WindowStyle Hidden` 创建两个子终端。它会等待页面、`/health/db`（只执行 `SELECT 1`）及前端 `/api/health/db` 均通过，再核对监听进程属于本轮启动且 SessionId 相同。访问 `http://localhost:3000/`，后端为 `http://127.0.0.1:8000/`；前后端只绑定回环地址。

每轮日志分别保存到 `logs/backend-*.out.log`、`logs/backend-*.err.log`、`logs/frontend-*.out.log` 和 `logs/frontend-*.err.log`。输出含本轮终端 PID、监听 PID 与停止命令。关闭一键启动窗口不会停止隐藏服务；确认没有进行中的业务操作后，使用本轮输出的 `taskkill.exe /PID <终端PID> /T /F` 分别停止前后端进程树。停止前重新核对 PID，不能复用历史 PID 或按所有 Python/Node 进程批量终止。需要通过 `Ctrl+C` 正常退出时，使用下方分终端调试方式。

端口被占用时入口报错并显示 PID，不自动终止已有服务。Vite 启用 `strictPort`，不会悄悄切换到其他端口。启动失败只回收本轮创建的子进程树。

### 分终端调试

分别在两个已登录桌面会话的终端执行，日志直接显示在终端，`Ctrl+C` 停止对应服务。

终端 1 启动后端：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\start_local.ps1 -Service Backend -Reload
```

稳定运行去掉 `-Reload`；桌面上的 `start_backend.bat` 也复用此入口。

终端 2 启动前端：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\start_local.ps1 -Service Frontend
```

`frontend/start_frontend.bat` 同样复用此入口。开发代理支持 `/api` 与 WebSocket，默认目标为 `http://127.0.0.1:8000`；前端 `.env.local` 如配置 `VITE_API_PROXY_TARGET`，应核对其仍为本机目标。

分终端启动后，在第三个相同桌面会话的终端执行：

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/health/db'
Invoke-RestMethod 'http://localhost:3000/api/health/db'
(Invoke-WebRequest 'http://localhost:3000/' -UseBasicParsing).StatusCode
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 3000,8000 |
    Select-Object LocalAddress,LocalPort,OwningProcess
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 3000,8000 |
    Select-Object -ExpandProperty OwningProcess -Unique |
    ForEach-Object { Get-Process -Id $_ | Select-Object Id,ProcessName,SessionId }
Get-Process explorer | Select-Object Id,SessionId
```

两个健康接口应返回 `status=ok`，页面返回 200。实际页面仍需浏览器验收，健康接口不能替代业务验收。

### 非桌面上下文与构建验收

当前上下文无法继承交互式凭据时，先用 `quser` 确认 `Administrator` 活动会话，再核对本机 `XinshiDebugBackendInteractive` 的主体、`LogonType=Interactive` 和 Actions。任务应调用 `deploy/start_backend_interactive.ps1`，PC 分支复用本机启动检查并记录 `logs/backend-interactive-startup.log`。任务不存在或配置不符时停止并报告，不自动创建 Session 0 服务。2026-10-09 核查时本 PC 未配置该任务，已登录桌面可直接启动。

完整构建使用 `npm.cmd run build`。如果本机 Nginx 正在服务 `frontend/dist`，改用现有两阶段发布脚本 `frontend/tools/publish-lan-frontend.ps1`，不能在服务中的目录直接构建。

启动后确认本机页面和接口可访问、8000 端口进程使用项目 Python，且其 SessionId 与启动所在桌面会话的 explorer.exe 一致。共享目录须在后端相同交互式上下文中只读枚举；其他登录上下文里的 `Test-Path` 不能代替该验证。自动化测试继续使用隔离数据库、专用端口及测试目录。

本机 HTTPS 未配置时先通过 localhost 完成普通功能联调；部署验收需先配置本机静态资源、HTTPS 和同源代理，并核对域名解析指向本机，不得将旧服务器页面记为本机验收结果。

云端 PostgreSQL 自动备份的运行和恢复步骤见 [云端数据库自动备份](云端数据库自动备份.md)。

## SSH 建议配置

以下仅供明确维护旧服务器或云端时使用；本机工作流不需要 SSH。在用户级 SSH 配置中维护别名（不要提交包含私钥或密码的文件）：

```sshconfig
Host xinshi-lan
    HostName 192.168.31.144
    User Administrator
    Port 22
    IdentityFile ~/.ssh/xinshi_lan_ed25519

Host xinshi-prod
    HostName 43.132.156.72
    User <云端实际用户>
    Port 22
    IdentityFile ~/.ssh/xinshi_prod_ed25519
```

首次配置局域网机器时，可用管理员密码完成公钥安装；后续统一使用：

```powershell
ssh xinshi-lan
```

## 凭据安全

- 局域网登录密码属于敏感凭据，不写入 `infra.md`、脚本、`.env`、Git 提交或终端历史。
- 用户本次提供的密码仅作为首次建立密钥认证的引导凭据；完成后应更换密码，并关闭不必要的密码登录能力。
- 局域网与云端必须使用不同密钥和不同凭据，禁止复用生产密钥。
- 应限制 `192.168.31.144` 的 SSH、数据库和调试端口只允许受信任局域网访问。

## 企业共享路径白名单

- `OPENPATH_ALLOWED_ROOTS` 是后端允许保存的企业 UNC 根目录白名单，只进行路径规范化、根目录边界和危险扩展名校验；不会探测目录是否存在，也不要求云服务器能够连接 SMB。
- `VITE_OPENPATH_ALLOWED_ROOTS` 是前端构建期的“打开路径”白名单。两项配置应保持一致，当前统一值为 `\\Win-server\服务器资料7;\\Win-server\服务器资料4`。
- 云端配置上述目录只代表允许保存这些逻辑路径，不挂载共享盘、不配置 SMB 凭据，也不改变云服务器的网络边界。实际打开或读取仍由具备局域网权限的 Windows 客户端或局域网交互式后端完成。
- 修改 `OPENPATH_ALLOWED_ROOTS` 后需要重新创建后端进程或容器；修改 `VITE_OPENPATH_ALLOWED_ROOTS` 后必须重新构建并发布前端静态资源。
- 白名单必须配置到共享根目录层级，不得为了兼容保存而允许任意 UNC 主机；路径穿越和可执行文件、脚本、快捷方式仍应被拒绝。

## 旧服务器远程验证基线

仅在明确维护旧局域网服务器时，先执行以下只读检查：

```powershell
ssh xinshi-lan 'powershell -NoProfile -Command "$env:COMPUTERNAME; Set-Location -LiteralPath ''E:\xinshi_system''; (Get-Location).Path; git rev-parse --short HEAD; & ''.\.conda_env\python.exe'' -c ''import sys; print(sys.executable)''"'
```

确认输出来自 `192.168.31.144`、项目目录为 `E:\xinshi_system` 且提交版本正确后，再执行构建或部署命令。生产环境不得复用调试机命令或调试用环境变量。

## 局域网启动方式

以下为旧服务器 `192.168.31.144` 的保留操作记录，不用于本机默认部署与验收。本机需通过交互式任务启动时，须先确认本机存在该任务，并执行相同的活动会话、任务主体、Interactive 登录类型、SessionId 与 UNC 验证规则。

后端使用项目已配置好的 Conda 环境。服务器本机人工启动时，可以在已登录的 `Administrator` 桌面会话中执行：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
& '.\.conda_env\python.exe' -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

旧服务器使用上方显式 Conda 命令；仓库中的批处理入口现在仅用于 PC。

Coding Agent 通过 SSH 远程重启时，不得直接执行上述 Uvicorn 命令，也不得使用 WMI、CIM 或 `Start-Process` 创建后台进程。必须先确认交互式会话与计划任务：

```powershell
quser
Get-ScheduledTask -TaskName 'XinshiDebugBackendInteractive' |
    Select-Object TaskName, State, @{Name='UserId'; Expression={$_.Principal.UserId}}, @{Name='LogonType'; Expression={$_.Principal.LogonType}}
```

只有在 `Administrator` 控制台会话处于活动状态，且任务的 `LogonType` 为 `Interactive` 时，才允许停止经过命令行校验的旧 Uvicorn 进程并执行：

```powershell
Start-ScheduledTask -TaskName 'XinshiDebugBackendInteractive'
```

重启验收必须同时满足：

1. 8000 端口返回 HTTP 200；
2. 监听进程使用 `E:\xinshi_system\.conda_env\python.exe`；
3. 监听进程的 `SessionId` 与 `explorer.exe` 的 `SessionId` 一致，当前应为交互式控制台会话而不是 Session 0；
4. 使用 `LogonType=Interactive` 的临时只读计划任务，在同一会话中对实际 `\\Win-server` 业务目录执行 `Get-Item` 和一次 `Get-ChildItem`，验证完成后删除临时任务和结果文件。

SSH 自身属于另一个登录会话。在 SSH 终端中直接执行 `Test-Path \\Win-server\...` 得到成功或失败，都不能证明后端进程拥有相同的共享目录权限。如果交互式会话不存在、任务配置不符或共享目录验收失败，应保持服务停止或恢复原交互式任务状态并向用户报告，不得回退到 Session 0 启动。

前端开发入口使用：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system\frontend'
npm run dev -- --host 0.0.0.0 --port 3000
```

调试访问地址为 `http://192.168.31.144:3000/`，后端为 `http://192.168.31.144:8000/`。

局域网日常使用入口为 `https://oa.xinshify.com.cn/`。内网 DNS 将该域名解析到
`192.168.31.144`，Windows Nginx 在 443 端口提供 HTTPS；80 和 3100 端口只负责跳转到
正式 HTTPS 地址。证书与私钥保存在仓库外的 `E:\xinshi_runtime\certs`，不得提交到 Git。
Nginx 提供 `frontend/dist` 生产构建，并通过 `/api` 反向代理到本机 8000 端口；计划任务
`XinshiLanProductionFrontend` 使用 `SYSTEM` 账号在开机时启动，不依赖交互式桌面会话。
更新代码后的前端发布使用两阶段脚本，不得直接在 Nginx 正在服务的 `frontend/dist` 中运行
`npm run build`。脚本会先在隔离目录完成依赖安装、构建和预算校验，再先复制哈希资源、最后
原子替换 `index.html`；旧哈希资源会保留，避免刷新页面时混用新旧版本：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'
& '.\frontend\tools\publish-lan-frontend.ps1'
```

只更新前端静态产物不需要重启 Nginx。修改 Nginx 配置时，才执行配置校验并通过计划任务重启：

```powershell
Set-Location -LiteralPath 'E:\xinshi_system'

& 'E:\xinshi_runtime\nginx-1.30.4\nginx.exe' `
    -t `
    -p 'E:\xinshi_runtime\nginx-1.30.4\' `
    -c 'E:\xinshi_system\deploy\nginx-lan.conf'
Stop-ScheduledTask -TaskName 'XinshiLanProductionFrontend'
Get-Process -Name nginx -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -eq 'E:\xinshi_runtime\nginx-1.30.4\nginx.exe' } |
    Stop-Process -Force
Start-ScheduledTask -TaskName 'XinshiLanProductionFrontend'
```

Nginx 由 `SYSTEM` 计划任务启动。SSH 管理员会话直接执行 `nginx -s reload` 会因为无权访问
该进程的全局 reload 事件而失败，因此远程更新统一通过上述计划任务重启，不直接热重载。

## 局域网只读查询分流

**原因**：局域网后端经公网连接云端数据库，每条 SQL 都要付一次公网往返；一个列表接口常有几十条顺序 SQL，云端几毫秒的请求在局域网变成数秒，并因线程池和连接预算被占满而排队超时。云端后端与数据库同机，因此把“纯数据库的只读查询”交给云端后端执行，局域网后端专注共享目录与本机文件。

**规则**（`deploy/nginx-lan.conf` 中的 `$xinshi_api_target` map，首个命中的正则生效）：

| 请求 | 去向 |
| --- | --- |
| 开拓须知的 `/api/project-notices/development/sections/{id}/attachments` 及其附件详情路径 | 云端 HTTPS，独立于只读分流开关 |
| GET 进账核对列表及 comparison、笔译项目 UUID 详情、考勤 today 和 mine | 云端，独立于只读分流开关，沿用 GET 网关故障回退。原图、回执、打卡按原规则处理 |
| GET 工作台 `work-items/project-tasks`、`work-items/my-projects`，聊天目录 `chat/sessions/history`、`chat/sessions/updates` | 云端，独立于只读分流开关 |
| GET `chat/sessions`（含尾斜杠） | 首次未连上云端时允许重连一次，每次建连上限 1.4 秒。两次均未连通则回退局域网。已建立连接后发生的本地网关 502/504 直接按原规则回退。上游返回的 HTTP 状态原样透传 |
| GET `chat/mentions`、`chat/mentions/senders`、讨论群 `deadline-context`、`project-context`、`progress-context` | 云端，独立于只读分流开关，沿用 GET 网关故障回退 |
| GET 标注群和讨论群 `group`、`chat/messages/search`、`chat/topics` | 云端 `backend-chat`，沿用 GET 网关故障回退 |
| GET `notifications/`、`notifications/page`、`notifications/filter-options`、`notifications/unread-count` | 云端业务 `backend`，沿用 GET 网关故障回退。单条已读走云端，批量已读留本机 |
| 笔译项目 POST 新增、PUT 编辑 | 仅带 `X-Xinshi-Database-Only: 1` 时走云端。含 UNC、目录导入、选择源文件或证件拆分任务时前端不加标记。旧页面默认本机。该标记仅用于路由，不能代替业务鉴权 |
| 开票需求预览、发送、回执、发票读写与交付、结算单元开票、笔译财务保存、表格修改、同步订单、业务财务保存 | 按网关白名单走云端 `cloud_statement`，验证证书，禁止自动重试和本机回退 |
| 工作台 `work-items/my`、数据库截图按 UUID 下载、草稿批量保存、标注状态提醒、单条已读 | 同上。部分 GET 有维护任务或续授权副作用，不能重放 |
| 笔译 list-page、标注详情、客户分页及经理选项、部门、草稿查询、会议摘要及日报预览等 | 白名单只读 GET 走云端，可按既有网关规则回退 |
| POST 标注群和讨论群 `messages`、`chat/presence/heartbeat`，PUT/DELETE 项目消息和讨论群消息的 `acknowledgement` | 云端 `backend-chat`，禁用网关重试和本机回退。POST `chat/presence` 查询仍走本机 |
| POST 标注群 `refresh`，标注群、讨论群 `message-stats` 和 `message-views`，PUT 讨论群 `preferences` | 云端 `backend-chat`，独立于只读分流开关，禁用重试及本机回退 |
| 未单独指定的 POST/PUT/PATCH/DELETE 等写操作、HEAD/OPTIONS | 本机 8000 |
| `/api/notifications/ws` | 本机 8000，聊天事件通过 Redis 跨端转发 |
| GET `/api/auth`、`/push`、`/health`、`/mail-settings`、`/project-mails`、`/mail-inline-images`、未单独指定的 `/editor-screenshots` | 本机 8000 |
| GET `/api/projects/annotation/office/*` | 本机 8000 |
| GET 稿件安排的 `projects/{id}/dispatch-files`（读共享目录）、`mail-status`、`mail-preview` | 本机 8000 |
| GET `/api/talents/duplicate-review/*`（读本机 `outputs` 文件） | 本机 8000 |
| GET 路径中含 `attachments`、`files`、`images`、`materials`、`task-images`、`custom-field-images`、`content`、`download`、`original-data` 段 | 本机 8000 |
| GET 路径段含 `export`、`template`、`excel`、`xlsx`、`pdf`（耗时长、依赖本机字体） | 本机 8000 |
| 未单独指定的 GET 查询（列表、详情、统计、选项等） | 分流开启时走云端 `https://www.oa.xinshify.com.cn/api/`，关闭时走本机 |
| 通用 Office 预览 POST `/api/file-preview/office/sessions` 和 GET `/api/file-preview/office/content/{32位十六进制ID}` | 始终经校验证书的云端 HTTPS 通道处理，保留签名查询串，不重试、不回退。标注资料编辑与回调仍沿用原路由 |

共享目录读取（`/project-files/source-path/inspect`、`/sub-orders/source-files`）以及稿件安排的新建、修改、确认、改派、选择文件、发送均为写请求，天然留在本机；稿件安排的列表与上下文查询走云端。响应头 `X-Xinshi-Api-Route` 显示 `lan`、`cloud` 或 `lan-fallback`，访问日志的 `upstream=` 记录实际上游。

Windows 后端将超过 5 秒的 GET 记录到 `logs/slow-reads.log`（5 MiB 轮转，保留两份备份），云端沿用容器日志。第 5 秒与第 11 秒仍未响应时记录 `request_pending`。按 `request_id` 与网关日志关联，网关 499 表示客户端已断开，后端状态只代表服务端处理结果。计时快照的 `db_ms` 仅累计已结束的 SQL，执行中的语句另记 `active_sql_ms`。

**维护约定**：新增读取共享目录、本机磁盘文件、本机环境配置（SMTP、密钥、字体等）或依赖进程内状态的 **GET** 接口时，必须在 map 中补充例外，并在 `tests/test_nginx_lan_api_routing.py` 增加用例；写接口无需处理。反之，在 `$xinshi_cloud_read_split` 仍为 `off` 期间，若合并或新增了**纯数据库高开销只读 GET 接口**（例如财务台账、开票结算单元、统计汇总等），必须在 `deploy/nginx-lan.conf` 的 `~^(?:on|off) GET ... cloud;` 白名单中同步纳入并在 `tests/test_nginx_lan_api_routing.py` 补齐测试，避免请求落回局域网 `127.0.0.1:8000` 经公网逐条查库放大为分钟级长事务。

**会话目录故障排查**

同步局域网网关时一起部署 `deploy/nginx-lan.conf` 和 `deploy/nginx-lan-catalog.inc`。首次连接、重连共用云端 TLS 校验及同一请求 ID。重连返回响应时可见 `X-Xinshi-Catalog-Reconnect: 1`，最终回退看 `X-Xinshi-Api-Route: lan-fallback`。日志中 `upstream_connect=-` 表示没有完成建连，结合错误日志区分连接超时和其他故障。按冒号分隔的上游地址及耗时依次对应各次尝试。建连上限不含后端查询和浏览器传输时间。429、503 等业务响应不会触发网关重试，原有并发限制保持不变。

可将 `XINSHI_TEST_NGINX` 设为本机测试用 Nginx 可执行文件路径，用项目虚拟环境运行 `tests/test_lan_catalog_reconnect.py`，在回环地址模拟握手超时和云端 HTTP 错误。测试不连接业务服务。

**双端发布顺序与局域网现场配置保留**（供负责更新、构建与部署的 Agent 严格遵循）：

1. **发布顺序**：涉及新增/优化纯数据库只读接口及分流规则时，**先更新云端后端**并验证 `/api/health/db` 与目标接口正常，**再更新局域网后端并同步 `deploy/nginx-lan.conf`**，防止局域网先把流量切到尚未上线的云端接口。
2. **核对局域网现场配置**：同步前比较差异，保留其他现场定制及开关值。核验普通笔译新增走云端，未标记请求及共享目录操作走本机。工作台 `work-items/my` 会处理委派与周期任务，必须禁止回放。
   同步配置后必须先执行 `nginx -t` 校验，再通过 `XinshiLanProductionFrontend` 计划任务重启 Nginx，并抽检关键接口响应头 `X-Xinshi-Api-Route` 确认为 `cloud`。
3. **2026-12-09 生产止血与同步备忘**：
   - 云端生产库已完成 `data/migrations/20261126_narrow_talent_review_lock_triggers.sql` 触发器收敛（`trg_talent_review_lock` 从 87 张表收敛为 32 个直接外键表触发器，已解除聊天/通知/草稿/标注主表等 63 张表的全局锁 `724092401` 阻塞；迁移前全量备份与触发器回滚 SQL 保存在云端 `backups/migrations/narrow-talent-lock-20261209-152548/`）。
   - `business_finance.ledger` 批量预加载优化及 `business-finance` / `invoice-parties` 纯数据库只读分流规则已合入 `main`（提交 `f57236e3` / `37efa705`），双端从 `897993a9` 升级部署时应按上述顺序同步上线，并验证 `GET /api/invoice-parties/settlement-units/annotation` 与 `GET /api/business-finance/annotation/ledger` 走 `cloud` 且响应正常。

**启用前置条件**（任一不满足都不得启用）。仓库中开关默认为 `off`：Nginx 直接读取仓库内的配置文件，拉取代码并重启 Nginx 不会自动切换，需由运维在局域网服务器把 `$xinshi_cloud_read_split` 改为 `on`：

1. 局域网与云端运行同一 Git 提交，避免前端拿到不同版本的接口结构。
2. 局域网签发的令牌能通过云端鉴权：在局域网服务器设置当前进程环境变量 `LAN_PERFORMANCE_TOKEN` 后执行 `tools/probe_lan_performance.py --with-lists`，两个 origin 的 `session` 用例均须返回 200。`SECRET_KEY` 不一致时云端会返回 401，前端会把用户登出。密钥只通过受保护渠道统一，不写入文档或仓库。
3. 上游证书信任文件 `E:\xinshi_system\.conda_env\Lib\site-packages\certifi\cacert.pem` 存在（httpx 依赖的 certifi 公共 CA 包）。该文件在配置加载时读取，**开关为 `off` 时也必须存在**，否则 `nginx -t` 失败；因此更新本配置后务必先执行 `nginx -t`，通过后才能重启 Nginx。
4. 局域网服务器能直连 `43.132.156.72:443`。

**切换与回退**：备份当前 `nginx-lan.conf`，把开关改为 `on` 后，按上一节方式执行 `nginx -t` 并通过 `XinshiLanProductionFrontend` 计划任务重启 Nginx；局域网后端与云端均无需重启。回退时把开关改回 `default off;`，普通 GET 查询恢复到本机 8000，校验后同样重启 Nginx。云端网关不可连接或超时时，已分流的普通 GET 查询会自动回退本机（`lan-fallback`），但这不能替代上述回退步骤。

**实时同步**：每个后端各自维护 WebSocket。两端都启用下文的聊天 Redis 转发后，远端变更可走现有 WebSocket 送达；未配置 Redis 时，跨入口继续依赖补拉。云端 `/api/` 读取超时为 30 秒，超长查询应优先优化 SQL。

### 会话功能双端发布与验收

标注群刷新和消息统计使用 POST 批量查询。阅读回执会写入阅读记录，讨论群偏好会更新已读位置、置顶或收藏，二者均会推送事件。启用前核实两个入口的鉴权、云端 `backend-chat` 和跨主机 Redis 转发。用隔离测试会话核实回执、偏好和未读计数在两端一致。网关故障时 `cloud_chat` 直接返回错误，不向本机重放。通用开关关闭不会撤销这些规则，回滚需恢复发布前的网关配置并重新校验加载。

2026-11-25（香港时间）从 PC 固定两个入口的目标地址进行无登录凭证探测。局域网入口的会话目录和历史目录返回 `X-Xinshi-Api-Route: cloud`。私聊的时间线、群组信息、消息历史及发送路径，以及讨论群消息与群组信息、标注群时间线、笔译群消息、主题和提及列表，实测均返回 `lan`。私聊发送路径的探测未携带登录凭证和消息正文，返回 401。现场网关存在与仓库通用分流模板不同的路由规则，发布时应保留现场配置并以实际响应头复核。

| 使用入口 | 会话请求执行位置 | 发布验收 |
| --- | --- | --- |
| 云端 HTTPS | 云端后端 | 发布云端后端和前端，验证目录限流、消息发送、WebSocket 推送。 |
| 局域网 HTTPS | 标注群和讨论群收发、确认、目录、心跳及通知查询等按上表走云端。私聊和笔译群发送、文件传输入口及 WebSocket 仍走局域网 | 核对各接口的路由头和访问日志上游，验证跨端推送、共享目录和附件。 |

- 上述新增分流在通用开关关闭时仍生效。按请求方法和路径分别统计，避免将同一路径的消息读取与发送合并。确认与取消确认分别检查 PUT、DELETE。发送超时后核对原 `client_message_id` 对应的消息，避免生成新 ID 重复发送。
- 心跳使用共享数据库租约，在线查询还读取本机 WebSocket 连接。验收时核对桌面端上线、离线和跨端状态，验证通知列表、未读数和本机标记已读保持一致。分别观察云端业务后端的通知耗时和聊天后端的排队耗时。

- 会话发送预留名额和目录并发限制按后端进程生效，两个后端都需要加载新代码。云端网关现有的目录并发限制适用于两个入口汇入云端的目录请求。超额目录请求应返回 429 和 `Retry-After`。局域网本地执行的发送请求依赖局域网后端的发送名额。
- 发布后使用授权测试会话分别验证同入口实时收发和跨入口可见性，检查发送、编辑、撤回、已读以及断线恢复。跨入口补拉通过共享数据库进行，应单独记录接收延迟。测试附件应使用已授权的测试文件。
- 分别采集两个入口的目录 429、发送 503、发送耗时和接收延迟。按局域网响应的 `X-Xinshi-Api-Route` 区分上游；本机隔离压测的发送耗时只作为应用回归基线。

### 跨端聊天 Redis Pub/Sub

- 云端和局域网后端使用同一受控 Redis 地址及同一 `CHAT_REALTIME_CHANNEL`。在各端受保护的运行时环境配置 `CHAT_REALTIME_REDIS_URL`，跨主机使用受控网络和证书校验的 TLS（`rediss://`）。云端 Compose 从环境注入配置，局域网后端从自身运行环境读取。不同环境使用独立频道，凭据只写入受保护配置。
- PostgreSQL 事务提交成功后，应用通过有界后台队列发布会话类型、记录 ID 和目标用户等实时提示。浏览器通过原鉴权 API 读取消息正文和历史。站内一般业务通知仍使用各自的推送流程。
- Redis 异常时，消息接口继续保存和返回。浏览器重连或 Redis 重新订阅后主动补拉，周期兜底仍可工作。需要停用时在两端留空 `CHAT_REALTIME_REDIS_URL`。该功能无需数据库结构迁移。
- 本机集成测试使用独立、仅监听回环地址的 Redis，设置 `CHAT_TEST_REDIS_URL` 后用项目虚拟环境运行 `tools/run_chat_phase_one_tests.py tests/test_chat_realtime_bus.py -k chat_relay`。测试启动临时 PostgreSQL 和两个本机后端实例，覆盖两向推送、目标用户隔离与游标补拉。

## 开拓须知附件存储

局域网入口将开拓须知附件的列表、上传、下载和删除统一转发至云端，由云端校验用户凭证及业务权限，并读写 `PROJECT_NOTICE_UPLOAD_DIR/development` 持久化卷。云端不可用时请求直接失败，以免文件重新分散。公告正文和其他板块附件继续走原有路由。

云端网关和前端代理需同时为上传接口保留 `22m` 请求体上限，后端继续执行 20 MB 文件上限。迁移局域网历史附件时按数据库 `storage_name` 和 `file_size` 核对，保留记录 ID，复制前后验证 SHA-256，同名内容不一致时停止覆盖并核查。局域网原件保留为迁移备份。

## 公网生产 HTTPS 入口

公网生产环境的正式入口为 `https://www.oa.xinshify.com.cn/`，阿里云公网 DNS 使用 A 记录
`www.oa.xinshify.com.cn -> 43.132.156.72`。局域网入口继续使用
`https://oa.xinshify.com.cn/ -> 192.168.31.144`，不要覆盖现有 `oa` 记录，以免公网与内网环境
互相影响。

公网 HTTPS 由 Compose 服务 `https_gateway` 提供。该服务监听宿主机 443 端口，再反向代理到
Compose 网络中的 `frontend:80`；原有 `http://43.132.156.72:3000/` 暂时保留为故障排查入口。
配置文件为 `deploy/nginx-cloud-gateway.conf`，服务定义位于
`deploy/docker-compose.cloud.yml`。证书与私钥保存在云服务器仓库外：

```text
/etc/xinshi/certs/oa.xinshify.com.cn.pem
/etc/xinshi/certs/oa.xinshify.com.cn.key
```

私钥权限必须保持为仅 root 可读，不得把证书私钥提交到 Git。更新网关配置后，先在云服务器
`/home/ubuntu/apps/xinshi_system/deploy` 中校验 Compose 配置，再只更新网关服务：

```bash
sudo docker-compose --env-file ../.env \
  -f docker-compose.cloud.yml \
  -f docker-compose.cloud.local.yml config --quiet

sudo docker-compose --env-file ../.env \
  -f docker-compose.cloud.yml \
  -f docker-compose.cloud.local.yml up -d --no-deps https_gateway
```

部署后至少验证 HTTPS 页面、`/api/auth/session` 以及 WebSocket 握手路径。证书续期时只替换
仓库外的 `.pem` 和 `.key` 文件，并重新创建 `https_gateway` 使新证书生效。

`XinshiDebugBackendInteractive` 调用 `deploy/start_backend_interactive.ps1`。脚本默认使用本机 `.venv\Scripts\python.exe`；明确维护仍使用 Conda 的旧服务器时，任务参数须指定 `-PythonPath '.conda_env\python.exe'`。脚本会在启动
Uvicorn 前最多尝试 24 次、间隔 5 秒，只读检查实际 UNC 目录（文件系统调用耗时另计）；
只有验证成功才会启动后端。服务器重启后仍必须先建立 `Administrator` 交互式控制台会话，
旧服务器未配置自动登录；无人登录时交互式后端任务不会启动，也不得改用 Session 0 绕过此限制。

## 沟通图片云端统一存储

- `CHAT_STORAGE_MODE=local`（默认）：使用 `CHAT_UPLOAD_DIR`；云端保持该模式及现有 Docker 持久化卷。
- `CHAT_STORAGE_MODE=remote`：局域网经 HTTPS 转发上传和读取，必须配置 `CHAT_REMOTE_ORIGIN=https://www.oa.xinshify.com.cn`。源站只能为 HTTPS origin，不含路径、查询参数或凭据。
- 转发携带用户原登录凭证，不跟随重定向、不使用系统代理、不退回本地存储。切换前必须验证局域网签发的令牌能通过云端 `/api/auth/session`；签名配置统一后，原局域网登录可能需要重新登录。密钥由有权限的运维人员通过受保护渠道配置，禁止写入文档和提交。
- `CHAT_UPLOADS_PAUSED=true` 可临时禁止本机附件上传（环境变量修改后需按对应环境规范重启）。日常必须为 `false`；维护不影响已有图片读取。
- 两层云端 Nginx 的附件上传路径均设 `client_max_body_size 12m`，后端仍执行单张 10MB 限制。前端上传/读取超时 60 秒，远程连接超时 5 秒、读写超时 45 秒。
- `tools/chat_image_inventory.py` 只读输出附件记录及文件大小/SHA-256。合并文件时保留 `storage_name` 和附件 ID；同名不同哈希禁止覆盖，复制后再次盘点。局域网原图作为迁移备份保留。
- 云端前端可采用 `deploy/Dockerfile.frontend-prebuilt` 封装已在本机构建和预算校验通过的 `dist/` 与 `nginx.conf`；构建上下文必须保留旧哈希资源，切换前为旧镜像加备份标签，切换后重新加载 HTTPS 网关以更新上游地址。
- 回滚前端可使用旧镜像或旧入口文件；远程图片服务故障时禁止以自动恢复本地写入作为回滚方案，以免产生新的分散文件。

## 云端人才附件挂载检查

独立发布目录必须复用宿主机固定目录 `/home/ubuntu/apps/xinshi_system/data/talent_uploads`。重建业务后端前，按本次实际使用的环境文件及全部 Compose 覆盖文件展开配置。以下示例假定已设置发布所需环境变量并在发布根目录运行。

```bash
current=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data/talent_uploads"}}{{.Source}}{{end}}{{end}}' xinshi_prod_backend) &&
docker compose -f deploy/docker-compose.cloud.yml -f deploy/docker-compose.cloud.local.yml config --format json |
  python3 deploy/check_talent_mount.py "$current"
```

检查失败时停止切换。旧发布目录若已有新附件，保留两边备份，经授权后仅补齐缺失文件，同名内容不同的文件逐个核对，不覆盖。切换前防止并发写入并复查，切换后再次核对实际挂载源及新旧附件可读性。检查脚本只读，不复制文件。
