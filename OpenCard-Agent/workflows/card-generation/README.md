# 卡片生成与适配工作流：CLI 交接入口 v1

答辩演示和复现步骤见[卡片及长文本适配演示](demos.md)。

这是宿主无关的工作流操作说明，复用 Python 模块和任务 CLI。当前已有独立环境探测、固定响应的真实构建复现、交接包导出与离线核验；已提供仓库内Codex格式Skill分发包，项目级发现及元数据读取已实测通过，界面/模型触发尚未完成验收；没有自动截图或一键完成全部适配验收的命令。实现及验证见[本轮报告](../../docs/development/workflow-bundle-report.md)。

## 触发条件与输入范围

适合将一个静态任务卡需求生成为 OpenHarmony API20 ArkTS 服务卡片，选择 2×2、2×4、4×4 的唯一子集，并将实际构建与人工预览证据交接给他人。当前生成范围为 Column/Text、固定数据、分规格排版，不包含 API 数据接入、任意交互组件或所有华为设备兼容。

输入包括需求文字、规格集合、已确认视口的 displayTargets、相应 capability profile、只读模板、调用次数及执行时间上限。非默认规格必须提供匹配的能力配置与目标；不要只修改规格枚举或将一个输入映射为多个数据案例。源码身份、目标、输入和截图的对应关系由现有模块核对。

在现有场景规则之外，工作流支持按信息优先级适配三项静态文本。三项均须在请求规格中完整展示，并有唯一的 `primary`。2×2 尝试突出重点值，2×4 尝试双区，4×4 按文字容量尝试并排或上下分区。某个规格的新排法超出容量时，保留该规格已通过容量检查的布局。

## 环境与调用边界

- Python 3.11、uv；在 backend 执行 `uv sync --locked --group dev`，仅安装仓库锁定依赖到本地环境。
- 真实构建使用当前锁定基线：DevEco Studio 6.1.0.860 ARM、OpenHarmony API20 / 6.0.0.47 Beta1 的五组件、Node 18.20.1、JBR 21.0.8、Hvigor 6.23.7。现有构建器执行时探测版本；缺失/不匹配应保留 BLOCKED，不能用另一个 SDK 的通过结果替代。
- 自然语言执行还需操作者在进程环境配置 `DEEPSEEK_API_KEY` 并确认本次运行预算。只执行 submit/get/preview-reports/export-bundle 或离线核验不调用模型；不要把密钥写进需求、文件或 Git。
- 实际预览当前由 DevEco Previewer 人工采集，再登记与关联；没有自动渲染，也没有真机/模拟器运行证据。离线核验只需要 Python 运行依赖，无需 SDK、模型密钥、原任务库或模板。

只读环境报告见[环境记录](../../docs/environment-report.md)。这里没有 SDK 自动安装步骤，运行失败也不修改全局配置。

## 0. 检查锁定工具链

在 backend 目录、准备执行生成任务前运行：

```sh
uv run --locked python -m opencard.execution.doctor \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

返回PASS/退出0表示当前构建器的已实现探测项通过；BLOCKED/退出2表示缺失或版本不匹配。检查五个SDK组件元数据、实际Node/Java版本、Hvigor元数据及入口，另检查Python范围。这里不会创建任务、编译、渲染、请求模型或安装SDK。报告中的四类执行状态均为NOT_RUN。

默认不要求模型密钥。如果准备运行本次已授权的真实模型任务，可在同一环境自行配置密钥，并加`--require-model-key`检查是否非空；PRESENT不表示凭据有效、API可达或有余额。原始密钥不进入报告或版本探测子进程。

该入口不检测IDE UI版本、ohpm/hdc、磁盘空间、完整SDK二进制或模板/输入合法性；这些已实现检查项的PASS不能代替实际构建/适配结果。完整范围与实际缺工具/缺密钥结果见[环境探测报告](../../docs/development/workflow-doctor-report.md)。

## 固定响应快速复现（不调用模型API）

可以先用这一条工作流验证本机的完整source_build链。它内部先执行环境探测，使用工作流自带的两份固定响应，之后调用未替换的SDK构建器与交接模块；不需要DEEPSEEK_API_KEY。

```sh
# 当前目录为 backend
mkdir -p ../runs
uv run --locked python -m opencard.workflows.reproduce \
  --project-root .. \
  --output ../runs/my-fixed-workflow-001 \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

