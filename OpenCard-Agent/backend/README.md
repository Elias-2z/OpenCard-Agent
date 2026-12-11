# OpenCard Agent 工作流执行基础

## 当前分支：账号与云端作品库

`feat/cloud-library` 基于 `feat/user-auth`，新增已完成任务的作品索引、补偿、认证查询、预览和源码下载。
作品接口及备份方式见[作品库实现说明](../docs/development/cloud-library-implementation-report.md)。
原生 App 账号服务与用户任务隔离详见
[实现与验收说明](../docs/development/user-auth-implementation-report.md)和
[TRD](../docs/superpowers/specs/2026-12-10-user-auth-trd.md)。

```sh
uv sync --locked --group dev
uv run --locked python -X utf8 -m opencard.api --project-root .. --state-root ../runs/user-auth
```

账号服务无需 SDK/密钥；缺少生成环境返回 503。旧匿名阅读生成接口已关闭，App 需要
更新到本分支版本。以下为既有工作流和历史阶段说明。

需要Python 3.11和uv。下列离线检查无需鸿蒙SDK或模型密钥；任务/产物登记使用内置SQLite，无需额外数据库服务。真实生成后的构建需要SDK，真实模型调用需要凭据与预算。

最新状态（2026-11-17）：三规格静态Column/Text任务链已有离线响应与真实编译证据，普通数据任务六视口通过；已新增独立环境探测、完整交接包和离线完整性核验。当前407项测试、Ruff/Mypy通过；历史18例仍16通过/2失败。使用入口见[工作流说明](../workflows/card-generation/README.md)。下方按开发阶段保留历史记录，准确续接以[PROGRESS](../docs/PROGRESS.md)为准。

```sh
cd OpenCard-Agent/backend
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked ruff check src tests
uv run --locked mypy src
uv run --locked opencard card-spec ../schemas/examples/v0.1/card-spec.json
```

首次同步会下载本项目依赖到 .venv；版本固定在 uv.lock，不修改全局Python环境。

## 当前实现

- 11份原始Schema中的10种独立契约（common是引用库）可离线结构校验。
- 全部10种独立契约返回Pydantic强类型对象；message以kind区分六种信封，Message.root是具体消息，序列化仍为扁平信封。
- 严格JSON入口拒绝重复键、NaN/Infinity、非法UTF-8、超过2MiB输入和超过64层嵌套。
- 稳定UTF-8序列化，以及opencard命令行检查入口。
- `check_layout_coverage`：尺寸集合、实际字段绑定、进度字段顺序、必需信息、容器假覆盖和省略规则。
- 上一轮代码验收222项测试、Ruff与Mypy通过；本轮文档更新没有重跑测试。

## 公开入口与范围

`opencard.contracts.parse_contract(kind, raw, schema_dir=None)`：kind使用Schema文件名前缀，例如card-spec；可显式注入Schema目录。默认从已安装wheel内资源或源码相对位置读取，不依赖当前工作目录。不为解析引用联网。

`serialize_contract(value)` 按实际字节生成可哈希JSON；它不接受/登记正式产物，不证明语义合法。

`opencard.validation.check_layout_coverage(layout, card)` 返回公共Issue列表（含稳定ID、fingerprint和字段位置）。它是M02局部纯函数，不是完整check_layout；尚未实现能力准入、全部字段/派生语义、资产安全、源码与证据核验。不要将其空错误列表直接当产品PASS。

## 现有执行链与后续开发

已落地公共Issue/CheckResult、稳定诊断工厂，以及M03首批ArtifactDraft/StoredArtifact/RuntimeContext/PortError和ArtifactStore端口。FileArtifactStore已实现put_proposed/read_verified/set_decision，包含请求隔离、不可变文件、SQLite事务登记和哈希验证；EventStore的append_event/read_events及NewEvent/EventRecord/EventPage也已落地；BuildRunner已落地，ModelClient及需求/布局角色现已实现；持久任务服务和登记/导出已实现，完整信封调度及澄清/修复恢复仍待实现。RuntimeContext保留任务身份和根路径；新增RunContext提供单次构建取消/截止时间。源码快照、最小工程生成和真实构建链也已落地。后续按A0～A6补目标约束、多规格生成、真实适配矩阵及Skill薄封装，不重做存储与构建基础。

已实现首版确定性工程生成（固定specs，2×2 Column/Text），已有DeepSeek调用适配器和需求/布局角色，尚无网页API服务或修复循环。离线测试不等于实际构建/预览证据；已有真实构建记录见下文，新卡片预览仍未执行。设计与分工见[开发指南](../docs/development/README.md)。

M03使用方式、状态规则、恢复边界及测试范围见[存储实现报告](../docs/development/artifact-storage-report.md)。SQLite只用作本地索引，无额外服务依赖。

