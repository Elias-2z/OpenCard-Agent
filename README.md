<div align="center">

<img src=".github/assets/opencard-banner.png" alt="OpenCard Agent，OpenHarmony 服务卡片，以及取件提醒、开放日日程和招新进度的真实预览" width="100%">

<h1>OpenCard Agent</h1>

<p><strong>用自然语言生成原生服务卡片</strong></p>

<p>
<img src="https://img.shields.io/badge/OpenHarmony-API%2020-167B6D?style=flat-square" alt="OpenHarmony API 20">
<img src="https://img.shields.io/badge/ArkTS-ArkUI-3067A5?style=flat-square" alt="ArkTS 和 ArkUI">
<img src="https://img.shields.io/badge/Python-3.11-3B678F?style=flat-square" alt="Python 3.11">
<img src="https://img.shields.io/badge/FastAPI-Backend-167B6D?style=flat-square" alt="FastAPI 后端">
<img src="https://img.shields.io/badge/DeepSeek-Multi--Agent-5F63AF?style=flat-square" alt="DeepSeek 多智能体">
</p>

<a href="#作品展示">作品展示</a> · <a href="#系统架构">系统架构</a> · <a href="#研究结果">研究结果</a> · <a href="#开发者-json-接入">开发者接入</a> · <a href="#快速开始">快速开始</a>

</div>

OpenCard Agent 是北京工业大学课题组的 2026 年 OpenHarmony 年度课题项目。写下你希望在桌面上看到的信息，例如「开放日 09:05 报到、10:20 参观展厅、14:10 听项目分享」，系统会整理数据、选择视觉组件、生成三种规格的 ArkTS 服务卡片工程，并调用 OpenHarmony SDK 实际构建。

## 作品展示

<a href=".github/assets/card-gallery.png"><img src=".github/assets/card-gallery.png" alt="真实 SDK 最小视口预览。七列分别为阅读进度、待交作业、取件条目、答辩清单、话费对照、气温趋势和日程时间轴，每列展示 2×2、2×4、4×4 三种规格。" width="100%"></a>

同一份需求可以在 **2×2** 突出一个重点，在 **2×4** 并列数据或展开轻量组件，在 **4×4** 保留明细与上下文。图为真实 SDK 预览，点击查看原图。

| 能力 | 实现 |
| --- | --- |
| 自然语言创作 | 从描述中提取数值、单位、时序、数据归属和用户指定的优先级 |
| 组件与多规格适配 | 进度、关键数值、条目、清单、对照、趋势和时间轴，必要时采用分层文字布局 |
| 开发者 JSON 接入 | 本地静态业务快照、JSON Pointer 字段映射与单位说明，通过 Python、CLI 或 Skill 生成卡片 |
| 原生工程交付 | 生成 ArkTS、ArkUI 布局和服务卡片配置，产出源码、HAP 及构建报告 |
| 可追溯的验证 | 记录任务状态、模型预算及产物引用，将预览证据绑定到任务、规格和视口 |
| 持续创作 | 账号隔离的作品库、源码下载、从旧作创建新版本、版本对照和关联反馈 |

### 原生应用与开发板

<table>
<tr>
<td align="center" width="35%"><a href=".github/assets/native-app.jpg"><img src=".github/assets/native-app.jpg" alt="Purple Pi OH V1C 上的 OpenCard Studio 阅读卡创作页" width="100%"></a></td>
<td align="center" width="65%"><a href=".github/assets/board-desktop.jpg"><img src=".github/assets/board-desktop.jpg" alt="Purple Pi OH V1C 通过 HDMI 捕获的系统桌面，已添加阅读进度卡片" width="100%"></a></td>
</tr>
<tr><td align="center">板端原生阅读创作页</td><td align="center">OpenHarmony 桌面的实际服务卡片</td></tr>
</table>

图为 **Purple Pi OH V1C、OpenHarmony 6.0 / API 20** 的 2026 年 12 月 11 日运行记录。板端阅读原型通过安装、启动和系统添加卡片验证，12 月 12 日另复核了三种桌面规格与内容刷新。当前主线还包含登录、作品库、版本及反馈，以及 App 联网趋势预览入口。各功能的运行环境和验收记录分别见[板端阅读适配](OpenCard-Agent/docs/development/reading-board-adaptation-20261212.md)、[趋势接入](OpenCard-Agent/docs/development/app-trend-integration-20261212.md)及[原生版本与反馈](OpenCard-Agent/docs/development/native-versions-feedback-acceptance.md)。

## 系统架构

<a href=".github/assets/architecture.png"><img src=".github/assets/architecture.png" alt="交互入口连接任务编排。需求智能体生成 CardSpec，布局智能体生成 LayoutSpec，确定性生成器产出 ArkTS 和卡片配置，再由 Hvigor 构建并收集独立验证证据。" width="100%"></a>

