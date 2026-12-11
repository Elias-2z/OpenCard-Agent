# 内部模块接口与前后端边界

状态：本文保留目标接口设计，其中部分已实现、部分仍是草案；不能整表视为现有API。当前精确签名以backend/src/opencard/contracts和各公开实现为准，差异需在对应任务中明确，不照抄文档覆盖已落地代码。对外JSON Schema仍为0.1.0。2026-11-12新增适配方向，下一步按[代码调整计划A0/A1](08-adaptation-code-change-plan.md)冻结最小增量。

## 1. 共同约定

- 业务校验失败以 `Issue` 返回；不把用户字段错误变成未知服务器异常。
- I/O/供应商故障使用定义好的 `PortError(code, message, retryable, details)`，由 M07 映射到既有 error/状态。details 不含密钥。
- 纯函数同步；LLM、构建、预览及流程推进使用 async。文件存储初期同步但受大小限制；M07/M08 必须在合适执行上下文调用，不阻塞 HTTP 主循环。
- 不用 `Any` 或任意 dict 作为所有模块的共同接口。业务实体使用已有契约模型；确需 JSON 时使用明确定义的 JsonValue 递归联合。
- RuntimeContext保留任务身份、输入版本与根路径；现有RunContext负责执行截止时间/取消，任务预算由任务服务持久管理。下表中目标接口需要核对实际实现，不为适配重复创建上下文。它不携带模型密钥，不允许 Agent 输出覆盖它。
- 模型输出是 proposed payload；ArtifactRef 的 hash、ID、revision 和路径由程序登记。程序内部候选对象不需要伪造 ArtifactRef。
- 同一进程同时只推进一个构建/预览任务；请求可排队。并行开发与产品运行并行是不同概念。

## 2. 内部类型表

以下是目标类型表，不是所有类型都存在。由M01统一维护，不能由每位开发者各写一份，也不会自动成为外部JSON Schema。新增TargetDisplayProfile、AdaptationCase、适配预览观察和AdaptationResult的字段/归属须经A0确定；当前不要直接导入这些拟议类型或向0.1.0载荷添加未知字段。

| 类型 | 必需内容 |
|---|---|
| Issue | 既有诊断格式：issueId/code/severity/owner/message/location/evidenceRefs/fingerprint |
| CheckResult | status、issues、summary；不含伪造的工具证据 |
| ContractKind | 11份 Schema 中可独立使用的具体类型枚举，common 除外 |
| ContractModel | ContractKind对应的Pydantic模型显式联合；解析时按kind选择，不能自由猜类型 |
| InputSnapshot | 已解析的 TaskRequest、CardSpec/LayoutSpec/Profile（按阶段可缺省）与对应真实引用 |
| ArtifactDraft | kind、schema_version、bytes、media_type；尚无 accepted 身份 |
| StoredArtifact | ArtifactRef、media_type、proposed/accepted/rejected/superseded 状态；状态不放进既有 ArtifactRef |
| EventRecord | sequence/event_type/recorded_at/message，沿用既有事件日志外层约定 |
| WorkspaceSnapshot | 属于本任务的 Path、SourceManifest；未登记前不冒充 ArtifactRef |
| GenerationPlan | 生成器所有文件及完整内容、CodeChangeSet候选、需求映射；不能含自由命令 |
| ToolchainConfig | 本地SDK/Node/Hvigor路径、目标版本、超时；由本地配置加载 |
| RunContext | RuntimeContext + run_id + 隔离输出目录；由编排器分配 |
| EvidenceFile | 任务内相对路径、media_type、role、大小、sha256；尚未登记的工具证据 |
| BuildObservation | run_id、status、exit_code、时间、日志EvidenceFile、产物列表、source_manifest_sha256、工具版本、issues |
| PreviewObservation | status、mode、renderer、源hash、尺寸/视口/图片EvidenceFile列表、issues |
| AcceptancePolicy | delivery_level、必需门禁、是否允许人工预览；由请求策略决定 |
| EvidenceBundle | 已登记日志/HAP/截图/manifest引用及可信读取结果，保留实际生产者信息 |
| ModelRequest | role、模板版本、结构化上下文、输出Schema标识、token/时间预算 |
| ModelResponse | 原始文本、finish_reason、实际模型标识、usage、耗时；不含业务成功结论 |
| AgentCall | 当前角色、InputSnapshot、相关问题、授权输出类型、剩余预算 |
| AgentOutcome | 明确联合：candidate(payload)/clarification(questions)/error(code,...) |
| TaskView | requestId/taskId、状态、当前阶段、预算摘要、最新 accepted 产物与检查状态 |
| EventPage | items、nextCursor、hasMore，游标为事件序号，不用客户端时间作游标 |
| DeliveryIndex | 请求与源码版本、交付级别、状态、下载/证据引用、未验证事项 |

