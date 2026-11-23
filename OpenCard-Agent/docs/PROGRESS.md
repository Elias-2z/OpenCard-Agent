# 当前进度与续接入口

## 下一次开发从这里开始 · 陌生需求端到端验收

2026-11-23 已保存基线并登记首轮请求。本轮要验证用户通过 Skill 提交新需求后，工作流能否识别重点、生成可编译的服务卡片，并在三个规格完整呈现必需信息。

- [x] **保存基线。** 本地提交 `ee643f8`。481 项测试、Ruff 和 Mypy 通过。取件卡固定响应复现的 OpenHarmony API 20 实编和交接包核验通过，请求为 `req_aba4b7d2e4584def85e8eeb2b32a5782`。
- [x] **冻结 8 条需求。** 4 条有唯一重点、2 条有并列重点、1 条含长文本、1 条缺少关键信息。原话、必需字段和验收判断已定稿，8 条正式请求均已登记。 [冻结用例](../workflows/card-generation/unseen-acceptance.json)
- [ ] **运行首次测试。** 通过同一 Skill 入口提交原话，使用真实 DeepSeek 和现有调用预算。每条保留首次请求 ID 和结果。对生成的工程执行 OpenHarmony API 20 编译，逐一检查 2×2、2×4、4×4 的最小和默认画板。选两张代表卡在模拟器桌面复核，其中一张覆盖长文本或布局回退。
- [ ] **按结果修复并复测。** 优先处理丢失必需信息、阻塞生成或反复出现的问题。修复后重跑相关失败用例，再用 2 条全新需求复核。若首轮均符合预期，直接用 2 条新需求验证。

首轮请求及状态文件位于本机 `runs/unseen-acceptance-20261123/`，目前均为 `RECEIVED`，模型调用数为 0。SDK 环境检查通过。执行进程需配置 `DEEPSEEK_API_KEY`，再从项目目录运行 `bash workflows/card-generation/run-unseen-acceptance.sh advance`。脚本使用既有任务 CLI，只执行仍处于 `RECEIVED` 的请求，每条上限两次模型调用。生成和构建结束后，按表补填 SDK 预览及模拟器证据。

**验收记录**按需求逐行填写。保留首次结果，复测用新的请求 ID 另记。预期澄清的案例以追问是否准确判定，编译和预览填“不适用”。同门的 Windows 独立复测可并行安排。

| 用例与请求 ID | 预期重点或澄清问题 | 首次实际结果 | 实际编译 | 三规格可读性与字段完整性 | 模拟器复核 | 日志或截图 |
| --- | --- | --- | --- | --- | --- | --- |
| printing | 剩余打印额度 | 已登记 | 待执行 | 待执行 | 待选 | `printing.json` |
| watering | 下次浇水时间 | 已登记 | 待执行 | 待执行 | 待选 | `watering.json` |
| exhibition | 免费入场 | 已登记 | 待执行 | 待执行 | 待选 | `exhibition.json` |
| equipment | 待归还 | 已登记 | 待执行 | 待执行 | 待选 | `equipment.json` |
| workshop | 两条安全要求同等醒目 | 已登记 | 待执行 | 待执行 | 待选 | `workshop.json` |
| practice | 报到与开练时间同等醒目 | 已登记 | 待执行 | 待执行 | 待选 | `practice.json` |
| route-long | 北门醒目，保留指引全文 | 已登记 | 待执行 | 待执行 | 待选 | `route-long.json` |
| missing-departure | 追问末班时间和上车点 | 已登记 | 待判定 | 待判定 | 待判定 | `missing-departure.json` |

本轮以填写完整的逐例记录、主要问题及复核结果收口。影响阅读的裁切、遮挡随本轮处理。纯视觉留白留到美化阶段，多条需求出现相同展示需求时再安排新组件。

## 已有实现与验证记录

2026-11-23 通用静态文本卡片已接入主工作流。三项文本都有明确绑定、在请求规格中均必需，且只有一个 `primary` 时，可以按信息优先级选择布局。2×2 突出重点，2×4 分区，4×4 尝试并排或上下摆放。布局选择按规格分别做容量校验，容不下时保留该规格已有的合格布局。优先级并列时保留布局候选的安排。 [复现命令](../workflows/card-generation/demos.md)

