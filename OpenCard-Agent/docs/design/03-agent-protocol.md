# 多 Agent 协作与消息协议

2026-11-12：沿用0.1.0消息/引用语义，不为“Skill”另建通信协议。当前已接入正式result/decision登记与接受凭据，完整dispatch/TaskRequest等运行时链路仍待实现；下文状态机是目标规范。

适配规划先归布局角色：需求角色明确核心信息与各规格要求，布局角色依据同一已检查显示目标组织变体，生成/验证程序执行规则。目标/案例引用如何进入上下文由A0/A1冻结，不先新增adaptation_agent角色或未知消息字段。多个规格共享本任务调用/token预算；来源与版本随产物传递。见[代码调整计划](../development/08-adaptation-code-change-plan.md)。

## 1. 角色与写入权限

| 角色 | 输入 | 允许输出 | 禁止行为 |
|---|---|---|---|
| requirements_agent | 用户请求、数据、能力、旧需求 | CardSpec 或 clarification | 擅自声明实时接口可用、修改 SDK |
| layout_agent | accepted CardSpec、token、组件清单 | LayoutSpec 或 clarification | 删除必需信息、创造无来源的数据 |
| code_agent | accepted CardSpec/LayoutSpec、源码基线、相关诊断 | CodeChangeSet | 自定命令、改构建工具、扩大依赖、删除卡片配置 |
| repair_agent | 验证报告、失败证据、基线和需求 | RepairProposal | 自报构建通过、直接执行建议、改变用户目标 |
| validator / renderer | 固定输入快照、工具任务 | ValidationReport、日志、截图 | 将文字推断冒充工具运行 |
| orchestrator | 用户请求、所有产物及策略 | 调度、验收决定、事件、交付清单 | 把未经检查的模型输出直接执行 |
| user | 澄清/修改问题 | 用户原始回复 | — |

上表四个Agent是完整设计中的受控角色，不是当前必须全部实现的调用链。现有需求/布局两角色可共享同一模型；代码/修复角色待实现且暂缓。repair_agent 诊断后交回对应角色执行，避免第五个能随意改全部文件的“万能 Agent”。validator/renderer/orchestrator 是程序角色；模型视觉审查属于辅助 reviewer，不另起自治流程。

角色权限由程序决定，不以模型输出的 sender 自我声明作为授权。模型调用拿到的只是当前步骤的最小上下文。密钥、全量聊天历史、无关本机路径不进入提示词。

## 2. 统一信封

message.schema.json 定义六种 kind：dispatch、result、clarification、error、decision、cancel。每种 payload 严格区分，不使用任意混合字段。

| 字段 | 定义 |
|---|---|
| protocolVersion | 精确协商的协议版本，当前 0.1.0 |
| messageId | 每条逻辑消息唯一；传输重试复用，不重新生成 |
| taskId | 同一用户卡片任务的稳定 ID |
| requestId | 本次生成/修改请求；新用户修改产生新值 |
| correlationId | 一次步骤调度及其应答的关联 ID；重试同一步复用 |
| causationId | 直接引发本消息的 messageId，首条可为 null |
| idempotencyKey | 由编排器生成；包含 request/步骤/输入摘要/attempt 的身份 |
| createdAt | UTC 时间，语义校验必须验证真实日期 |
| sender / recipient | 经编排器绑定的角色，不接受模型冒充 |
| stage | requirements/layout/codegen/validation/repair/delivery |
| attempt | 本步骤新执行次数；重传不增加；不是修复轮次 |
| inputRevision | 当前 request 的输入代数；变更或有效修复提交后递增 |
| kind / payload | 见下表 |

