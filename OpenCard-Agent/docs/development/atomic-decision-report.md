# 产物决策与事件原子提交

日期：2026-11-11。新增公共端口DecisionJournal，实现FileDecisionJournal.commit_decision(context, event) -> EventRecord。外部JSON Schema不变。

## 行为

输入是已有decision信封包装的NewEvent，sender须为orchestrator，outputRefs须非空且不重复。一个决策可以同时接受/拒绝/失效多个产物。每个目标仍校验本请求登记、完整引用、实际hash、输入代数和状态转换。

同一个request-local SQLite事务中：登记事件、更新全部目标状态、记录decision_commits原子凭据。任一检查或写入失败全部回滚。JSONL仍在事务提交后刷新，不将文件镜像替代权威事件。

重试复用原messageId/idempotencyKey：已提交则返回历史EventRecord，检查引用但不重新应用状态。特别是旧accept事件重放，不能把已superseded的产物复活；历史receipt不代表产物当前仍accepted。

若提交成功但JSONL刷新失败，接口可能报错，但事件和状态已同时持久化；同身份重试恢复镜像并返回唯一receipt。调用方不能用新消息ID重发来掩盖未知提交结果。

旧版单独写入的decision事件没有decision_commits凭据，新接口报UNCOUPLED_DECISION_EVENT，不假装它曾与状态原子提交。该异常需人工/未来迁移策略处理，不静默修复历史。

## 调用边界与兼容性

工作流须使用DecisionJournal，不可手动依次调用set_decision和append_event。通用FileEventStore.append_event现在拒绝decision，报ATOMIC_DECISION_REQUIRED；其他五类事件不变。这是进程内调用约束收紧，没有修改消息Schema。

FileArtifactStore.set_decision保留为低层兼容接口，本身仍不写事件；因此本轮保证仅适用于新原子接口，不承诺任意低层调用天然具有审计一致性。未来编排器只注入/使用DecisionJournal执行工作流决策。

sender检查只是程序协议约束，不能代替外部身份认证。可信调用者仍须完成需求、能力、证据与角色调度校验；不能因为有一个accept信封就直接接受用户提交的任意产物。

## 实际验证

后端108项测试通过；Ruff通过；Mypy对17个源码文件通过。新增14个案例包括正常提交/重复重试、多目标整体回滚、事件插入后故障、状态更新后故障、提交后投影失败、历史重放不复活、幂等冲突、空/重复目标、过期输入、非编排器sender、通用事件接口绕过防护、并发冲突仅一个成功、旧未耦合事件拒绝、日志上限回滚（部分场景合并在同一测试）。

故障为测试注入，不声称经过真实断电验证。没有运行LLM、HAP构建或预览。本轮未实现整个任务状态机重放、操作系统权限隔离或远端认证。

下一步回到G1：实现受控源码快照与最小text/column生成器，在新任务目录生成完整2×2卡片，再接真实构建。避免继续扩展与MVP无关的基础设施。