事件日志与游标：`FileEventStore`提供请求内追加、幂等检查、分页和JSONL镜像恢复。使用说明与未实现的整流程恢复边界见[事件存储报告](../docs/development/event-storage-report.md)。

工作流决策使用`FileDecisionJournal.commit_decision`，在同一事务内更新产物状态并登记事件；普通append_event不再接受decision。重试和兼容边界见[原子决策说明](../docs/development/atomic-decision-report.md)。

首条生成链已实际编译PASS，见[生成与构建报告](../docs/development/generator-report.md)。新生成卡片尚未预览或运行在设备上。

已提供一条命令生成并实际编译：`python -m opencard.bootstrap`；独立构建入口为`python -m opencard.execution.cli`。参数、真实PASS证据和限制见[构建器报告](../docs/development/build-runner-report.md)。无需依赖大模型即可复现完整静态生成/编译流程。

DeepSeek入口：`python -m opencard.model_flow`。需要在运行命令的同一终端设置`DEEPSEEK_API_KEY`；[配置、调用预算与验证状态](../docs/development/deepseek-report.md)。已完成一次真实deepseek-flash需求→布局→生成→OpenHarmony API20编译测试，结果PASS；新卡片预览NOT_RUN。密钥未保存在项目中，后续运行仍需自行配置。

任务入口：`python -m opencard.orchestration.cli`，支持submit/get/advance/cancel/history/recover。submit不调用模型，advance才执行；已认领任务不自动重放。用法、状态、预算和当前限制见[任务生命周期报告](../docs/development/task-lifecycle-report.md)。TaskService端口位于contracts.tasks，ports重导出；没有HTTP服务。

正式产物接线已完成：TaskView.latestArtifacts从M03接受状态与原子凭据重建，规范引用连接到正式profile/CardSpec。任务CLI新增events/export，支持源码ZIP和已完成任务HAP，读取时校验hash，导出不覆盖已有文件。用法见[登记与导出报告](../docs/development/registered-artifacts-report.md)。这仍不是完整Agent消息调度或HTTP服务。

## 显示目标输入（A1首批接线）

任务CLI的submit支持`--display-targets examples/display-targets-2x2.json`（以backend为当前目录），将已声明目标持久化并传给需求/布局两角色。旧命令不带该参数仍可运行。当前只接受OpenHarmony API20的2×2 Previewer目标声明，不表示已执行预览；说明和本轮255项测试结果见[接线记录](../docs/development/display-target-integration-report.md)。

## 固定输入多规格生成（A2）

确定性生成/构建入口现支持2×2、2×4、4×4的Column/Text布局变体；完整工程与真实构建证据见[三规格报告](../docs/development/multisize-generator-report.md)。任务CLI和模型提示仍只开放2×2，多规格视觉验收尚未完成。本轮259项测试、Ruff/Mypy通过。

## 人工截图登记（A3）

新增`python -m opencard.orchestration.preview_cli`，核对实际截图对应的源码/输入后，登记PNG、观察与原子接受凭据。默认视觉NOT_RUN，登记本身不判适配通过。用法与本轮281项测试记录见[截图登记报告](../docs/development/manual-preview-registration-report.md)。真实三规格预览仍阻塞，尚无新截图。

## A3场景矩阵准备

`python -m opencard.orchestration.suite_cli`可生成正常/长文本/空数据的独立工程及18项源码绑定案例。完全空白字符串快照现在使用布局的emptyState。实际三份构建PASS；长文本2×2预览存在截断，矩阵尚未通过。用法和证据见[场景报告](../docs/development/adaptation-scenarios-report.md)。

## 已登记适配报告

`python -m opencard.orchestration.report_cli`按同请求原子接受凭据复核观察与截图，再计算矩阵结论；新增rendered指标区分实际渲染和完整适配。当前6项有真实渲染证据，5项长文本失败。复算方法见[报告说明](../docs/development/registered-adaptation-report.md)。

## 有界正文修正候选

`python -m opencard.orchestration.text_repair_cli`可根据声明的视口提出一次LayoutSpec局部修正，保留原输入和字号；空间不足时输出诊断，不能自动判PASS。本轮较大规格正文经实际预览已完整显示，2×2仍未解决，见[修正报告](../docs/development/bounded-text-repair-report.md)。

## 显式显示目标的任务容量反馈

带displayTargets的任务现在在生成源码前检查文字容量估计。超预算或结构需要人工核验时进入WAITING_INPUT；可行的有限调整会保存审计记录并继续原构建门禁。等待任务不自动重放或恢复，旧无目标任务行为保留。范围及297项测试结果见[接线报告](../docs/development/task-text-capacity-report.md)。

## 生成源码的必需文字检查

