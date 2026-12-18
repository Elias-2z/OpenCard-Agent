# 测试与真实编译记录

## 2026-12-17 Mac 独立复现、新输入与正式 CLI 验证

从 b9cc46b 独立接手，锁定 Python/SDK 工具链准备及 doctor PASS。相关离线245 passed/5 deselected，固定响应实编1+4 passed；两个新的模拟输入经独立消费项目的 submit --data-file → get → advance → get → export-bundle 完成真实生成，七份新包 integrity PASS。每个真实任务2次 Flash 调用，合计4次/21783 tokens；技能宿主四处 skills/list 均发现一份启用的repo Skill，无 turn/start。Ruff/Mypy通过，无业务代码修改。

首次中文输出路径造成五项固定响应构建FAILED，原日志与任务保留；改用英文路径创建新任务后通过。新输入的预览、视觉、人工评审和设备运行保持NOT_RUN，不借用Windows已人工通过的12图。细节、任务ID、模型记录、路径限制及包位置见 [Mac复现报告](MAC_REPRODUCTION.md) 与 [机器记录](MAC_REPRODUCTION_RESULTS.json)。


## 2026-12-17 用户人工评审通过登记

用户本轮明确声明：“修复后的预算和运动截图人工评审通过，请登记结论，更新交接记录和交接包，并提交 Git Commit。仍然全程后台操作，不开窗口。”据此新增人工声明证据及12条逐图 manual / visualStatus PASS 观察，reviewer 标为项目用户，助手仅代录；记录时间为登记时间，不虚构用户实际看图时间。

| 最终矩阵 | requestId | 人工范围 | 汇总 |
|---|---|---|---|
| 预算断行修复回放 | req_5048c27759f3407d8c62838cf01c85cc | 2x2、2x4、4x4各最小/默认视口，6图 | planned6/rendered6/passed6，PASS |
| 运动R2真实模型 | req_cc0986488e9e49ed9f78d995b581290c | 同上，6图 | planned6/rendered6/passed6，PASS |

每条人工观察绑定原 PNG SHA-256、原输入、受控源码和目标视口；用户声明原文及登记依据以 raw_log 接受凭据分别保存在证据库和任务库，随后通过既有 attach-preview 追加人工附件。人工通过只覆盖这两个最终矩阵，不覆盖旧预算6图；旧预算2图数字拆行的FAIL更正、此前render NOT_RUN与助手PASS均保留，不能改写成全部历史通过。

本次没有调用模型、编译、重新采图或修改代码。登记前后核对任务状态、checks、已预留预算、模型报告哈希、生产manifest字节及HAP哈希均未变化。checks.preview 与 device_runtime 的历史 NOT_RUN 仍保留，人工视觉结果在独立附件中为PASS，二者不能混写。

最终人工记录保存于 `D:/Doc/OpenCard-Toolchain/dev-budget-fixed-preview-1217/` 和 `dev-activity-preview-1217/` 下的 human-review.json、human-selection.json、human-reviewed-task.json 及新增 evidence-human-reviewed.zip；此前 evidence-reviewed.zip 等旧文件保留。两份新包通过独立 verify_bundle 校验。机器索引已更新为所选12图 independentHumanStatus=PASS，旧预算矩阵仍保持此前结论。

两份新人工包均含45个已登记产物、3份预览附件报告，保留初始待审、助手复核和本轮人工通过三阶段。人工报告各 planned6/rendered6/passed6，FAIL/BLOCKED/NOT_RUN均为0；这不改写旧预算另一任务的失败结论。声明原文和人工记录文件随新版增量交接包一并交付。

本次验证重点为已接受凭据、原图/源/输入hash、人工附件汇总、产物导出和新交接包完整性，不重跑上一阶段106项代码回归与SDK实编。设备运行、独立机器、其它数据/字体和宿主隐式路由仍未验证。

## 2026-12-17 独立项目、运动真实模型与 SDK 采集（人工登记前历史记录）

本轮接续 ecdb537，仍限静态 JSON 和 Skill，不含动态刷新、自动宿主集成或 App 改造。独立项目复用已有任务，运动单独提交；每个真实任务最多 2 次调用、360 秒活动时间，实际每次 attempts=1。使用已授权的原有进程凭据，未复制到仓库或日志。

