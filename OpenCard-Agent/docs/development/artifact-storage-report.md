# M03：首批产物存储实现

日期：2026-11-11。实现路径：backend/src/opencard/artifacts/file_store.py。基于首批ArtifactStore端口，没有改动公共Schema或接口签名。

## 使用方式

```python
from pathlib import Path
from opencard.artifacts import FileArtifactStore
from opencard.contracts.internal import ArtifactDraft, RuntimeContext

root = Path('runs').resolve()
store = FileArtifactStore(root)
context = RuntimeContext('task_demo', 'request_demo', 1,
                         root / 'task_demo' / 'request_demo')
item = store.put_proposed(context, ArtifactDraft(
    'user_input', '0.1.0', b'{"description":"example"}', 'application/json'))
assert store.read_verified(context, item.ref) == b'{"description":"example"}'
# 只有编排器完成业务检查后才应接受；存储自身不判断用户需求。
accepted = store.set_decision(context, item.ref, 'accept')
```

目录：`runs/{taskId}/{requestId}/registry.sqlite3` 保存登记元数据，`artifacts/{kind}/r0001.data` 保存原始字节。ArtifactRef.path相对request目录。SQLite使用Python标准库，不新增依赖或外部数据库服务。

## 行为约定

- 每个request中，artifactId使用kind；每种kind的revision独立递增。该规则补足目前ArtifactDraft不包含逻辑ID的接口，后续多卡片/多同类逻辑产物需另行扩展，不能假设已有任意artifactId分配接口。
- 同kind、输入代数、hash、协议和媒体类型重复写入，返回既有引用与当前状态。新输入代数即使字节相同也产生新revision。已拒绝的产物重复提交仍返回rejected，不自动洗回proposed。
- payload先写临时文件并fsync，再用不覆盖的硬链接安装；元数据在SQLite事务内登记。文件写入失败不会登记成功。
- 两次决策相同可幂等返回；允许proposed→accepted/rejected、accepted→superseded。终态不能重新接受。决策前核验hash和输入代数。
- read_verified允许读取本请求任意已登记状态，用于诊断。它不保证accepted；下游只消费accepted由编排器执行，而不是把“读到字节”当验收通过。
- 处理退出导致payload已安装但元数据未提交时，同内容重试可恢复为proposed。若存在同位置不同内容孤儿文件，拒绝覆盖并报冲突，保留现场。

## 安全与范围

校验任务/请求ID和task_root对应关系；拒绝绝对路径、..、空路径段、反斜杠、盘符及符号链接越界。消费时要求引用全部字段与本请求登记相符，并核对文件实际SHA-256。默认payload上限64MiB。

存储根必须为本应用私有工作区，不支持不可信进程同时替换目录或篡改SQLite文件的场景，不声称实现OS级沙箱或对恶意本机用户的竞争攻击防护。没有网络或密钥访问。调用方仍必须完成Schema、语义与证据检查。

本轮没有事件日志、事件与接受决策的统一恢复协议、源码快照接口或清理策略；也没有模型、编排器、构建或预览接线。不得把SQLite登记状态当真实构建证据。

## 实际验证

完整后端74项测试通过，Ruff检查通过，Mypy对15个源码文件检查通过。

新增测试覆盖：重开读取、重复写入、新版本保留、接受/拒绝/失效状态、旧输入代数、内容篡改、伪造引用、跨请求读取、路径穿越、payload/registry/request目录符号链接、模拟写失败回滚、8次并发重复写仅一条登记、未提交payload恢复、大小与上下文限制。

仅在当前macOS/Python3.11环境执行；未宣称Windows/Linux、突然断电耐久性或完整多进程恢复已通过。测试注入故障明确属于测试，不是真实磁盘故障。

下一步建议：补齐M03事件追加/游标/恢复端口与测试，随后连接M02证据汇总；工程生成仍须按既有G1计划逐步实现。