用取件提醒、长地址取件提醒和备份状态三组固定响应完成 OpenHarmony API 20 实编。长地址在 2×2 换行、2×4 回退单列、4×4 改为上下分区。三组最小及默认画板共 18 份 SDK 预览均逐张复核并关联到对应源码，三份含预览交接包独立核验通过。目录分别为 `runs/pickup-demo-20261123/`、`runs/generic-pickup-long-20261123/` 和 `runs/generic-backup-20261123/`。真实模型和设备运行未执行。全量 481 项测试、Ruff 和 Mypy 通过。

2026-11-23 恢复核心生成与适配迭代，Windows 原生验收并行跟踪。会议卡 4×4 接入分区。短地点使用并排版，开始时间拆出时刻突出显示。长地点改用通栏。用已保存的会议样例和长地点变体离线运行两次，OpenHarmony API 20 实编及交接包核验均通过。两组 4×4 的最小和默认画板实际渲染，主题、时间和地点完整。截图独立保存于本机 `runs/meeting-square-20261123/` 和 `runs/meeting-square-long-20261123/`。设备运行未验证。

会议卡现可使用 `reproduce --example meeting` 复现。新任务 `req_7300f0aa28e8497bafc5b99eb8f0c0e4` 完成真实 OpenHarmony API 20 编译和交接包独立核验。界面 ArkTS 与上述已预览的短地点样例逐字节一致，新任务预览和设备运行仍为 `NOT_RUN`。[复现命令](../workflows/card-generation/demos.md)

先恢复 Windows 上的离线交接包核验，再处理原生一键复现。根据第一轮同门试跑记录，Windows 11 Intel x64 上用 OpenHarmony SDK 6.0.0.47（API 20）分步生成和编译了固定响应旅行卡，并在 HarmonyOS 6.0 模拟器桌面验证 2×2、2×4、4×4。四项必需信息均完整显示。Windows 一键流程在该次测试中未产出交接包。

| 待办 | 同门实际遇到的问题 | 后续验收 |
| --- | --- | --- |
| 模板换行 | Windows 检出的模板被转为 CRLF，生成报 `TEMPLATE_HASH_MISMATCH`。现通过模板目录的 `.gitattributes` 保留提交字节。 | 2026-11-20 本机以 `core.autocrlf=true` 验证前后两次干净检出。修改前 21 个文件哈希不匹配，修改后 21 个全部匹配，旅行卡在 Mac 上完成 API 20 实编和交接包核验。Windows 本机一键构建仍待验证。 |
| 离线包核验 | 第二轮试跑中 `bundle_cli` 因包初始化加载 `fcntl` 退出。已延迟导入任务服务，在禁止导入 `fcntl` 的新进程成功核验真实旅行卡交接包。 | 同门用 Windows 本机复测有效及损坏交接包。 |
| 中文路径导入 | 2026-11-23 在同门指南中提供 `uv sync --no-editable` 和对应运行命令，避开 editable 路径加载。 | Mac 中文路径的隔离安装在未设置 PYTHONPATH 时核验了六图交接包，104 项执行及任务服务测试通过。实编发现 Hvigor 拒绝中文构建工作区，改用英文输出路径后旅行卡实编与核验通过（请求 `req_17a58d915b2848b6911f910c5cd240c8`）。Windows 原生复测待完成。 |
| 文件锁 | 2026-11-20 新增 Windows `msvcrt.locking` 分支，对旧锁文件的第一个字节使用非阻塞独占锁。任务忙、异常解锁和既有中断恢复已在本机覆盖。 | Windows 原生进程间竞争与异常退出仍待实测。 |
| 工具链与构建进程 | Windows 路径使用 DevEco 安装根目录中的内置 Node、Java 和 Hvigor，沿用锁定版本。Windows 启动器先加入 Job Object，再启动构建。取消、超时与日志超限结束启动器时，系统回收同组子进程。若不能创建受控环境，doctor 返回 `WINDOWS_JOB_UNAVAILABLE`。 | Windows 原生执行仍待验收。Mac 回归覆盖真实编译、进程取消及超时清理。Windows 目标类型检查和启动器替身通过。 |

当前主线转向卡片视觉设计。2026-11-19 完成 2×2 重点值试验。会议卡突出「今天15:00」，阅读卡突出「80/200页」。两组使用同一冷白蓝色主题和同一份业务数据，候选仅改文字层级、位置、字重和间距。两张候选真实 HAP 编译 PASS，前后在 132×132 和 140×140 vp 的 DevEco 画板都完整可读。重点值 22 fp 并保持单行。当前通过独立复现脚本启用，默认工作流继续采用原规则。423 项测试、Ruff 和 Mypy 通过。[复现和前后截图](development/focus-2x2-report.md)。下一项验证 2×4 双区与标签值组件，同步核对更窄视口的可读性。