| 任务 | requestId | 模型 / 构建 / 包 | 说明 |
|---|---|---|---|
| 独立项目预算 | req_72e9a7f18764458ab1895d5a47502d7f | 2 次真实调用 / PASS / integrity PASS | 从消费项目 app 子目录推进原 RECEIVED 任务，三规格 COMPLETED；10812 tokens |
| 运动 R1 | req_82323431e1154b9e986d8ea85ca2706f | 2 次真实调用 / NOT_RUN / 未导出成功包 | WAITING_INPUT，横卡预计143.2vp超过132vp；10958 tokens |
| 运动 R2 | req_cc0986488e9e49ed9f78d995b581290c | 2 次真实调用 / PASS / integrity PASS | 三规格 COMPLETED，2x4与4x4均为 line_chart；10948 tokens |
| 预算显示修复后新模型任务 | req_1f0d6904fb2c400bb5e60559a7c10e64 | 2 次真实调用 / NOT_RUN / 未导出成功包 | WAITING_INPUT，模型重复金额明细使横卡预计147.2vp；12030 tokens，未反复重试 |
| 预算显示修复回放 | req_5048c27759f3407d8c62838cf01c85cc | 2 个 test 回放响应 / PASS / integrity PASS | 使用首项真实模型已接受的候选输出，付费调用0，三规格 COMPLETED；不是新的真实模型验收 |

本轮共 8 次真实 DeepSeek 调用，均 tool / SUCCEEDED，共44748 tokens；另有回放任务的2次 test 预算预留。两个 WAITING_INPUT 保留，未重置预算、删除任务或放宽容量。独立项目目录为 `D:/Doc/OpenCard-Toolchain/developer-consumer-1217/`，原任务库为 tasks，新模型停止记录为 tasks-r2，确定性修复回放为 tasks-replay-fix。运动记录分别位于 `developer-live-activity-20261217/` 与 `developer-live-activity-r2-20261217/`。

运动 R1 的模型把仅小卡必显的今日值、目标扩展到了三个规格，造成原生趋势不适用。已明确外部字段非空 requiredIn 的尺寸分配提示，不再默认扩展；保持所有字段、真实值、原标签和用户要求，R2 保留小卡6200步/目标8000步，横卡、大卡绑定原历史序列5100、7300、6200，日期依次12月15/16/17日。小卡为文字，另外两规格为真实折线。

### 预算小卡评审更正与修复

首轮六视口 SDK 图已真实采集。助手最初将分母跨行作为限制后判通过，用户随后提供同组总览，进一步检查确认2000被拆为2与000，应判可读性失败。已追加更正报告（planned6/rendered6/passed4/failed2/status FAIL），保留最初 NOT_RUN、过宽的 PASS 和更正 FAIL，不能只选择早先 PASS 交付。

修复限于外部进度的2x2文字回退：在斜线之后显式换行，保持每个数量完整，例如 `1280/\n2000元`。容量估算与 ArkTS 发射使用同一 formatter，原始样值不改，横卡、大卡原生进度不变。回归断言实际生成源码中的断行，回放原成功模型输出后真实编译通过；独立结果和后续截图使用全新请求/快照身份，不能挂回旧任务冒充其成功。

### 后台采集、关联与评审边界

复用现有 SDK 隐藏图像流采集实现，补齐仅预览副本的 @Preview 注解及确定性尺寸播种。attach-preview 从生产源码重新推导两种允许副本的 SHA-256，任意源修改、错误输入、错误目标仍拒绝。增加 `scripts/developer_preview.py`，无模型调用、IDE、模拟器或桌面控制。具体执行见 [ACCEPTANCE.md](ACCEPTANCE.md)。

SDK 使用 API20、中文、浅色、dpi160和默认字体；每任务计划6个真实目标：2x2为132×132/140×140，2x4为285×132/300×140，4x4为285×293/300×312vp。每图保留 LoadDocument 原始流、PNG、源码和输入hash、视口、时间、编译及 PreviewBuild 日志。初次关联 visualStatus=NOT_RUN；助手逐图看图后的结论另行登记，标明 assistant，不等于独立人工签字。checks.preview 和 device_runtime 保持既有 NOT_RUN，附件汇总单独报告。独立人工结论尚未收到，保持 NOT_RUN。

产物目录为 `dev-consumer-preview-1217/`（旧预算，含更正失败）、`dev-activity-preview-1217/`（运动）和 `dev-budget-fixed-preview-1217/`（预算修复回放），均位于 `D:/Doc/OpenCard-Toolchain/`。各目录的 capture-state.json、registry、selection、独立证据 ZIP、原图与评审记录供逐项复核。截图不能代替长文本/空数据、其它字体、设备运行、独立机器或宿主隐式路由验收。