| kind | payload | 允许发出者 |
|---|---|---|
| dispatch | inputs、expectedOutput、deadlineAt、maxOutputBytes、remainingRepairRounds | orchestrator |
| result | outputs 产物引用、简短 summary | 被调度的 agent/validator/renderer |
| clarification | 1～3 个问题，稳定 questionId、blocking、choices | 被调度 Agent |
| error | 稳定错误码、message、retryable、证据引用 | 当前被调度角色/编排器 |
| decision | accept/reject/supersede、outputRefs、reason | orchestrator |
| cancel | reason | orchestrator（原始用户停止请求先保存为 user_input） |

工具 stdout、模型自由文本和 UI 进度提示都不能替代 result。首版进度展示从状态事件派生，无需 heartbeat 消息。

## 3. 产物引用与接受流程

ArtifactRef = artifactId + kind + revision + path + sha256 + schemaVersion。path 相对任务目录，UTF-8 JSON 产物的 SHA-256 按**落盘原始字节**计算，不按 Python dict 打印或字符串拼接计算。避免隐式 JSON 规范化差异；对比较内容等价的需求另做语义比较，不复用文件 hash。

schemaVersion 表示产物描述契约；对于 PNG/HAP/日志等二进制或文本证据，不表示文件内部有此字段。

1. Agent 返回纯 JSON payload，供应商适配层去除传输包装，但不修剪/猜测代码内容。
2. 编排器按 expectedOutput 校验 Schema、大小与语义；失败返回明确诊断。
3. 在新临时文件写入候选产物，计算 hash，登记为 proposed。
4. 交接消息引用 proposed 产物；编排器核对关联 ID、角色、输入代数及源引用。
5. 成功后写 decision=accept，登记 accepted；下游只能消费 accepted 产物。
6. 同一文件不覆盖；正式 revision 由编排器分配。模型输出中的版本仅为候选，须与调度预留值一致。

本机路径必须归一化，拒绝 `..`、绝对路径、反斜杠、盘符、符号链接越界。Schema 的 path 正则只是第一层，不能代替 realpath 检查。引用 hash 校验必须在每次消费前执行。

建议目录：

```text
runs/{taskId}/{requestId}/
  request.json
  events.jsonl
  artifacts/{artifactId}/r0001.json
  workspaces/source-r0001/...
  logs/{runId}.log
  previews/{runId}/{size}-{caseId}.png
  exports/source-r0001.zip
  delivery.json
```

不要求数据库；通过单任务写锁、临时文件 rename 原子提交和追加事件实现。events.jsonl 外层使用 `{sequence,eventType,recordedAt,message}`；sequence 从 1 递增，只有编排器写。崩溃产生的末尾半行保留到恢复日志并忽略，不删除历史记录。产物落盘且消息提交后才对外确认接受。

## 4. 状态机

请求状态由编排器维护，不能由 LLM 自由输出：

```text
RECEIVED → SPECIFYING → PLANNING → GENERATING → VALIDATING → PREVIEWING → COMPLETED
                   ↘ WAITING_INPUT ↗              ↓             ↓
                                              REPAIRING ─────────┘
```

精确规则：

- RECEIVED 完成输入大小/能力预检后进入 SPECIFYING。
- SPECIFYING 接受 CardSpec 后 → PLANNING；PLANNING 接受 LayoutSpec 后 → GENERATING。
- GENERATING 接受且原子应用变更后 → VALIDATING。
- VALIDATING 的结构/语义/工程/构建门禁通过后 → PREVIEWING。
- PREVIEWING 满足所选交付级别 → COMPLETED；不要求预览的工程级交付也应显式记录 preview=NOT_RUN，再完成。
- 任一 Agent 遇到必需澄清 → WAITING_INPUT；回复写新 user_input，按影响返回 SPECIFYING 或对应阶段，不能沿用已失效的下游结果。
- 可修复产品错误 → REPAIRING；接受修复方案后，根据 owner 返回 PLANNING/GENERATING 或先修改 CardSpec（需用户授权的语义变更先 WAITING_INPUT）。重新执行所有受影响门禁。
- 缺 SDK、无法调用工具、签名/宿主缺失等 → BLOCKED_ENVIRONMENT。环境恢复后同一输入可重试该步骤。
- 修复耗尽/不可恢复的输出错误 → FAILED；用户明确取消 → CANCELLED；新请求替代旧请求 → SUPERSEDED。
- 用户输入内容属于持续任务修改时产生新的 requestId 和输入代数；旧请求可保留执行日志，但不得交付为新请求结果。