2026-11-19 补齐 2×4 双区试验。会议左侧为主题、右侧为带标签的时间和地点；阅读左侧为书名、右侧为带标签的进度和目标。两张候选均真实编译 PASS，285×132 与 300×140 vp 的前后对照均保持必需信息完整。容量检查按每列宽度估算，长文本保护已有回归。双区由独立脚本启用，模型默认生成入口仍使用原布局。424 项测试、Ruff、Mypy 通过。[真实预览与复现](development/two-zone-2x4-report.md)。

2026-11-19 完成 2×4 阅读进度条试验。使用同一页数数据生成 40% 原生线性进度条，带高度预检和纯文字回退。OpenHarmony API 20 HAP 构建 PASS，285×132、300×140、324×152 vp 的 Previewer 均完整显示书名、页数和阅读目标。组件仍通过独立复现入口启用。后续把验证过的重点值、双区和进度条接入主工作流的组件选择，并沿用各规格的容量约束。[真实预览与复现](development/reading-progress-2x4-report.md)。

2026-11-19 将重点值、双区和进度条接入默认工作流。程序根据阅读或会议字段、尺寸和容量估算选择组件，空间不足时保留文字并回退。两个固定响应任务经正式入口完成三规格实编及交接包核验；从编译源码创建的阅读卡 2×2 和 2×4 预览副本各三档可读。4×4 使用原有布局规则，视觉与真机仍待验证。432 项测试、Ruff 与 Mypy 通过。[规则、截图与验证](development/automatic-presentation-report.md)。

2026-11-19 复测 2×2 长文字。16 字书名和 22 字会议主题分别保留两行和三行，重点值仍单行。两张重点卡 OpenHarmony API 20 实编 PASS，DevEco 三档画板的对照与重点布局均完整显示必需文字。40 字书名触发待澄清，未生成源码。保留原有布局规则并增加三项回归，全量 438 项通过。[前后截图与编译记录](development/long-focus-2x2-report.md)。

2026-11-19 复测 2×4 双栏边界。13 字地点保留双栏，14 字阅读目标让出进度条空间，24 字地点自动回退单列。三个工程均实编通过，DevEco 三档画板的必需文字均完整。新增四项回归，全量 442 项通过。[截图与核验](development/long-wide-2x4-report.md)。

2026-11-19 完成 4×4 阅读卡分组试验。顶部书名、中部进度、底部阅读目标，前后两版 OpenHarmony API 20 实编通过，DevEco 三档画板必需文字完整。通过独立脚本启用，全量 443 项测试通过。[前后截图与复现](development/grouped-reading-4x4-report.md)。

2026-11-19 验证 4×4 阅读卡分组边界。长书名与长目标分别保留分组和进度条，无效比例保留原文字，长内容同时出现时回退单列。四组实编通过，候选均通过三档 DevEco 预览，448 项测试通过。下一项把有界分组选择接入主工作流，并复测同一卡片三规格产物。[复现与截图](development/grouped-reading-edge-report.md)。

2026-11-19 完成 4×4 阅读卡双组件试验。常规目标并排显示，长目标退回上下分组。两组均完成实编和三档预览，451 项测试通过。双组件通过试验入口启用。[复现与截图](development/paired-reading-4x4-report.md)。

2026-11-19 将 4×4 双组件和回退接入默认阅读卡规则。来自同一需求的三规格工程真实编译、交接包完整性核验均通过。九个锁定尺寸的 Previewer 画板保留所有必需文字。各规格分别决定是否显示进度条，新增回归覆盖 4×4 长目标、超限和跨规格进度条选择。全量 455 项通过。[三尺寸实际预览](development/three-size-reading-workflow-report.md)。

2026-11-19 课程作业卡复用三规格组件。普通样例使用 2×2 截止重点、2×4 双栏、4×4 两个标签和值区域。20 字作业名在小规格换行，宽规格按容量回退。两组三规格工程实编、交接包核验通过，18 个画板完整显示课程、作业与截止时间。全量 457 项通过。[课程卡验证](development/course-component-reuse-report.md)。

