# 旅行提示修正后真实复测

日期：2026-11-18。按用户“好的测试”，使用opencard-agent的普通任务链、修正后的需求提示和完全相同的旅行描述，创建新请求，保留全部历史失败。4×4美化按用户最新指示延后，仍验证三规格生成准入。

- 请求：`req_fe5cf7b767c44a3b898dee75916d81dc`。
- 数据：杭州、G1234、周六08:30、东站2号口，四项在2×2/2×4/4×4均必需。
- 预算：预先冻结最多2次调用，无自动重试；实际1次DeepSeek调用、4602 tokens。
- 环境探测PASS。需求阶段FAILED，`DATA_TYPE_MISMATCH`；诊断为requirements/semantics、`FIELD_SAMPLE_SET`、`/data`。
- 该检查拒绝重复字段ID或fields与sample键集合不相等。当前日志不能区分具体是哪一种，也没有保留原始无效响应，不能推断具体缺少/多出哪个字段。
- 代码检查顺序表明本次通过了待确认假设检查，但单次观测不能证明该问题已稳定解决；不能将本次新失败追认为历史失败原因。
- 未接受CardSpec、未进入布局/源码生成；真实编译、预览、设备运行均NOT_RUN，无交接成功包。

[任务](../logs/travel-prompt-retest-20261118/final-task.json)、[诊断](../logs/travel-prompt-retest-20261118/agent-output-diagnostics.json)、[模型用量](../logs/travel-prompt-retest-20261118/model-usage.json)、[流程](../logs/travel-prompt-retest-20261118/model-flow-report.json)、[哈希](../logs/travel-prompt-retest-20261118/evidence-hashes.json)。完整本地记录在runs/deepseek-travel-prompt-retest-20261118。

本轮仅测试及记录，无生产代码、模板、Schema或SDK改动，未重复单元测试（最近代码验收414项pytest及Ruff/Mypy通过）。没有手动修正模型响应、删字段、放宽门禁或追加请求。下一步建议细分字段重复/键集合不匹配诊断并强化模型的字段一致性约束，离线验证后再有界真实测试；4×4视觉美化暂缓。