日期、hash、路径校验遵循现有设计。媒体文件类型不新增到 ArtifactRef；保存在 StoredArtifact 的本地登记元信息中，HTTP 下载据此设置媒体类型。

## 3. 核心端口

### M01：契约解析

```python
parse_contract(kind: ContractKind, raw: bytes) -> ContractModel
serialize_contract(value: ContractModel) -> bytes
```

解析拒绝重复 JSON 键、NaN/Infinity、过大输入、未知字段和隐式类型转换。序列化固定 UTF-8、LF、稳定键序与缩进策略；hash 始终以实际写入字节为准，不假设其他序列化器相同。schema 文件路径由 bootstrap 注入，不依赖当前工作目录或开发者绝对路径。

### M02：语义校验与报告汇总

```python
check_card(card: CardSpec, profile: CapabilityProfile, request: TaskRequest) -> CheckResult
check_layout(layout: LayoutSpec, card: CardSpec, profile: CapabilityProfile, request: TaskRequest) -> CheckResult
check_changes(changes: CodeChangeSet, snapshot: WorkspaceSnapshot, policy: FilePolicy) -> CheckResult
check_project(snapshot: WorkspaceSnapshot, expected: InputSnapshot) -> CheckResult
aggregate_report(inputs: InputSnapshot, evidence: EvidenceBundle, policy: AcceptancePolicy) -> ValidationReport
```

FilePolicy 是 M01 内部 DTO，包含允许操作的相对路径/文件所有者、大小上限、受保护路径；由模板登记信息生成，不能来自模型。

M02的单项CheckResult由M07交给M03保存为程序检查记录（raw_log或已登记报告），取得真实引用后再汇总；不能为满足PASS的evidenceRefs要求捏造路径。

M02 不直接遍历不受控文件系统。snapshot/evidence 必须由程序提供；需要核验文件字节时通过 M01 的 EvidenceReader 端口 `read_verified(ref)->bytes`，M03 实现。M02 可以复核证据一致性，但不能凭文本将观察结果升级为真实运行。

### M03：产物与事件

```python
put_proposed(context: RuntimeContext, draft: ArtifactDraft) -> StoredArtifact
read_verified(context: RuntimeContext, ref: ArtifactRef) -> bytes
set_decision(context: RuntimeContext, ref: ArtifactRef, decision: Decision) -> StoredArtifact
append_event(context: RuntimeContext, event: NewEvent) -> EventRecord
read_events(context: RuntimeContext, after_sequence: int, limit: int) -> EventPage
record_snapshot(context: RuntimeContext, snapshot: WorkspaceSnapshot) -> ArtifactRef
```

Decision=accept/reject/supersede；NewEvent 是不含 sequence 的事件草稿。只有 M07 调用 set_decision；M03 检查状态转换与写入原子性，不作业务验收决定。put_proposed 分配正式引用与文件hash；如果相同 ID 的内容不同，拒绝覆盖。快照记录后仍需在实际构建前核对来源。

事件写入和接受决策要有可恢复的顺序；M03 测试崩溃点，M07 测试重放。不要分属两个模块又假设它们天然是一个数据库事务。

### M04：工程生成与受控变更

```python
plan(inputs: InputSnapshot, template: TemplateSnapshot) -> GenerationPlan
materialize(context: RuntimeContext, plan: GenerationPlan, template: TemplateSnapshot) -> WorkspaceSnapshot
apply_changes(context: RuntimeContext, changes: CodeChangeSet, base: WorkspaceSnapshot, policy: FilePolicy) -> WorkspaceSnapshot
```

