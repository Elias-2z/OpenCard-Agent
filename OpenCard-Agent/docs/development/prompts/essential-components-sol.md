# Sol 开发交接 · 四种通用组件

按 A 关键数值、B 条目列表、C 状态清单、D 双值对照逐项实施，每项独立保存证据。C 复用 B 的行绑定，D 复用 A 的数值排版。画板右上角可切换两组设计。路径相对于包含 `backend/` 的 OpenCard-Agent 目录。工作区已有组件改动，接手时用 `git status --short` 和实际源码核对基线。[视觉规范](../essential-component-design.md) · [三尺寸设计稿](../../images/essential-components/board.html)

## 当前代码与可复用入口

| 位置 | 接入点和限制 |
| --- | --- |
| `backend/src/opencard/agents/requirements_data.py`、`agents/roles.py` | 静态输入支持字符串和两种结构化序列，分别为 `{label,value}` 数列与 `{time,event}` 日程。两者转成不同列定义的 `record_list`。普通数值目前以字符串承载，课程地点与取件码无法直接作为现有日程列。 |
| `backend/src/opencard/contracts/{card,layout}.py`、`schemas/v0.1/{card-spec,layout-spec}.schema.json`、`backend/examples/profile-static-three-sizes.json` | 契约能声明 `metric` 和 `list`，本次静态路径的能力准入、`validate_static_card` 与生成器仍使用文本语义及受限布局，无须开放模型生成这两种节点。 |
| `backend/src/opencard/validation/layout_coverage.py` | `check_layout_coverage` 校验各尺寸节点与 `informationId`/字段的对应关系，以及 `requiredIn`/省略记录。绑定一整个列表只证明字段覆盖，还要验证渲染后必需行和行内字段仍在。 |
| `backend/src/opencard/generation/{components,presentation,text_repair,static}.py` | `select_panel_face` 已共享给 4×4 面板的容量估算与 ArkTS 发射，有带单位的数量、时刻、短码。通用 `select_presentation` 依赖既定根节点和字段结构。实现 A 时可复用面板样式和选择流程，为单重点及三规格补窄范围候选。 |
| `backend/src/opencard/model_flow.py`、`generation/{trend,timeline}.py` | `model_flow` 接入正式候选、逐尺寸估算及模式记录。存在 `record_list` 时目前绕过通用面板选择，再尝试折线图、时间轴等分支。若 B 扩展列表形状，需显式识别系列、日程、列表，连同 `validate_static_card` 和 `format_field` 一起分流，避免新列表落入数列。 |

## A · 打通关键数值

```text
在 OpenCard-Agent 项目实施关键数值。先按 AGENTS.md 顺序阅读 docs/project-direction.md、docs/PROGRESS.md 最新段落、docs/development/08-adaptation-code-change-plan.md、docs/development/03-roadmap.md。用户指定本次组件任务；按设计稿和 docs/development/essential-component-design.md 实施。保留现有改动、旧请求默认 2×2、模型预算、覆盖校验、真实构建门禁和产物引用。此阶段只实施关键数值。

主用例：本周有 2 项待交作业，数据库实验周五 18:00 截止，课程报告周日 20:00 截止；指定小卡仅显示本周待交数量，横卡另显示数据库实验及截止，大卡同时列两项及各自截止。计数、作业名、截止时间保持原绑定；主用例明确指定横卡重点，泛化用例没有可比较的截止日期基准时不得推断「最早」。2×2 用标签、大数字「2 项」、本周范围；2×4 左侧数值、右侧关联截止；4×4 上方数值，下方两项列表。补一个其他业务的同结构例验证复用，例如「本月剩余额度 125.5 元」。

用现有字符串字段表达明确带单位的单个数值。基于用户要求、信息优先级和字段语义判定唯一数值焦点，避免依赖作业标题、固定字段 ID 或只数数字字符。保留原始符号、精度、单位和时间范围；模型未给出可确认的单位、编号或短码、单独日期时间、比例和已有进度、多个并列主值、明确纯文字要求均需要有可预期的拒选结果。覆盖零和有意义的负数。原字符串是文字回退来源；输入只给作业名而无计数时先使用文字，除非给了完整集合且用户明确要求计算数量，并另有确定性和覆盖证明。

在 generation/presentation.py 或相邻的现有策略入口做逐尺寸候选。在 generation/components.py 中复用纯选型与尺寸参数，保持 generation/text_repair.py 和 generation/static.py 读取同一渲染决策。优先用原有 Text 字段绑定，调整视觉分组与字号时保留 informationId、节点唯一性和原省略关系。依最小与默认视口检查数值和行的实际占位，样式放不下时回到同内容的文字布局。必需信息仍放不下时沿用 text_capacity 的 WAITING_INPUT。记录每尺寸采用的模式或理由。

在 workflows/card-generation/example/assignment-metric 增加 description.txt、requirements-response.json、layout-response.json，按 class-schedule 的三文件约定接入 backend/src/opencard/workflows/reproduce.py 的 Example。用正式流程固定响应复现。至少检查正常值、纯文字、零/负数、长值、取件码和现有进度；相关回归放 backend/tests/generation 与 backend/tests/orchestration/test_multisize_flow.py。执行文末命令并交接请求 ID、逐尺寸结果、产物和证据。完成 A 并保存验证结果后可继续 B。
```