输出目录必须不存在，父目录需已存在。环境缺失返回BLOCKED/2并且不创建输出；成功返回PASS/0并保存environment.json、示例哈希、tasks/、final-task.json、result.json和evidence.zip。失败/等待保留新目录和诊断，不能用相同输出目录重复覆盖；没有自动重试。

此命令默认生成“本周学习”三规格静态示例。可用 `--example reading`、`--example course`、`--example meeting`、`--example travel` 或 `--example pickup` 分别复现阅读、作业、会议、旅行或取件提醒卡。两次固定响应标为 `test`，实际编译由已验证工具链执行。新交接包的 `previewSummaries` 在采集新预览前为空。跨电脑复现需要完整仓库和锁定工具链。

本轮实际干净目录构建、交接和离线核验记录见[复现报告](../../docs/development/workflow-reproduce-report.md)。若要处理自然语言需求，继续按下面步骤显式提交与执行真实模型任务。

## 1. 定义并提交任务

以下以仓库根目录下的 backend 为工作目录，输出使用独立 runs 目录；换电脑后应从自己的环境路径设置工具链。下面函数仅统一已有 CLI 参数，不实现第二套生成或构建逻辑。

```sh
cd OpenCard-Agent/backend
export OPENCARD_TASK_ROOT=../runs/my-card-tasks
export OPENCARD_DEVECO_CONTENTS=/Applications/DevEco-Studio.app/Contents
export OPENCARD_SDK_ROOT="$HOME/Library/OpenHarmony/Sdk"

task() {
  uv run --locked python -m opencard.orchestration.cli \
    --root "$OPENCARD_TASK_ROOT" \
    --profile examples/profile-static-three-sizes.json \
    --template ../examples/baseline-card \
    --template-manifest ../schemas/examples/v0.1/source-manifest.json \
    --deveco-contents "$OPENCARD_DEVECO_CONTENTS" \
    --sdk-root "$OPENCARD_SDK_ROOT" "$@"
}

task submit --description '本周学习：完成数据库实验，周五20:00截止' \
  --idempotency-key demo-three-size-001 \
  --sizes 2x2 2x4 4x4 \
  --display-targets examples/display-targets-three-sizes.json \
  --max-calls 3 --max-active-seconds 360
```

保存返回的 requestId。相同幂等键与相同输入返回原任务；改变需求需使用新键。此步骤不调用模型。已有历史请求不因更换配置而升级能力或自动执行。

## 2. 执行、查询与失败处理

将下面示意 ID 换为上一步实际值。`advance` 会调用真实模型并执行构建，需配置凭据、费用预算与 SDK 路径。正常请求调用需求和布局 Agent 各一次。`--max-calls 3` 允许其中一个 Agent 在输出未通过协议校验时额外调用一次，重试仍计入费用。希望限制为两次时，提交时使用 `--max-calls 2`。

```sh
task advance req_REPLACE_WITH_ACTUAL_ID
task get req_REPLACE_WITH_ACTUAL_ID
```

| 结果 | 含义与后续操作 |
|---|---|
| COMPLETED | source_build 完成；分别读取 build 检查与适配报告，不能推导预览或设备 PASS |
| WAITING_INPUT | 保留容量/结构诊断；只在容量重提适用时，用 retry-capacity 创建新请求并人工精简文字，原失败及已用预算保留 |
| BLOCKED_ENVIRONMENT | 检查错误码对应的 SDK、工具或密钥；认领后的任务不自动重放模型调用，不能无限 advance 或自行扩预算 |
| FAILED | 用 get/history/events 定位错误，保留原日志，不交付为成功 |
| CANCELLED / 中断 | cancel 请求清理；异常认领使用 recover 显式收束，不能把恢复命令当作继续付费执行 |

任务 CLI 的原状态退出码：FAILED=1、BLOCKED_ENVIRONMENT=2、WAITING_INPUT=3。其他返回 0 的状态也必须读取 state；取消不是成功交付。容量重提说明见[重提报告](../../docs/development/capacity-resubmission-report.md)。

## 3. 登记实际适配证据

先冻结全部目标与评测规则，按实际生产输入建立受控预览快照，采集对应视口截图，通过 preview_cli 登记人工观察；最后调用：