模型工作流生成卡片后，在任务的 `flow/source-display-audit.json` 逐规格记录源码检查。报告列出已核对的必需纯文字字段，能定位缺失的值、共享值缺少区分标签和重复标题。出现问题时，报告也登记为 `raw_log`，可用任务 CLI 导出。源码检查独立于构建状态，专用渲染器会标为 `NOT_RUN`。文字是否截断或重叠仍需查看实际预览。

容量失败任务可用`retry-capacity <request_id> --description <精简描述> --idempotency-key <新键>`创建独立新任务，继承显示约束、能力快照与预算上限，创建时不调用模型。原任务与已用预算不变，新请求只有显式advance才执行；不支持一般澄清恢复或自动摘要。用法、幂等规则与311项测试结果见[容量重提报告](../docs/development/capacity-resubmission-report.md)。历史适配矩阵仍为16通过、2失败，不因提供重提路径变为PASS。

A4角色层已支持显式`requested_sizes`规划目标，需求/布局Agent共享显示约束并检查完整变体与必需信息。326项离线测试通过；三规格测试能力为内存测试快照，正式能力状态、任务和model_flow准入仍限2×2。具体范围与后续接线见[角色目标接线报告](../docs/development/agent-target-context-report.md)。未调用付费API。

2026-11-16：三规格任务/model_flow链已接通。使用`examples/profile-static-three-sizes.json`以及匹配的`--sizes 2x2 2x4 4x4 --display-targets examples/display-targets-three-sizes.json`显式提交；默认仍2×2，旧配置不自动开放新规格。337项测试通过，离线响应→真实SDK编译PASS。新任务预览NOT_RUN，真实三规格API验收未执行。完整命令与证据见[三规格任务报告](../docs/development/multisize-task-flow-report.md)。

static_type_v1分规格文字策略由Agent上下文、生成器与容量估算共用。2×2仍16/14/12fp；2×4为20/16/12fp，4×4为24/18/14fp且顶部对齐。空态也检查实际提示文字容量。340项测试、Ruff/Mypy及真实SDK编译通过；实际预览范围见[排版报告](../docs/development/responsive-typography-report.md)。旧源码的视觉PASS不自动适用于新字号。

任务入口新增`attach-preview <request_id> --evidence-root <路径> --selection <选择文件>`及`preview-reports <request_id>`。证据复制到任务内，输入/预览源/目标及接受凭据必须匹配；分母取全部任务目标，原source_build状态和预算不变。`get`返回`previewReports`，报告按现有`export`命令导出。仅支持单个生产数据案例，详情与353项测试结果见[关联报告](../docs/development/task-preview-link-report.md)。

## A6 工作流交接包

任务 CLI 新增 `export-bundle <request_id> --output <新ZIP路径>`，导出已完成任务全部接受版本；独立 `python -m opencard.orchestration.bundle_cli <ZIP>` 可在没有 SDK、密钥、原任务库的工作目录核验文件和报告内部一致性。原失败/部分报告保留，原任务、预算、源码ZIP及HAP不变。当前369项测试通过；真实28份产物交接与干净目录验证见[实现报告](../docs/development/workflow-bundle-report.md)，操作与复现说明见[工作流入口](../workflows/card-generation/README.md)。这不是重新构建、适配认证或完整Skill发布。

## A6 独立环境探测

`python -m opencard.execution.doctor --deveco-contents <Contents> --sdk-root <SDK根目录>`复用构建器的锁定版本探测，输出环境PASS/0或BLOCKED/2，始终保留编译/模型/预览/设备NOT_RUN。可选`--require-model-key`只检查配置存在，不验证API；不创建任务库或传入目录。当前407项测试、Ruff/Mypy通过。完整范围、实际三场景结果及未检查项见[环境探测报告](../docs/development/workflow-doctor-report.md)。

## A6 固定响应工作流复现

`python -m opencard.workflows.reproduce --project-root <仓库根> --output <新目录> --deveco-contents <Contents> --sdk-root <SDK根>`直接使用工作流示例和本地ModelClient实现，先环境探测再执行真实生成/SDK构建/交接。无提供商客户端或API调用，固定两次响应标test；原预算、接受凭据与真实构建门禁保留。395项测试、Ruff/Mypy通过；新任务实际构建PASS，预览/设备仍NOT_RUN。用法、失败处理及证据见[复现报告](../docs/development/workflow-reproduce-report.md)。

## 全局节点ID诊断

角色提示及发送示例已按整个LayoutSpec全局唯一规则修正。共享check_layout_identity返回重复与首次定义位置，角色在容量/生成前拒绝错误候选；model_flow保存并登记layout-id-diagnostics.json（raw_log），任务FAILED/DUPLICATE_NODE_ID，预算不重置。407项pytest、Ruff/Mypy通过；本轮无新API/编译，修改后真实模型表现尚未重验。见[修正报告](../docs/development/layout-id-validation-report.md)。