## B · 打通条目列表

```text
接着实施条目列表，先阅读 A 的改动与结果以及本交接的当前代码表。复用 A 的逐尺寸选择、容量与发射共用规则、文字回退和分项证据。保留关键数值、日程时间轴、折线和已有文字任务。

固定用例 1：明日 08:30 软件工程（博学楼 302）、10:15 数据结构（知行楼 205）、14:00 计算机网络（博学楼 401）。用户指定小卡看第一条且带地点；横卡列全三条时间和名称；大卡列全三条及地点。用例 2：南门驿站 03-0216、北区快递柜 07-0831、西门服务点 02-0148。用户指定小卡看第一组，横卡和大卡列全。顺序按明确输入保留，取件码按字符串逐字保留。2×2 突出用户指定的一条，2×4 列成紧凑的同级行，4×4 放大首条再追加其余行。任何尺寸要求同级展示时保持同级；没有日期基准或优先规则时不用「下一项」。按缩减权限，地点只在横卡明确可选时省略。

先尝试以已有 Text 字段和原子行绑定完成首版，例如每个条目的字符串保留完整的主信息与配对值，再依明确的名单、字段语义和顺序呈现。若句子拆分或逐尺寸字段覆盖无法得到可靠保证，就用有限的结构化列表。在 requirements_data.py 为首版列形状增加明确分支，保持旧字符串、数列、日程入参兼容。课程的时间/名称/可选地点、取件的地点/原始码要保存在同一行，现有 CardSpec record_list/itemFields/sample 可承载已定义列。对形状、条数、空值和行内字段进行校验；同步角色提示、静态准入、格式化和按尺寸消费的入口及相应回归用例。简短文字摘要若单独绑定，须与列表的所选行一致。一个整列表字段无法单独证明逐行覆盖，增加针对最终选型、发射内容的逐尺寸断言；必要时对规格要求显式绑定，现有覆盖规则继续执行。

触发依赖重复、同构、已配对的条目和展示意图。保持图表和时间轴的既有判定，对明确列表/纯文字要求执行对应的布局。拒选无可靠配对、单条、混合结构、用户明确指定纯文字和超出条件的列表，先走保留原有顺序和配对的文字布局。缺地点仍保留已知信息，缺必需的取件码或无法确定码对应哪一条时走既有澄清。条数和长文本以本次目标的可用空间和必需信息判断，不根据样稿固定截成三条；必需四条超限时既不截条也不把宽卡通过误算为小卡通过。测试重复地点或同一时刻、前导零和连字符、缺地点、缺码、长地点、小卡明确要求全列和用户明确纯文字。增加 course-entries、pickup-entries 两组固定响应和 Example 参数，按文末验收。
```

## C · 在条目列表上实现状态清单