2026-11-19 微调阅读与作业卡的 4×4 并排分支。面板更紧凑，标签同高，最小画板的「课程设计报告」完整单行。两张常规卡通过三档 DevEco 预览，常规和长作业三份工程实编通过。全量 457 项测试通过。[大卡片打磨对照](development/square-card-polish-report.md)。

2026-11-19 继续打磨 4×4 的重点层级。阅读卡突出完成比例并保留原始页数，作业卡分层突出截止时刻。两张卡三档预览可读，三份工程实编通过，长作业回退界面源码与前次一致。457 项测试通过。[前后对照](development/square-card-polish-report.md)。

2026-11-19 新增 `--example reading` 和 `--example course` 两个离线入口。两者从独立输出目录完成 OpenHarmony API 20 实编和交接包核验，卡片 ArkTS 与此前已预览的同数据版本一致。新任务预览和真机为 NOT_RUN，461 项测试通过。新的数据库系统作业卡真实模型任务 `req_3c4adb6a103346afb23f736d8567d680` 已接收，因执行环境缺少 `DEEPSEEK_API_KEY` 暂未执行，已用调用数为零。[操作步骤](../workflows/card-generation/demos.md) · [离线核验](logs/replay-showcase-20261119/verification.json)

2026-11-19 同一真实模型作业任务已完成。DeepSeek 两次调用、OpenHarmony API 20 实编、交接包完整性核验通过。9 个 DevEco 画板保留全部字段。模型省略独立标题后，三规格均未触发课程组件规则，最小 2×2 有孤字换行，4×4 存在大片留白。下一项用本次模型输出离线验证无标题布局也能使用课程组件。[验收报告](development/course-live-acceptance-report.md)

