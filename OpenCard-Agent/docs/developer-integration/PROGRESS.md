# 外部数据接入进度

2026-12-17。开发分支 `feature/developer-data-interface`。基线 `217d304` 来自 `origin/codex/mobile-unified-generation`，包含此次检查时的 `origin/master` `878facf`。以本分支 Git 日志查看最新提交。

| 验收项 | 当前状态 |
|---|---|
| 轻量 JSON、字段类型、单位和原始路径追溯 | 已实现规范化及输入校验 |
| 双智能体和现有 CardSpec / LayoutSpec 门禁 | 已接入，业务样值固定由程序提供 |
| Python、CLI、正式 Skill | 已接入本地任务服务，Skill 文档已更新 |
| 五类业务样例及固定响应验证 | 五例均通过接入及三规格 ArkTS 源码生成，执行结果见 [TEST_REPORT.md](TEST_REPORT.md) |
| 真实三规格 SDK 编译、HAP 交付和真实模型 | 待接力实测，当前没有新增通过证据 |
| SDK 视觉和真机 | 待后续验证，编译结果不能替代视觉与运行结果 |

进度以验收门禁为准。下一项是使用现成的真实 DevEco 和 OpenHarmony API 20 SDK 跑代表案例，核对源码、HAP 和实际组件选择，然后按 [HANDOFF.md](HANDOFF.md) 继续。

对照任务书的八项最终验收，目前约为 65%–70%。协议、Python/CLI/Skill 入口、双智能体接入、代表案例的组件选型和三规格源码生成已落地并完成定向验证。兼容性目前有定向回归证据。实编、真实模型验收及其他成员独立复现仍待完成。该估算以门禁状态为依据，不代表测试通过率。
