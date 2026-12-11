# 2×2 阅读卡与会议卡长文字复测

2026-11-19。使用本地固定响应经过正式任务入口，面向 132×132 和 140×140 vp 两个目标运行。对照组保留原单列和已有容量修正，重点版启用主工作流的组件选择。组内数据、配色和尺寸相同。每个工程只注册 2×2，Previewer 也额外显示了 152×152 vp 最大档。

| 卡片 | 必需文字 | 重点版选择 |
| --- | --- | --- |
| 阅读 | 深入理解计算机系统与程序设计实践、80/200页、今晚读20页 | 页数用 22 fp，16 字书名换成两行 |
| 会议 | 跨部门项目阶段验收与下一季度交付计划评审会议、今天15:00、线上会议 | 时间用 16 fp 加粗着色，22 字主题可用三行 |

两个重点版均实际执行 OpenHarmony API 20 `assembleHap` 并生成未签名 HAP。另有 40 字的必需书名在最小目标预计需要六行，超过现有四行上限。工作流返回 `WAITING_INPUT`，没有发布源码。三项共使用六次本地固定响应，付费 API 调用为零。

两组前后对照在三档画板均逐字通过，未见裁切或重叠。阅读卡原字号的书名在最小和默认档占三行，重点版在同样两档占两行。会议卡前后均能读全主题，重点版把时间提到了主题上方。四份预览的工程文件都与对应源码核对一致，两张重点版截图对应已经实编的源码。真机状态为 NOT_RUN。

- 阅读卡 [对照版](../images/long-focus-2x2-20261119/reading-before.jpg) · [重点版](../images/long-focus-2x2-20261119/reading-after.jpg)
- 会议卡 [对照版](../images/long-focus-2x2-20261119/meeting-before.jpg) · [重点版](../images/long-focus-2x2-20261119/meeting-after.jpg)
- [构建、截图哈希与超限记录](../logs/long-focus-2x2-20261119/verification.json)

离线回归可在 `backend` 下执行 `uv run --locked pytest -q tests/orchestration/test_multisize_flow.py -k small_card_long_required_text`。
