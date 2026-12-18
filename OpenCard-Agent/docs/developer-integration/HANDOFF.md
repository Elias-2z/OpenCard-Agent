# 接力交接

## 主分支发布收口

用户已授权将静态 JSON 开发者接入功能写入 GitHub 主页并合并主分支。根 README 新增字段映射、示例 JSON、CLI 调用、验收入口和静态范围声明；保留所有历史失败与未测记录。发布前 external_data 与 API 回归 103 passed、5个SDK用例 deselected（SDK已在前轮独立实编），新增提交凭据模式扫描无匹配，README本地链接与Git空白检查通过。此阶段不新增模型调用、编译、截图或设备验收。下文“未推送”描述此前Mac复现阶段，发布阶段按用户新授权推送并合并 master。


## 2026-12-17 Mac 独立复现接续完成

接手基线 b9cc46b；使用独立 Git 工作树和全新任务，未推进任何 Windows 旧请求。245项相关离线回归通过，五类固定响应 API20 实编通过；新“资料整理”和“归还清单”分别完成2次真实模型调用、三规格编译与导出，共4次/21783 tokens。七份新 evidence.zip 独立完整性校验通过，四处项目 Skill 发现通过。首次五个固定响应任务因中文构建路径被 Hvigor 拒绝，失败保留；改用纯英文验证路径后以新任务复测通过，没有改动生成能力或门禁。详见 [Mac复现报告](MAC_REPRODUCTION.md) 和 [本轮机器索引](MAC_REPRODUCTION_RESULTS.json)。

本轮全程后台，未采集新图或启动模拟器，未验证新样例视觉/设备/宿主隐式路由；原Windows最终12图人工结论保留，不推广到新样例。新增 Mac 增量交接包不包含另一台机器的历史截图二进制。仅本地 Git Commit，不推送。


开发分支为 `feature/developer-data-interface`。在包含该分支的工作区先执行 `git status --short --branch` 和 `git log -3 --oneline`，再读本目录。基线为 `217d304`。在本机仓库、远端分支和常用资料目录中未找到任务书提到的独立专项分析文件，因此以该提交的 `docs/development/mobile-handoff-20261216.md`、统一生成记录和源码核对基线。

关键文件包括 `backend/src/opencard/contracts/external.py`、`external_data.py`、`orchestration/service.py`、`orchestration/cli.py`、`agents/roles.py` 和 `model_flow.py`。五个输入文件在 `backend/examples/developer-integration/`。测试入口是 `backend/tests/orchestration/test_external_data.py`。

## 2026-12-17 当前接续点

Windows 上已完成五个固定响应样例的真实 API 20 实编、HAP 和证据包校验。独立消费项目已推进原预算任务完成真实模型生成、实编和导出；运动真实模型 R2 完成三规格，横卡、大卡为折线。请先读 TEST_REPORT.md 的最新段落及 ACCEPTANCE.md，避免重做已通过链路。

预算真实模型验收已完成：按用户指示复用既有凭据，仅加载到任务进程环境。两轮均沿正式 CLI 的 submit --data-file、advance、get、export-bundle 完成，每任务恰好两次 DeepSeek 调用，三规格 API 20 构建和证据包校验通过。首轮发现额外金额明细导致原生进度回退文字，已修复；第二轮横卡、大卡选择 native_activity_progress，小卡保留准确文字。任务与产物见 TEST_REPORT.md 的真实模型段落，原任务及预算均未改写。

本轮新增后台 SDK 采集及确定性预览副本校验，工具为 scripts/developer_preview.py。累计18张真实图；旧预算小卡将2000拆行，助手最初的PASS已追加更正FAIL（4通过/2失败），历史全部保留。断行修复后，使用原成功模型输出回放的新请求 req_5048c27759f3407d8c62838cf01c85cc 已三规格实编通过，付费调用0；此回放不能宣称新增真实模型成功。当前选定运动和修复预算各6张图，均通过助手逐图复核，各自 evidence-reviewed.zip 为37产物且 integrity PASS。当前技术矩阵已完成，机器索引见 ACCEPTANCE_RESULTS.json；最新截图、失败历史和范围以测试报告及交接包为准。

用户本轮已明确确认“修复后的预算和运动截图人工评审通过”。人工结论追加到 req_5048c27759f3407d8c62838cf01c85cc（预算修复回放）及 req_cc0986488e9e49ed9f78d995b581290c（运动R2），各6视口、合计12图；reviewer 为项目用户，登记依据为本轮聊天明确声明，助手仅代录。人工通过只适用于这两个最终矩阵，旧预算的4通过/2失败和此前NOT_RUN/助手PASS全部保留。

本次静态外部数据接口的选定验收矩阵已闭环。接手先核对 TEST_REPORT.md 最新人工登记段落和 ACCEPTANCE_RESULTS.json，以及各组 human-review.json、human-selection.json、evidence-human-reviewed.zip；无需重跑模型、构建或截图。登记仅新增人工观察及附件，原任务状态、预算、模型记录、生产源码和HAP均未改变。独立机器、设备运行、其它数据/字体与宿主隐式路由仍未验收，不属于本轮新增功能，不能从这12图的人工通过推广。

本轮另有运动R1 req_82323431e1154b9e986d8ea85ca2706f 和预算新模型 req_1f0d6904fb2c400bb5e60559a7c10e64 因容量停在 WAITING_INPUT。两次都保留两次真实调用的预算和诊断，不要重新advance或删除数据库重试。已通过的独立项目、运动R2和五类固定响应无需重复调用。当前测试与产物索引见 TEST_REPORT.md。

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

截至本次接续，五个固定响应样例、独立项目预算及运动R2均已通过三规格实编，预算和运动已有真实模型记录及 SDK 截图。旧预算小卡数字拆行问题已更正FAIL并做确定性格式修复和回放实编；最终修复预算与运动各6图已由用户明确人工评审通过并登记，当前选定矩阵闭环。先读最新 TEST_REPORT.md、ACCEPTANCE_RESULTS.json 和 ACCEPTANCE.md，核对新增人工证据及仍未覆盖的范围，避免重做已通过项目。保持后台操作，不打开窗口；不扩展动态刷新、自动集成或App功能。

使用本次获授权的模型凭据，通过正式 Skill 和 CLI 的 submit --data-file、advance、get、export-bundle 流程验证预算或运动样例。每任务默认最多两次模型调用。核对业务值、单位、必显字段、组件选择和三个尺寸。仅用模拟或脱敏数据，密钥只放进程环境。

遇到失败就定位原因、做最小修复并复测。缺少工具链或模型权限时，记录阻塞并继续可独立完成的任务。优先核查 Windows 下 .agents/skills/opencard-agent 能否被发现，再用独立项目的脱敏样例验证 Skill 接入说明。

沿用现有双智能体架构和校验规则。范围限静态 JSON 与 Skill 调用，排除动态刷新、自动集成宿主、第三方数据库和 App 改造。

完成每个阶段后，更新进度、测试报告和交接记录，提交相关 Git 变更。分别报告固定响应、真实模型、SDK 编译和预览的实际结果，附提交号、产物位置、阻塞原因及下一步。直接执行到任务完成或确实受阻。
```
