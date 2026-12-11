# A6 首个子任务：工作流交接包与离线完整性核验

日期：2026-11-17。本轮完成已接受任务产物的一次完整交接，提供[宿主无关的操作说明](../../workflows/card-generation/README.md)。这不是完整 A6 里程碑或宿主专属 Skill 发布。

## 实现

任务 CLI 新增 `export-bundle <request_id> --output <新ZIP路径>`，内部复用 TaskService.get / preview_reports / read_artifact，不复制生成、预算、接受或构建逻辑。只允许已完成、未取消的 source_build 任务；交接包必须有源码 ZIP 和 HAP。任务的全部已接受产物版本保留，部分和完整预览报告同时存在，不采用只挑最新 PASS 的筛选方式。没有预览报告时输出空列表，不填适配 PASS。

新 bundle 模块使用内部 `bundleVersion=1`，不修改 schemas/v0.1、不冒充 ValidationReport/DeliveryIndex。manifest 包含原 TaskView、逐产物 ref/member/bytes 和报告内容。ZIP 内采用固定序号文件名，不使用用户提供的 ref.path 写入。临时包在输出同目录完成写入、读取校验和任务快照对比后，使用独占硬链接发布；已有文件或悬空符号链接均不覆盖，发生错误清理的只有本轮临时目录。调用期间检测到任务变更则拒绝导出，不自动重试。

`python -m opencard.orchestration.bundle_cli <ZIP>` 可独立离线核验，不构造任务服务、不读取原数据库、不解压、不需要模板/SDK/密钥。检查成员集合、重复与预算、大小和 SHA-256、报告与原 raw_log 一致、依赖存在、观察源/输入身份及用原汇总器重新计算的结果。512 MiB 解压后总预算、4096 成员上限、manifest 最大2 MiB。退出0表示 integrity PASS，退出1表示完整性失败并返回固定 BUNDLE_INVALID；不会将任意异常内容或原始提供商文本输出。

导出命令退出0仅代表包生成成功，通用设置/读取错误退出2。独立核验的 `verificationScope=copied_bytes_and_report_consistency` 明确限制结论：它不是新编译、视觉复审、数字签名验证或权威 M03 接受凭据。Git 里的 manifest 也不能重建原接受数据库。包会含原用户需求与业务数据，未打包进程环境、模型凭据或 SQLite；它保留现有证据中的执行类别，测试响应不会变成真实模型结果。

## 实际交接结果

沿用真实编译和六视口验收任务 `req_cff5fe10ba9f413aa846df0a59f84496`，通过实际任务 CLI 导出本机 `runs/workflow-bundle-20261117/evidence.zip`，共28份已接受产物。原件约3.1MB，不提交 Git；索引见[bundle manifest](../logs/workflow-bundle-20261117/bundle-manifest.json)。

随后在仓库外新建的临时工作目录，移除子进程的模型密钥/PYTHONPATH/PYTHONHOME，使用已安装项目的 Python `-I -m` 调用离线核验。结果 integrity PASS，见[实际命令与核验结果](../logs/workflow-bundle-20261117/offline-verification.json)。这是同一电脑的干净工作目录验证，没有在第二台电脑安装 SDK 或重新构建。

| 记录 | 保留结果 |
|---|---|
| 原任务 | COMPLETED，build PASS；本轮没有新编译 |
| 原预览检查 / 设备检查 | TaskCheck 仍 NOT_RUN / NOT_RUN，不自动改状态 |
| 部分预览报告 | 原六目标、4 PASS / 2 NOT_RUN，整体 NOT_RUN |
| 完整预览报告 | 原六目标、6 PASS / 0 NOT_RUN，整体 PASS |
| 模型预算 | 已用2/上限2，原值不变，本轮0调用 |
| 原产物 | 原 HAP / source_archive 引用和全部版本保留 |

原任务快照读取前后相等，[任务读回](../logs/workflow-bundle-20261117/task-after.json)已保存。跨电脑复制完整包后可运行同一核验入口；需要重新生成/编译时，按操作说明使用已有固定响应脚本和新输出目录，而不是将包内历史结果当作本机新执行结果。

## 代码验证

全量369项pytest、Ruff、Mypy（57个源码文件）通过。本轮新增16项测试覆盖：部分/完整报告同时保留；原任务、事件、预算与历史不变；移除隔离测试库后仍可离线验证；无预览不伪造结果；等待/阻塞/失败/取消任务拒绝；原文件/符号链接不覆盖；缺少 HAP 拒绝并清理临时输出；损坏字节、成员缺失、非法额外路径、摘要不一致、路径重写拒绝；真实 CLI 无凭据导出/离线核验及固定错误输出；FAIL/BLOCKED 原样保留；导出期间任务变更拒绝。测试中的 HAP 和截图明确为替身，仅验证打包与完整性逻辑。

本轮没有更改 ArkTS、模板、JSON Schema、模型角色或能力准入，没有新 SDK 构建/预览/付费模型请求。交接包包含已有真实证据，并不是本轮产生新的真实编译或适配结果。

## 下一步

继续完成 A6 环境探测的独立入口与可复现样例，明确工具缺失时的 BLOCKED，再确定宿主 Skill 包格式。历史18例仍16 PASS / 2 FAIL，2×2长文本容量问题保留；商业 HarmonyOS、设备宿主、系统大字体/其他主题、真实 DeepSeek 三规格仍未验证。操作说明保留容量等待、受控重提、取消/中断和失败边界，不追加一般性的恢复或自动修复框架。
