# M07：正式产物登记、引用链与导出

日期：2026-11-11。**222项测试、Ruff、Mypy通过；真实OpenHarmony API20构建PASS。** 本轮模型响应来自MockTransport，未进行付费模型调用。预览/设备运行NOT_RUN。

## 当前行为

任务生成链通过可选on_artifact接口发布已校验的产物，复用M03 FileArtifactStore、FileEventStore和FileDecisionJournal。独立model_flow入口不传回调时保留原行为；持久TaskService默认接入正式登记。

| 产物kind/ID | 内容与接受时机 |
| --- | --- |
| capability_profile | 已通过契约与当前基本能力检查的快照，在需求调用前登记 |
| user_input | 本次原始需求JSON |
| card_spec | 需求候选通过契约、静态子集与数据模式检查后登记 |
| layout_spec | 确定性生成器通过布局绑定/覆盖等检查后登记 |
| source_manifest | 已生成工程的完整源文件清单与hash |
| source_archive | 根据manifest打包的完整工程源码ZIP |
| raw_log | 一份JSON执行证据包：流程结果、可用的构建观察与原始构建日志 |
| hap | 仅真实构建证据门禁通过后登记的unsigned HAP |

CardSpec.capabilityProfileRef与LayoutSpec.cardSpecRef现在使用M03返回的正式引用，而非只在最终结果上补编号。未经校验的布局不会被接受，也不会产生可导出的源码ZIP。

source_archive按manifest固定文件顺序、时间戳与权限生成；每份源文件读取后核对长度和SHA-256，归档前后复验快照。ZIP不包含local.properties、本机SDK路径、IDE缓存或旧HAP。相同源码快照在同一工具环境下重复归档的字节一致；这不代表不同SDK环境的HAP具有相同字节。

raw_log是程序保存的执行证据包，不是正式ValidationReport。失败日志被接受表示证据本身完成登记，不能推导构建成功。模型来源tool/test、构建执行来源、PASS/FAIL/BLOCKED/NOT_RUN仍分别保留。

## 原子凭据与读取边界

每次发布先创建不可变proposed payload，追加result登记事件，再使用DecisionJournal事务提交accept状态、decision事件和原子receipt。result和decision共享correlationId，decision.causationId关联result。所有登记事件sender为orchestrator，准确表示程序登记行为；不是伪装成模型自主执行工具，也不是完整Agent dispatch传输实现。

新增两个内部存储端口：ArtifactStore.list_accepted列出当前inputRevision的accepted元数据；DecisionJournal.committed_message_ids读取真实事务提交凭据。TaskService只暴露同时具有accepted状态、accept事件和原子凭据的引用。旧版独立写状态/事件且缺receipt的记录会拒绝暴露。

TaskView.latestArtifacts由M03权威记录重建。因此即使产物事务已提交而任务视图尚未更新，查询也能找到已接受产物；不需要重新请求模型。SQLite任务状态与M03登记并非跨库统一事务，任务仍可能停在中间阶段；沿用上一批的保守中断规则，不自动重放。

读取只接受requestId、artifactId和revision，不接受本机源文件路径或客户端自填的hash/ref。读取时重新核验登记身份、所属请求、不可变路径与SHA-256。proposed/rejected/superseded或无审计凭据的记录不可导出。HAP额外要求任务COMPLETED；取消或未完成请求不能导出HAP。

源码ZIP可以在构建缺环境或失败时读取，便于检查和移交；这不代表source_build交付已通过。元数据列表本身不逐次重新读取所有二进制文件，完整字节校验发生在实际读取/导出时。

## CLI

复用[任务生命周期报告](task-lifecycle-report.md)中的task_options公共参数。新命令：

```sh
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" events REQUEST_ID --after 0 --limit 100
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" export REQUEST_ID source_archive --revision 1 --output generated-source.zip
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" export REQUEST_ID raw_log --revision 1 --output execution-evidence.json
backend/.venv/bin/python -m opencard.orchestration.cli "${task_options[@]}" export REQUEST_ID hap --revision 1 --output generated-unsigned.hap
```

将REQUEST_ID替换为返回的实际编号。events支持游标分页，返回EventPage。export先完成登记与hash验证，再独占创建目标文件；已有文件或符号链接会失败，不覆盖用户文件。输出位置由本机CLI用户指定，不会成为未来HTTP接口的任意文件路径参数。

超时或进程中断时仍保留原始run目录与任务审计，本轮未自动补登记所有中断日志。

任务根内新增registry/<taskId>/<requestId>，存放M03登记、不可变payload与events.jsonl。既有requests/<requestId>/flow工程与构建目录保留。旧任务不会自动补登记，也不会因查询而重新调用模型或重编译。

## 实际验证

运行目录：`runs/registered-artifacts-smoke-20261111-221434`。

- 两次HTTPX MockTransport响应通过真实角色解析和生成器，模型明确execution_kind=test。
- 正式profile→CardSpec→LayoutSpec引用链完成，真实OpenHarmony API20构建execution_kind=tool、exit=0、PASS，TaskView=COMPLETED。
- 登记8类产物，生成16条result/decision事件和8份原子接受凭据；逐个读取并匹配SHA-256。
- 源码ZIP逐文件匹配manifest；重复advance不触发第三次模型调用。
- 关闭服务后用一个禁止创建模型客户端的新实例完成所有产物读回和凭据验证。
- [读回验证](../logs/registered-artifacts-smoke-20261111-221434/readback-verification.json)、[TaskView](../logs/registered-artifacts-smoke-20261111-221434/task-view.json)、[审计事件](../logs/registered-artifacts-smoke-20261111-221434/events.json)、同目录specs/manifest/真实构建报告/日志已保留。

222项测试覆盖登记幂等、跨实例读取、投影失败修复、只有result无accept时拒绝导出、缺原子凭据的旧接受记录、下游真实引用、错误布局拒绝接受、失败/阻塞证据保留、跨请求与路径读取、文件篡改、ZIP缓存排除/源码校验、CLI禁止覆盖文件等。Ruff与Mypy对39个源码文件通过。

## 后续范围

尚未实现澄清答复恢复、跨请求修改与输入代数、完整Agent dispatch/clarification/error/cancel信封接线、TaskRequest正式登记、ValidationReport/DeliveryIndex总体汇总、有限自动修复、HTTP API和网页。源码归档是M04确定性输出，尚无自由生成ArkTS的代码Agent。开发板仍未连接、未刷机。
