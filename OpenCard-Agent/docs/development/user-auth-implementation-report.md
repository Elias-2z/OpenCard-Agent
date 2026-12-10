# 用户注册登录：实现与验收说明

日期：2026-12-10。分支：`feat/user-auth`。基线：`62a273c`（`codex/agent-output-diagnostics`）。
设计依据：[用户已确认的 TRD](../superpowers/specs/2026-12-10-user-auth-trd.md)。

## 1. 交付状态

已实现 Python 认证服务和原生 App 接入源码。注册、登录、退出和 auth-only 启动已通过实际 loopback HTTP 测试。App 新页面、真机/模拟器登录及桌面清理没有在本机执行鸿蒙编译或设备验收，状态为 **NOT_RUN**。

未安装鸿蒙 IDE/SDK、调用真实模型、部署公网或提交应用市场。原型 README 中 2026-11-27 的验收是历史证据，不能替代本次注册登录的验收。

## 2. 本次实现

- `auth/`：用户名规范化唯一约束、Argon2id 密码哈希、24 小时随机会话、token 哈希保存、当前会话撤销、SQLite 持久限流及有界哈希并发。
- `api/`：FastAPI/单进程 Uvicorn、受限严格 JSON、统一错误、loopback 启动、账号接口、最近任务、创建/运行/查询/取消、阅读结果和受控产物读取。
- `UserTaskGateway`：只从认证身份选择用户目录，每用户独立任务库及 M03 产物；跨用户可以使用相同幂等键。旧共享目录不迁移、不自动归属。
- 保留原任务预算、持久认领、不可变登记、源码/HAP 检查；只补原子新建标识及受控查询辅助方法，不修改 Agent Schema。
- 单服务实例和跨用户生成锁。同任务重复运行返回已有状态，其他任务占用时返回 429；实际工作和清理结束后才释放执行位。
- 旧 `opencard.mobile_preview` 启动命令转交统一服务，兼容 `--task-root` 参数别名；匿名 `/v1/reading-preview` 返回 410，不执行模型。
- 在现有 `examples/native-card-app` 增加 Login、Register、MySpace；复用原 Index 创作、阅读预览、PNG 和桌面卡片。
- App token 只在内存保存，重启需要登录；退出/401 清理会话，网络退出失败提供“仅退出本机”并说明服务端未撤销。
- `authEpoch` 拒绝旧响应并清理未完成请求上下文；桌面操作串行化，中性化队列等待在途刷新后写快照、刷新实例。账号退出/登录不等待该队列，创作和桌面应用保留清理屏障。旧 PNG 不删除。

## 3. 启动账号服务

PowerShell：

```powershell
cd C:\Users\Paul\OpenCard-Agent\OpenCard-Agent\backend
uv sync --locked --group dev
uv run --locked python -X utf8 -m opencard.api --project-root .. --state-root ../runs/user-auth
```

默认 `http://127.0.0.1:8812`，`GET /healthz` 返回进程存活状态。没有网页登录界面，用户界面在原生 App。

无需 SDK/密钥即可注册、登录、退出、查看个人任务列表；生成返回 503，不创建假任务或调用模型。真实生成由具备环境的电脑设置 `DEEPSEEK_API_KEY`、`OPENCARD_SDK_ROOT`、`OPENCARD_DEVECO_CONTENTS`；启动复用既有工具链预检，单纯存在目录不算环境就绪。

App 默认使用同一 loopback 地址；设备联调沿用 `hdc rport tcp:8812 tcp:8812`。正式部署需 HTTPS，并修改 `services/ApiConfig.ets` 的地址及 release 配置。当前源码保留 debug 配置，尚未接入发布流水线，不能直接上架。

状态位于 Git 忽略的 `runs/user-auth/`：`auth.sqlite3` 保存账号和会话，`users/usr_<id>/tasks/` 保存个人任务。请整体保留数据；删除认证库不能恢复原账号或自动接管旧用户目录。没有默认账号，首次使用自行注册。