```sh
task attach-preview req_REPLACE_WITH_ACTUAL_ID \
  --evidence-root /absolute/path/to/your-evidence-store \
  --selection /absolute/path/to/your-selection.json
task preview-reports req_REPLACE_WITH_ACTUAL_ID
```

选择结构、采集与身份约束见[任务关联说明](../../docs/development/task-preview-link-report.md)和[截图登记说明](../../docs/development/manual-preview-registration-report.md)。不要复制历史 selection 来给新源码赋予 PASS；案例的源、输入或目标不同会被拒绝。关联只支持一个与生产 CardSpec 匹配的数据案例。缺少观察保留 NOT_RUN；FAIL 不自动变成 PASS；原 TaskCheck.preview/device 不自动升级。

## 4. 导出完整交接包

已完成任务可执行：

```sh
task export-bundle req_REPLACE_WITH_ACTUAL_ID --output ../runs/my-card-evidence.zip
```

输出必须是不存在的路径，父目录必须已存在。该命令重新验证任务本地 M03 接受凭据和报告，再复制**全部已接受版本**，包括生产源码 ZIP、未签名 HAP、能力/输入/布局、构建记录、预览 manifest、规则、观察、PNG 及各版本报告。没有预览证据时仍可导出源码构建包，但报告列表为空，不能标为适配通过。未完成任务或缺少源码 ZIP/HAP 拒绝导出，错误不留下半个交付文件。所有执行/导出均保持原调用预算。

ZIP 根目录是 `manifest.json`，`artifacts/0000.data` 等文件名由程序生成，避免把引用路径当作写入路径。manifest 中每一项含原 ref、member、bytes；按 kind 找到 source_archive（本身为源码 ZIP）、hap 或 screenshot，再按 member 读取原始字节。没有单独复制源码目录，也不自动安装 HAP。

## 5. 在其他工作目录/电脑核验

将导出包与仓库代码交给合作者，安装锁定的 Python 依赖后：

```sh
uv run --locked python -m opencard.orchestration.bundle_cli /absolute/path/to/my-card-evidence.zip
```

核验不创建任务服务，不解压文件、不调用 SDK 或模型。它检查成员集合、体积预算、每份原始字节的大小与 SHA-256、报告依赖和案例汇总一致性。输出 `integrity=PASS` 只表示**复制内容与报告内部一致**，不是重新构建、重新预览、数字签名验证或重新接受 M03 产物；包不包含权威数据库凭据。运行退出码 0/1 表示完整性核验成功/失败，适配结果仍读取 previewSummaries；其中可同时保留部分、失败和通过报告。总解压后预算 512 MiB、最多4096个成员（含 manifest），manifest 不超过2 MiB；不解包嵌套源码 ZIP/HAP。

当前真实交接样例见[六视口报告](../../docs/development/task-six-view-report.md)及[交接核验记录](../../docs/logs/workflow-bundle-20261117/offline-verification.json)。Git 只保存证据索引，完整包保留在本机 runs，跨电脑需要主动复制；克隆文档不等于已有本地任务库。

需要重新生成和编译时，优先使用本文的`opencard.workflows.reproduce`入口。旧[固定响应验收脚本](../../docs/logs/multisize-task-20261116/reproduce.py)作为历史证据保留。新入口使用当前代码与新请求，不承诺历史二进制哈希，也不生成新的预览PASS。

## 当前未完成项

历史18例仍16 PASS、2 FAIL，2×2长文本容量问题保留。普通数据六视口通过只覆盖默认字体、当前主题、OpenHarmony API20 Previewer；商业 HarmonyOS、更多系统字体/主题、设备宿主和真实 DeepSeek 三规格均未通过本轮验证。独立环境探测入口已实现；工作流级复现案例已实现；最小Codex Skill分发包已提供；项目级发现已通过，界面/实际触发仍待验收；不将该说明包装成已自动验收全部适配条件的 Skill。

Codex格式的薄封装见[opencard-agent Skill](../../skills/opencard-agent/SKILL.md)，不会替换本文的可执行模块。包可复制到仓库外，但需显式定位完整项目与环境；本轮未安装到宿主，验证范围见[Skill报告](../../docs/development/opencard-skill-report.md)。

项目根的`.agents/skills/opencard-agent`已链接Skill源。当前宿主可从工作区及后端发现它；这不修改全局技能配置。已执行的宿主发现与尚未通过的界面验证见[接入报告](../../docs/development/project-skill-discovery-report.md)。
