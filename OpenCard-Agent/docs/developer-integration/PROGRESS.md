# 外部数据接入进度

2026-12-17。开发分支 `feature/developer-data-interface`。基线 `217d304` 来自 `origin/codex/mobile-unified-generation`。以本分支 Git 日志查看最新提交。

| 验收项 | 当前状态 |
|---|---|
| 轻量 JSON、字段类型、单位和原始路径追溯 | 已实现规范化及输入校验 |
| 双智能体和现有 CardSpec / LayoutSpec 门禁 | 已接入，业务样值固定由程序提供 |
| Python、CLI、正式 Skill | 已接入本地任务服务，Skill 文档已更新 |
| 五类业务样例及固定响应验证 | 五例均通过接入及三规格 ArkTS 源码生成，执行结果见 [TEST_REPORT.md](TEST_REPORT.md) |
| 真实三规格 SDK 编译、HAP 交付 | 五个固定响应样例均通过 API 20 实编，HAP 和证据 ZIP 已核验 |
| 真实模型验收 | 预算两轮各两次 DeepSeek 调用，均 COMPLETED / build PASS / integrity PASS；第二轮横卡、大卡原生进度通过，运动趋势仍待真实模型验证 |
| Windows 项目级 Skill 和独立项目 | 已修复入口发现，独立项目 CLI 提交与查询通过 |
| SDK 视觉和真机 | 待后续验证，编译结果不能替代视觉与运行结果 |

进度以验收门禁为准。当前下一项为预算等外部数据样例的 SDK 截图和人工视觉评审，按 [HANDOFF.md](HANDOFF.md) 继续。已复用用户指定的既有凭据，密钥缺失不再是本机阻塞。

此前 65%–70% 的估计属于尚未实编的上一阶段记录。当前进度以逐项验收表为准，未覆盖的真实模型场景、视觉、真机与独立机器验收仍需各自证据。

本轮 Windows 缓存遍历修复、五例实编记录及独立项目验证范围见 [测试报告](TEST_REPORT.md#2026-12-17-windows-实编接续)。历史进度估计保留为该阶段记录，当前状态以逐项验收表为准。
