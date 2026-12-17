# 接力交接

开发分支为 `feature/developer-data-interface`。在包含该分支的工作区先执行 `git status --short --branch` 和 `git log -3 --oneline`，再读本目录。基线为 `217d304`。在本机仓库、远端分支和常用资料目录中未找到任务书提到的独立专项分析文件，因此以该提交的 `docs/development/mobile-handoff-20261216.md`、统一生成记录和源码核对基线。

关键文件包括 `backend/src/opencard/contracts/external.py`、`external_data.py`、`orchestration/service.py`、`orchestration/cli.py`、`agents/roles.py` 和 `model_flow.py`。五个输入文件在 `backend/examples/developer-integration/`。测试入口是 `backend/tests/orchestration/test_external_data.py`。

## 2026-12-17 当前接续点

Windows 上已完成五个固定响应样例的真实 API 20 实编、HAP 校验和证据包独立核验，并修复 SDK 缓存遍历问题。项目级 Skill 的 Windows 入口及独立项目提交/查询也已验证。请先读 TEST_REPORT.md 的 Windows 接续段落。

预算真实模型验收已完成：按用户指示复用既有凭据，仅加载到任务进程环境。两轮均沿正式 CLI 的 submit --data-file、advance、get、export-bundle 完成，每任务恰好两次 DeepSeek 调用，三规格 API 20 构建和证据包校验通过。首轮发现额外金额明细导致原生进度回退文字，已修复；第二轮横卡、大卡选择 native_activity_progress，小卡保留准确文字。任务与产物见 TEST_REPORT.md 的真实模型段落，原任务及预算均未改写。

当前下一项是本分支外部数据样例的 SDK 截图及人工视觉评审：使用当前任务的受控源码和显示目标关联证据，不能借用旧 App 或其他请求的截图。按既有注册流程分别记录渲染和人工结论；无头截图能力不可用时如实记录限制，不打开窗口。运动样例的真实模型趋势选型、独立机器和设备运行仍待各自验收。已有五例固定响应实编与预算真实模型结果不需要重复执行。

Windows Git 未保留符号链接时，可在 OpenCard-Agent 项目目录运行 scripts/install-project-skill.ps1，再用宿主 skills/list 核对。当前验证包括仓库根、backend 和独立项目目录的发现，界面选择和隐式路由尚待验证。

## 原始接力任务记录（历史顺序，当前状态以上文及测试报告为准）

1. 先核对 [TEST_REPORT.md](TEST_REPORT.md) 的已测范围。提交 `5231f74` 接入外部 JSON，`8570b44` 完善组件选型，`a7156c6` 记录离线回归和实编交接。检查之后的提交是否已有新的验收结果。
2. 真实编译由已有 DevEco 6.1.0.860 与 API 20 SDK 6.0.0.47 的成员接手。设置 `OPENCARD_DEVECO_CONTENTS` 和 `OPENCARD_SDK_ROOT`，按 [实编命令](TEST_REPORT.md#真实编译接续) 先跑课程三规格固定响应实编，再运行其他四例。用新目录保留任务、输入、CardSpec、LayoutSpec、构建日志、模型调用记录以及 HAP。核对交接包完整性。
3. 在进程环境中配置已有授权的 `DEEPSEEK_API_KEY`，对预算或运动样例用正常 CLI advance 验证。默认预算两次。重点复核真实模型是否保留字段标签和必显尺寸，以及进度条、折线图和清单的实际生成结果。不要把离线替身或旧版证据作为本分支的实编或真实模型结果。
4. 更新本目录进度、测试和交接记录，提交下一阶段 Git Commit。

如需从新机器准备环境，沿用项目锁定依赖与已有工具链。早期缺少工具链及模型环境的阻塞已在本次 Windows 接续解除；新机器仍须独立运行 doctor，不复制凭据或假定历史绝对路径可用。

锁定版本可核对 [OpenHarmony API 20 SDK 发布说明](https://github.com/openharmony/docs/blob/master/zh-cn/release-notes/OpenHarmony-v6.0-release.md) 和 [DevEco Studio 6.1.0.860 发布说明](https://developer.huawei.com/consumer/en/doc/harmonyos-releases/deveco-studio-new-features-610/)。

## 给接力智能体的 Prompt

```text
请直接接续 OpenCard Agent 外部 JSON 数据接入与 Skill 开发。
仓库 https://github.com/Elias-2z/OpenCard-Agent
分支 feature/developer-data-interface

先检查 Git 状态和分支最新提交，保留其他成员的改动。定位含 AGENTS.md、backend 和 skills 的 OpenCard-Agent 子目录，按 AGENTS.md 的顺序阅读项目要求，再读 docs/developer-integration 下的 DESIGN.md、PROGRESS.md、HANDOFF.md 和 TEST_REPORT.md。以最新代码和验收记录为准，从尚未完成的最高优先级任务继续。

截至本次 Windows 接续，五个固定响应样例已通过三规格 API 20 实编，预算已完成两轮真实模型与真实编译，Windows Skill 发现和独立项目提交/查询通过。先读 TEST_REPORT.md 的最新记录，避免重做已通过项目；下一项为当前外部数据任务的 SDK 截图及人工评审，另有运动真实模型趋势选型、独立机器与设备运行待验收。保持后台操作，不打开窗口。

使用本次获授权的模型凭据，通过正式 Skill 和 CLI 的 submit --data-file、advance、get、export-bundle 流程验证预算或运动样例。每任务默认最多两次模型调用。核对业务值、单位、必显字段、组件选择和三个尺寸。仅用模拟或脱敏数据，密钥只放进程环境。

遇到失败就定位原因、做最小修复并复测。缺少工具链或模型权限时，记录阻塞并继续可独立完成的任务。优先核查 Windows 下 .agents/skills/opencard-agent 能否被发现，再用独立项目的脱敏样例验证 Skill 接入说明。

沿用现有双智能体架构和校验规则。范围限静态 JSON 与 Skill 调用，排除动态刷新、自动集成宿主、第三方数据库和 App 改造。

完成每个阶段后，更新进度、测试报告和交接记录，提交相关 Git 变更。分别报告固定响应、真实模型、SDK 编译和预览的实际结果，附提交号、产物位置、阻塞原因及下一步。直接执行到任务完成或确实受阻。
```
