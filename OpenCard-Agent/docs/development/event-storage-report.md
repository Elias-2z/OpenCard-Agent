# M03：事件日志、游标和投影恢复

日期：2026-11-11。实现：backend/src/opencard/artifacts/event_store.py。

## 已落地接口

contracts.internal：NewEvent、EventRecord、EventPage；contracts.ports：EventStore。

```python
append_event(context, NewEvent(event_type='result', message=message)) -> EventRecord
read_events(context, after_sequence=0, limit=100) -> EventPage
```

消息沿用原0.1.0 Schema，eventType必须匹配message.kind。taskId/requestId/inputRevision必须匹配RuntimeContext；序号与recordedAt由存储分配，不接受调用方指定。记录格式为sequence/eventType/recordedAt/message，Message序列化仍是扁平信封。

事件在request内从1递增；游标是已读序号，不是时间戳。分页limit为1..1000，禁止bool冒充整数。空页保留输入游标，hasMore通过额外读取一条计算。历史输入代数的事件可读取，存储不负责判断流程执行到哪一步。

同messageId或idempotencyKey且内容相同返回既有记录；键相同内容不同、或分别命中两个不同既有事件，报PROTOCOL_IDEMPOTENCY_CONFLICT。消息结构先校验，但角色是否被授权、阶段/因果关系是否有效仍由编排器负责。

## 持久化决策

复用request-local registry.sqlite3，通过BEGIN IMMEDIATE串行分配序号和唯一消息键。SQLite提交记录是权威事件源；events.jsonl是可重建镜像，每个事件严格占一行。这是对原“追加JSONL事件日志”方案的具体落地选择，不新增数据库服务或第三方依赖。

先验证/同步已有镜像，再提交新事件，最后刷新JSONL。刷新用临时文件、fsync和replace；提交后刷新失败可能返回错误，但事件已经保存，调用者必须复用原消息身份重试，不能重新分配messageId来“重发”。重试不会新增重复事件。

读取也会恢复缺失或落后的镜像。非完整尾行先将原始镜像完整备份到events-recovery-{id}.bin，再从已提交事件重建。完整记录若与权威前缀不符则EVENT_LOG_CORRUPT，保留现场，不自动吞掉或重写。备份不是模型摘要，保留原始字节（包括非法UTF-8）。

默认每请求事件镜像上限16MiB，超过上限的新事件不提交。当前每次同步会扫描请求内事件，适合小规模MVP；高吞吐或大日志需要后续增量投影优化，不宣称无限扩展。

## 实际检查

后端94项测试通过，Ruff通过，Mypy对16个源码文件通过。新增测试覆盖分页/重开读取、JSONL单行格式、重复与键冲突、并发唯一序号及并发重复提交、半行原文备份、完整损坏拒绝、投影缺失恢复、提交后刷新失败重试、真实os.replace故障注入、符号链接隔离、参数与大小限制。

测试只在当前macOS/Python3.11执行，没有真实进程崩溃/断电实验；采用受控故障注入验证指定中断点。

## 未实现边界

这是事件存储与镜像恢复，不是整个Agent任务恢复。没有跨“产物接受决策+事件追加”的统一原子操作，没有事件重放状态机、源码快照登记、执行器或模型调用。只有编排器能够消费已授权事件并决定下一步；不能把事件里写了PASS当成构建证据。

后续应先明确接受决策与事件提交的恢复协议，再补编排器重放。公开Schema未改版；本轮只新增进程内端口和DTO。
