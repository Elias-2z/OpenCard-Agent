# 阅读卡 2×4 进度条试验

同一张双区阅读卡继续显示《人月神话》、80/200页和「今晚读20页」。右列在页数下方加一条 6 vp 高的原生 ArkUI 线性进度条，进度为 40%。背景、配色、字号和原有文字与对照版本一致。对照组的源码清单与[上一轮双区候选](../logs/two-zone-2x4-ab/reading/after/source-manifest.json)逐字节一致。

进度条与页数共用同一字段。试验只接受明确给出的「当前页数／总页数」，总页数须大于零，当前页数须位于 0 至总页数之间。容量预检为进度条预留 6 vp 高度和一段列内间距。格式无法解析或空间不足时，独立试验入口保留纯文字版。2×2 继续用数字表达进度，默认生成工作流仍使用现有组件配置。

OpenHarmony API 20（SDK 6.0.0.47、Hvigor 6.23.7）实编 **PASS**，`assembleHap` 退出码为 0，生成未签名 HAP。[构建报告](../logs/progress-2x4-ab/build-report.json) · [候选源码清单](../logs/progress-2x4-ab/source-manifest.json)

DevEco Previewer 视觉验收 **PASS**。285×132、300×140 与 324×152 vp 三档均完整显示书名、页数、进度条和阅读目标，未见裁切或重叠。截图采集前后核对了预览工作区与候选源码清单。真机状态为 NOT_RUN。[原双区预览](../images/two-zone-2x4-ab/reading-after.jpg) · [新增进度条预览](../images/progress-2x4-ab/reading-after.jpg) · [视觉检查记录](../logs/progress-2x4-ab/preview-review.json)

在 `backend` 下运行，指定一个未存在的输出目录。

```sh
mkdir -p ../runs
uv run --locked python ../workflows/card-generation/example/replay_reading_progress.py \
  --output ../runs/reading-progress-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

脚本复用已归档的静态数据，生成两份源码并实际编译候选。模型 API 调用次数为 0。全量 pytest 427 项通过，Ruff 和 Mypy 通过。
