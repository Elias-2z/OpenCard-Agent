# 工程生成、证据验证与有限修复

2026-11-12修订：保留既有构建与工程保护门禁，新增[适配评测规则](07-adaptation-evaluation.md)。source_build语义不变；历史编译PASS不升级为适配PASS。新增接口/报告先按[代码调整计划](../development/08-adaptation-code-change-plan.md)实现，本轮没有代码或Schema变化。

## 1. 生成策略

以真实编译成功的baseline-card为模板，生成到独立工作目录。编排器固定工具链与模板版本；当前确定性生成器依据受控specs生成ArkTS、配置和资源，生产入口只支持2×2 Column/Text。代码Agent与通用修复尚未实现，不作为多规格适配的前置。

不让模型每次重新编写 SDK 设置、hvigor 脚本、依赖清单或签名配置。首版应先完成确定性组件映射，再允许受限代码生成；能确定生成的内容由程序完成。组件映射失败必须报告，不能退化成普通页面后声称完成服务卡片。

## 2. 文件所有权

| 范围 | 所有者 | 修改方式 |
|---|---|---|
| SDK、hvigor、oh-package、签名配置 | 固定模板/本地环境 | 用户或维护者明确升级，LLM 禁止修改 |
| app/module/form_config 注册关联 | 确定性生成器 | 从 CardSpec 与目标适配器生成，Code Agent 不能直接覆盖 |
| 生成卡片 UI / 受控能力业务文件 | 当前确定性生成器；未来受控code_agent | 程序映射；未来模型修改须经CodeChangeSet白名单 |
| 文字/颜色/图片资源映射 | 生成器 | 按已登记字段、主题及资产生成 |
| 日志/截图/HAP/源码快照 | 工具与编排器 | 不允许模型制造成功证据 |

第一条 UI 白名单可从 `entry/src/main/ets/widget/pages/WidgetCard.ets` 开始；其他可生成文件按具体模板登记。不能仅检查扩展名为 .ets 就允许任意路径。

CodeChangeSet 只支持 create/update，不支持删除、重命名或 shell。update 必须有与当前文件相符的 baseSha256，create 必须 baseSha256=null 且路径不存在。单文件最多 128 KiB、总变更 1 MiB、最多 32 文件；UTF-8、LF。content 为完整文件内容，不是模型随意生成的补丁格式。

应用方式：校验全部前置条件 → 临时副本应用所有变更 → 配置/语义门禁 → 提交新源码版本。任意文件失败则整批拒绝，不能留下半完成项目。source-manifest 按路径排序，记录每个文件 hash、字节数和所有者；覆盖全部构建相关源码/配置/资源，排除 build、缓存、IDE 设置、密钥和 local.properties。

构建环境的绝对 SDK 路径与可执行路径单独登记，导出仅给 local.properties.example。签名信息不进入下载工程。

## 3. 构建执行约束

运行器只接受 commandId=assemble_hap，映射到固定 Node/Hvigor argv；不执行 LLM 的 command 字符串。cwd 必须为本任务工作目录。SDK 与构建工具来自本地可信能力清单，文件路径经过边界检查。

生成目录中不得新增构建 hooks、生命周期安装脚本、未经允许的依赖或可执行二进制。构建只消费模板允许的脚本，不因“是编译命令”就假设任意工程内容安全。初期本地单用户运行，后续远端/多人服务需独立进程权限与文件隔离设计，不在本轮直接实现云沙箱。

构建前登记源码 manifest、工具链 profile、开始时间、runId；必须排除先前 HAP 被误认成本轮结果，可用独立干净输出目录或构建前记录并清理**本任务生成的**旧输出。stdout/stderr 原文落盘；摘要给模型时限制长度，保留关键报错前后文和原始日志引用。

## 4. 验证门禁

| 门禁 | 强制检查 | 判定主体 |
|---|---|---|
| schema | JSON 结构、类型、枚举、required、未知键 | 程序 |
| semantics | ID 唯一、引用存在、字段类型、派生 DAG、版本/能力匹配 | 程序 |
| requirements | 必需信息、尺寸集合、动作和验收项完整 | 程序 + 有明确依据的人工审查 |
| project | form 扩展/元信息/profile/src 链、资源、API、模板文件未受损 | 程序 |
| build | 实际命令、退出码、日志、新产物 | 工具 |
| package | HAP 内 form 元信息、卡片配置、widgets.abc 等及目标版本 | 程序 |
| preview | 指定源码快照与尺寸已实际渲染 | Previewer + 人工或自动采集 |
| visual | 文字可读、无遮挡、合理层级、长内容/空数据 | 人工/视觉辅助模型 |
| device_runtime | 安装、桌面发现、添加、交互 | 指定模拟器或真机；未做即 NOT_RUN |

源码/Schema 检查不能伪称 HAP 检查。视觉模型可报告建议，但不能由其输出编译 PASS。每个 evidenceRef 都必须真实存在且 hash 一致，并与本轮源版本和目标关联。

## 5. 状态定义及总体结论

- PASS：该项实际执行且条件满足。
- FAIL：实际执行后，发现违反该检查条件；构建退出非零或产物不符合约定均 FAIL。
- BLOCKED：因环境/工具/超时/取消无法得到有效判定，必须说明原因。
- NOT_RUN：未计划或尚未运行。