TemplateSnapshot 包含可信模板目录、manifest、版本和 FilePolicy。plan 只算输出，不修改文件；materialize 只写新任务目录；apply_changes 只在新临时副本应用，全部前置条件通过后返回新快照。校验失败不得写入基准工程或留下半更新的正式版本。

组件映射按注册表选择确定性 emitter。Code Agent 补充的候选只影响允许文件。多尺寸布局的 ArkTS 适配必须通过目标 SDK 验证，不能假设存在某个断点 API。

### M05：工具执行

```python
probe(config: ToolchainConfig) -> ToolchainProbe
async build(snapshot: WorkspaceSnapshot, config: ToolchainConfig, run: RunContext) -> BuildObservation
async preview(snapshot: WorkspaceSnapshot, cases: list[PreviewCase], config: ToolchainConfig, run: RunContext) -> PreviewObservation
```

ToolchainProbe 包含可用性、观察到的版本、缺失项与诊断。PreviewCase 含尺寸、实际视口、数据用例 ID。BuildObservation的PASS只表示该工具步骤实际满足退出码与新产物等条件；对外ValidationReport.build还须结合package门禁，HAP内部不合格则最终build=FAIL，不能直接透传Observation为产品成功。构建使用固定 argv 模板，不接收自由 shell。取消标记由 runner 轮询/监听，仅终止自身任务进程组。没有对应操作系统工具链时返回 BLOCKED。

源码与输出由该 run 独占；禁止用户修改同一工作目录时继续认为输入hash有效。Observation 只是工具事实，完整 ValidationReport 由 M02 汇总。M05 不写 accepted 登记，不调用修复 Agent。

### M06：模型与角色

```python
async generate(request: ModelRequest, cancellation: CancellationToken) -> ModelResponse  # ModelClient
async invoke(call: AgentCall, model: ModelClient) -> AgentOutcome                     # AgentRunner
```

CancellationToken 是 M01 内部只读取消协议，至少 `is_cancelled()`。四个角色共用 invoke，角色提示词和可输出类型不同。输出必须先解析为候选契约，再交回 M07/M02；不生成可执行命令，不直接保存正式工程。

ModelRequest还必须携带M07预留的max_attempts和最大token预算；M06只能在这份配额内调用，每次尝试都记录。M07从全局余额预留配额并在返回后按实际调用结算，异常时以已记录调用为准，不能在恢复/重试时重置余额。

供应商重试责任唯一：M06 根据 M07 分配的 attempt/调用预算执行有限网络重试，并报告每次实际调用；M07 不再额外包一层三次供应商重试。超过预算立即返回 error。不得把 MockModel 的 usage/结果展示为真实模型调用。

### M07：应用服务

```python
submit(command: SubmitCommand) -> TaskView
async advance(request_id: str) -> TaskView
get(request_id: str) -> TaskView
answer(request_id: str, command: AnswerCommand) -> TaskView
modify(request_id: str, command: ModifyCommand) -> TaskView
cancel(request_id: str, reason: str) -> TaskView
events(request_id: str, after_sequence: int, limit: int) -> EventPage
delivery(request_id: str) -> DeliveryIndex
```

SubmitCommand 是 HTTP/CLI 输入归一后的内部命令，包含用户原文、结构化数据、尺寸、交付级别、幂等键；不允许客户端指定消息角色或产物hash。AnswerCommand 关联 questionId 和答案；ModifyCommand 包含原文和基准request/revision，产生新requestId。advance 按状态推进可执行步骤，不在 WAITING_INPUT 上忙循环。

TaskService 端口由 M01 声明，M07 实现；M08 不导入 M07 内部。预算、状态、幂等和证据决策仅此一处实现。bootstrap 给单个后台 worker 注入服务实例；首版禁止多 API worker 同时执行任务。

## 4. HTTP 契约草案（M08 冻结后生成 OpenAPI）

HTTP v1 与内部 protocolVersion=0.1.0 分开命名。先采用请求轮询，不先做 WebSocket。

