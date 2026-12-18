# OpenCard Agent

比赛课题：基于多智能体的自然语言生成服务卡片。

第一次参与独立复现，请先读[同门试跑指南](docs/collaborator-quickstart.md)。

OpenCard Agent 将自然语言需求生成可实际编译的 OpenHarmony API 20 静态 ArkTS 服务卡片。需求与布局两个 Agent 交换结构化结果，生成器根据内容和视口选择排版，输出 2×2、2×4、4×4 工程及构建证据。

OpenHarmony 开发者可通过本地 JSON 快照、Python API、CLI 或 Skill 接入静态业务样例。[接入指南](docs/developer-integration/DESIGN.md) · [开发交接](docs/developer-integration/HANDOFF.md) · [Mac 独立复现](docs/developer-integration/MAC_REPRODUCTION.md)

静态 JSON 接口已完成选定验收：Windows 五类样例实编及预算/运动最终12图人工评审，Mac 245项相关离线测试、五类固定响应实编和两份新JSON真实生成/实编。仅覆盖静态快照工程交付；动态刷新、自动宿主集成和新Mac样例视觉/设备运行不在已验收范围。

## 演示和交付

- [离线演示与复现](workflows/card-generation/demos.md)提供阅读和课程作业等案例。固定响应可以复现三种尺寸、执行真实编译并导出交接包，无需模型密钥。
- [工作流用法](workflows/card-generation/README.md)包含输入、运行、交付与核验入口。[同门试跑指南](docs/collaborator-quickstart.md)适用于其他电脑复现。
- [组件图册](docs/development/component-catalog.md)展示组件及尺寸选择。[真实输入验收](docs/development/final-workflow-acceptance-report.md)记录逐条结果。
- [原生 App 注册登录](docs/development/user-auth-implementation-report.md)已提供账号服务、个人空间和每用户任务隔离源码；运行方式及验证范围见实现说明，本轮新增 App 页面和换号桌面行为仍待 SDK 编译及设备验收。
- [云端作品库](docs/development/cloud-library-implementation-report.md)提供当前账号的自动入库、搜索分页、详情、已有预览及源码 ZIP 下载；新增原生页面仍待 SDK/设备验收。

