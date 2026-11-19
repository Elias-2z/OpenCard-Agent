# 4×4 阅读卡的长文字和无效页数

2026-11-19。沿用同一个暖色阅读卡，分别改变书名、阅读目标或页数。声明的容量目标为 285×293 和 300×312 vp；实际 Previewer 还检查 324×340 vp。

| 输入 | 试验版选择 |
| --- | --- |
| 16 字书名「深入理解计算机系统与程序设计实践」 | 书名换行，保留三组和进度条 |
| 长目标「今晚读完第三章并整理读书笔记，再复习上周划线的段落」 | 目标换行，保留三组和进度条 |
| 无效比例 `80/0页` | 保留原文本和原有分组，省略进度条 |
| 上述长书名与长目标同时出现 | 分组超出估算容量，回退到单列并保留三个必需字段 |

选择顺序为有进度条的分组、无条的分组、单列。无有效比例时直接尝试纯文字分组。测试还包含一个合成 280 vp 高度，验证只删除进度条就足够时保留分组。条件仍受最小视口约束，同一工程不会因为换了 Previewer 画板而自动更换布局。

在 `backend` 下执行以下命令可复现。把 `long-book` 换成 `long-goal`、`invalid-pages` 或 `long-both`，为每项选择一个新输出目录。

```sh
uv run --locked python ../workflows/card-generation/example/replay_grouped_reading.py \
  --sample long-book --output ../runs/grouped-reading-long-book \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

复现入口生成对照版和规则选中的候选，记录布局选择并编译两份 HAP。模型调用为零。该规则目前通过独立复现入口启用。

四组对照和候选均通过 OpenHarmony API 20 实编。四份候选在三档 DevEco 画板上均逐字显示必需信息，未见裁切或重叠。无效比例仍显示输入原文，单列回退保留较多空白。观察仅覆盖当前暖色主题和默认字体，真机尚未验证。448 项测试、Ruff、Mypy 通过。

- [长书名](../images/grouped-reading-edge-20261119/long-book.jpg)
- [长目标](../images/grouped-reading-edge-20261119/long-goal.jpg)
- [无效页数](../images/grouped-reading-edge-20261119/invalid-pages.jpg)
- [长书名与长目标同时出现](../images/grouped-reading-edge-20261119/long-both.jpg)
- [构建状态与截图核验](../logs/grouped-reading-edge-20261119/verification.json)
