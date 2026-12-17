# Mac 独立复现与新 JSON 验收

日期：2026-12-17。分支 `feature/developer-data-interface`，从远端 `b9cc46b` 新建独立 Git 工作树接手。原工作目录的未跟踪文件及手机开发分支均保留，没有合并、重置、覆盖或推送。

本轮范围为既有静态 JSON、项目 Skill 和正式 CLI 的本机独立复现。未增加业务能力、修改架构或放宽任何门禁。此前 Windows 预算、运动最终12图的人工PASS是历史证据，不作为本轮新输入的视觉结论。

## 1. 本机环境

| 项目 | 实际检查结果 |
|---|---|
| 主机 | Mac arm64；sw_vers：macOS 26.7.1 / 25G241；doctor 的 host.release：25.6.0，保留原始记录 |
| Python / uv | Python 3.11.16；uv 0.13.4 |
| 依赖 | 在新工作树 `backend/.venv` 执行 `uv sync --offline --locked --group dev --python 3.11`，锁定依赖准备成功 |
| 工具链 | `/Applications/DevEco-Studio.app/Contents`；SDK `/Users/2zelias/Library/OpenHarmony/Sdk` |
| doctor | PASS，SDK 五组件 6.0.0.47、Node 18.20.1、Java 21.0.8、Hvigor 6.23.7 |
| Skill 宿主 | codex-cli 0.178.0-alpha.5，后台 app-server |
| 模型 | DeepSeek Flash，现有用户授权凭据仅加载到 advance 子进程环境，不写入代码、命令参数或日志 |

所有操作均在后台完成。没有启动 IDE 窗口、模拟器、截图采集或连接开发板，没有安装新的大型 SDK，也没有修改全局工具链配置。

## 2. 首次路径失败与最小修正

第一批五个固定响应实编任务全部为 FAILED，Hvigor 返回 `00306003 Specification Limit Violation`：其构建工作目录位于中文“交接材料”目录下。工具链要求工程路径符合其允许字符集合，因此拒绝该路径。

本次只将**新的验证任务库和构建输出根目录**改为纯英文路径：

`/Users/2zelias/Developer/OpenCard-validation/developer-mac-independent-20261217-r2`

原失败任务、日志和预算保留在：

`/Users/2zelias/Documents/ChatGPT/OpenCard/交接材料/developer-mac-independent-20261217-r1`

未推进或覆盖失败请求，也未改动 Hvigor、生成器或路径校验来绕过限制。五个失败任务使用固定模型替身，付费请求数为0。随后课程单例先通过，再以另一个全新测试目录运行其余四例。

**接手注意：输入 JSON 文件本身可位于中文路径，但会进入 SDK 构建的任务库/工程输出根目录应使用 Hvigor 允许的路径字符，建议完整绝对路径均使用英文。不要删除旧失败记录重试。**

## 3. Skill 发现及跨目录调用

仓库原有 `.agents/skills/opencard-agent` 符号链接在本机正常。独立消费项目有自己的 Git 根、`app/` 子目录、`inputs/` 和 `tasks/`，其项目级 Skill 链接指向这份仓库的正式 Skill，未安装到全局。

实际后台请求仅为 initialize、initialized、skills/list（forceReload=true）；没有创建模型会话或调用 turn/start。四处均恰好发现1个 `opencard-agent`，scope=repo、enabled=true、无相关错误：

1. 本轮代码仓库根。
2. 本轮 backend 目录。
3. 独立消费项目根。
4. 独立消费项目的 app 子目录。

Skill 的 external-data 路由文档已实际读取并遵循。两份数据从消费项目 app 目录以相对 `--data-file ../inputs/<case>.json` 提交；随后在消费项目根使用同一个 requestId 跨进程 get、advance 和 export-bundle。全过程均使用本机新建请求，没有推进交接文档中的旧 ID。

这证明宿主发现、显式遵循 Skill 文档的 CLI 执行和跨目录读取；**未验证界面选择、隐式自动路由，或由新宿主模型自动规划全部调用步骤**。

## 4. 测试与真实编译结果

| 验证 | 结果 |
|---|---|
| external_data、CLI、service、multisize_flow、static、reading_progress、entries、trend、trend_preview，排除 SDK 标记 | 245 passed，5 deselected |
| 五个固定响应 SDK 用例 | 课程1项通过；其余4项通过，全部真实 API20 编译并交付 HAP |
| 两个新独立消费项目 JSON 真实模型任务 | 均 COMPLETED，build PASS，每任务2次真实调用 |
| 七份新 evidence.zip 独立 verify_bundle | 全部 integrity PASS |
| 相关9个 Python 源/测试文件 Ruff | PASS |
| 相关8个 Python 源文件 Mypy | PASS |
| Git 空白检查 | 提交前执行 |

