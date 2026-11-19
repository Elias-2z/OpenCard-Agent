# 会议卡与阅读卡的 2×4 双区试验

2026-11-19。两张卡复用两列等宽布局。左区显示卡名与会议主题或书名，右区用「标签＋值」展示重点和明细。重点值使用 24 fp，两列间距为 12 vp。对照组使用同样的业务数据和冷白蓝色主题。

| 卡片 | 左区 | 右区 | 前后预览 |
| --- | --- | --- | --- |
| 会议 | 今日会议、项目评审 | 开始时间、地点 | [原布局](../images/two-zone-2x4-ab/meeting-before.jpg) · [双区](../images/two-zone-2x4-ab/meeting-after.jpg) |
| 阅读 | 阅读计划、人月神话 | 阅读进度、本次目标 | [原布局](../images/two-zone-2x4-ab/reading-before.jpg) · [双区](../images/two-zone-2x4-ab/reading-after.jpg) |

两张候选通过 OpenHarmony API20 HAP 编译。人工核对每个前后版本的 285×132 和 300×140 vp 画板，全部保留必需文字，重点值完整单行显示，未发现裁切或重叠。截图对应同一组编译源码及资源。验收范围为 DevEco 默认字体和当前主题的 2×4 UI。[验收记录](../logs/two-zone-2x4-ab/review.json)

容量预检按扣除内边距和列间距后的单列宽度换行，再用较高一列判断整体高度。长正文超过该布局可容纳范围时会留下诊断。双区及对应字号通过独立试验入口启用。普通模型工作流继续使用原有组件配置。

在 `backend` 下运行，指定一个未存在的输出目录：

```sh
mkdir -p ../runs
uv run --locked python ../workflows/card-generation/example/replay_two_zone.py \
  --output ../runs/two-zone-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

脚本用固定业务输入生成四份对照源码并真实编译两个候选，无需模型密钥。全量 pytest 424 项通过，Ruff 和 Mypy 通过。