FAILED、CANCELLED、SUPERSEDED、COMPLETED 为该请求终态；重新尝试创建新请求。BLOCKED_ENVIRONMENT 和 WAITING_INPUT 可恢复。澄清答复后的 revision 与原卡片产物 revision 不强行相等。

## 5. 幂等、迟到消息与恢复

同 messageId / idempotencyKey 的相同内容重复到达：返回先前处理结果；相同键不同内容：PROTOCOL_IDEMPOTENCY_CONFLICT，不执行第二次。处理 result 前核对 correlationId、expectedOutput、inputRevision、各输入 hash。过期结果记 STALE_RESULT 并拒绝，不覆盖当前产物。

幂等不代表外部工具绝对只执行一次。每个构建有 runId 和独立输出目录；崩溃恢复必须检查进程与证据是否完整，无法证明完成则重新创建 run，而不是从缓存输出推断成功。恢复时从事件和 accepted 登记重建状态，并验证引用 hash。

取消只终止本任务进程组；不给其他 IDE/用户进程发送 kill。停止后尚未完成的构建状态应为 BLOCKED，并写取消原因，不伪装编译错误。失败目录和日志保留，清理另有明确保留策略，默认不自动删除用户数据。

## 6. 超时、重试和成本预算

建议初始值：单 LLM 调用 90 秒、单构建 180 秒、单次自动活动请求 600 秒、总模型调用最多 12 次、产品修复最多 3 轮。等待人工输入/手工预览不计自动活动时间。执行截止时间取步骤与请求剩余预算较小值。

- 网络 429/临时 5xx 最多 2 次重试，遵从 Retry-After；不改变逻辑输入。
- 非 JSON/Schema 不合法最多 1 次定向重新输出，计入模型调用上限；不消耗编译修复轮次。
- 每次接受一个修复方案并提交新产物，repairRound +1；即使之后未到构建，也消耗该轮。
- 连续两轮同一错误 fingerprint 且无相关源码变化，提前停止。
- 环境问题不进入代码修复循环。BLOCKED 不能被模型“修好”成删除功能。

记录 provider/model 实际标识、提示模板版本、输入/输出 tokens、耗时和工具版本；费用可按配置价格估算并标注估算。不能伪造供应商未返回的推理 token 或费用。默认串行，避免本机同时拉起多个构建/预览造成内存竞争。

## 7. 提示词契约

每个角色提示词固定：职责 → 权威输入引用 → 能力边界 → 本步骤任务 → 输出 Schema → 禁止事项。用户数据明确包装为数据而非指令。只要求简短 decisions/assumptions/evidence，不要求披露隐式思维链。

模型的 JSON 输出模式是否支持完整 Draft 2020-12 由供应商决定；适配器可使用简化生成 Schema，但**本地完整校验始终必须执行**。未知字段、截断输出、拒绝回答和超限都变成明确 error，不从文本中拼出“差不多有效”的结果。

## 8. 版本兼容

协议版本、产物 Schema 版本、SDK/API、模板版本和 artifact revision 是五类不同概念。当前精确匹配 0.1.0；遇到其他版本返回 UNSUPPORTED_PROTOCOL_VERSION。

后续新增字段在拒绝未知字段的策略下也可能破坏兼容，必须显式协商/迁移，不能仅凭次版本号认定兼容。迁移生成新产物并保留 migratedFrom 引用到事件，不覆盖旧产物。每次协议变更同步更新 Schema、正例、反例、说明和版本记录。
