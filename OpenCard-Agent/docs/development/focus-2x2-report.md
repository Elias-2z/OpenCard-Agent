# 会议卡与阅读卡的重点值试验

日期 2026-11-19。用同一套重点值规则重排两张 2×2 卡。每张卡的前后版本共用一份业务数据和冷白蓝色主题，主题也在两个场景之间统一。预览副本与编译输入的源码一致。

候选把重点值放在标题下方，使用 22 fp 加粗蓝字。后面依次呈现主要说明和辅助信息，容器沿用 Column 和 Text。容量检查按相同字号估算。试验脚本的候选顺序是单行 22 fp、单行 16 fp、原布局，两张实测卡均采用首选。默认工作流继续使用原字号策略。

| 场景 | 重点值 | 前后对照 | 候选 HAP 编译 |
|---|---|---|---|
| 会议卡 | 今天15:00 | [调整前](../images/focus-2x2-ab/meeting-before.jpg) · [调整后](../images/focus-2x2-ab/meeting-after.jpg) | [PASS](../logs/focus-2x2-ab/meeting/after/build-report.json) |
| 阅读卡 | 80/200页 | [调整前](../images/focus-2x2-ab/reading-before.jpg) · [调整后](../images/focus-2x2-ab/reading-after.jpg) | [PASS](../logs/focus-2x2-ab/reading/after/build-report.json) |

人工检查每张截图的 132×132 和 140×140 vp 两个画板。前后共八个画板的必需信息完整可读，无明显裁切或重叠。调整后的时间和进度均以单行呈现，视觉层级与说明区的差异更明显。检查限默认字体、2×2 和本次样例，设备运行未验证。[预览记录与源码哈希](../logs/focus-2x2-ab/review.json)

在 `backend` 目录运行以下可复现脚本，指定一个尚未存在的输出目录。脚本生成对照源码并编译两份候选 HAP，使用已归档的固定数据。

```sh
mkdir -p ../runs
uv run --locked python ../workflows/card-generation/example/replay_focus.py \
  --output ../runs/focus-ab-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

全量 pytest 通过 423 项，Ruff 和 Mypy 通过。