## 4. 接口与行为

注册/登录均发送 UTF-8 JSON `{username,password}`；用户名 4～32 位 ASCII 字母/数字/下划线且不区分大小写；密码 12～128 个 Unicode 码点、UTF-8 不超过 512 字节，无控制字符。

登录返回 `accessToken`，后续携带 `Authorization: Bearer <token>`。不在日志、仓库或截图中保存真实凭据。

| 功能 | 接口 |
| --- | --- |
| 注册/登录 | `POST /v1/auth/register`、`POST /v1/auth/login` |
| 当前用户/退出 | `GET /v1/auth/me`、`POST /v1/auth/logout` |
| 最近任务 | `GET /v1/me/tasks?limit=20`，返回 nextCursor 可作为 before |
| 创建任务 | `POST /v1/tasks`，正文 `{description}`，必须带稳定的 Idempotency-Key |
| 执行/状态/取消 | `POST /v1/tasks/{requestId}/run`、`GET /v1/tasks/{requestId}`、`POST /v1/tasks/{requestId}/cancel` |
| 阅读结果/产物 | `GET /v1/tasks/{requestId}/reading-preview`、`GET /v1/tasks/{requestId}/artifacts/{artifactId}?revision=1` |

先创建取得 requestId，再执行。响应丢失后复用原幂等键或 requestId，不自动新建任务。失败/阻塞任务沿用旧认领及预算规则，不自动再次收费调用模型。完整作品库、版本管理和反馈尚未实现。

## 5. 验证

```powershell
cd C:\Users\Paul\OpenCard-Agent\OpenCard-Agent\backend
$env:PYTHONUTF8 = '1'
uv run --locked pytest tests/api -q
uv run --locked ruff check src tests
uv run --locked mypy src
uv build --wheel --offline
cd ..
node tests/native_auth_logic.cjs
```

已执行：

- 新增后端：32 passed、1 skipped。覆盖真实哈希、过期/撤销、持久限流、双用户 SQLite/产物隔离、幂等竞争、认领前重复运行及慢执行期间的身份查询和退出。
- 其中三个独立子进程测试覆盖新入口、旧 mobile_preview 命令及不完整 SDK 目录，在没有有效生成环境的进程内以实际 HTTP 完成注册、登录、身份查询、生成拒绝和退出。
- 客户端逻辑：11 passed。执行实际 `.ets` 服务及非渲染页面控制器源码，覆盖迟到 401、桌面刷新排序、旧排队写入、刷新失败计数、内存会话、网络失败复用任务、release 地址校验、缓存页面换号及持续未完成的清理。
- 一次现有任务服务和新 API 定向回归：80 passed、2 deselected；此后新增的两个并发用例及不完整 SDK 用例已包含在上述 32 项中。
- Ruff、Mypy（89 个源文件）通过；wheel 构建成功，安装到独立测试目录后新模块导入和包内 Schema 校验通过。

客户端测试要求 Node >= 22.13，使用类型擦除和平台替身，**不等于 ArkTS 编译、页面渲染或系统桌面验收**。

Windows 初始回归受 GBK 默认编码和自动 CRLF 转换影响，固定输入的字节/hash 引用失配。已使用 UTF-8 进程并恢复 Git 中原始字节，增加 `.gitattributes` 对固定文件的字节保留规则；基准源码和历史证据没有内容变更。恢复后构建/归档/预览关联定向回归为 47 passed、2 failed，两个失败均为无符号链接权限；失败集复验为 65 passed、1 failed，剩下的历史字号案例引用字节也已恢复。

原生控制器修复前执行的筛选回归命令：

```powershell
$env:PYTHONUTF8 = '1'
uv run --locked pytest -q --tb=short -k 'not symlink and not test_bundle_refuses_overwrite_and_missing_hap'
```

