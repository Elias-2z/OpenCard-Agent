# 可分配模块任务卡

这些卡是模块范围清单，不表示当前待办顺序。已有基础模块不重做；2026-11-12起优先按[代码调整计划A0～A6](08-adaptation-code-change-plan.md)选一个小任务，再填写基准SHA、owner、允许文件、已冻结接口和检查命令。M00启动任务为历史参考；新增适配接口由A0/A1统筹。各任务按[接口文档](02-module-interfaces.md)与[验收文档](05-testing-and-integration.md)执行。

## M00：负责人启动任务

目标：让其他人可以不猜接口就开工。

交付：确认模块目录、公共DTO/Protocol名称、错误构造规则、模块owner；确定Python/uv/dev依赖版本、API草案与本机配置；将第一条smoke输入与当前实际能力对齐；确定公共文件修改流程。

不做：实现全部业务、创建空壳“完成”九模块、下载每个人不需要的SDK。

验收：每张短任务有输入/输出、依赖、允许文件和正常/错误判定；已选定一台真实构建验收机器；共享接口可以由M01开始落地。复杂决策由负责人一次处理，后续普通任务不重复设计。

## M01：contracts

允许路径：`backend/src/opencard/contracts/`、`backend/tests/contracts/`、经M00授权的公共fixtures/pyproject/uv.lock。现有Schema只读，若发现冲突提议修订。

输入：schemas/v0.1和开发接口文档。输出：严格模型、parse/serialize、内部DTO/Protocol、统一Issue构造和测试入口。

短任务顺序：①基础JSON解析和公共类型；②CardSpec/LayoutSpec；③其余产物/消息模型；④内部端口及Fake契约测试；⑤可端到端使用的smoke fixture。

验收：alias往返一致、未知键拒绝、bool/int不混用、重复键/NaN拒绝；原Schema正反例行为不退化；Pydantic生成Schema与原契约的语义一致，不能只比较JSON文本；公开接口不依赖SDK/模型供应商。

无外部依赖验收；模型/Schema兼容缺陷必须先解决，不能被其他模块各自绕过。

## M02：validation

允许路径：`backend/src/opencard/validation/`、`backend/tests/validation/`。前置：M01模型和Issue契约。

输入：typed specs/profile/request、受控快照和证据。输出：CheckResult/ValidationReport。

短任务：①CardSpec数据类型/引用；②LayoutSpec必需信息覆盖；③能力/尺寸/节点限制；④文件变更与注册检查；⑤证据与总体状态汇总。

验收重点：错误绑定不能通过写informationId冒充覆盖；候选能力需要development授权；缺新HAP不得PASS；必需门禁未执行不能overall PASS。校验纯逻辑不直接发网络/运行构建。

独立开发：使用固定模型对象和EvidenceReader Fake。不要依赖M07已实现。

## M03：artifacts

允许路径：`backend/src/opencard/artifacts/`、`backend/tests/artifacts/`。前置：M01 ArtifactRef/内部DTO。

输入：bytes、限定根目录、事件草稿与决策。输出：不可变引用、验证读取、事件页和源码manifest引用。

短任务：①安全路径与hash读写；②proposed/accepted登记；③事件追加/游标；④失败恢复与快照。

验收：写入失败无半成品accepted；同hash读回；内容变化拒绝；路径穿越/符号链接越界拒绝；事件序号单调；末尾半行可恢复且原始证据保留。不把业务校验塞进store。

独立开发：全部用临时目录，无SDK/模型密钥。

## M04：generation

允许路径：`backend/src/opencard/generation/`、`backend/tests/generation/`；新增可分发模板目录需负责人明确授权。`examples/baseline-card/`只读。

输入：合法specs、可信模板快照与FilePolicy。输出：GenerationPlan、新WorkspaceSnapshot。

当前优先：①保留已实现text/column与文字转义；②按A2完成多规格映射、配置集合和最少Row/空间策略；③配合A3验证长文本/空数据；④按证据改进适配。通用代码变更和metric/list/progress/image按真实场景需要后续独立增加，不再作为多尺寸前置。

验收：输出是真正卡片工程；原基准不变；所有生成路径受控；特殊文字不会破坏ArkTS语法；操作部分失败整批不提交；源码manifest可复验。CodeChangeSet不能覆盖构建配置或依赖。

