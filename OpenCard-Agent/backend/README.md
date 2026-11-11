# OpenCard Agent 后端：第一批可运行代码

需要 Python 3.11 和 uv；无需鸿蒙 SDK、模型密钥或数据库。

```sh
cd OpenCard-Agent/backend
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked ruff check src tests
uv run --locked mypy src
uv run --locked opencard card-spec ../schemas/examples/v0.1/card-spec.json
```

首次同步会下载本项目依赖到 .venv；版本固定在 uv.lock，不修改全局Python环境。

## 当前实现

- 11份原始Schema中的10种独立契约（common是引用库）可离线结构校验。
- 全部10种独立契约返回Pydantic强类型对象；message以kind区分六种信封，Message.root是具体消息，序列化仍为扁平信封。
- 严格JSON入口拒绝重复键、NaN/Infinity、非法UTF-8、超过2MiB输入和超过64层嵌套。
- 稳定UTF-8序列化，以及opencard命令行检查入口。
- `check_layout_coverage`：尺寸集合、实际字段绑定、进度字段顺序、必需信息、容器假覆盖和省略规则。
- 222项测试，Ruff与Mypy检查通过。

## 公开入口与范围

`opencard.contracts.parse_contract(kind, raw, schema_dir=None)`：kind使用Schema文件名前缀，例如card-spec；可显式注入Schema目录。默认从已安装wheel内资源或源码相对位置读取，不依赖当前工作目录。不为解析引用联网。

`serialize_contract(value)` 按实际字节生成可哈希JSON；它不接受/登记正式产物，不证明语义合法。

`opencard.validation.check_layout_coverage(layout, card)` 返回公共Issue列表（含稳定ID、fingerprint和字段位置）。它是M02局部纯函数，不是完整check_layout；尚未实现能力准入、全部字段/派生语义、资产安全、源码与证据核验。不要将其空错误列表直接当产品PASS。

## 后续开发

已落地公共Issue/CheckResult、稳定诊断工厂，以及M03首批ArtifactDraft/StoredArtifact/RuntimeContext/PortError和ArtifactStore端口。FileArtifactStore已实现put_proposed/read_verified/set_decision，包含请求隔离、不可变文件、SQLite事务登记和哈希验证；EventStore的append_event/read_events及NewEvent/EventRecord/EventPage也已落地；BuildRunner已落地，ModelClient及需求/布局角色现已实现；完整任务编排仍待实现。RuntimeContext保留任务身份和根路径；新增RunContext提供单次构建取消/截止时间。文件存储和事件追加现已实现，下一步推进受控源码快照、最小工程生成与真实构建链。

已实现首版确定性工程生成（固定specs，2×2 Column/Text），已有DeepSeek调用适配器和需求/布局角色，尚无网页API服务或修复循环。本次测试不代表新卡片编译/预览通过。设计与分工见[开发指南](../docs/development/README.md)。

M03使用方式、状态规则、恢复边界及测试范围见[存储实现报告](../docs/development/artifact-storage-report.md)。SQLite只用作本地索引，无额外服务依赖。

事件日志与游标：`FileEventStore`提供请求内追加、幂等检查、分页和JSONL镜像恢复。使用说明与未实现的整流程恢复边界见[事件存储报告](../docs/development/event-storage-report.md)。

工作流决策使用`FileDecisionJournal.commit_decision`，在同一事务内更新产物状态并登记事件；普通append_event不再接受decision。重试和兼容边界见[原子决策说明](../docs/development/atomic-decision-report.md)。

首条生成链已实际编译PASS，见[生成与构建报告](../docs/development/generator-report.md)。新生成卡片尚未预览或运行在设备上。

已提供一条命令生成并实际编译：`python -m opencard.bootstrap`；独立构建入口为`python -m opencard.execution.cli`。参数、真实PASS证据和限制见[构建器报告](../docs/development/build-runner-report.md)。无需依赖大模型即可复现完整静态生成/编译流程。

DeepSeek入口：`python -m opencard.model_flow`。需要在运行命令的同一终端设置`DEEPSEEK_API_KEY`；[配置、调用预算与验证状态](../docs/development/deepseek-report.md)。已完成一次真实deepseek-flash需求→布局→生成→OpenHarmony API20编译测试，结果PASS；新卡片预览NOT_RUN。密钥未保存在项目中，后续运行仍需自行配置。

任务入口：`python -m opencard.orchestration.cli`，支持submit/get/advance/cancel/history/recover。submit不调用模型，advance才执行；已认领任务不自动重放。用法、状态、预算和当前限制见[任务生命周期报告](../docs/development/task-lifecycle-report.md)。TaskService端口位于contracts.tasks，ports重导出；没有HTTP服务。

正式产物接线已完成：TaskView.latestArtifacts从M03接受状态与原子凭据重建，规范引用连接到正式profile/CardSpec。任务CLI新增events/export，支持源码ZIP和已完成任务HAP，读取时校验hash，导出不覆盖已有文件。用法见[登记与导出报告](../docs/development/registered-artifacts-report.md)。这仍不是完整Agent消息调度或HTTP服务。