1. **两阶段结构化决策**。需求智能体先生成 `CardSpec`，保留事实与显示重点。布局智能体再生成 `LayoutSpec`，选择组件并分配各规格的信息层次。
2. **可校验的确定性工程生成**。模型输出先通过契约、字段引用、布局覆盖和容量检查。生成器根据已校验的结构写入工程模板，Hvigor 提供实际构建结果。
3. **把视觉适配变成具体的检查项**。每个规格有独立的组件编排与目标视口，按内容优先级决定保留、重排或回退。构建、SDK 预览和设备运行各自记录证据。

[设计与协议](OpenCard-Agent/docs/design/) · [JSON Schema](OpenCard-Agent/schemas/v0.1/) · [核心编排](OpenCard-Agent/backend/src/opencard/orchestration/) · [卡片生成器](OpenCard-Agent/backend/src/opencard/generation/)

## 研究结果

| 指标 | 结题数据 | 统计范围 |
| --- | ---: | --- |
| 首次 SDK 编译 | **24 / 24** | 第五轮固定案例，其中 2 个请求在编译前经过模型输出纠错 |
| 关键语义事实召回 | **211 / 214（98.60%）** | 最终采用组合，AI 辅助规则回溯评价 |
| 严格组件命中 | **69 / 72（95.83%）** | 24 个案例 × 3 个规格，另外 3 项为允许的回退 |
| 严格视觉质量 | **140 / 144（97.22%）** | 24 个案例 × 3 个规格 × 最小与默认 2 档，另有 4 个横卡位置未满足信息层次要求 |
| 单卡三规格构建交付中位耗时 | **69.4 秒** | 第五轮 24 个历史任务，从需求登记到构建交付，包含模型调用及必要纠错 |

最终采用组合由第五轮 21 条非对照案例和第八轮 3 条对照案例组成。它用于固定案例的迭代与回溯。九视口展示另含最大视口，固定案例视觉统计采用上表的 144 个位置。耗时范围截至构建交付，预览、人工审核、安装加卡和后续版本修改分别计量。[固定案例与批次配置](OpenCard-Agent/workflows/card-generation/unseen-acceptance.json)

## 开发者 JSON 接入

将课程、预算、项目、运动或待办的**模拟／脱敏 JSON 快照**交给 OpenCard Agent，复用现有双智能体与 SDK 构建链，生成 2×2、2×4、4×4 原生卡片工程。无需为每个业务重新编写一套生成流程。

- **保留业务事实**：通过 JSON Pointer 声明字段名称、类型、单位和必显规格，程序规范化并固定业务值，保留原始字段路径追溯。
- **适配不同信息结构**：支持标量、受限趋势／日程／清单记录及显式分子分母进度；根据容量选择组件或文字兜底。
- **交付可核验产物**：沿用任务预算、字段覆盖、真实编译和 hash 校验，导出源码、HAP 与证据包。

<details>
<summary>输入示例：项目进度（静态样例）</summary>

```json
{
  "version": 1,
  "dataPolicy": "synthetic_or_redacted",
  "source": "ProjectManager",
  "title": "项目进度",
  "description": "展示已完成与总任务数，小卡突出进度，横卡和大卡补充项目名称。",
  "sizes": ["2x2", "2x4", "4x4"],
  "data": { "project": "资料整理", "done": 9, "total": 24 },
  "fields": {
    "/project": { "label": "项目名称", "requiredIn": ["2x4", "4x4"] },
    "/done": { "type": "integer", "label": "已完成" },
    "/total": { "type": "integer", "label": "任务总数" }
  },
  "progress": { "value": "/done", "total": "/total", "label": "任务进度", "unit": "项" }
}
```

</details>

