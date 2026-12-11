# 模块化开发与协作入口

更新：2026-11-12，文档计划0.2。核心交付调整为**可复用卡片生成与适配Skill／工作流**，优先完成适配能力。现有代码与schemas/v0.1继续作为基础，本轮仅修订文档。

## 开工顺序

先读[项目方向](../project-direction.md)、[最新进度](../PROGRESS.md)与[下一次代码调整计划](08-adaptation-code-change-plan.md)。默认先完成A0目标探测与接口核对，再按A1～A6推进，不自动接续历史记录中的澄清恢复或网页任务。

一个仓库、一个本地执行进程、模块化Python接口继续适用。产品中的Agent角色、开发项目的编程助手，以及将来交付给宿主的Skill是不同概念。Skill封装复用现有模块，不复制生成/构建实现；具体宿主格式尚未确定。

## 文档导航

| 文档 | 作用 |
|---|---|
| [代码调整计划](08-adaptation-code-change-plan.md) | 当前限制、具体文件、前置修改顺序、首任务提示词 |
| [开发顺序](03-roadmap.md) | A0～A6、适配先行、多人分工和后置范围 |
| [适配验收](../design/07-adaptation-evaluation.md) | 目标矩阵、真实证据、指标与分母 |
| [模块结构](01-module-architecture.md) | M01～M09归属与依赖目标 |
| [内部接口](02-module-interfaces.md) | 已落地增量与较完整目标接口；区分草案和实际代码 |
| [多人协作](04-collaboration.md) | 分支、共享文件归属和跨电脑交接 |
| [测试与集成](05-testing-and-integration.md) | 替身、真实工具与适配验收层级 |
| [AI开发指南](06-ai-development-guide.md) | 用短任务与明确接口指导编程助手 |
| [模块任务池](07-work-packages.md) | 按A阶段选择对应模块工作，不按目录顺序全部重做 |

现有可运行入口见[后端说明](../../backend/README.md)、[DeepSeek报告](deepseek-report.md)、[任务生命周期](task-lifecycle-report.md)和[产物登记/导出](registered-artifacts-report.md)。这些历史实现记录不会自动升级为适配成功证据。

## 可复制的提示词

默认首任务使用[代码调整计划第6节](08-adaptation-code-change-plan.md#6-给下一位编程助手的首任务)。后续用[实现模板](prompts/implement.md)填入一个A阶段子任务、基准SHA、允许路径、真实接口和验收条件。

[审查](prompts/review.md)、[定位失败](prompts/debug.md)、[交接](prompts/handoff.md)、[接口变更](prompts/architecture-change.md)继续可用；[M02示例](prompts/example-m02.md)作为短任务写法参考，不作为当前默认待办。

高级模型用于边界、接口与疑难诊断；日常实现可用较轻量模型完成已明确的小任务。提示模板不能代替实际检查，也不改变付费调用或软件安装授权。

本轮文档检查范围与未执行项见[目标调整检查记录](direction-update-review-20261112.md)。
