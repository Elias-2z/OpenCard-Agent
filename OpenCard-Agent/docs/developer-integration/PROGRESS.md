# 外部数据接入进度

2026-12-17。开发分支 `feature/developer-data-interface`。基线 `217d304` 来自 `origin/codex/mobile-unified-generation`。以本分支 Git 日志查看最新提交。

| 验收项 | 当前状态 |
|---|---|
| 轻量 JSON、字段类型、单位和原始路径追溯 | 已实现规范化及输入校验 |
| 双智能体和现有 CardSpec / LayoutSpec 门禁 | 已接入，业务样值固定由程序提供 |
| Python、CLI、正式 Skill | 已接入本地任务服务，Skill 文档已更新 |
| 五类业务样例及固定响应验证 | 五例均通过接入及三规格 ArkTS 源码生成，执行结果见 [TEST_REPORT.md](TEST_REPORT.md) |
| 真实三规格 SDK 编译、HAP 交付 | 五个固定响应样例均通过 API 20 实编，HAP 和证据 ZIP 已核验 |
| 真实模型验收 | 当前进程缺少 DEEPSEEK_API_KEY，未执行 |
| Windows 项目级 Skill 和独立项目 | 已修复入口发现，独立项目 CLI 提交与查询通过 |
| SDK 视觉和真机 | 待后续验证，编译结果不能替代视觉与运行结果 |

进度以验收门禁为准。当前下一项为在进程环境具备授权密钥后，按 [HANDOFF.md](HANDOFF.md) 验证预算或运动样例的真实双智能体输出。

此前 65%–70% 的估计属于尚未实编的上一阶段记录。当前进度以逐项验收表为准，真实模型、视觉、真机与独立机器验收仍需各自证据。

本轮 Windows 缓存遍历修复、五例实编记录及独立项目验证范围见 [测试报告](TEST_REPORT.md#2026-12-17-windows-实编接续)。历史进度估计保留为该阶段记录，当前状态以逐项验收表为准。