| 方法/路径 | 输入 | 输出/状态 |
|---|---|---|
| POST /api/v1/tasks | description、inlineData（可选）、sizes、deliveryLevel；Idempotency-Key头 | 202：TaskView |
| GET /api/v1/requests/{requestId} | 无 | 200：TaskView |
| GET /api/v1/requests/{requestId}/events?after=0&limit=100 | 游标和上限 | 200：EventPage |
| POST /api/v1/requests/{requestId}/answers | questionId/answer 数组，Idempotency-Key | 202：TaskView |
| POST /api/v1/requests/{requestId}/modifications | instruction、baseRevision，Idempotency-Key | 202：新request的TaskView |
| POST /api/v1/requests/{requestId}/cancel | reason，Idempotency-Key | 202：TaskView，保留最终取消进度 |
| GET /api/v1/requests/{requestId}/delivery | 无 | 200：DeliveryIndex；尚未交付409 |
| GET /api/v1/requests/{requestId}/artifacts/{artifactId} | 仅登记ID，无本机路径 | 文件流；未知/不属于请求404 |

生产 API 不接受 capabilityMode=development 任意外部输入；开发模式由本机维护者配置/CLI设置。sizes 默认 ["2x2"]，deliveryLevel 默认 preview_verified；客户端可明确选择 source_build，创建后不可由模型降级。

TaskView 最小字段固定为 `taskId, requestId, inputRevision, state, stage, latestArtifacts, checks, pendingQuestions, updatedAt`；列表字段为空用 []。checks 各项有 `checkId,status,summary`，不将模块测试中的模拟PASS透传成构建PASS。阶段尚未开始时 stage 可为 null。

HTTP 错误体：`{error:{code,message,retryable,details},requestId}`；尚未分配 requestId 时 null。400=格式/能力不满足，404=不存在，409=版本或幂等冲突，422=字段验证失败，503=服务不可用。已接受任务内部 build FAIL/BLOCKED 应返回正常 TaskView，不把它冒充 HTTP 500。details 只含安全字段定位，去除本机秘密。

POST 幂等按路由/主体/键的组合登记；相同键不同请求体409，同体返回原任务。TaskView 不是 accepted CardSpec 的替代品；原始契约通过产物ID获取。

本机首版仅监听回环地址，默认不暴露到局域网/互联网；多人合作通过源代码交付，不依赖开放未认证的编译服务。远程部署的身份认证和授权需另行设计。

## 5. 独立开发与替身

M01 提供 Protocol 与 DTO；每个模块在自己的测试目录实现最小 Fake。替身行为必须符合端口，包括错误路径，不能永远返回成功。公共集成替身由负责人统一管理。

FakeBuildRunner 的测试 Observation 必须标注来源 test，不能被生产 bootstrap 注册；生产证据登记拒绝测试路径/来源。这个来源标记属于内部DTO登记元信息，不擅自修改外部 Schema。

借助 Python Protocol 可以约束结构化接口，但类型标注本身不能代替运行时校验或行为测试。[Python 官方说明](https://docs.python.org/3.11/library/typing.html#typing.Protocol)

## 已落地增量：任务产物与导出（2026-11-11）

以上章节保留完整目标接口；当前实现以contracts.tasks/ports为准，尚未实现answer/modify。TaskService现有submit/get/advance/cancel与两个读取端口：

```python
events(request_id: str, after: int = 0, limit: int = 100) -> EventPage
read_artifact(request_id: str, artifact_id: str, revision: int = 1) -> bytes
```

M03新增ArtifactStore.list_accepted(context) -> list[StoredArtifact]（只列当前输入代数的接受元数据），DecisionJournal.committed_message_ids(context) -> set[str]（实际原子提交凭据）。读取端组合接受状态、accept事件和原子凭据，再调用read_verified；HAP还需要任务COMPLETED。TaskView.latestArtifacts从此权威记录重建，不依赖跨库事务或重发模型。

M04新增archive_source(snapshot) -> bytes，导出manifest限定的可移交源码ZIP。M07登记通过model_flow可选on_artifact(kind, bytes) -> ArtifactRef回调接线，回调仅由程序提供；CardSpec/LayoutSpec的上游引用使用正式登记值。完整边界与验收见[登记与导出报告](registered-artifacts-report.md)。这没有更改v0.1 JSON Schema或模型输出协议。
