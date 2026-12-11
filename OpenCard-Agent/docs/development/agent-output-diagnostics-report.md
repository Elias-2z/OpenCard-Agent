# 生成失败字段诊断与旅行卡观测

日期：2026-11-17。承接用户确认的顺序：先定位旅行生成失败，再处理大规格视觉适配。本次可验收子任务是失败可定位，不扩展布局组件或放宽能力检查。

## 代码变化

- 严格JSON Schema和Pydantic校验保留规则类型、字段位置及可信Schema位置；未知的模型字段名统一标为`<key>`。每次最多20条协议错误，不保留被拒绝的值、原始模型响应或校验异常消息。
- Agent记录json/envelope/clarification/metadata/contract/semantics阶段和requirements/layout角色。程序拥有的元数据、无效候选、缺信息布局继续拒绝。
- 静态能力检查补充固定字段路径；待确认假设可以精确定位到`/assumptions/<index>/requiresConfirmation`。不自动改成false，也不接受被拒绝的CardSpec。
- 流程保存`agent-output-diagnostics.json`并经现有raw_log产物登记。`INVALID_AGENT_OUTPUT`和语义能力错误的已完成HTTP调用摘要被保留；预算仍由原持久账本预留和记录，无重置、无自动重试。
- 保留原有`DUPLICATE_NODE_ID`专用路径和已有证据。本次不改变公共JSON Schema/任务状态/成功门禁、基准工程和SDK。

## 真实旅行观测

两次均使用此前完全相同的旅行描述、四项必需信息、三规格和六个已声明目标。每个独立新请求冻结最多2次调用，本轮最多4次，实际各用1次便在需求阶段停止，总计2次/9106 tokens。旧请求及其失败状态不变。

| 观测 | 请求 | 结果 |
|---|---|---|
| 初版诊断代码 | req_f4ab1777e7a9416cb1c8621d2daf4971 | UNSUPPORTED_CAPABILITY；未编译；暴露语义门禁尚未记录字段及调用摘要的缺口 |
| 补齐语义诊断后 | req_826ba6f53e9e47b7907c41f6084f1fbe | UNSUPPORTED_CAPABILITY；requirements/semantics；STATIC_CARD_ONLY，位置/assumptions；未编译 |

第二次已确认至少一项假设的requiresConfirmation=true，这是静态候选拒绝的直接条件。未保存原始响应，不能确定该假设的具体文字或模型生成动机；这也不能追认为最早`INVALID_AGENT_OUTPUT`的原因。第二次诊断时使用集合路径`/assumptions`，最终代码在离线测试后细化为具体索引和requiresConfirmation字段，保留实测原日志，不重写成新版日志。

观察后修正需求提示：用户给出的相对日期、时间、车次和地点作为静态原文展示，无需解析日期或核验外部真实性；若确有阻塞问题应返回clarification，不提交带待确认假设的candidate。这是通用规则，不是旅行专用模板。修正后未再调用API，故**旅行生成修复仍待真实复测**，不报告成功或编译PASS。

[模型用量账本](../logs/agent-output-diagnostics-20261117/model-usage.json)、[初版结果](../logs/agent-output-diagnostics-20261117/first-observation/final-task.json)、[补齐诊断的结果](../logs/agent-output-diagnostics-20261117/diagnostic-observation/final-task.json)、[真实诊断](../logs/agent-output-diagnostics-20261117/diagnostic-observation/agent-output-diagnostics.json)、[哈希索引](../logs/agent-output-diagnostics-20261117/evidence-hashes.json)。初版model-flow-report摘要为空，用SQLite真实调用账本补充计数；后一次报告已正确记录4557 tokens。

## 验证与后续

新增离线用例覆盖无效JSON、空澄清、Schema缺字段/类型错误、额外字段脱敏、布局校验失败时两次调用摘要、语义拒绝位置及错误码。持久服务测试读回已接受raw_log，确认无CardSpec/源码/HAP被错误接受，失败任务再次advance不增加调用。离线响应不代表真实模型成功。

最终全量pytest：414项通过（371.90秒）；Ruff通过；Mypy通过（63个源码文件）。最终具体假设字段路径另有1项定点测试通过。此前中间运行曾出现新增测试报告字段名写错（已修正），另一次并行测试期间两个CLI子进程超时；保留该事实，不修改超时或生产验收阈值来通过。

4×4布局本轮未修改，也未产生新的预览或适配PASS。已有会议/阅读的2×2真实效果图继续见[多场景报告](varied-card-live-report.md)。下一子任务先获取同一生成源各尺寸、正确dimension分支的实际画面，冻结改进目标，再设计4×4信息分区；不通过添加虚构数据填满卡片。
