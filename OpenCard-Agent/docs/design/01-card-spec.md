# 数据与需求规范：CardSpec

2026-11-12方向补充：CardSpec继续作为同一业务的语义来源。2×2/2×4/4×4共享字段和信息含义，通过priority、requiredIn和布局变体决定信息密度；不能为不同设备复制互相漂移的需求。sizes是卡片规格，不是物理像素或真实可用vp宽高。目标显示条件在A0/A1统一设计，不向当前0.1.0任意添加字段。见[项目方向](../project-direction.md)与[适配评测](07-adaptation-evaluation.md)。

本文保留完整契约设计，不代表所有数据/组件类型已可生成；生产实现当前仍为2×2静态Column/Text。

## 1. 职责与边界

需求 Agent 将“用户最想知道什么”转换为可验证的需求。它不生成布局坐标，不编写 ArkTS，也不假设用户已授权网络接口。每个任务 v0.1 仅生成一个卡片定义及多个尺寸变体；一个工程可以容纳它们，后续再支持多个卡片定义。

输入：用户原文、用户提供的数据、当前能力清单、已有 CardSpec（修改任务时）。输出：候选 CardSpec 或结构化澄清问题。编排器验证后登记为 accepted 版本。

## 2. 字段约定

完整字段以 card-spec.schema.json 为准。所有对象默认拒绝未知字段；非必填字段省略，除明确允许外不使用 null。

| 字段 | 语义与不变量 |
|---|---|
| schemaVersion | 契约版本，当前固定 0.1.0；不是 SDK API |
| cardId / revision | 卡片稳定标识 / 此产物自身递增版本；模型不分配正式版本 |
| intent / title | 用户关注目标 / 展示标题；修改标题不改变 cardId |
| locale / timezone | v0.1 固定 zh-CN / Asia/Shanghai，避免半实现国际化 |
| capabilityProfileRef | 对应不可变能力快照；不能仅写“最新 SDK” |
| sizes | 请求尺寸集合，不得重复；与布局及工程配置集合相等 |
| data | 数据来源、字段、派生计算、样例与图片资产 |
| information | 需要展示的信息单元、主次和必需尺寸 |
| style | 主题、密度、强调色；用户指定配色应保留 |
| actions | 行为意图；当前静态基线能力清单只接受空数组 |
| assumptions | 明确用户说的、产品默认的、推断的各项决定 |
| acceptance | 可追踪验收要求；required=true 不能在修复中删掉 |

## 3. 数据模型

### 3.1 字段与值

- 字段 ID 在 data.fields 与 data.derived 的并集内唯一，允许英文小写、数字、下划线、短横线。
- 原始字段支持 string、integer、number、boolean、datetime、image、record_list。
- record_list 必须声明 itemFields，列表元素是这些字段构成的对象；首版不允许嵌套列表。子字段 ID 只在该列表作用域内有效。
- data.sample 必须逐项按声明的类型校验，拒绝未声明键、缺失非 nullable 字段和隐式转换。`"3"` 不自动变成整数 3。nullable=true 的字段必须存在但允许 null。
- datetime 使用带时区的 ISO 8601 字符串；输入“明天”基于用户请求记录的时间和 timezone 解析为绝对时间，原文留在 user_input 产物。卡片时间展示与时区转换由确定性格式化器完成。
- image 值是已登记的 asset ID，不是任意 URL、Base64 或本地绝对路径。
- sample/inline 的区别是样例与用户提供快照；两者在 v0.1 都生成静态内容，不意味着持久数据源。
- connector 为预留表达能力，必须有 connectorId，必须匹配服务端连接器登记表。当前能力清单不支持，返回 UNSUPPORTED_CAPABILITY，不伪造实时数据。
- 生产数据不得放入版本控制示例；发送给模型只提供用户授权且当前设计所需的字段。密钥只保存在运行环境，协议里只出现凭据引用；v0.1 不实现凭据流转。

### 3.2 派生数据

支持的设计运算：count（一个 record_list 字段）、subtract（两个数字字段）、ratio（两个数字字段）。当前 Schema 不支持自由路径或对子字段的聚合；需要总和时由输入数据提供汇总字段。三种运算均须在实现后通过能力验证，当前基线不承诺已经支持。

派生字段只引用原始或其他派生字段；必须做无环依赖检查，拓扑计算。null 输入传播为 null。ratio 分母 ≤0 返回 null 并产生 DATA_INVALID_DENOMINATOR，不抛出未经处理的异常，也不显示 NaN/Infinity。ratio 必须声明 zeroDenominator="null"，其他运算不得声明它。subtract 可以得到负数，不无条件夹到零。进度视觉可限制在 0..100%，实际数字仍保留并表达超额。

不得接受 eval、自由 JavaScript 表达式、SQL 或用户提供的函数。未支持计算应请求数据源提供已计算字段。

### 3.3 数据状态与刷新

首版只实现静态 ready / empty 两种内容状态：数据完整时 ready；列表空或主要值为 null 时展示 emptyState/emptyText，不杜撰值。未来连接器模式另加 loading/error/stale、更新时间与刷新策略；不能把当前 Schema 的 source.refresh 字段当作已经实现刷新。

source.mode=sample 或 inline 时，refresh 必须为 none。freshnessLabel 用于明确“示例数据”或“截至某时的快照”，交付界面必须显示，是否放入卡片由布局决定。

## 4. 信息层级

information 是数据与布局之间的桥梁：id 稳定，kind 指定信息含义，fieldIds 明确数据来源，priority 决定展示顺序，requiredIn 指定在哪些尺寸不能省略。

- primary 至少一项，最多两项，避免所有内容都强调。
- requiredIn 必须是 sizes 的子集；不能因为 priority=tertiary 就忽略 requiredIn。
- metric 对应一个数字字段；progress 对应两个数字字段（当前值、目标）；list 对应一个 record_list；image 对应一个 image；text 对应一个标量字段。
- 新的布局表达形式不应改变业务字段含义。
- 每个尺寸的每项信息必须“有正确绑定的节点覆盖”或“明确记录省略原因”；仅写一个 informationId 不代表覆盖成立。

## 5. 行为规范

actions 声明意图：open_app 指向注册的应用内目标，send_event 指向注册事件。不能传任意 ability 名称、URI、脚本或网络地址。

这两种行为仅是预留协议；当前 capability profile actions=[]，因此任何非空 actions 都不能被接受执行。后续增加适配器时，需要验证卡片类型、目标 API、宿主及更新路径，并修改能力清单。本轮不承诺“完成待办”等交互。

## 6. 澄清与自然语言修改

必须澄清：真实数据来源不明、关键字段含义冲突、请求能力不支持且需要降级、修改会删除必需信息。普通配色、间距可用默认值并记录 assumptions；不阻塞用户。

协议一次最多三个问题，问题携带 questionId、reason、blocking、可选 choices。用户回复关联 requestId/questionId；需要确认的假设未被确认前，CardSpec 不能 accepted。超时不视为同意。

修改先定位 CardSpec 或 LayoutSpec。ChangeRequest 包含原始用户指令引用、基准产物 SHA、受限 JSON Patch（add/replace/remove），先在内存副本应用，再重新校验。不得修改 schemaVersion、cardId、revision、引用和能力清单来逃避约束；这些元数据由编排器更新。撤回操作生成一个新 revision，不覆盖旧版本。

示例：“颜色改蓝”→ CardSpec.style.accent；“显示本年度”→ 时间范围与语义需求，不能只换标题；“标题大一点”→ LayoutSpec 样式 role，在 design token 支持范围内调整。删除必需内容必须来自用户新的明确请求，并保留前后差异。
