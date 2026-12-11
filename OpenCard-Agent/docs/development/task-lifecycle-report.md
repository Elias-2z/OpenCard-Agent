# M07 首批：单机持久任务生命周期

日期：2026-11-11。状态：**首批实现完成，非完整M07**。204项测试、Ruff、Mypy通过。模拟模型响应→真实生成→真实OpenHarmony API20构建的集成验收通过；本轮没有付费API调用，新卡片预览/设备运行NOT_RUN。


后续更新：正式产物登记与events/export命令已接线，见[登记与导出报告](registered-artifacts-report.md)。下文记录首批任务生命周期版本的边界。

## 实现范围与模块边界

新增 `contracts.tasks`：SubmitCommand、TaskView、TaskCheck和TaskService端口，ports重导出TaskService。新增 `orchestration.LocalTaskService`，组合已有model_flow、M06模型接口、M04生成器、M05构建器。没有复制ArkTS模板、供应商解析或源码验证逻辑。

当前命令支持submit/get/advance/cancel/history/recover。只接收静态2×2、source_build交付，描述最多8000字符，调用预算1～12次，活动时间1～900秒且不能超过能力profile的maxTaskSeconds。默认2次模型调用、360秒。尺寸、交付级别和输入错误不会被静默降级。

submit仅保存输入，不创建模型客户端，不执行编译。advance认领任务后执行已有线性流程；get/history可由另一个CLI进程读取。任务编号由程序分配，不接受用户指定目录或状态。状态迁移为：

```text
RECEIVED → SPECIFYING → PLANNING → GENERATING → VALIDATING → PREVIEWING → COMPLETED
              ↓            ↓                       ↓
         WAITING_INPUT / FAILED / BLOCKED_ENVIRONMENT / CANCELLED
```

PREVIEWING在source_build交付中表示检查预览要求，无需运行预览器；preview和device_runtime始终明确NOT_RUN。缺构建配置时即使源码生成成功，也保持BLOCKED_ENVIRONMENT/TOOLCHAIN_NOT_CONFIGURED，build=NOT_RUN。

完成门禁读取真实BuildObservation，检查tool来源、compiler_executed、exit=0、PASS、当前源码manifest、重新验证源码快照、构建目录、日志与HAP哈希。仅有FlowResult的PASS或模拟build结果不能使任务COMPLETED。

## 持久化、幂等与中断

任务根包含tasks.sqlite3、单worker文件锁和requests目录。SQLite事务保存规范化提交体、能力profile快照、TaskView历史、执行认领与调用预留。

- 同幂等键、同规范化输入返回原任务；同键不同输入报IDEMPOTENCY_CONFLICT。
- OS文件锁限定同一任务根只有一个advance worker；竞争报TASK_WORKER_BUSY，不并行重复执行。查询、提交和取消不需要等待构建结束。
- 每次模型调用前先事务预留1次，异常、超时和崩溃均不退款。modelCallsReserved是保守预留数，不是已计费次数。
- 此M07切片给M06设置max_attempts=1，不做供应商或编排层自动重试；两种角色共用持久预算。后续若恢复有限网络重试，必须先实现每次HTTP尝试的持久分配。
- 持久认领后，重复advance只返回状态。即使重启进程或换LocalTaskService实例，也不重新创建客户端或重置预算。
- recover只能在没有活动worker时将中断的阶段标成BLOCKED_ENVIRONMENT/INTERRUPTED_REVIEW_REQUIRED，不重发可能已计费的请求。进程异常退出测试实际在子进程的模型调用入口os._exit后验证了这一行为。
- 本阶段不恢复被中断的执行，不自动重试BLOCKED任务；确认情况后需用新幂等键创建新任务。保留证据供后续恢复机制使用。

取消活动任务先持久标记cancelRequested，由模型/构建的取消接口完成清理，清理后才标记CANCELLED。未启动任务直接取消。总时限通过asyncio取消传播，模型和构建仍保留原有单步限制；同步生成/文件校验不能硬中断，流程返回时也检查是否超时。取消客户端等待不能保证供应商停止执行或不计费。

审计只保存角色、调用序号、状态和成功响应的模型名/usage/来源等摘要，不保存密钥、请求头、模型原始内容、推理内容或供应商原始错误。描述属于用户任务数据，会保存到任务根。构建子进程现在剔除DEEPSEEK_API_KEY，已有测试验证。

## CLI 使用

从OpenCard-Agent目录执行，可用zsh/bash数组复用公共选项：

```sh
task_options=(
  --root runs/local-tasks
  --profile backend/tests/fixtures/smoke_static_2x2/profile.json
  --template examples/baseline-card
  --template-manifest schemas/examples/v0.1/source-manifest.json
  --deveco-contents /Applications/DevEco-Studio.app/Contents
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
)
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" submit \
  --description '本周学习，完成数据库实验，周五20:00截止' \
  --idempotency-key study-task-001 --max-calls 2
```

记录返回的requestId。只有advance才可能发起真实模型请求；该进程必须通过环境变量获取已授权的DEEPSEEK_API_KEY，不能把密钥放入命令参数或仓库。示例不会自动读取.env。

```sh
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" advance <requestId>
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" get <requestId>
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" history <requestId>
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" cancel <requestId> --reason '用户取消'
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" recover <requestId>
```

尖括号为占位符，执行时替换为实际编号，不保留尖括号。CLI退出码：FAILED=1，BLOCKED_ENVIRONMENT或命令错误=2，WAITING_INPUT=3，其余=0。submit返回0仅代表已接收，不能当成编译成功。完整工程位于任务根下requests/<requestId>/flow/source，构建报告、日志、unsigned HAP位于同次flow/build。

## 验收证据

本轮集成运行：`runs/task-lifecycle-smoke-20261111-205936`。

- 使用HTTPX MockTransport和两个候选fixture，模型来源明确execution_kind=test，没有实际HTTP访问。
- 真实生成完整服务卡片；真实SDK构建execution_kind=tool、status=PASS、exit_code=0。
- TaskView最终COMPLETED，build=PASS，preview/device_runtime=NOT_RUN。
- 重复advance不再调用模型；总计2次模拟调用。
- [TaskView](../logs/task-lifecycle-smoke-20261111-205936/task-view.json)、[历史状态](../logs/task-lifecycle-smoke-20261111-205936/task-history.json)、[构建报告](../logs/task-lifecycle-smoke-20261111-205936/build-report.json)、同目录原始构建日志与源码manifest已保留。
- 204项离线测试覆盖并发提交、跨实例幂等、调用预算、503不重试、无SDK不完成、坏候选、两种澄清停点、活动取消/外部取消、超时、真实子进程异常退出、模拟PASS拒绝、路径与CLI状态。

## 尚未实现

这套TaskView历史是内部任务生命周期记录，不是既有Agent消息信封，也不是M03的正式产物接受事件。latestArtifacts当前为空；候选与源码留在隔离的flow目录，不能冒充已登记下载产物。

还没有M03接受决策接线、TaskRequest正式登记、跨请求修改/输入代数、澄清答复恢复、阶段检查点恢复、有限自动修复、ValidationReport/DeliveryIndex总体汇总、HTTP API、网页、自动预览或设备运行。未实现的交付级别在输入处拒绝。下一步优先接入正式产物与消息审计，再实现澄清恢复和API。