独立开发：plan和文件行为用离线测试。最终交M05工具链机器验证，不因本机无SDK而伪报PASS。

## M05：execution

允许路径：`backend/src/opencard/execution/`、`backend/tests/execution/`；现有scripts只读参考，复用/修改需任务授权。

输入：WorkspaceSnapshot、ToolchainConfig、RunContext。输出：带来源和hash的BuildObservation/PreviewObservation。

构建器已有实现。当前优先：A0探测实际规格/视口/字体等控制能力；A3登记与源码/数据案例绑定的人工截图，再评估自动Previewer。既有构建、旧产物防护、超时与取消继续回归。

验收：退出0无新HAP=FAIL；缺工具=BLOCKED；超时保留日志并停止本任务进程；不误杀其他IDE进程；输出source hash匹配；真实证据不得由模型填。只引用本机已验证路径，不全局改PATH。

独立开发：进程适配层Fake测试可无SDK。合并真实runner前，负责人必须在SDK电脑完成实际验收。截图自动化是单独任务，不能把“打开面板”算完成。

## M06：agents

允许路径：`backend/src/opencard/agents/`、`backend/tests/agents/`，产品运行时提示模板放agents自己的目录，与本套开发提示分开。

输入：AgentCall、ModelClient、已冻结Schema。输出：typed AgentOutcome。

已有ModelClient、DeepSeek与需求/布局角色。当前短任务按A4：从统一目标构造提示、输出全部所需变体、校验信息取舍和预算。代码/修复角色暂缓；适配规划先由现有布局角色承担，不以增加调用次数为目标。

验收：供应商JSON不能跳过本地校验；未知角色/输出类型拒绝；调用预算准确；敏感配置不进日志；网络重试不会和M07叠乘；纯文本“编译成功”不产生PASS。角色不能直接写工程或接受正式产物。

默认用Fake离线测试；实际模型调用需要本机明确凭据和预算，文档示例不是调用授权。

## M07：orchestration

允许路径：`backend/src/opencard/orchestration/`、`backend/tests/orchestration/`；bootstrap接线由负责人或明确授权任务处理。

输入：TaskRequest、用户回复、端口、事件。输出：TaskView、调度/决策、DeliveryIndex。

已有持久任务、预算、取消和登记/导出基础。当前优先：接入适配案例/报告，分离构建与适配完成门禁，复用既有引用和预算。通用澄清恢复、跨请求修改和完整信封调度暂缓；不移除已实现安全边界。

验收：状态按规则推进；模型不能自选状态；修复≤3；同请求重复提交不重复启动；旧结果不覆盖；取消只作用本任务；预算和deadline不因重试重置。先用Fake端口，后用真实适配器替换，测试语义不改变。

特别注意：别重新实现文件hash、ArkTS模板和供应商解析，这些属于其他模块。

## M08：api

允许路径：`backend/src/opencard/api/`、`backend/tests/api/`；公开OpenAPI更新属于共享契约改动。

输入：HTTP请求与TaskService端口。输出：已冻结HTTP响应/下载流。

短任务：①提交/查询；②事件/澄清；③修改/取消；④报告/产物下载；⑤OpenAPI与TS类型同步。

验收：请求返回不等待整个编译；幂等键/版本冲突409；字段错422；任务构建失败仍可查询正常TaskView；下载只能按本请求登记ID，不能接任意本机路径；默认回环监听，不开未经设计的远程服务。

独立开发：FakeTaskService，API测试无需SDK/真实模型。

## M09：frontend

允许路径：`frontend/`，前端依赖与锁文件由本模块启动任务一次冻结。后端与Schema只读。

输入：冻结HTTP/OpenAPI和mock样例。输出：简单需求输入、任务阶段、澄清、结果/截图/源码下载界面。

短任务：①API client与Mock；②提交和状态；③澄清/修改；④报告/下载/预览；⑤实际API接线。

验收：PASS/FAIL/BLOCKED/NOT_RUN不混淆；旧request结果不覆盖新request；截图标明来源；没有截图时不能展示占位图冒充真实预览；不把模型密钥放客户端；轮询有节流、取消和卸载清理。

独立开发：Mock HTTP即可，不安装SDK。真实API接线后另做端到端检查。