固定响应的两次预算预留对应 `execution_kind=test`，不是付费API请求。两份真实任务均为 deepseek-flash、`execution_kind=tool`，每角色 attempts=1；合计**4次真实请求，21783 tokens**。没有供应商额外重试、增加预算或重新生成旧验收样例。

机器可读完整记录、每包 SHA-256、模型调用和检查项见 [MAC_REPRODUCTION_RESULTS.json](MAC_REPRODUCTION_RESULTS.json)。

## 5. 两份新模拟 JSON

输入随本报告保存在 [mac-reproduction/inputs](mac-reproduction/inputs)。均声明 synthetic_or_redacted，人工检查为纯模拟字段，没有用户数据、凭据或私有接口地址。

| 样例 | 新 requestId | 数据与选型 |
|---|---|---|
| 资料整理 | `req_60782eda185b4cf9b43d7cdefce18532` | 文档归档，9/24项；小卡 text_fallback，横卡/大卡 native_activity_progress |
| 归还清单 | `req_ae4b66451da04189bae8f4be5891e6fe` | 归还设备/待完成/周五17:00；备份资料/已完成/周四18:00；小卡 text_fallback，横卡/大卡 entry_list |

核对内容：

- 提交后均为 RECEIVED、预留调用0；后续完成时 maxModelCalls=2、modelCallsReserved=2。
- `user_input.externalInput` 等于按 ExternalRequest 补齐默认值后的提交；其 `data` 与原 JSON 数据精确一致。不能因规范化补齐 nullable/requiredIn/constraints 等默认字段，就要求原始 JSON 文本逐字节等同于模型序列化结果。
- CardSpec、LayoutSpec 均包含三规格，来源为静态 sample、refresh=none。
- 项目9/24值及组合单位、清单名称/状态/截止时间均保留，source-display-audit PASS；该审计明确 visualVerified=false。
- 七份 HAP 均为未签名工程产物；编译与包完整性不代表可以直接在未配置签名的设备安装。

## 6. 产物与增量交接包

本机验证根目录：

`/Users/2zelias/Developer/OpenCard-validation/developer-mac-independent-20261217-r2`

主要文件：

- `environment.json`、`offline-tests.log`、`fixed-course.log`、`fixed-remaining.log`。
- `skill-discovery.json`：只保存本项目 Skill 的过滤结果，不保存其他用户 Skill 内容。
- `consumer/inputs/`、`consumer/tasks/`：新输入和独立任务库。
- `live-project/`、`live-todo/`：提交/查询/执行/导出结果、实际命令记录、各自 evidence.zip 和 verification.json。
- 固定响应证据位于 `fixed-course/`、`fixed-remaining/` 各用例目录内。
- `results.json`：本轮汇总。

新增增量交接包名为 `OpenCard-developer-mac-handoff-20261217.zip`，保存在本机验证根目录，并在用户交接材料目录放置副本。包内收录本报告、机器索引、合成输入、七份独立校验通过的证据包、复现日志、初次路径失败诊断和文件SHA-256清单；不包含 SDK、虚拟环境、编译缓存、凭据或消费项目 `.git`。

原 Windows 人工验收包位于历史交接记录描述的另一台机器，本轮未在本机取得、重打包或独立核验其二进制内容。增量包不冒充包含那12张历史图，旧 ACCEPTANCE_RESULTS.json 及人工声明不改写。

## 7. 后续接手和未测范围

当前新输入的真实生成、SDK 编译与证据导出已通过，无需为复现本轮结果再次调用模型。使用 `python -m opencard.orchestration.bundle_cli <evidence.zip>` 可离线检查现有包。

本轮未测：新样例 SDK 截图、视觉和人工评审、实际设备运行、其它字体/边界数据、独立第二台 Mac、宿主隐式 Skill 路由。已有 Windows 人工PASS不推广到新样例。

用户限定本轮不做动态刷新、自动宿主集成和 App 改造；本次遵守。没有发现需修复的业务代码问题，仅修正本地输出路径并补齐可复现文档。后续如需新的适配或视觉验证，应单独确定范围，不无限追加调用。