最终累计采集18张真实 SDK 图。当前选定矩阵为运动R2和预算修复回放，各 planned6/rendered6/助手passed6/status PASS，合计12图；旧预算6图保留并以追加更正后的4通过/2失败为当前结论。每组先前render已完成但visual NOT_RUN的报告仍保留，不能把它们删除后只呈现PASS。最新两个 evidence-reviewed.zip 均通过 verify_bundle，每包37个已登记产物；旧预算 evidence-corrected.zip 为44个产物，完整性PASS不改变其视觉FAIL。独立人工签字仍为NOT_RUN。

机器可读索引见 [ACCEPTANCE_RESULTS.json](ACCEPTANCE_RESULTS.json)，包含任务、实际调用、截图输入/源码/图片hash和当前矩阵结论。总览 overview.png 是便于查看的排版，原始登记图仍是各 capture-*/capture.png，二者不混用。

### 本轮回归

修复后接口、static、reading_progress、entries、trend_preview、trend、target_roles、SDK流协议、预览副本组合回归 **106 passed，6 deselected**。其中5个既有 SDK 用例已于前轮实编通过，1个符号链接权限用例未在此组执行。另一次预览/关联组合为 **43 passed，1 failed**，失败为既有 test_bundle_refuses_overwrite_and_missing_hap 创建符号链接触发 WinError1314，未放松断言或冒充通过。修改的5个源码文件及验收脚本 Mypy 通过，所有修改 Python 文件 Ruff、Git空白检查通过。

## 2026-12-17 真实 DeepSeek 预算验收

用户指示复用此前保存的配置后，读取既有凭据至任务子进程环境，未写入仓库、命令参数或日志。使用仓库合成预算样例，经正式 CLI submit --data-file → advance → get → export-bundle。两轮任务各限 2 次模型调用、360 秒活动时限，均完成三规格源码和真实 API 20 构建。两轮是独立任务，首轮产物和预算没有重置。

| 轮次 | requestId | 状态 / 构建 / ZIP | 实际模型调用 | token 总量 | 组件结果 |
|---|---|---|---|---|---|
| R1 | req_4a16f6250b3144f6a82da1efaf98ffa4 | COMPLETED / PASS / integrity PASS | deepseek-flash，2 次，均 tool / SUCCEEDED / attempts=1 | 11159 | 三规格文字，发现多项金额明细的选型缺口 |
| R2 | req_d2b845e8e2454de1abb87ec8d5b2c426 | COMPLETED / PASS / integrity PASS | deepseek-flash，2 次，均 tool / SUCCEEDED / attempts=1 | 10987 | 2x4、4x4 为 native_activity_progress；2x2 为文字 |

R1 的输入值和尺寸约束均正确，但原生外部进度仅接受单个补充字段；保留月份、已支出、预算时会回退文字。修复为保留全部已绑定的字段标签和值，再沿用原有最小视口与文字容量校验选择组件，超出容量仍回退。新增回归覆盖横卡的月份和支出、大卡另含总预算，断言源码保留全部明细及小卡容量回退。最新定向离线 external_data、static、reading_progress、entries、trend_preview 为 **71 passed，6 deselected**（五项既有 SDK 用例已另行通过，一项 Windows 符号链接权限测试未运行）。修改文件 Ruff 和 reading_arkts.py 的 Mypy 通过。

R2 业务值为 12月、1280 元、2000 元、1280/2000元；规范化来源仍为 sample / 开发者静态样例 / refresh=none。月份必显于横卡和大卡，进度三规格必显。任务包含 2x2、2x4、4x4，两个模型记录均为真实 tool，而非固定替身。每份 evidence.zip 均含 9 个已登记产物，通过独立 verify_bundle，构建为 PASS，preview 和 device_runtime 均为 NOT_RUN。此结论不包含 SDK 截图、人工视觉或设备运行。

产物目录：`D:/Doc/OpenCard-Toolchain/developer-live-budget-20261217/` 与 `D:/Doc/OpenCard-Toolchain/developer-live-budget-r2-20261217/`。各目录包含 submitted.json、advance.json、final-task.json、verification.json、evidence.zip；模型审计、源码及构建日志在 requests/<requestId>/flow/。R2 证据包 SHA-256 为 `fb9d353fbb996366d212b8a445b224b1db67c3dfc0988b44f4823d440a3f00b3`。

下一项为这些外部数据任务的 SDK 截图与人工评审，另外运动样例的真实模型趋势选型、独立机器及设备运行仍待验证。Windows Skill 的界面选择和隐式路由未验收，独立消费项目此前提交的任务仍为 RECEIVED；不得用本次仓库预算任务替代该项目的生成验收。

