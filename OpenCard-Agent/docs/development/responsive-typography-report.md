# A5：分规格字号与共享容量策略

日期：2026-11-16。实现首轮有限排版改进：较大卡片不再沿用2×2的同一组字号，4×4内容从顶部组织。没有增加复杂组件或改变业务数据。

## 改变

新增程序拥有的static_type_v1策略，由ArkTS生成、容量估算和Agent上下文共用：

| 规格 | 标题 / 正文 / 说明 fp | hero fp | 内容纵向对齐 |
|---|---|---|---|
| 2×2 | 16 / 14 / 12 | 32 | 居中，保持原规则 |
| 2×4 | 20 / 16 / 12 | 36 | 居中 |
| 4×4 | 24 / 18 / 14 | 40 | 顶部 |

hero仍只是已支持Text的语义角色，没有新增Metric组件。间距sm/md/lg继续4/8/12vp，边距继续8/12/16vp；将数值集中到同一策略模块，不暗中扩大间距或新增Schema字段。默认主题颜色不变。

正常文本和合法空态均使用相应规格字号。空态容量检查现在估算实际渲染的标题+emptyState及12vp间距，而非未显示的业务字段节点；超长空态提示不能凭空通过容量检查。

有界修复仍最多提出一次紧凑布局，不缩字、不改CardSpec。当前长文本在4×4的18fp正文需要4行，旧的3行预期相应更新；估算使用实际发射字号，并保持4行上限。2×2长文本仍产生TEXT_LAYOUT_NEEDS_CLARIFICATION，不能用本次字号改进宣称已解决。

两类Agent的上下文和容量审计日志均包含typography策略ID与规格字号/间距/对齐，模型不能指定任意字号或修改策略。JSON协议仍为0.1.0，调用次数和预算没有增加。

## 真实效果对比

下列都是实际Previewer截图；相同normal数据、相同Minimum视口和画布缩放。旧证据保持原文件，不追认为新策略的PASS。视觉观察是标题更突出、正文更大、4×4上方留白减少；本轮R1不包含客观美观评分，也不宣称已达到最终视觉质量。

| 规格 | 改前 | 改后 |
|---|---|---|
| 2×4 | [旧截图](../images/task-preview-20261116/2x4-minimum.png) | [新截图](../images/typography-preview-20261116/normal-2x4-minimum.png) |
| 4×4 | [旧截图](../images/task-preview-20261116/4x4-minimum.png) | [新截图](../images/typography-preview-20261116/normal-4x4-minimum.png) |

## 代码与构建验证

完整340项pytest通过，Ruff、Mypy（53个源码文件）通过。新增3项回归验证：普通2×2生成分支与此前正式源ZIP逐字一致；34字任务在新正文大小下确需额外换行；超长emptyState按实际渲染文字阻塞且不改业务输入。补充角色测试确认策略真正进入模型上下文。

使用既有[离线响应→真实SDK复现脚本](../logs/multisize-task-20261116/reproduce.py)，以新输出目录runs/typography-task-20261116执行。需求/布局为两次本地MockTransport响应，不访问DeepSeek；之后真实OpenHarmony API20/6.0.0.47构建PASS，exit 0、compiler_executed=true、execution_kind=tool。任务source_build为COMPLETED，HAP未签名，预览/设备TaskCheck未自动改写。预算仍2/2。

证据：[编译报告](../logs/typography-build-20261116/build-report.json)、[日志](../logs/typography-build-20261116/build.log)、[最终任务](../logs/typography-build-20261116/final-task.json)、[完整源ZIP](../logs/typography-build-20261116/delivered-source.zip)、[HAP](../logs/typography-build-20261116/delivered.hap)、[容量策略审计](../logs/typography-build-20261116/text-capacity.json)。普通输入走实际任务链；长文本/空态预览是另建的固定输入候选，不冒充已完成的模型任务。

## 本轮预览范围

采集前冻结R1规则和八个受影响规格案例，逐个完整同步受控工程并重载Previewer；截图只在正确规格/加载完成后保存。结束后已恢复全部原示例文件，基准和历史生产源码/HAP不变。

| 数据 | 2×4 Minimum | 2×4 Default | 4×4 Minimum | 4×4 Default |
|---|---|---|---|---|
| normal | PASS | PASS | PASS | PASS |
| long | PASS | 本轮未采集 | PASS | 本轮未采集 |
| empty | PASS | 本轮未采集 | PASS | 本轮未采集 |

[本轮八例矩阵](../logs/typography-preview-20261116/matrix.json)经M03接受凭据复核，P=8/F=0/B=0/U=0（分母仅为上述预先声明的八例）。长文本必需任务/截止时间和4×4补充说明均完整，空态标题/提示完整，无可见重叠、裁切或圆角冲突。保持默认字体倍率和当前主题，画布缩放仅用于人工看清文字。

这不是新的完整18例通过结果：长文本/空态Default以及其他条件未在本轮计划内，不能沿用旧源码截图。历史18例仍16通过、2失败，新任务旧字号六例仍仅对各自源码有效；新字体的2×2未重采，普通分支以源码逐字回归及原字号保持验证。

[登记引用](../logs/typography-preview-20261116/registered-references.json)绑定八份独立PNG、输入与预览副本manifest；JPEG原件保留。预览副本只设置LocalStorage默认规格，不能证明onAddForm宿主生命周期。接受凭据保留本机runs/typography-evidence-20261116，task_typography / req_preview；报告CLI实际exit 0。人工sidecar未自动合入原TaskView。

下一步补齐新字号下long/empty的Default回归，再评估完整适配矩阵和更丰富的信息结构。仍缺真机/模拟器、系统大字体和其他主题验证；真实三规格DeepSeek质量验证须另有本次预算授权。本轮无付费调用、工具安装或设备写入。
