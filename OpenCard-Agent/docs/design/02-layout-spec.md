# 布局与视觉规范：LayoutSpec

2026-11-12：适配由扩展功能提升为主验收目标。仍按每规格一个variant表达设计；相同规格的多个可用视口是测试条件，不制造重复size变体。目标profile/案例模型由[代码调整计划A0/A1](../development/08-adaptation-code-change-plan.md)确定，当前Schema未变。

优先保留核心信息，再按空间重排、调整可选内容数量、换行与间距；不把等比拉伸或无限缩字当作适配。字号下限和允许省略项要在评测前冻结。布局声明正确仍需[实际视觉验证](07-adaptation-evaluation.md)。

## 1. 设计目标

卡片应在短暂注视时表达核心信息。布局Agent输出语义组件树；当前确定性生成器将支持的Column/Text映射为ArkUI，代码Agent仍是后续可选扩展。首版不设计任意 CSS/像素坐标语言，不允许嵌入脚本、HTML 或自由 ArkTS 片段。

布局输入：accepted CardSpec、能力快照、设计 token、少量真实验证的布局例子。输出：LayoutSpec，包含 cardSpecRef、各尺寸变体和简短 rationale。rationale 只说明设计决定，不要求或存储模型隐式推理过程。

## 2. 组件契约

| 组件 | 必需数据/属性 | 映射方向（需逐个验证） |
|---|---|---|
| column | gap、children | Column |
| row | gap、children | Row |
| grid | columns、gap、children | 首版可用 Row/Column 组合，避免额外复杂组件 |
| text | literal 或 field+format，maxLines、overflow | Text |
| metric | 数字 field、label、unit | 数字与单位 Text 组合 |
| progress | valueField、maxField、showLabel | 原生进度或基础布局适配器，以验证结果为准 |
| image | assetField、fit、aspectRatio、alt | 本地资源 Image |
| list | record_list 字段、maxItems、item 子字段映射、emptyText | 有限条目重复布局，不默认使用滚动容器 |

节点 ID 在整张 LayoutSpec 的全部变体中唯一。稳定 ID 用于用户修改定位，不能通过数组下标作为长期身份。嵌套最多 6 层，每个尺寸最多 64 节点，列表最多 8 条（各尺寸可进一步收紧）。只允许容器 children 嵌套；list 的 item 只映射子字段，不嵌套另一个布局语言。

绑定规则：text.format 必须匹配字段类型，integer/decimal1/percent0 对应数字，date/time/datetime 对应 datetime，plain 对应普通标量。unit 与 CardSpec 字段单位一致，变更需上游批准。容器节点不能声明 informationId/actionId，避免假覆盖；叶节点 informationId 与类型、实际 field 绑定一致。

## 3. 设计 token v0.1

以下为建议起点，需要在实现和实际预览中调整；数值是 vp/fp 设计单位，不是截图像素。

| token | 建议值 |
|---|---|
| spacing.sm / md / lg | 4 / 8 / 12 vp |
| padding.sm / md / lg | 8 / 12 / 16 vp |
| title | 16 fp，偏粗 |
| hero | 32 fp，偏粗 |
| body | 14 fp，常规 |
| caption | 12 fp，常规 |
| primary_text / secondary_text / accent | 由主题表解析，不由组件各自任意指定 |

主题初始值：warm_light（#FFF8F0 / #2D241E / #6D5E52 / #AD4E25）、cool_light（#F3F7FF / #18253B / #52627A / #2563EB）、neutral_light（#FFFFFF / #172033 / #586174 / #335CDB）、neutral_dark（#18202C / #F5F7FA / #B2BDCC / #8DB4FF）；顺序为背景/主文字/次文字/强调色。此表是设计建议，不声称已完成对比度或暗色适配验证。

CardSpec.style.theme 必须等于 LayoutSpec.theme；accent 覆盖默认强调色，但须做可读性检查。不要通过修改用户颜色来偷偷通过检查，应选择适当背景/文字或提出修正。comfortable 使用默认间距，compact 容器间距降一级但文字不自动缩小。显式节点 gap 优先于密度默认值。

role 默认：text=body，metric=hero；title 应位于首层主要阅读路径；caption 只承载辅助信息。容器 style 只允许 align；叶节点 style 可用 role/color/align，类型不适用属性由语义校验拒绝。

卡片圆角优先交给宿主裁切；不假设能实现 macOS 材质、实时背景模糊或跨平台相同外观。图片必须有 alt 和缺图占位，图标只使用登记资源。不能单凭红绿区分状态。

## 4. 多尺寸策略

每个 CardSpec.sizes 元素恰好对应一个 variant。`2x2` 等是协议内部标记，生成 form_config 时映射为 `2*2` 等平台标记，不能当成固定像素宽高。

| 尺寸 | 建议的信息密度 | 必须检查 |
|---|---|---|
| 2×2 | 一个主要数值/事件 + 一到两个辅助信息 | 标题与核心值完整；最多两三条短列表，实际取决于内容 |
| 2×4 | 主信息与辅助区并排，或有限横向信息 | 不把小卡片直接拉宽；长标题与尾部截断 |
| 4×4 | 主摘要 + 列表/分组明细 | 不为填满空间而虚构数据；分区和留白 |

每个 variant 明确 padding、root、omittedInformation、emptyState。omittedInformation 只能引用非本尺寸必需的信息，reason 说明空间或优先级原因。相同字段在多个位置出现应有明确用途，不能用重复节点凑覆盖。

较大尺寸可展示同一列表更多条目，无须增加新的数据字段。新增信息必须来自 CardSpec。缩小字号不能作为溢出的唯一补救；优先降低次要信息数量、改分组、合理换行。

## 5. 边界内容与视觉验收

每个组件适配器至少准备：正常数据、长中文/英文、空列表、nullable 值、超长数值、目标为零、缺图、超额进度。不要把 schema 合法当作视觉正确。

建议标题最多两行，短状态一行省略，正文按 maxLines 限制；ellipsis 必须映射到平台溢出策略。wrap 表示允许换行，到 maxLines 仍容不下时需诊断或重新布局，不能悄悄裁掉必需信息。

语义检查负责字段/覆盖/条数/约束；实际截图审查负责遮挡、裁切、对比、层级、空白。视觉模型评价可以辅助发现问题，不能单独证明交互、数据真实性或平台可运行。截图不含可机器读取布局边界时，溢出判定应注明 human/model review，而不是宣称精确几何检测。

当前只实测了 2×2 的 132×132、140×140、152×152 vp Previewer 预设。其他尺寸的检查视口必须从目标 SDK/预览器实际配置读取，不能照搬这些值或从网格名称猜测。
