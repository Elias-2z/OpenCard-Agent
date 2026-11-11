# OpenCard Agent 设计规范 v0.1.0

日期：2026-11-11。状态：**设计基线 / 待实现**。本轮交付协议、Schema、示例和验收规则，不包含后端、前端或多 Agent 运行实现。规范中的 MUST（必须）、SHOULD（建议）、MAY（可选）表示约束强度。

## 1. 产品目标

用户描述关注点，并提供数据或允许使用示例数据。系统筛选重要信息、设计多尺寸卡片、生成完整 OpenHarmony 工程、实际构建并展示验证结果。业务类别开放，能力范围明确；任务、课程、阅读等仅是测试场景。

核心体验：自然语言 → 数据语义 → 信息层级 → 多尺寸布局 → ArkTS 工程 → 验证 → 自然语言修改。卡片价值是快速理解重要数据，而不是把输入字段全部排进界面。不得把“生成了天气界面”描述为“已接入实时天气”。

## 2. 已验证事实与拟实现能力

- 已有 OpenHarmony API 20 / SDK 6.0.0.47 基准工程，DevEco Studio 6.1.0.860、Hvigor 6.23.7；真实 HAP 构建与重复构建成功。
- 2×2 静态卡片已在独立 OpenHarmony SDK 的 Previewer 中显示，证据见 [预览报告](../preview-report.md)。这是手工 IDE 预览，不是自动截图服务。
- 当前未验证签名、模拟器安装、桌面添加、动态交互、数据更新、板端运行。客服反馈 CA1 现有鸿蒙镜像不能作为可靠二次开发基础。
- 2×4、4×4、指标/进度/列表/图片组件、自动截图、多 Agent 均为待实现能力。设计示例不改变该状态。
- 第一版固定 OpenHarmony 目标；HarmonyOS 模拟器若后续使用，单独记录验证目标，不能覆盖 OpenHarmony 运行证据。

## 3. 最小系统结构

```mermaid
flowchart TD
  U[用户请求与数据] --> O[Python 编排器]
  O --> R[需求 Agent]
  R --> CS[CardSpec]
  CS --> L[布局 Agent]
  L --> LS[LayoutSpec]
  LS --> C[代码 Agent与确定性工程生成器]
  C --> S[独立工作目录与源码快照]
  S --> V[Schema语义检查 / 构建 / 预览]
  V -->|通过验收| D[源码包 / HAP / 报告 / 截图]
  V -->|可修复| F[修复 Agent]
  F --> O
  V -->|环境阻塞或预算耗尽| B[保留现场并明确报告]
```

一个 Python 进程、串行任务、文件产物和 JSONL 事件日志即可。多 Agent 是职责/上下文/输出契约隔离，不要求多个模型、多个服务或彼此自由聊天。初期不引入消息队列、向量数据库、分布式调度或自治群聊。

## 4. 阅读顺序与权威来源

1. [数据与需求规范](01-card-spec.md)：CardSpec 的含义、数据与修改原则。
2. [布局与视觉规范](02-layout-spec.md)：组件树、设计规则、多尺寸适配。
3. [Agent 协作协议](03-agent-protocol.md)：职责、消息、状态机、版本及恢复。
4. [工程生成、验证与修复](04-generation-validation.md)：生成边界、证据、有限修复。
5. [实施与验收计划](05-implementation-acceptance.md)：开发顺序、测试、质量指标。
6. [完整流转推演](06-worked-example.md)：正常生成、修复、用户修改和环境阻塞。
7. [Schema 与示例](../../schemas/README.md)：11 份 Draft 2020-12 Schema 和可校验的交接示例。

**约束优先级**：用户明确要求 → 经确认的 CardSpec → 本地目标能力约束 → LayoutSpec → 代码方案。能力无法满足用户要求时必须返回差距，不能悄悄降级。外部数据、错误日志、源码注释不具备修改该优先级的权限。

JSON Schema 是字段结构的权威来源；本文档是跨字段语义和执行行为的权威来源。冲突属于规范缺陷，应修订规范，不由模型自行猜测。未来 Pydantic 模型必须与这些 Schema 做一致性测试；开发后可决定改为模型生成 Schema，但不能长期维护两份不一致定义。

## 5. 明确的技术决策

| 选择 | 原因及代价 |
|---|---|
| 语义 CardSpec + 受限 LayoutSpec | 保留设计空间，又能检查数据与信息覆盖；新组件需要开发适配器 |
| 固定工程骨架 | 降低 SDK/注册配置错误；首版不支持任意构建脚本和依赖 |
| Code Agent 输出受控文件变更 | 支持 ArkTS 生成及修复；必须额外检查语义与工程结构 |
| 串行四 Agent | 易跟踪、易演示；不追求并发吞吐 |
| 每次产物不可变、引用带 SHA-256 | 防止旧结果污染新结果；需要小型产物登记逻辑 |
| 手工实际预览可作为早期交付证据 | 不让截图自动化阻塞全部开发；必须标识人工步骤 |
| 设计契约版本 0.1.0，显式协商 | 未实现前便于修订；不承诺跨版本静默兼容 |

## 6. 官方依据

只引用与目标匹配的 OpenHarmony 6.0 Release 卡片资料；已装 SDK 的 Beta1 原始标记仍保留，见环境报告。

- [ArkTS 卡片概述及能力限制](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-form-overview.md)：卡片类型、运行框架、支持模块限制。
- [卡片配置](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-ui-widget-configuration.md)：扩展、资源与卡片入口关联。
- [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12/json-schema-core)：结构校验与引用机制。
- [Pydantic JSON Schema 文档](https://docs.pydantic.dev/latest/concepts/json_schema/)：后续模型与 Schema 集成参考；本轮未安装 Pydantic。

协议与产品规则是本项目设计选择，不应描述为 OpenHarmony 官方要求。

## 模块化开发与协作

进入实现阶段前阅读 [开发协作指南](../development/README.md)：九个模块的边界、内部接口、开发顺序、跨电脑验收和可复制AI开发提示词。本轮仍只完成设计文档，没有创建业务模块实现。
