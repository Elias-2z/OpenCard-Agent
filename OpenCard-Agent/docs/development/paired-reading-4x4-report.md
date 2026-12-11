# 4×4 阅读卡双组件试验

2026-11-19。书名保留在顶部，下方把「阅读进度」和「本次目标」并列。左侧的标签和值使用强调底色，页数下方是一条细进度条。右侧用浅边框区分「本次目标」及原始文字。两栏共用「标签＋值」渲染，标题、页数和目标仍来自原卡片的数据。

并排布局适合可以简洁回答「读到哪了」与「接下来做什么」的阅读卡。生成前检查两个组件的实际可用宽度。重点页数需要保持单行，目标最多允许两行；超过容量时改用上下分组，再按原规则回退。只有总页数有效且当前页数在范围内才绘制进度条。该选择仍通过独立试验入口启用。

同数据的对照版是此前的紧凑分组，源码清单逐字节一致。[上下分组对照](../images/grouped-reading-compact-20261119/after.jpg)

在 `backend` 下运行下列命令。将 `normal` 换成 `long-goal` 可复现长目标回退，两个样例各使用新输出目录。

```sh
uv run --locked python ../workflows/card-generation/example/replay_grouped_reading.py \
  --paired --sample normal --output ../runs/paired-reading-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

正常和长目标样例的对照与候选均通过 OpenHarmony API 20 实编。三个 DevEco 画板上，正常样例的两个组件和长目标样例的上下分组均完整显示必需信息。并排版在最大画板下方仍有留白。真机尚未验证。451 项测试、Ruff 和 Mypy 通过。[双组件实际预览](../images/paired-reading-4x4-20261119/paired.jpg) · [长目标回退](../images/paired-reading-4x4-20261119/long-goal.jpg) · [构建与截图核验](../logs/paired-reading-4x4-20261119/verification.json)