## 2026-12-17 Windows 实编接续

本轮基于 `5e7b835` 的独立 `feature/developer-data-interface` 工作树。工具链探测 PASS，使用 DevEco 6.1.0.860、OpenHarmony API 20 / SDK 6.0.0.47、Hvigor 6.23.7、Node 18.20.1、Java 21.0.8 和 Python 3.11.18。

首次课程任务 `req_5bcebf2df33b4fc683d02b9eb33b94a6` 的 Hvigor 已编译成功，但旧快照校验先递归 SDK 缓存再过滤，遇到 Windows 深层缓存路径的 FileNotFoundError，任务被保留为 FAILED。现改为遍历前剪枝，只跳过原有构建目录和本地 SDK 配置，源码文件集合、路径和 SHA-256 校验继续执行。回归测试明确禁止进入 SDK 缓存目录，仍检查新增源码拒绝。

修复后使用全新目录执行原有 requires_sdk 用例。五例均为两个本地固定响应，模型记录 SUCCEEDED / execution_kind=test；每例预留 2 次，实际付费模型请求为 0。

| 样例 | requestId | 状态 | 实际 SDK 构建 | 证据 ZIP |
|---|---|---|---|---|
| course | req_cf53372376e54134a5661ea7d928904f | COMPLETED | PASS | integrity PASS |
| budget | req_595169f1e92e453a914bbdae3a11a5ee | COMPLETED | PASS | integrity PASS |
| project | req_65ebd2c9a9314c1b9fde3238708ebb8e | COMPLETED | PASS | integrity PASS |
| activity | req_d1bb21f60cdb44c8a63ada45c4df7f0e | COMPLETED | PASS | integrity PASS |
| todo | req_644aefe96a154f9aa01d9c7a38e100c5 | COMPLETED | PASS | integrity PASS |

五份包均经 verify_bundle 独立校验。CardSpec 包含 2x2、2x4、4x4，HAP 包内元数据均为 API 20、compileSdkVersion 6.0.0.47。HAP 是未签名调试包。此次外部数据样例没有新增 SDK 截图、视觉通过或设备运行证据。

产物保存在 `D:/Doc/OpenCard-Toolchain/dev-sdk-course-fixed/` 和 `D:/Doc/OpenCard-Toolchain/dev-sdk-remaining/`，各用例的 `<case>/evidence.zip` 内保留输入、规格、源码、构建证据和 HAP。完整路径、包摘要和任务检查项登记在 `D:/Doc/OpenCard-Toolchain/developer-sdk-validation-20261217.json`。首轮失败保存在 `dev-course-1217/`。

定向离线回归覆盖 external_data、static、reading_progress、entries、trend_preview，共 70 项通过。5 个 SDK 参数用例在这组命令中排除，已另行全部实编通过。另 1 个依赖符号链接创建权限的用例因本机权限限制未运行，保留测试原断言。Ruff 和 Mypy 通过本轮修改的 Python 源码，Git 空白检查通过。

### Windows Skill 与独立项目

根目录跟踪的 Git 符号链接在本机被检出为普通文本，首次 skills/list 从仓库根、backend 均发现 0 个 opencard-agent。新增 `scripts/install-project-skill.ps1` 后，在根 `.agents/skills/opencard-agent-windows` 创建目录联接，源仍为同一份仓库 Skill。入口由 Git 忽略，不修改原跟踪链接或用户全局配置。脚本已重复执行验证幂等。

使用本机 codex-cli 0.155.0 的真实 app-server，仅发送 initialize、initialized、skills/list（forceReload），两处均恰好发现 1 个 scope=repo、enabled=true 的 opencard-agent，无相关解析错误。没有创建模型会话或发送 turn/start。过滤后的记录在 `D:/Doc/OpenCard-Toolchain/developer-skill-discovery-1217/`。

独立测试仓库 `D:/Doc/OpenCard-Toolchain/developer-consumer-1217/` 使用自己的脱敏预算 JSON。其仓库根和 app 子目录均发现 1 个项目 Skill，正式 CLI submit --data-file 与跨目录 get 均成功，任务 `req_72e9a7f18764458ab1895d5a47502d7f` 为 RECEIVED，maxModelCalls=2、modelCallsReserved=0。此项验证发现和提交链路，界面选择、自动路由及真实模型生成待验收。

### 当阶段模型环境探测（后续已解除）

