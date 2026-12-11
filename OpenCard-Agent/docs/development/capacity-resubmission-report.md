# 文字容量冲突的显式重提入口

日期：2026-11-16。本次实现A3已知容量冲突的最小交付路径，为A4接线保留安全边界；不实现通用澄清恢复。

## 用户可执行的行为

任务因显式显示目标下的文字容量不足进入WAITING_INPUT，且errorCode为TEXT_LAYOUT_NEEDS_CLARIFICATION时，可调用LocalTaskService.retry_capacity，或任务CLI的retry-capacity子命令，提交自己改写的精简描述和新幂等键。

新请求是独立任务，状态为RECEIVED；TaskView.retryOfRequestId指向原请求，inputRevision仍为1。原任务继续WAITING_INPUT，原问题、模型调用计数、源输入、历史和正式产物保持原样。程序不自动摘要、改写或声称精简后语义完全相同；新描述来自用户，后续仍经过需求、布局、容量、生成与真实构建门禁。

沿用原提交的sizes、displayTargets、deliveryLevel、maxModelCalls和maxActiveSeconds，以及原提交时持久化的能力快照。重提接口不接受覆盖尺寸或提高预算的参数，且重新核对目标是否仍受当前程序支持。

创建、查询、重提均不调用模型。新任务只有显式advance才执行；其预算计数从0开始、上限继承，原任务已消耗次数不退还。这是用户明确创建的新请求，不是原请求的免费重试，也不是跨请求的总预算池。不得把该入口接成自动循环。

## CLI用法

在backend目录，使用原任务所在root。以下原请求ID和幂等键由调用者替换：

```sh
uv run --locked python -m opencard.orchestration.cli \
  --root ../runs/my-tasks \
  --profile tests/fixtures/smoke_static_2x2/profile.json \
  --template ../examples/baseline-card \
  --template-manifest ../schemas/examples/v0.1/source-manifest.json \
  retry-capacity 'req_原请求ID' \
  --description '本周学习：完成数据库实验，周五20:00截止' \
  --idempotency-key 'concise-task-001'
```

成功返回exit 0，包含新的requestId及retryOfRequestId。应检查新描述和新任务信息，后续显式执行advance；真实执行时仍需配置原有工具链与模型凭据。上面的样例不是本轮付费执行命令。

重提同一原请求、描述和幂等键返回同一新请求，不创建多份任务。相同键对应不同内容或不同来源时返回IDEMPOTENCY_CONFLICT；普通submit也不能用同一键冒充已有的关联重提。原请求资格检查、幂等比较和新任务创建位于同一SQLite事务，并发重复提交仅产生一个身份。

## 拒绝与兼容

- 非容量不足的等待（包括TEXT_LAYOUT_REVIEW_REQUIRED）、普通RECEIVED、已完成或已取消任务拒绝，错误为CAPACITY_RETRY_NOT_ALLOWED。取消原请求后也不能新建重提；查询已创建的新请求使用get。
- 没有显式displayTargets的原请求不能使用该入口。
- 仅增加前后空白、描述未改变时返回CAPACITY_INPUT_UNCHANGED；空白/空描述、超长描述和非法幂等键仍按SubmitCommand校验拒绝。
- “描述已改变”不保证容量足够；若模型仍输出超容量候选，新请求也进入WAITING_INPUT，不生成源码/HAP。
- TaskView只新增可缺省的内部字段retryOfRequestId，旧SQLite视图缺少该字段仍可读取，旧submit幂等字节不变。不修改schemas/v0.1、协议版本或原有完成状态含义。

## 验证与边界

实际执行：311项pytest通过，Ruff通过，Mypy检查52个源码文件通过。新增14项用例覆盖真实服务层的MockTransport容量失败、重提/重启/独立执行、显示约束和能力快照保持、原产物与预算保持、并发幂等、来源冲突、无凭据CLI、非法/未改变输入、非通用恢复、旧记录兼容，以及新候选仍过长时再次停止。模型为HTTP测试替身，没有付费调用。

本轮未修改ArkTS、SDK、基准工程或尺寸准入，没有新增HAP构建或视觉PASS。历史[18例矩阵](final-r1-matrix-report.md)仍为16 PASS、2 FAIL；提供新的用户操作路径不会修复旧卡片，也不能将原失败改为通过。

下一步按A4从离线的目标/规格上下文与完整变体校验开始；三规格任务准入需要需求、布局、生成、配置及测试链同步实现，继续保留容量拒绝与真实适配状态的区分。
