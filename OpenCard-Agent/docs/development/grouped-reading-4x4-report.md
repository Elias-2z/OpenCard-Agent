# 4×4 阅读卡分组试验

2026-11-19。对照组与分组版使用同一份暖色主题和静态数据。「人月神话」、「80/200页」和「今晚读20页」都是必需信息。

| 区域 | 内容与设计 |
| --- | --- |
| 顶部 | 保留「阅读计划」标题，突出书名 |
| 中部 | 用浅色圆角容器集中展示 40 fp 页数与原生线性进度条 |
| 底部 | 用「本次目标」标明原有阅读计划 |

进度条使用同一个页数字段，80/200 对应 40%。只有总页数大于零且当前页数在有效范围内时才绘制条形。预检按三个区域的总高度计算空间，并计入进度条、组间留白以及容器内边距。该版通过独立复现入口启用，主工作流仍按此前规则生成 4×4。

两个版本均使用 OpenHarmony API 20 实际构建未签名 HAP。复现时在 `backend` 下运行：

```sh
mkdir -p ../runs
uv run --locked python ../workflows/card-generation/example/replay_grouped_reading.py \
  --output ../runs/grouped-reading-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

脚本保留两个布局、源码和构建报告。模型调用次数为零。443 项测试通过，并通过 Ruff 和 Mypy 检查。

285×293、300×312 和 324×340 vp 三档 DevEco 画板均完整显示三个必需值。对照版的信息集中在左上角，分组版在中部突出进度，并把阅读目标独立放在下方。两组使用已编译的同源文件采集。视觉验收范围为暖色主题和当前默认字体，真机尚未验证。[旧版预览](../images/grouped-reading-4x4-20261119/before.jpg) · [分组版预览](../images/grouped-reading-4x4-20261119/after.jpg) · [构建与截图校验](../logs/grouped-reading-4x4-20261119/verification.json)

## 分组间距微调

按设计反馈改为从顶部依次排布，使用原本的 12 vp 组间距，让「本次目标」紧跟进度区。剩余空间留在卡片下方。重跑同一个标准样例产生的 ArkTS 只有纵向对齐属性变化。

调整后通过 OpenHarmony API 20 实编，三档 DevEco 画板的书名、页数和目标均完整可读，448 项测试通过。[微调后的实际预览](../images/grouped-reading-compact-20261119/after.jpg)