最初 require-model-key 探测为 BLOCKED，唯一问题码 MISSING_API_KEY，原因是执行进程未设置 DEEPSEEK_API_KEY。用户随后明确要求复用既有配置，两轮真实预算任务已通过，见本文开头；该旧探测不再是当前阻塞。

## 前一阶段记录

日期 2026-12-17。所用分支 `feature/developer-data-interface`，基线 `217d304`。

外部接入与进度、趋势、清单的定向回归共 51 通过、5 跳过。课程、预算、项目、运动、待办五例均使用两个固定响应，通过本地任务入口、需求与布局验证并获得三规格源码。构建状态为 `NOT_RUN`，任务因 `TOOLCHAIN_NOT_CONFIGURED` 停在 `BLOCKED_ENVIRONMENT`。五个真实 SDK 用例因为缺少工具链而跳过。修改的 Python 源文件通过定向 Ruff 和 Mypy。使用正式 CLI 提交预算样例后，`get` 返回同一请求，状态为 `RECEIVED`，模型预算消耗为 0。

生成记录中，课程使用文字布局。预算横卡和大卡使用原生通用进度，小卡因容量保留准确的文字金额。项目三个规格均使用通用进度。运动横卡和大卡使用折线，小卡显示今日与目标步数。待办横卡和大卡使用清单，小卡显示文字。这些是源码生成决策，组件视觉与实际设备显示尚待核验。

旧 CLI、任务服务及多规格流程定向回归为 170 通过、1 失败。更广的 Windows 离线回归为 768 通过、8 失败、2 跳过、6 排除。八个失败均发生于创建符号链接时，错误为 `WinError 1314`。排除项含五个真实 SDK 用例，以及已在定向回归失败的 `test_symlinked_control_paths_are_rejected`。九例均在基线 `217d304` 上复现相同权限错误，并在 WSL Ubuntu 的 Linux 文件系统创建测试链接时全部通过。最后补上的空数据回归已进入前述 51 项定向回归。

从 backend 运行：

```sh
uv run --offline --locked pytest tests/orchestration/test_external_data.py -q
uv run --offline --locked pytest tests/orchestration/test_external_data.py tests/generation/test_reading_progress.py tests/generation/test_trend_preview.py tests/generation/test_entries.py -q
uv run --offline --locked pytest tests/orchestration/test_cli.py tests/orchestration/test_service.py tests/orchestration/test_multisize_flow.py -q
uv run --offline --locked pytest -q -m 'not requires_sdk and not requires_model and not requires_previewer' -k 'not test_symlinked_control_paths_are_rejected'
```

第一条使用固定模型响应，仍经过真实的任务门禁、两个角色解析、CardSpec/LayoutSpec 校验和 ArkTS 工程生成。保留测试工作目录时使用 `--basetemp` 指向一个尚不存在的目录。任务证据位于用例下的 `requests/<request-id>/flow/`。

Windows 若使用非 UTF-8 的 Python 默认编码，可在当前终端执行 `$env:PYTHONUTF8 = '1'` 后复现本报告的测试。

本机已将五个模拟样例的输入、CardSpec、LayoutSpec、源码、展示审计、模型替身记录和任务状态保存到本机项目的 `runs/developer-integration-evidence-20261217/`。该目录另含 `toolchain-doctor.json`，记录此次探测失败原因。其他成员可用上述命令在各自的测试工作目录重新生成。

## 真实编译接续

本机环境探测为 `BLOCKED`，缺少 SDK 组件及 DevEco 配套的 Node、Java 和 Hvigor。未配置模型凭据。真实 SDK 编译、真实外部模型、视觉验收和真机运行均待验证。

由已有工具链的成员从 `backend` 执行。先将 `OPENCARD_DEVECO_CONTENTS`、`OPENCARD_SDK_ROOT` 设置为本机绝对路径。使用已准备好的 Python 锁定环境。

```sh
uv run --offline --locked python -m opencard.execution.doctor --deveco-contents "$OPENCARD_DEVECO_CONTENTS" --sdk-root "$OPENCARD_SDK_ROOT"
uv run --offline --locked pytest tests/orchestration/test_external_data.py -m requires_sdk -k course -q --basetemp ./runs/developer-sdk-course
```

确认测试通过，任务为 `COMPLETED`、build 为 `PASS`，并保留用例目录内的 HAP、构建日志和 `evidence.zip`。用 `uv run --offline --locked python -m opencard.orchestration.bundle_cli <evidence.zip路径>` 复核交接包。去掉 `-k course` 并指定一个新的 `--basetemp` 可验证五例。固定响应实编与真实模型验收的记录分开保存。
