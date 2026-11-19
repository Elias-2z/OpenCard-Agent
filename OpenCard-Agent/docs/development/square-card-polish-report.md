# 阅读与作业卡的 4×4 视觉打磨

2026-11-19。参考 Apple 对天气、日历和屏幕使用时间小组件的说明。大卡片的首要信息仍要一眼可见，额外空间用来呈现与任务直接相关的细节。阅读卡继续展示页数和本次目标，作业卡继续展示截止时间和作业名。[Apple 小组件设计指南](https://developer.apple.com/design/human-interface-guidelines/widgets) · [Apple 设计示例](https://developer.apple.com/videos/play/wwdc2020/10103/)

调整主工作流选中的 4×4 并排分支。两个面板从 168 vp 降到 128 vp，标签与文字起点对齐，整组内容上下留白。左右外边距从 16 vp 减至 12 vp，栏间距从 12 vp 减至 8 vp。两栏继续使用已有组件和字号。容量检查采用同一份间距参数，长作业名仍按已有规则回退。

使用与历史截图相同的阅读和作业数据生成新版三尺寸工程。普通阅读、普通作业与长作业三份工程均通过 OpenHarmony API 20 实编，交接包完整性核验通过，全量 457 项测试、Ruff 和 Mypy 通过。本轮未调用付费模型。

两张新版卡在 285×293、300×312 和 324×340 vp 下均完整可读。最小档的「课程设计报告」已整行显示。最大档仍留有上下空白，长作业的回退与上一轮已预览的 ArkTS 逐字节一致，本轮对该样例重新编译。真机尚未验证。

- 阅读卡 [修改前](../images/reading-three-auto-20261119/4x4.jpg) · [修改后](../images/card-polish-20261119/reading-after.jpg)
- 作业卡 [修改前](../images/course-reuse-20261119/4x4.jpg) · [修改后](../images/card-polish-20261119/course-after.jpg)
- [构建、交接包与截图核验](../logs/card-polish-20261119/verification.json)