结果为 **647 passed、1 skipped、12 deselected**（470.71 秒），无失败。筛选排除了符号链接相关测试及其同名参数化分支；这不是未筛选全量通过。该回归早于第 8 节的修复和补测，修复后重新执行认证/API、客户端逻辑、Ruff/Mypy 和 wheel 检查，结果见第 8 节。最终 wheel 也重新构建、安装并验证通过。

本机创建符号链接报 WinError 1314，没有提权或开启系统开发者模式；相关检查需在有权限环境复验，不宣称未过滤全量通过。TestClient 当前依赖有 httpx 弃用提示，不影响上述结果。

## 6. 鸿蒙设备验收清单（待执行）

1. 在有工具链的电脑打开 `examples/native-card-app`，编译新增页面/服务，确认 ArkTS API 与目标 SDK 匹配。
2. 启动认证服务、配置端口转发，注册 A、登录、进入空间；核对重名、错误密码及返回键门禁。
3. A 联网生成，检查任务归属、三尺寸、本地预览、PNG、桌面更新；超时后复用原请求。
4. 退出 A 并核对桌面中性内容；登录 B 后看不到 A 的任务、书名或旧页面。
5. 分别在模型请求、桌面刷新期间退出/换号，验证迟到结果不会覆盖新账号。
6. 断网退出核对“仅退出本机”说明；重启 App 重新登录；服务端撤销/过期后不能继续访问。
7. 沿用原型限制：阅读卡实例共享当前账号最后一次主动应用的数据，本次不做每实例独立作品绑定。

## 7. 难点与边界

| 问题 | 本次解决方式 | 剩余边界 |
| --- | --- | --- |
| master 缺少后续成果 | 从包含原生 App 的完整分支建功能分支 | 不自行合并，集成由作者决定 |
| 本地工作流无用户身份 | 认证网关和每用户任务目录，保留已有产物事实 | 多机部署/云端作品库另行设计 |
| 生成耗时、重放和断网 | 创建/执行分离、持久幂等/认领、全局执行位 | 不做自动付费重试或分布式队列 |
| 换号后的旧界面和桌面 | epoch、清理回调、串行桌面操作及中性状态 | 系统刷新失败要提示，真实设备待验收 |
| Windows 字节与权限 | UTF-8、固定文件按原始字节保存 | 符号链接测试需权限环境复验 |
| 最终上架 | 保留原生 App 工程及 debug/release 地址边界 | 商用 SDK、签名、设备、HTTPS、账号运维和发布验收未完成 |

没有密码找回、账号注销、短信/华为账号、长期免登录和云端多设备同步；完整作品库、继续编辑/版本记录及反馈留在后续三项。

## 8. 提交 PR 前的复核

独立审查补上两项原生控制器问题，并经复审确认修复：

- 缓存页面返回：每次 onPageShow 重新校验账号与 epoch，退出立即清空缓存页面的私人字段，成功登录/退出后清除旧导航栈；创作动作自身也执行门禁。避免 Back 返回上一用户的卡片或将其以新账号应用。
- 持续未返回的桌面刷新：账号退出/登录和查看空间不再等待系统刷新；中性化队列和创作/桌面屏障仍保留，个人空间显示清理进度、阻止创作并提供重试。不会因为超时允许旧写入越过屏障。

新增真实 `.ets` 非渲染页面控制器测试覆盖缓存 Index/MySpace 和持续未完成的清理，客户端逻辑总计 11 passed；它仍不证明 ArkUI 渲染或 SDK 编译。
补测注册/IP 限流、成功登录预算、哈希并发饱和以及通过正式接受凭据读取成功阅读结果，最新认证/API 测试 32 passed、1 skipped；成功投影为显式测试数据，不冒充真实生成/编译。
Ruff/Mypy 和 wheel 构建重新通过。附加 Codex CLI 复核因认证不可用未完成；独立代码、原生和计划/覆盖审查已完成，未将 CLI 结果算作通过。