```text
按视觉规范“答辩准备”的完整原话，用 B 的条目结构绑定事项、状态原文及源顺序。先核对 B 实际实现和行内字段覆盖，通过正常需求 → 布局 → 容量 → ArkTS 入口选型。仅用明确的状态语义归类。数据未提供状态时保留未知含义，遇到未识别的自定义状态沿用原文列表。复用原有纯文字分支。静态勾号旁保留状态文字，禁止添加可点击控件。

小卡按明确的缩减权限突出缺项；横卡列出全部事项与状态；大卡突出用户指定重点且其余项目各出现一次。完整集合和明确状态才允许从行中推导缺项数，未知、未完成和零各有不同含义。用答辩和行前准备两个领域检验触发；补全准备好、两个缺项、状态未知、空集合、同名不同状态、长名称及禁止摘要的回归。检查逐尺寸最终行内容、状态与原始条目配对、遗漏授权和容量。把 defense-checklist 注册为固定响应示例，按下节实编并核对六个实际视口。
```

## D · 从两个有共同口径的值生成对照

```text
复用 A 的值和单位排版。读取视觉规范中学习时长与手机话费两条原话，为每组保留标签、源字段、数值原文、单位和口径。学习时长是一个复合时长，两个有标签的时长才构成一组比较。不要从一串任意数字或不同指标猜出对照。优先复用字段与信息优先级，保持原始顺序与精度，处理零和负数。主次无法确定时用同等强调。无明确比较意图时沿用已支持的表达；不同口径、缺单位或缺参照值时展示带标签的已知事实，必要时走既有澄清。首版只展示给定两值，不自动生成百分比。

小卡与宽卡必须保住两个时期、两个值、各自单位；大卡有独立明细才拓展，绑定正确时期。生成、估算、回退共用选型结果。测试基期为零、两值相等、货币尾零、复合时长、不同币种、不同统计时段口径、超长标签及不允许省略参照值。加入 study-comparison、bill-comparison 两组正式固定响应示例，回归 reading 的进度和 study-trend 的趋势。每例六个 SDK 视口均核对读序、基线对齐、原始精度和字段对应。
```

## 复现与验收

以下命令交给 Sol 执行。此文编写时对入口做了只读核对，六个新示例参数按 A 至 D 的开发阶段注册，执行当前已实现阶段对应的命令。

```sh
cd backend
uv run --locked pytest -q tests/generation tests/validation tests/orchestration/test_multisize_flow.py tests/workflows
uv run --locked pytest -q -m 'not requires_model'
uv run --locked ruff check src tests
uv run --locked mypy src

mkdir -p ../runs
opencard_run="$(date +%Y%m%d-%H%M%S)"
export opencard_run
replay_card() {
  uv run --locked python -m opencard.workflows.reproduce \
    --example "$1" --project-root .. --output "../runs/essential-$opencard_run-$1" \
    --deveco-contents /Applications/DevEco-Studio.app/Contents \
    --sdk-root "$HOME/Library/OpenHarmony/Sdk" &&
  uv run --locked python -m opencard.orchestration.bundle_cli \
    "../runs/essential-$opencard_run-$1/evidence.zip"
}
# A 至少复现 assignment-metric、reading。B 复现两组列表和旧分支。
replay_card assignment-metric
replay_card reading
replay_card course-entries
replay_card pickup-entries
replay_card pickup
replay_card class-schedule
replay_card study-trend
# C、D 完成后复现新增样例
replay_card defense-checklist
replay_card study-comparison
replay_card bill-comparison
```

- **离线工作流**逐尺寸检查布局覆盖、选型/回退、必需内容和 `flow/text-capacity.json`，注明模型响应固定。SDK 不可用时仍运行离线测试，实编记 BLOCKED。
- **真实实编**检查每个新请求的 HAP、源码、尺寸注册及交接包。输出路径含 `final-task.json` 和 `tasks/requests/<请求ID>/flow/source`。SDK 实编和交接包核验单独列结果。
- **实际视觉**每个新请求从同一生成工程的 `entry/src/main/ets/widget/pages/WidgetCard.ets` 采集六个视口。按 `backend/examples/display-targets-three-sizes.json` 检查 132×132/140×140、285×132/300×140、285×293/300×312 vp。A 六张，B 十二张，C 六张，D 十二张。检查文字、单位、行关系、顺序、必需字段及截断。按 [预览关联流程](../task-preview-link-report.md) 登记新截图并导出、重新核验含预览的交接包。HTML 设计稿是视觉参考。
- **真实模型和设备**本交接实施验收使用固定响应，真实模型、真机及模拟器桌面、大字体和其他系统主题分别记 NOT_RUN。按请求及尺寸交付模式、回退原因、必需字段、构建和预览状态、命令与证据路径。
