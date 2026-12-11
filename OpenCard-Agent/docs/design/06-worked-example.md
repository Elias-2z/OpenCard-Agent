# 一次请求如何流转：读书卡示例

阅读提示（2026-11-12）：本文为0.1.0协议的设计推演，示例中三规格、代码/修复角色和修改恢复不代表已实现。当前开发目标与顺序以[项目方向](../project-direction.md)、[代码调整计划](../development/08-adaptation-code-change-plan.md)为准；实际适配演示按[评测规范](07-adaptation-evaluation.md)补足源码与矩阵证据。

本文是流程推演，不是模型调用或构建的实际记录。可读取的 JSON 对照在 schemas/examples/v0.1；所有示例明确为 fixture。

## 1. 正常路径

用户：“本月读了3本书，目标5本，做一张温暖简洁的卡片，三种尺寸都要有。”

1. 编排器保存原文和接收时间，创建 TaskRequest。正式用户模式只能使用 verified 能力；当前高级组件和三尺寸仍未验证，因此真实产品此时应返回能力差距。本流程假设后续已完成对应组件验证，或者维护者明确创建 development 请求。
2. 调度需求 Agent。它输出 CardSpec：两个整数数据字段、一个主指标、一个目标进度；两项信息在全部尺寸必需；source=sample，refresh=none。
3. 编排器校验字段、样例、能力和用户意图，落盘并登记 CardSpec r1。需求 Agent 没有接入外部 API，也没有创造书名。
4. 调度布局 Agent，输入 CardSpec r1 的 hash。2×2 纵向排标题、数字、进度；2×4 可改横向主次区；4×4 在没有更多数据时保持留白，不虚构详细书单。
5. 布局校验：三个尺寸齐全，节点 ID 唯一，metric 绑定 completed，progress 绑定 completed/target，必需信息均覆盖。通过后接受 LayoutSpec r1。
6. 确定性生成器准备模板配置与资源。代码 Agent 接收源码基线 hash，生成允许文件的 CodeChangeSet；编排器检查、原子应用，再登记源码快照。
7. 运行器调用固定 assembleHap 命令。真实工具返回后才填写退出码、日志、HAP；若通过，再核验 HAP 内卡片注册与目标信息。
8. 预览器按请求尺寸渲染，截图绑定源码 manifest；人工或辅助视觉审查确认可读性。选择 preview_verified 时，缺少任何尺寸的实际预览都不能完成此级别。
9. 编排器按门禁计算总体结论，发布下载包。展示“OpenHarmony API20、静态示例数据、unsigned HAP、未做设备运行”，不会只显示一个模糊的“全部成功”。

## 2. 必需信息遗漏

如果布局 Agent 只输出大数字，删除了进度节点：

- JSON Schema 可以通过（仍然是一棵合法树）。
- 语义检查发现 goal_progress 在 2×2 缺失，返回 REQUIRED_INFORMATION_MISSING。
- 未执行构建，build=NOT_RUN；总体针对布局门禁为 FAIL。
- repair_agent 引用错误和原需求，建议 layout_agent 恢复进度。
- layout_agent 输出新候选；编排器分配 r2，并使旧代码/预览结果失效。
- 重验通过后进入生成；不能修改 requiredIn 或 acceptance 来消除错误。

这正是 invalid-missing-required、validation-failure-fixture、repair-proposal 之间的关系。单纯文本替换的 code-change-set 示例也应在后续布局一致性门禁被拒绝，不能因为能编译就交付。

## 3. 用户继续修改

用户：“把强调色改成蓝色，其他不动。”

编排器创建新 requestId，保存新原文；ChangeRequest 引用 CardSpec r1，replace `/style/accent`。通过前置条件后生成 CardSpec r2。即使布局树内容不变，也要重新发布引用 CardSpec r2 的 LayoutSpec，明确已重新确认依赖；不能把 r1 的截图继续算作 r2 的证据。

代码生成只调整受影响的主题资源，重新检查并构建、预览。保留 completed/target、信息 ID、尺寸和用户未修改的验收要求。

如果旧请求的布局结果随后到达，因 requestId/inputRevision/输入 hash 过期被拒绝，记录 STALE_RESULT，不覆盖新版本。

## 4. 工具或环境不可用

如果机器缺 SDK，或者 Previewer 无法启动，返回 BLOCKED_ENVIRONMENT；相应门禁 BLOCKED，已有构建结果仍如实保存。系统告诉用户缺什么、已完成什么、恢复后从哪一步继续。此时不调用代码 Agent 反复改布局，也不将示意图当作真实截图。