JSON Schema 只检查有限结构条件；运行器必须执行以下语义规则：

1. build.PASS 需要 exitCode=0、开始结束时间、完整日志、新 HAP 引用，且 HAP 检查 PASS。退出 0 但没有 HAP → FAIL。
2. build.FAIL 可以 exitCode 非零，也可以 exitCode=0 但产物检查失败；需要 rawLog 与诊断。进程尚未启动时不填写虚假的时间/退出码。
3. build.NOT_RUN 的 exitCode=null、outputRefs=[]，不带时间/log；BLOCKED 已启动时可带日志，但不能复用旧输出。超时没有退出码时保留 null。
4. preview 每个 PASS case 需要截图、尺寸、视口和与源快照关联的采集记录；mode=none 时 cases=[] 且 status=NOT_RUN。截图 capture 失败不得标 PASS。
5. 任一必需 gate FAIL → overallStatus=FAIL；没有 FAIL 但必需 gate BLOCKED → BLOCKED；仍有必需 gate NOT_RUN → NOT_RUN；全部必需 gate PASS 才 PASS。可选 gate 的失败/未运行必须显式展示。
6. recommendation=deliver 只允许该交付级别 overallStatus=PASS；必须标明级别，不能默认“全平台通过”。

交付级别由编排器创建 request 时固定，不由模型下调：

| 级别 | 必需门禁 |
|---|---|
| source_build | schema/semantics/requirements/project/build/package |
| preview_verified（适配演示目标，当前入口未开放） | source_build + 冻结目标/数据矩阵的真实preview + visual |
| runtime_verified | preview_verified + 指定平台 device_runtime |

task COMPLETED 表示完成该级别，不表示所有可选能力通过。交付包必须同时显示目标 OpenHarmony/API、签名状态、示例/真实数据标记、证据范围。

## 6. 修复分类与错误码

| 错误码示例 | 分类 / 默认处理 |
|---|---|
| INVALID_SCHEMA / UNKNOWN_FIELD | 定向重发，最多一次 |
| STALE_RESULT / BASE_HASH_MISMATCH | 拒绝旧结果，按新基线调度 |
| DATA_TYPE_MISMATCH / BINDING_NOT_FOUND | 需求或布局修正 |
| REQUIRED_INFORMATION_MISSING / SIZE_COVERAGE_MISMATCH | 布局补齐，禁止删除需求 |
| UNSUPPORTED_CAPABILITY | 检查输入或等待用户决定，不擅自降级 |
| CARD_REGISTRATION_BROKEN / RESOURCE_NOT_FOUND | 生成器检查/代码引用修正 |
| ARKTS_COMPILE_ERROR | 最小代码变更后重编译 |
| PREVIEW_OVERFLOW / LOW_TEXT_CONTRAST | 布局/样式修正并重新预览 |
| SDK_MISSING / TOOL_UNAVAILABLE / BUILD_TIMEOUT | 环境阻塞，不让 LLM 改项目绕过 |
| REPAIR_BUDGET_EXHAUSTED / NO_PROGRESS | 停止并保留失败结果 |

issueId 每条诊断唯一。fingerprint = SHA-256（错误码 + 规范化文件位置 + 主要错误文本），剔除时间、临时目录、端口和 runId。不同源版本仍可比较问题是否重复。

RepairProposal 必须引用 ValidationReport 与失败源 manifest，说明 issueId、依据、建议 owner/路径、保留验收项。disposition=repair 必须有 steps；其余 disposition 的 steps 必须为空。修复建议不是执行授权，仍按所有权和变更前置条件检查。

每轮只处理一组相关根因，优先原始报错而非大量级联错误。不能删除 FormExtensionAbility、降低目标 API、移除所需尺寸、硬编码假的成功状态，或用空界面替代卡片。成功后检查原需求覆盖及所有受影响门禁，不只检查错误行消失。

## 7. 预览与证据真实性

早期允许使用 IDE 人工打开准确工作目录、执行预览构建、选择尺寸、保存截图；记录 sourceManifestRef、renderer、viewport、时间、操作者和截图 hash。人工采集只有与源版本明确绑定后才可作为交付证据。

后续自动截图应作为独立技术验证任务：启动、等待真正渲染、处理首次加载/超时、采集、关闭本任务资源。不得把 UI 一直“加载中”当成功，也不能将 HTML 模拟图当 ArkUI 实际预览。schema/examples 中报告只表示协议样例，不是新卡片的真实编译结果。

## 8. 多规格与适配增量

生成器必须核对请求、CardSpec、LayoutSpec和form配置的规格集合及布局选择机制；HAP与源码互相一致仍不足以发现二者同时漏掉请求尺寸的错误。不能只注册三种尺寸，却始终输出variants[0]的内容。

实际预览case需关联目标profile、可用vp尺寸、数据用例、源码身份、截图和采集方式。当前静态数据变更产生不同源码快照；按实际渲染路径重新构建/预览，不复用正常文本截图来证明长文本/空数据。合成视口另标来源，不冒充设备测试。

执行成功、视觉检查与整组适配结果分别判断。按冻结矩阵汇总FAIL/BLOCKED/NOT_RUN/PASS，任何缺失案例不能默认为成功；判定和分母以适配评测文档为准。完整适配报告尚未实现，内部DTO与外部协议的扩展按A0/A1决定。
