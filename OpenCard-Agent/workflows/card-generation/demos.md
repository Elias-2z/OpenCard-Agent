# OpenCard Agent 演示与复现

## 阅读卡、课程作业卡、会议卡与取件提醒卡

阅读卡展示 2×2 的页数重点、2×4 的线性进度条和 4×4 的进度与目标分区。作业卡复用同一个流程，三个规格突出截止时间，4×4 并排显示截止时间与作业。[历史实际预览与前后对照](../../docs/development/square-card-polish-report.md)

会议卡展示「项目评审」「今天15:00」和「线上会议」。4×4 把开始时间和地点并排，并单独放大时刻。

取件提醒卡演示按信息优先级适配。把「取件码 681930」标为唯一重点后，生成流程会在 2×2 突出取件码，在 2×4 将包裹与取件信息分区，在 4×4 并排显示取件码和取件点。较长取件点可触发单列或上下分区。

在 `backend` 下执行。每个示例需一个新输出目录。

```sh
mkdir -p ../runs
for sample in reading course meeting pickup; do
  uv run --locked python -m opencard.workflows.reproduce \
    --example "$sample" --project-root .. --output "../runs/showcase-$sample" \
    --deveco-contents /Applications/DevEco-Studio.app/Contents \
    --sdk-root "$HOME/Library/OpenHarmony/Sdk" || break
done
```

成功后保存各自的 `evidence.zip`。可用 `uv run --locked python -m opencard.orchestration.bundle_cli ../runs/showcase-pickup/evidence.zip` 独立核验取件卡交接包。这些入口都使用固定响应和真实 SDK 编译，无需 API 密钥。新任务的截图应从新输出重新采集。[阅读和作业卡构建记录](../../docs/logs/replay-showcase-20261119/verification.json)

## 旅行卡 · 自然语言生成三尺寸

展示「周末出行」卡片如何从自然语言生成 ArkTS 工程，再通过 OpenHarmony API20 SDK 编译并关联预览。演示时打开三尺寸各自的最小及默认画板，逐一确认「杭州、G1234、周六08:30、东站2号口」。2×4 展示自动收紧间距后的布局。

- [真实运行结果](../../docs/logs/travel-compact-preview/live-replay/results.json)
- [六个实际视口及源码关联记录](../../docs/logs/travel-live-six-preview/attachment.json)
- [带预览交接包的离线核验摘要](../../docs/logs/travel-live-six-preview/bundle-verification.json)

答辩现场可从 `backend` 运行固定响应复现。输出目录需尚未存在。程序用已归档的需求数据和布局候选重新生成源码，执行真实 SDK 编译，并导出新的 `evidence.zip`。

```sh
mkdir -p ../runs
uv run --locked python -m opencard.workflows.reproduce \
  --example travel --project-root .. --output ../runs/my-travel-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

固定响应运行无需模型密钥。 [本机复现和独立交接包核验](../../docs/logs/travel-offline-replay/verification.json)。两次响应在流程报告中标为 `test`，实际编译标为 `tool`。上面的六张预览属于历史真实模型任务。复现输出若需要预览证据，应按该次源码重新采集。

要重新执行真实模型任务，按[工作流入口](README.md)配置独立任务目录和工具链，从[旅行测试计划](../../docs/logs/travel-compact-preview/live-replay/test-plan.json)取 `cases[0].description`，选择 `2x2 2x4 4x4`，使用 `backend/examples/display-targets-three-sizes.json`，预算设为两次。模型结果按该次任务重新验收。

## 学习卡 · 长文案超限后的两条路径

演示顺序为 44 字正文提交 2×2 → 任务等待输入 → 分别展示保留原文的 2×4 与使用 31 字精简样例的 2×2。选择更大规格时重新提交任务。保留 2×2 时使用 `retry-capacity`，它创建新任务、记录原任务引用并复用原视口约束。31 字文案是预先写好的测试输入，演示时由操作者提供。

| 路径 | 真实编译 | 最小画板 | 默认画板 |
| --- | --- | --- | --- |
| 2×4 保留 44 字原文 | PASS | [285×132 vp](../../docs/images/long-text-recovery-demo/original-2x4-minimum.jpg) | [300×140 vp](../../docs/images/long-text-recovery-demo/original-2x4-default.jpg) |
| 2×2 精简为 31 字样例 | PASS | [132×132 vp](../../docs/images/long-text-recovery-demo/concise-2x2-minimum.jpg) | [140×140 vp](../../docs/images/long-text-recovery-demo/concise-2x2-default.jpg) |

四个画板均可完整阅读各自的正文和「周五 20:00」。原任务仍为等待输入。两份关联预览的交接包已重新导出并核验。验收范围为 OpenHarmony API20 Previewer、静态样例和默认字体主题。[运行结果](../../docs/logs/long-text-recovery-demo/result.json)

从仓库的 `backend` 目录运行。输出目录需尚未存在，父目录需已准备好。

```sh
mkdir -p ../runs
uv run --locked python ../workflows/card-generation/example/replay_capacity.py \
  --output ../runs/my-capacity-demo \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

脚本使用六次固定响应，实际编译两个 HAP，并核验两份导出的交接包。打开输出目录的 `result.json` 查看三个请求 ID。两份源码分别位于 `tasks/requests/<请求ID>/flow/source`。在 DevEco 打开生成工程的 `entry/src/main/ets/widget/pages/WidgetCard.ets`，用 Previewer 选择任务对应的尺寸，核对最小与默认画板。新的截图通过 [预览关联入口](../../docs/development/task-preview-link-report.md) 登记，再导出包含新预览的交接包。