2026-11-19 无独立标题的课程卡现可使用三规格布局。使用前一真实任务的录制结果离线回放，OpenHarmony API 20 实编、交接包核验及全量 463 项测试通过。DevEco 九个画板均保留三个字段，最小 2×2 的作业名恢复单行。双栏 2×4 最小档和 4×4 最大档仍各有一次作业名孤字换行。人工预览独立保存，真机尚未验证。[回放与预览记录](development/course-live-acceptance-report.md#组件选择修复后的离线回放)

2026-11-19 修复课程样例的窄栏孤字换行。OpenHarmony API 20 实编、交接包及 463 项测试通过。2×4 和 4×4 六个实测画板保留全部字段，「报告」在需要换行时同排显示。2×2 源码分支与前次一致。真机未验证。[实编与预览](development/course-live-acceptance-report.md#窄栏孤字换行修复)

2026-11-19 课程卡省略独立标题时，重复课程名的自动标题改为「课程作业」，保留自定义标题。离线回放实编、交接包及 465 项测试通过。九个 DevEco 画板均保留三项信息，真机未验证。[实编与预览](development/course-live-acceptance-report.md#课程标题去重)

2026-11-19 完成阅读卡、常规旅行卡及 15 字集合点旅行卡离线适配验收。三个交接包实编及完整性核验通过，27 个 DevEco 画板显示全部必需字段。52 字集合点进入待澄清，未生成源码。旅行卡 2×4 和 4×4 仍使用单列布局，空间利用有改善余地。下一项可用阅读卡验证正式预览登记和交接包关联。[验收报告](development/cross-scenario-acceptance-report.md)

2026-11-19 旅行卡 4×4 增加出发时间与集合点分区。短集合点并排，15 字集合点切换通栏，最小及默认档避免单字换行。两个样例实编、交接包及六个 DevEco 画板验证完成；2×2 和 2×4 源码分支逐字节一致。466 项测试通过，真机未验证。[4×4 调整](development/cross-scenario-acceptance-report.md#旅行卡-44-布局调整)

2026-11-19 旅行卡 2×4 复用双区，长集合点保留紧凑单列。两组离线回放实编与交接包核验通过。新双区预览及设备运行待验证。[2×4 调整](development/cross-scenario-acceptance-report.md#旅行卡-24-双区)

2026-11-19 使用 OpenHarmony API 20 SDK Previewer 实际渲染两份旅行卡 2×4 产物。常规双栏与长集合点全宽回退共六个画板均保留四项信息。截图独立保存，正式预览索引和设备状态仍待验证。[实际渲染复核](development/cross-scenario-acceptance-report.md#24-实际渲染复核)

2026-11-19 常规旅行卡六个目标画板完成实际渲染、人工复核与正式任务关联，适配报告 6/6 PASS。新版交接包含 27 个产物版本及六张截图，禁用 fcntl 的独立进程离线核验通过。设备运行未验收。[六画板交接](development/cross-scenario-acceptance-report.md#常规旅行卡六画板交接)

更新：三尺寸旅行卡新增固定响应入口 `opencard.workflows.reproduce --example travel`。在未提供模型密钥的进程完成真实 OpenHarmony API20 编译和交接包独立核验。两份固定响应标为 test，实际模型调用 0 次。界面源码与历史旅行卡逐字节一致，新任务的 Previewer 与真机状态为 NOT_RUN。[复现命令](../workflows/card-generation/demos.md)、[复现核验](logs/travel-offline-replay/verification.json)。

更新：长文本两条恢复路径已完成固定响应复现。44 字原文本在 2×2 保留 WAITING_INPUT，独立重提 2×4 完整显示 44 字正文，`retry-capacity` 的 2×2 子任务完整显示预先准备的 31 字测试文案。两份真实编译 PASS，四个最小及默认画板均通过可读性检查，关联预览的两份交接包均核验通过。原任务状态和历史保留。实际模型调用 0 次。本轮增加演示脚本和复现说明。[旅行卡与长文本演示](../workflows/card-generation/demos.md)。

更新：2×2 文字容量按完整字符逐行估算，常规间距放不下时复用 4 vp 行距和 8 vp 内边距，必需正文允许在原字号下换行。独立 30 字边界样例通过 OpenHarmony API20 真实编译，132×132 与 140×140 vp 在默认字体和主题下完整显示四行正文、标题及截止时间。原 44 字样例在 132×132 vp 预计需 6 行，超过 4 行上限，现有流程会显示具体限制并等待澄清。此前 18 例矩阵仍按历史结果记录。 [真实预览](images/long-text-2x2-compact.jpg)、[构建](logs/long-text-2x2-compact/build-report.json)、[超限诊断](logs/long-text-2x2-compact/original-overflow.json)。

更新：自动生成的旅行卡已关联六项 DevEco Previewer 可读性证据，任务 `req_b7a8da70b3424a9b9991dac286a58deb` 的 2×2、2×4 和 4×4 各最小及默认视口均通过。六个画板均完整显示周末出行、杭州、G1234、周六08:30、东站2号口，未见裁切或重叠。使用已编译源码的分尺寸副本，仅设置预览默认规格。新交接包 `runs/travel-live-six-preview/travel-with-preview.zip` 包含任务关联报告并重新核验通过。[六视口报告](logs/travel-live-six-preview/attachment.json)、[交接包核验](logs/travel-live-six-preview/bundle-verification.json)。本轮只采集证据，未调用模型或重编 HAP。验收限普通静态输入、默认字体和主题下的 SDK Previewer。后续优先解决 2×2 长文本截断。

更新：旅行卡的 2×4 紧凑布局已完成独立候选真实编译和 DevEco 预览。最小 285×132 vp 与默认 300×140 vp 均完整显示四项必需信息。[截图](images/travel-compact-2x4-preview.jpg)及[采集记录](logs/travel-compact-preview/preview-review.json)。

自动流程在 2×4 常规布局与原有间距尝试均超出估算容量时，继续尝试 4 vp 行距和 8 vp 内边距。原旅行需求的新真实任务 `req_b7a8da70b3424a9b9991dac286a58deb` 自动采用紧凑布局，三尺寸工程真实编译 PASS，交接包独立核验通过。实际 DeepSeek 调用 2 次，共 11185 tokens。新任务的预览与真机运行尚未执行，截图对应上述独立候选。420 项 pytest、Ruff 与 Mypy 通过。4×4 整体美化仍延后。[端到端结果](logs/travel-compact-preview/live-replay/results.json)。

## 当前方向与下一次首任务

先读[项目方向](project-direction.md)、[代码调整计划](development/08-adaptation-code-change-plan.md)和[适配验收](design/07-adaptation-evaluation.md)。A3的18例真实证据已采齐，但适配通过里程碑仍未完成。容量冲突已有显式重提路径，仍保留原失败；A4角色与持久任务链已有离线响应和真实编译证据，较大规格只在显式能力配置及目标下准入；新任务普通数据六视口已有受控预览证据；分规格文字策略及八项受影响预览已实现；较大规格十二项回归已采齐；任务预览证据关联已有实现；当前普通数据任务六视口证据已齐；工作流交接包与操作说明已有实现；独立环境探测入口已有实现；固定响应复现入口已完成真实新构建与交接；最小Codex格式Skill已提供；项目级宿主发现已实测通过；用户已用Skill附件显式发起包核验并实际执行成功；隐式路由及界面点选仍未独立验收，复用现有入口，保留2×2长文本失败和未验证条件。首次真实DeepSeek三规格失败保留；修正后第二轮真实API→source_build已通过。用户最新要求的多场景测试已执行：两例source_build通过，一例需求校验失败。INVALID_AGENT_OUTPUT 的结构化诊断已补齐，旅行真实复测已通过需求校验和 2×4 容量估算，并完成真实编译。课程/会议/阅读的新源码仍待各自同源六视口预览和报告。后续DeepSeek调用按本用户持续授权执行，不重复请示，仍用显式有界任务预算。不得把历史FAIL改为PASS；不要沿历史记录推进通用澄清恢复或网页。

可复用基础：2×2静态Column/Text生成、真实OpenHarmony API20构建、需求/布局两角色、持久任务和正式产物登记/导出。上一轮222项测试及真实构建证据保留，本轮未重跑。固定输入三规格生成已有真实编译证据；已有真实人工适配矩阵及汇总报告；新卡片自动预览、真实三规格大模型验收与Skill隐式路由/界面点选验收仍待完成。

文档计划修订0.2不改变可执行JSON协议0.1.0。首个适配试点18个案例已有真实结果：16通过、2失败；OpenHarmony基线不等于商用HarmonyOS所有设备兼容。

本轮检查见[目标调整检查记录](development/direction-update-review-20261112.md)。

以下为历史阶段记录，保留当时的测试数量、限制和后续建议；其中旧的任务排序已由A0～A6替代。

## 已完成

- 官方 DevEco Studio 6.1.0.860 ARM 与独立 OpenHarmony API20 / SDK6.0.0.47 五组件已安装。
- 基准2×2静态服务卡片真实编译 PASS，两次 clean 构建成功；保留 unsigned HAP、源码与原始日志。
- 已使用 OpenHarmony Previewer 实际显示卡片并保存 docs/images/baseline-card-preview.png，详见 preview-report.md。
- 多 Agent 与卡片规范 v0.1.0 已写入 docs/design；11 份 Schema、协议示例和反例位于 schemas；规范验证报告见 docs/design/validation-report.md。

## 后续工作边界

当前已实现契约、存储、确定性生成、构建及需求/布局模型角色。完整编排器、网页服务、自动修复和新生成卡片预览尚待实现。开发入口见 docs/development/README.md。

模拟器安装未完成：CLI 提示仅中国大陆可用，IDE 提示无法获取 emulator 组件；已发现系统代理开启但未修改。下载授权和用户对相关协议的同意仍保留，无需重复询问同一许可。

用户转述正点原子客服：CA1 鸿蒙镜像不能可靠二次开发、外设适配不完整，不能根据旧宣传页认定可运行项目。未连接开发板、未刷机、未签名、未完成桌面宿主运行验收。

Schema 的 PASS 只表示已执行的契约校验；读书卡例子是 fixture，不能当成已生成、编译或预览的应用。

## 协作开发规划补充

2026-11-11：新增 docs/development，明确单仓库九模块、Python内部端口/HTTP边界、分阶段开发、多电脑分工、测试等级及六份AI开发提示模板。后续从该目录README进入；先落实M00/M01，再分配独立实现任务。本轮仍未开发后端/前端或调用模型API。

## 第一批后端实现

已开始M01与M02局部实现：backend/pyproject.toml与uv.lock、严格JSON/离线Schema解析、四类强类型契约、布局必需信息覆盖检查和CLI。28项测试、Ruff、Mypy通过。其他协议强类型和公共端口尚待补齐；未实现模型/API/生成器。具体命令和边界见backend/README.md。

## 契约与首批端口补齐

全部10种独立契约均接入Pydantic，六类消息以kind判别，新增公共CheckResult/Issue诊断与M03首批存储DTO/Protocol。54项测试、Ruff、Mypy和仓库外wheel资源检查通过。M03存储、事件端口、执行/模型/编排端口仍未实现；本轮未运行模型或新卡片构建。

## M03首批文件存储

已实现FileArtifactStore前三个端口：不可变payload、SQLite本地事务索引、逐版本hash核验与接受状态。后端74项测试、Ruff、Mypy通过。事件追加/恢复和源码快照尚未实现，存储也未接入真实构建。详见docs/development/artifact-storage-report.md。

## M03事件日志

新增FileEventStore、NewEvent/EventRecord/EventPage和EventStore端口：顺序追加、幂等键、游标分页、JSONL单行镜像和半行备份恢复。94项测试、Ruff、Mypy通过。SQLite为权威事件源，JSONL可重建；尚无接受决策/事件统一事务或编排重放。见docs/development/event-storage-report.md。

## 原子决策提交

新增DecisionJournal/FileDecisionJournal，在同一SQLite事务提交目标状态、事件和原子凭据。通用append_event拒绝decision；低层set_decision仍保留，不具备自动审计保证。108项测试、Ruff、Mypy通过。后续回到G1：受控源码快照、最小生成器和真实构建。

## 首份生成卡片与真实构建

M04首版确定性生成器已实现，固定specs生成2×2 Column/Text完整工程。本周学习样例在examples/generated-study-card，实际构建PASS（155554），HAP与源码manifest证据在docs/logs。124项测试、Ruff、Mypy通过。尚无自然语言/LLM接线，新卡片预览/设备运行NOT_RUN。详见docs/development/generator-report.md。

## M05与组合入口

新增HvigorBuildRunner、LocalProcessRunner、BuildRunner端口与单次运行类型，提供opencard.execution.cli和opencard.bootstrap。组合入口已真实执行PASS；148项测试、Ruff、Mypy通过。构建始终使用新副本、固定argv/no-daemon，报告保留tool/test来源和源/日志/HAP哈希。LLM/API/预览仍未接线。

## M06 DeepSeek与两角色组合

新增HTTPX适配器、公共ModelClient/ModelRequest/ModelResponse、需求/布局角色、opencard.model_flow，接入已验证的确定性生成和可选构建。176项测试、Ruff、Mypy及wheel资源检查通过。真实API检查BLOCKED/MISSING_API_KEY，无HTTP调用或模型费用；用户需在运行CLI的同一终端配置密钥。完整M07编排/自动修复/预览仍待实现。

## 首次真实DeepSeek端到端测试

用户授权使用标准模型后，deepseek-flash关闭思考完成requirements/layout各一次真实请求，共7548 tokens。模型输出通过契约和布局校验，生成完整静态2×2服务卡片，实际OpenHarmony API20编译PASS（exit 0），HAP包核验通过；预览/设备运行NOT_RUN。没有重试或自动修复。密钥只在本次进程内使用，未保存到仓库或构建环境。详见docs/development/deepseek-report.md及docs/logs/deepseek-live-20261111-195237。历史缺密钥检查不再代表当前验证状态。

## M07首批持久任务管理

新增contracts.tasks与LocalTaskService、CLI，实现submit/get/advance/cancel/history/recover。SQLite持久幂等、输入快照、认领和调用预留，OS锁限制单worker；取消等待清理，超时/中断不自动重发。204项测试、Ruff/Mypy通过。模拟模型响应→真实生成→OpenHarmony API20实际编译验收PASS，TaskView为COMPLETED、preview/device NOT_RUN；本轮没有付费调用。latestArtifacts为空，M03正式登记/Agent信封、澄清恢复、有限修复和HTTP尚未接入。见docs/development/task-lifecycle-report.md。

## M07正式登记与导出

正式接入M03不可变产物、result/decision登记事件与原子接受凭据，profile→CardSpec→LayoutSpec使用真实登记引用。TaskView从权威登记重建latestArtifacts；CLI新增events/export，按任务/产物ID/版本读取并核验hash，不覆盖文件。源码ZIP只包含manifest源文件；HAP只对已完成任务开放。222项测试、Ruff/Mypy通过。模拟模型→真实OpenHarmony API20构建PASS，8类产物、16条事件、8份原子凭据读回验证通过，没有付费模型调用，preview/device NOT_RUN。当时建议下一步为澄清恢复，现已被2026-11-12适配优先计划替代；完整信封调度/TaskRequest/ValidationReport/DeliveryIndex/修复/API尚待实现。见docs/development/registered-artifacts-report.md。
