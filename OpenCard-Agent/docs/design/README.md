# OpenCard Agent 设计与协议入口

更新：2026-11-12，文档计划修订号0.2。可执行JSON Schema仍为0.1.0；本次没有升级协议或修改代码。目标与优先级见[项目方向](../project-direction.md)，实现顺序见[代码调整计划](../development/08-adaptation-code-change-plan.md)。

## 1. 产品目标

交付可复用的服务卡片生成与适配工作流，并提供Skill封装。输入自然语言、数据和目标显示条件，输出完整OpenHarmony工程、真实构建结果、预览证据和适配评测。CLI是首个入口，网页可后补。

卡片需要直观表达用户关注的重要信息。同一份语义数据在不同规格、可用空间和内容状态下采用合适的信息密度；业务类别开放，任务、阅读、日程等是评测场景，不是产品仅能生成的固定类别。

“Skill”指调用上述工作流的能力封装，不默认实现自动创造任意Skill或工作流定义的系统。适配质量和可复现交付是主要指标，Agent数量不作为质量指标。

## 2. 已实现与待实现

| 范围 | 当前事实 |
|---|---|
| 基准 | OpenHarmony API20 / SDK6.0.0.47，真实编译与重复构建PASS；2×2基准有实际Previewer截图 |
| 执行基础 | 严格契约、产物登记/原子接受、确定性生成、真实构建器、持久任务与导出已落地 |
| 模型角色 | DeepSeek需求/布局两角色已接入，并有一次真实调用与构建证据 |
| 生成能力 | 当前仅2×2静态Column/Text，不能以Schema枚举推定支持三规格 |
| 本轮新增规划 | 多规格、显示条件、适配矩阵与Skill交付；尚未实现 |
| 未验证/未实现 | 新生成卡片自动预览、桌面宿主运行、动态交互、通用修复和完整Agent信封调度 |

当前事实与历史证据见[进度](../PROGRESS.md)、[后端说明](../../backend/README.md)和[预览报告](../preview-report.md)。已安装SDK的原始Beta1标记保留。OpenHarmony与商用HarmonyOS目标分别验证；不将一个平台的编译成功解释为所有华为设备可用。

## 3. 工作流结构

```mermaid
flowchart TD
  I[自然语言 / 数据 / 目标显示条件] --> W[可调用工作流]
  S[Skill或CLI入口] --> W
  W --> C[需求角色：CardSpec]
  C --> L[布局与适配职责：LayoutSpec]
  L --> G[确定性工程生成器]
  G --> B[真实构建]
  B --> P[目标矩阵预览与适配检查]
  P --> D[工程 / 证据 / 适配报告]
  P -->|有预算且可修正| R[局部诊断与修正]
  R --> L
```

图中显示完整目标，预览矩阵/适配修正/Skill尚待落地。先保持一个Python进程和串行执行，复用现有SQLite登记与JSONL事件镜像。职责隔离通过结构化契约实现，不要求先增加模型角色、消息队列或微服务。

需求/布局角色负责语义和信息组织；程序负责SDK、配置、代码映射、预算、证据及最终状态。受限代码Agent和修复Agent仍是可选扩展，不是开始适配工作的前置条件。

## 4. 阅读顺序与权威来源

1. [CardSpec](01-card-spec.md)：数据与信息层级、各规格必需内容。
2. [LayoutSpec](02-layout-spec.md)：布局变体、组件边界、重排与信息取舍。
3. [Agent协议](03-agent-protocol.md)：角色权限、消息、引用与接受。
4. [生成与验证](04-generation-validation.md)：工程保护、真实证据、有限修复。
5. [实施与验收](05-implementation-acceptance.md)：阶段、语义规则与交付门禁。
6. [流转示例](06-worked-example.md)：结构推演，不能作为执行证据。
7. [适配验收与评测](07-adaptation-evaluation.md)：矩阵、数据状态、指标分母与对照实验。
8. [Schema](../../schemas/README.md)与[模块开发指南](../development/README.md)。

用户明确要求优先；能力不能满足需求时报告差距，不悄悄降级。经确认的CardSpec必需项不能被布局/修复删除；外部数据、日志和源码注释不具有指令权限。

字段结构以Schema为准，当前调用接口以已实现contracts和模块代码为准；文档规定语义和目标。适配新概念在A0确认、A1落实，不能提前写进拒绝未知字段的0.1.0载荷。已有Pydantic一致性测试需要继续维护。

## 5. 官方依据

只使用与目标版本匹配的卡片资料；以下链接是既有平台依据，本轮没有重新验证新的平台能力。

- [OpenHarmony 6.0 Release卡片概述](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-form-overview.md)
- [对应版本卡片配置](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-ui-widget-configuration.md)
- [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12/json-schema-core)

适配指标、模块分工与协议是本项目的设计选择，不是OpenHarmony官方验收要求。
