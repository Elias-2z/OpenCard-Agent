# 验证范围

运行 `python3.11 tests/check_baseline.py` 检查服务卡片注册链、源码路径、2×2 尺寸、固定文案和资源引用。这是配置检查，不能证明 ArkTS 语法、SDK 兼容或 HAP 编译成功。

真实构建使用 `python3.11 scripts/build_baseline.py`，状态及日志见 `docs/logs/`。

后续有合适系统时手工验收：安装已签名 HAP → 桌面服务卡片列表能发现“今日任务” → 添加 2×2 卡片 → 三段文案完整显示 → 浅色/深色下均可读。当前未执行设备验收，不连接开发板。

## 设计契约校验（独立于应用构建）

`tests/validate_design_contracts.cjs` 使用本机 DevEco Studio 已安装的 Ajv 8 检查 11 份 Draft 2020-12 Schema、16 个结构正例、7 个反例、引用 hash 和部分布局语义。运行方法、覆盖边界见 [Schema 说明](../schemas/README.md)。它不调用模型、不编译 ArkTS，不替代未来完整的协议运行器测试。

## 适配阶段新增验收（待实现）

2026-11-12起，以[适配评测规范](../docs/design/07-adaptation-evaluation.md)组织多规格、真实视口和正常/长文本/空数据案例；按[代码调整计划](../docs/development/08-adaptation-code-change-plan.md)分阶段增加测试。当前check_baseline仍只验证2×2基准，不承担三规格或视觉验收。

后端离线行为检查在backend/tests；多规格编译、实际预览与适配结论分别收集证据。222项既有测试通过是上一轮结果，本次没有运行代码测试、编译或预览。