冻结的 24 条自然语言案例均已使用真实 DeepSeek API 生成，并通过内容与三尺寸适配验收、OpenHarmony API 20 实编和 SDK 预览，共 144 张截图。验收由一轮全量测试和最后一次对照组定向复测组成，设备运行尚未验证。[最终验收与逐案例记录](docs/development/final-workflow-acceptance-report.md#24-条真实-api-验收收口)

## 项目范围

当前交付以可复用的生成与适配 Skill／工作流为核心。网页用于本机演示。商用 HarmonyOS 应用、设备端生成、动态数据和交互留待后续单独验证。

开发接续见[项目方向](docs/project-direction.md)、[开发顺序](docs/development/03-roadmap.md)和[适配验收规则](docs/design/07-adaptation-evaluation.md)。协议仍使用 JSON Schema 0.1.0。

## 项目结构

```text
OpenCard-Agent/
├── AGENTS.md                编程助手续接规则
├── docs/                    目标、设计、计划、历史证据
├── examples/baseline-card/   已真实验证的2×2基准，作为只读回归依据
├── examples/generated-study-card/  已生成并编译的样例
├── backend/                 Python工作流、模型/生成/构建/存储模块
├── schemas/                 0.1.0 JSON契约与fixture
├── skills/opencard-agent/    最小Codex Skill源，项目入口在根.agents/skills
├── workflows/               宿主无关操作说明、交接与复现入口
├── scripts/                 现有工具链与构建入口
├── tests/                   基准和设计契约检查
├── frontend/                可选展示入口，尚未开发
└── runs/                    本机任务产物，不提交Git
```

## 现有运行入口

后端安装与离线检查见[backend/README](backend/README.md)。固定输入生成/构建见[构建器报告](docs/development/build-runner-report.md)，自然语言调用见[DeepSeek报告](docs/development/deepseek-report.md)，任务操作见[生命周期报告](docs/development/task-lifecycle-report.md)，events/export见[产物登记报告](docs/development/registered-artifacts-report.md)。任务/模型入口在显式能力配置和匹配显示目标下已支持三规格；固定输入生成/构建已支持三规格，见[三规格实测报告](docs/development/multisize-generator-report.md)。

## 已验证环境

macOS 26.7.1 / Apple M5 arm64 / 16GB；DevEco Studio 6.1.0.860 Mac ARM；配套 Node 18.20.1、JBR 21.0.8、ohpm 6.1.1.830、Hvigor 6.23.7。Python 3.11.16、uv 0.13.4。

独立 OpenHarmony SDK：API 20 / 6.0.0.47，ets/js/native/previewer/toolchains 五组件，安装在 `~/Library/OpenHarmony/Sdk/20`。原始压缩包已与官方 **6.0 Release** SHA-256 对上，包内 Beta1 标记未改写。IDE 内置的 HarmonyOS 6.1.0 / API 23 SDK 未用于本工程。

## 编译方法

在项目根目录执行：

```sh
cd /Users/2zelias/Documents/ChatGPT/OpenCard/OpenCard-Agent
source scripts/toolchain-env.sh
python3.11 tests/check_baseline.py
python3.11 scripts/build_baseline.py
```

`source` 只影响当前终端，不修改全局 PATH 或 shell 配置。自定义安装位置可先设置 `OPENCARD_DEVECO_CONTENTS` 和 `OPENCARD_SDK_ROOT`；将 `examples/baseline-card/local.properties.example` 复制为 `local.properties`，令 sdk.dir 与 OHOS_SDK_HOME 指向同一个 SDK 根目录。当前本机 local.properties 已配置，并被 Git 忽略。

配置检查不能替代编译。构建脚本实际调用：

```sh
"$HVIGORW" --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap
```

重复干净构建：

```sh
cd examples/baseline-card
"$HVIGORW" --mode module -p product=default -p module=entry@default clean
cd ../..
python3.11 scripts/build_baseline.py
```

HAP：`examples/baseline-card/entry/build/default/outputs/default/entry-default-unsigned.hap`。构建日志和机器结果写入 docs/logs；脚本退出码 PASS=0、FAIL=1、BLOCKED=2。首次初始化构建工具可能访问官方依赖仓库；业务依赖为空，`ohpm install --all` 已成功且未生成锁文件，不手工伪造锁文件。Hvigor/plugin 由固定 IDE 安装包提供。

IDE 打开 `examples/baseline-card/` 即为本工程。另一个 `/tmp/OpenCardBaselineTemplate-20261110` 是官方模板对照工程，不是交付工程；其默认 HarmonyOS 配置未被用于本工程编译。

## 报告与遗留问题

- [环境报告](docs/environment-report.md)、[技术决策](docs/architecture-notes.md)、[安装记录](docs/installation-report.md)、[构建报告](docs/build-report.md)。
- 最终 HAP 已核验 OpenHarmony、API 20、form 扩展、卡片 profile、2×2 静态属性及 widgets.abc/modules.abc。
- 仍有非阻断警告：createFormBindingData 的异常处理提示、BundleTool 的 pkg-sdk-info-path 提示，以及未配置签名。详见构建报告。
- 包内 apiReleaseType 为 Beta1，与官方 Release 包中的原始元数据一致。不得将构建成功视作任意板端版本可运行。
- IDE 官方 Empty Ability 向导已使用；GUI 卡片向导未完成，卡片按已安装官方模板文件核对、精简实现，真实编译已通过。
- 2×2 静态实际预览已通过，见 [预览报告](docs/preview-report.md)；尚未验证签名、字体缩放、深色模式效果或板端卡片宿主。未连接开发板、未刷机。

## 下一阶段与验收边界

按A0～A6推进：目标/接口核对→多规格生成→真实适配矩阵→Agent接线→有界改进→工作流/Skill交付。新规划详见[开发顺序](docs/development/03-roadmap.md)，执行前先完成[代码调整计划](docs/development/08-adaptation-code-change-plan.md)的前置任务。

保留OpenHarmony API20基线。商用HarmonyOS设备需另立目标与证据，不从“华为设备”自动推定兼容。模拟器下载仍有环境问题，CA1镜像不适合作为可靠二次开发基础，见[板端记录](docs/board-compatibility-notes.md)。当前不连接开发板、不刷机。

分规格排版已落地：2×2保持原字号，较大规格使用更清楚的文字层级；340项测试与真实编译通过，本轮八项受影响视口R1通过，范围和对比截图见[排版报告](docs/development/responsive-typography-report.md)。历史长文本失败未改写。

新字号下2×4/4×4的normal、long、empty在Minimum/Default共12项R1已通过；本轮补齐4项Default真实截图，见[回归报告](docs/development/typography-default-review-report.md)。该范围不包含2×2，历史长文本失败与未验证条件继续保留。

任务CLI支持`attach-preview`关联匹配的人工预览证据，`preview-reports`查询范围与缺口，`get`返回报告引用。353项测试通过；本机任务示例显示4/6通过、2项未测试，不能把部分覆盖当成全部适配通过。用法见[任务预览关联报告](docs/development/task-preview-link-report.md)。

当前普通数据任务的六视口R1验收已完成，并通过任务入口查询/导出完整报告；原部分覆盖报告保留。见[六视口任务记录](docs/development/task-six-view-report.md)。这不替代历史长文本失败或真机/其他字体条件验证。

工作流交接现支持 `export-bundle` 和独立 `bundle_cli`：一次导出全部已接受版本、源码 ZIP/HAP、报告与截图，在无 SDK/密钥/任务库的工作目录核验内容一致性。入口、环境和失败处理见[工作流操作说明](workflows/card-generation/README.md)，实际28份产物交接结果及范围见[实现报告](docs/development/workflow-bundle-report.md)。完整性 PASS 不替代编译或适配 PASS。

工作流新增只读 `python -m opencard.execution.doctor`，复用锁定SDK/Node/Java/Hvigor探测，缺失项返回BLOCKED，可显式检查密钥是否配置而不请求API。用法与真实三场景验证见[环境探测报告](docs/development/workflow-doctor-report.md)；环境PASS不等于新编译或适配PASS。

新增 `python -m opencard.workflows.reproduce`：工作流自带固定响应、环境探测、持久任务、真实SDK编译、交接包导出。已在干净工作目录实际新构建PASS并完成独立离线核验；不调用模型API，新任务预览仍NOT_RUN。用法见[工作流入口](workflows/card-generation/README.md)，证据与范围见[复现报告](docs/development/workflow-reproduce-report.md)。

已提供[opencard-agent Skill](skills/opencard-agent/SKILL.md)，区分固定复现、用户需求生成和证据核验，调用已有CLI并保留预算与适配门禁。原目录/仓库外复制目录结构校验及实际doctor/包核验命令通过；宿主安装、自动发现和触发尚未验证。范围及证据见[Skill报告](docs/development/opencard-skill-report.md)。

本次真实DeepSeek三规格课程作业卡测试已执行：两次API响应成功，原自动链因跨变体节点ID冲突失败；独立本地副本仅修正ID后实际编译PASS，并查看2×2最小视口。原失败及预算保留，未宣称全自动/六视口适配通过。根因、证据和下一次修改范围见[真实测试报告](docs/development/deepseek-course-live-report.md)。

已修正真实试验暴露的全局节点ID问题：角色提示及示例统一、重复ID前置定位并登记诊断。旧真实响应本地回放准确拒绝，原失败记录不变；407项pytest、Ruff/Mypy通过，本轮没有新API调用或编译。见[节点ID修正报告](docs/development/layout-id-validation-report.md)。

项目级Skill入口已接入：根目录`.agents/skills/opencard-agent`链接到唯一Skill源，当前宿主从工作区/后端均实际发现一份enabled repo技能，临时最小Git仓库迁移检查也通过。没有全局安装或模型调用；电脑控制工具禁止操作Codex自身，界面选择/自动触发未通过本轮验证。见[宿主发现报告](docs/development/project-skill-discovery-report.md)。

修正后的第二轮真实DeepSeek三规格测试已自动完成：2次调用/11224 tokens，任务COMPLETED、真实编译PASS、交接包独立核验PASS，无人工改名或本地fixture替换；预览/设备仍NOT_RUN。见[重验报告](docs/development/deepseek-course-live-r2-report.md)。本用户已授权本项目今后按需调用其DeepSeek API，不再逐次请示，任务预算仍有界。

已新增三个课程之外的真实API测试：会议日程与阅读计划均生成三规格工程、真实编译PASS且交接包核验PASS；旅行安排在需求协议校验阶段失败，未编译。共5次调用/26732 tokens，无重试；新场景预览均未运行。样例数据、工程位置、成功与失败证据见[多场景测试报告](docs/development/varied-card-live-report.md)。

生成失败定位现已提供[阶段/字段诊断及旅行观测报告](docs/development/agent-output-diagnostics-report.md)。旅行需求的待确认假设已定位、提示已修正，修正后真实复测及4×4视觉改进仍待完成。


### Windows 项目 Skill 入口

如 Git 将根目录 `.agents/skills/opencard-agent` 检出为普通链接文本，可从本项目目录运行：

```powershell
.\scripts\install-project-skill.ps1
```

脚本创建本仓库的 Windows 目录联接，指向同一份 `skills/opencard-agent`。再次执行会检查现有目标。已具备正常符号链接时直接使用原入口。Windows 接续测试和宿主发现范围见 [开发者接入测试报告](docs/developer-integration/TEST_REPORT.md)。