按 [Skill 执行说明](OpenCard-Agent/skills/opencard-agent/references/execution.md#external-business-data) 配置本机路径并定义 `task()` 后，在 `OpenCard-Agent/backend` 执行：

```sh
task submit --data-file examples/developer-integration/project.json \
  --display-targets examples/display-targets-three-sizes.json \
  --idempotency-key my-project-v1 --max-calls 2
# 将提交结果中的 requestId 保存为 OPENCARD_REQUEST_ID
task advance "$OPENCARD_REQUEST_ID"
task get "$OPENCARD_REQUEST_ID"
task export-bundle "$OPENCARD_REQUEST_ID" --output /absolute/path/new-evidence.zip
```

提交与查询不调用模型；`advance` 需要进程环境中的模型凭据及匹配 SDK。每任务最多两次模型调用，新验证创建新任务，输出文件不得覆盖已有证据。构建输出的完整绝对路径建议使用英文，避免 Hvigor 拒绝中文路径。

**验收范围**：Windows 已完成五类固定响应实编、真实模型样例及预算／运动最终 12 张 SDK 截图的用户人工评审；Mac 独立复现通过 245 项相关离线测试、五类固定响应实编、两份新 JSON 的真实生成与实编，七份新证据包完整性通过。Mac 新样例未做截图和设备运行验收，这些记录不合并进上方结题指标。

本接口生成**静态快照工程**，不包含运行时外部 API 订阅、动态刷新、自动宿主应用集成或任意生成卡片的 App 桌面加载。执行时模型服务可能接收提交的样例，只提交模拟或脱敏数据，凭据不得写入 JSON、日志或仓库。

[接入设计与 Python API](OpenCard-Agent/docs/developer-integration/DESIGN.md) · [五类输入样例](OpenCard-Agent/backend/examples/developer-integration/) · [Windows 验收记录](OpenCard-Agent/docs/developer-integration/TEST_REPORT.md) · [Mac 独立复现](OpenCard-Agent/docs/developer-integration/MAC_REPRODUCTION.md)

## 快速开始

### 1. 安装依赖，查看结构化输出

需要 Python 3.11 与 [uv](https://docs.astral.sh/uv/)。以下命令可离线校验仓库内的示例规范，首次同步依赖需要联网。

```sh
git clone https://github.com/Elias-2z/OpenCard-Agent.git
cd OpenCard-Agent/OpenCard-Agent/backend
uv sync --locked --group dev
uv run --locked opencard card-spec ../schemas/examples/v0.1/card-spec.json
```

### 2. 用固定响应实际构建三规格示例

在 `backend/` 执行。以下路径适用于已安装匹配工具链的 macOS。本项目的构建基线为 OpenHarmony API 20（SDK 6.0.0.47）和对应 DevEco 工具链。环境探测用法、其他路径及版本要求见[工作流文档](OpenCard-Agent/workflows/card-generation/README.md#0-检查锁定工具链)。

```sh
mkdir -p ../runs
uv run --locked python -m opencard.workflows.reproduce \
  --project-root .. \
  --output ../runs/readme-example \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

该命令使用固定模型响应，不需要 API 密钥。输出目录须为新建路径。构建通过后，可在输出目录查看源码、构建记录和交接包。

### 3. 提交自己的需求或运行 Studio

- **自然语言生成**。在本机进程环境配置 `DEEPSEEK_API_KEY`，按[工作流指南](OpenCard-Agent/workflows/card-generation/README.md#1-定义并提交任务)提交三规格任务，设置调用预算并执行 `advance`。
- **启动本地 API**。在 `backend/` 执行下面的命令。账号服务可单独启动，联网生成另需模型密钥和 SDK；本地默认端口为 `8812`。App 工程位于 [examples/native-card-app](OpenCard-Agent/examples/native-card-app/)，签名、安装及 HDC 转发参照[原生应用说明](OpenCard-Agent/examples/native-card-app/README.md)与[最新板端记录](OpenCard-Agent/docs/development/app-trend-integration-20261212.md)。

```sh
uv run --locked python -m opencard.api --project-root .. --state-root ../runs/studio
```

这里的 API 部署用于本机开发与受控调试。请把密钥、签名文件和任务状态数据保留在本地。

## 目录

| 路径 | 用途 |
| --- | --- |
| [`backend/`](OpenCard-Agent/backend/) | 多智能体编排、契约校验、工程生成、FastAPI 和作品服务 |
| [`examples/`](OpenCard-Agent/examples/) | 基准卡片、生成示例和 OpenCard Studio 原生应用 |
| [`schemas/`](OpenCard-Agent/schemas/) | 源码、布局与任务的机器可读契约 |
| [`workflows/`](OpenCard-Agent/workflows/) 和 [`skills/`](OpenCard-Agent/skills/) | 工作流复现、固定案例与 Skill 封装 |
| [`docs/`](OpenCard-Agent/docs/) | 架构、开发说明、运行记录与验收证据 |

## 参与贡献与路线图

欢迎通过 Issue 提报可复现的生成、适配和构建问题，或提出新的组件设计。提交测试场景或代码前，请阅读[贡献指南](CONTRIBUTING.md)。

后续方向包括复杂需求和展示约束的理解、更多组件与主题、开发板和不同终端宿主实测，以及从静态示例向动态数据源适配延伸。

**课题组**　北京工业大学 OpenCard Agent 课题组

**课题名称**　基于多智能体的自然语言生成服务卡片

**许可状态**　仓库级开源许可证及素材授权正在确认。
