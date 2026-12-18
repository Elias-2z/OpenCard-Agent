# 外部业务数据接入

开发者在本地提交静态 JSON 快照。任务服务沿用 submit、advance、get、export-bundle。规范化器输出现有 CardSpec 可用的数据，需求智能体决定信息与尺寸，布局智能体负责绑定和布局，源码生成和 Hvigor 验收沿用既有门禁。

## JSON 协议

`version` 默认 1，`dataPolicy` 必须为 `synthetic_or_redacted`，确认输入是模拟或脱敏的生成样例。必填 `source`、`description`、`data`，默认尺寸 `2x2`。可选 `title`、`sizes`、`theme`、`constraints`、`fields` 和 `progress`。不指定标题时使用 `source`。

`fields` 以 JSON Pointer 标注原始数据字段，例如 `"/course/name"`。字段可声明 `id`、`type`、`label`、`description`、`unit`、`nullable`、`requiredIn`。顶层合法标识保留，其他标识按原始路径稳定生成，也可显式指定。对象递归映射到叶子。标量以静态文字进入现有 CardSpec，原始类型和值及对应关系保留在 `user_input`。数列 `[{ "label": "12月17日", "value": 6200 }]` 使用统一单位，日程记录使用 `time/event`，待办记录使用 `name/status/due`。其他数组以有界静态文字处理。声明 `nullable: true` 的字段收到 `null` 时以「字段名 未提供」显示，映射仍保留声明类型。`progress` 通过 `value` 和 `total` 两个 JSON Pointer 声明同单位数量关系，组合展示字段由程序生成。

输入最多 64 KiB，映射结果最多 32 个字段。重复键、未知属性、缺少已声明字段、类型冲突、非有限或超安全范围数值、超长文本、过深结构和凭据字段会被拒绝。序列和日程还受既有静态生成限制。容量不足沿用任务等待或失败处理。完整进度支持以 [测试报告](TEST_REPORT.md) 为准。

要求模型引用稳定字段名并沿用原始字段标签。CardSpec 的标题和数据由程序注入。布局中的事实值通过字段绑定，文字常量只能使用已提供标题。默认要求每项数据在至少一个所需规格中有明确绑定，`requiredIn` 可指定必须展示的尺寸。显式进度组合可以覆盖分子和分母，避免重复显示。满足既有尺寸容量的整型金额和计数可使用原生进度，带小数或容量不足时保留准确的文字值。要保留小数尾零等原始显示格式，请用字符串提供该字段。

可通过 `ExternalRequest.model_json_schema(by_alias=True)` 从 Python 获取 JSON Schema。字段与尺寸的交叉约束由规范化器及现有任务服务校验。

## Python

```python
from pathlib import Path
from opencard.agents import DeepSeekClient
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import ToolchainConfig
from opencard.orchestration import LocalTaskService

root = Path("/path/to/OpenCard-Agent/OpenCard-Agent")
samples = root / "backend/examples"
targets = DisplayTargets.model_validate_json(
    (samples / "display-targets-three-sizes.json").read_bytes()
)
service = LocalTaskService(
    Path("/path/to/new/task-store"),
    profile=samples / "profile-static-three-sizes.json",
    template=root / "examples/baseline-card",
    template_manifest=root / "schemas/examples/v0.1/source-manifest.json",
    client_factory=DeepSeekClient.from_env,
    config=ToolchainConfig(Path("/path/to/DevEco/Contents"), Path("/path/to/SDK")),
)
task = service.submit_external(
    (samples / "developer-integration/budget.json").read_bytes(),
    idempotency_key="budget-sample-v1",
    display_targets=targets,
)
# After checking toolchain, authorization and input, call await service.advance(task.request_id).
```

提交返回 TaskView，包含任务和请求 ID、状态、预算、检查项及已登记产物引用。`get` 查询状态，`read_artifact` 按已登记的 ID 获取字节，`export-bundle` 需要通过现有完成门禁。多规格示例使用随仓库附带的 OpenHarmony API 20 Previewer 档案。使用其他目标时，提供与尺寸相符的已验证档案。

## CLI 与 Skill

先按 [Skill 执行参考](../../skills/opencard-agent/references/execution.md) 定义 `task()`，再从 backend 执行：

```sh
task submit --data-file examples/developer-integration/budget.json \
  --display-targets examples/display-targets-three-sizes.json \
  --idempotency-key budget-sample-v1 --max-calls 2
task advance "$OPENCARD_REQUEST_ID"
task get "$OPENCARD_REQUEST_ID"
task export-bundle "$OPENCARD_REQUEST_ID" --output "$OPENCARD_BUNDLE"
```

将提交时返回的 `requestId` 作为后续调用参数。各场景示例在 `backend/examples/developer-integration/`。Skill 使用仓库中的 `skills/opencard-agent`，安装方法沿用项目 README 的项目级 Skill 发现配置。

## 数据和交付边界

本机提交不调用模型。执行 advance 时，配置的外部模型服务可能收到脱敏样例、字段说明和展示要求。数据策略是调用者声明，无法自动识别所有敏感数据。不要提交真实用户数据、凭据或整库。任务库和已登记的输入、产物均可包含实际提交的样例，交接前应核对。沿用现有预算及每任务单次领取机制。生成的原生工程由开发者自行集成，本接口提供静态快照生成。
