# 首轮 R1 真实适配矩阵完成记录

日期：2026-11-16。本轮完成剩余12项人工Previewer验收，沿用采集前冻结的[R1规则](static-visual-review-v1.md)，未修改业务代码或降低通过条件。

## 结果

[完整矩阵](../logs/final-matrix-20261116/matrix.json)：18项计划、18项实际渲染，PASS=16、FAIL=2、BLOCKED=0、NOT_RUN=0。执行覆盖率100%，计划通过率88.89%，整体 **FAIL**。执行完成不等于适配里程碑通过。

| 输入 | 2×2 Minimum / Default | 2×4 Minimum / Default | 4×4 Minimum / Default |
|---|---|---|---|
| normal | PASS / PASS | PASS / PASS | PASS / PASS |
| empty | PASS / PASS | PASS / PASS | PASS / PASS |
| long | FAIL / FAIL | PASS / PASS | PASS / PASS |

本轮12项：normal/empty的2×2双视口，以及normal/empty/long的2×4和4×4 Minimum、long的2×2双视口。其余6项沿用此前同一R1协议下已接受的Default观察；没有将旧NOT_RUN或旧失败截图追认为通过。

真实视口分别为2×2的132×132 / 140×140、2×4的285×132 / 300×140、4×4的285×293 / 300×312 vp。只覆盖默认字体、当前主题和OpenHarmony API20 SDK6.0.0.47 Previewer；不代表美观、系统大字体、交互、桌面宿主、商用HarmonyOS或所有设备兼容。

## 两项失败及后续决策

[最小2×2](../images/final-matrix-20261116/long-2x2-minimum.png)和[默认2×2](../images/final-matrix-20261116/long-2x2-default.png)均只显示任务正文的前两行，末尾为“需求分析、”，44字任务的其余内容缺失。标题与截止时间可见，不能抵消必需正文不完整的失败。

2×4和4×4修复后的布局，在Minimum及Default均能显示本轮所选必需字段；4×4还完整显示补充说明。当前试点不能据此宣称任意长度都可适配。

现有显式displayTargets任务容量门禁会将超容量2×2输入转为WAITING_INPUT / TEXT_LAYOUT_NEEDS_CLARIFICATION，不生成该候选的源码/HAP；它是拒绝不合格交付的保护，不是修好了失败卡片。没有displayTargets的旧入口仍保留原行为。此轮直接使用固定输入快照做负例验收，未绕过任务门禁来宣称成功。

下一步围绕容量冲突建立可执行的选择：用户精简内容后提交新任务，或在后续三规格模型接入具备完整校验时选择更大规格。不得静默删去必需内容或缩小字体。A3的18例证据采集已完成，但适配通过里程碑仍未完成；下一阶段必须保留这两项已知失败和容量拒绝边界，不能直接放宽尺寸白名单。

## 证据与复核

- [登记索引](../logs/final-matrix-20261116/registered-references.json)包含18份观察引用；每项关联源码manifest、输入及截图哈希和同请求原子接受凭据。
- 继续使用runs/regression-evidence-20261116中的task_regression / req_r1，未覆盖旧观察或历史矩阵。原P=6/F=0/U=12的[上一轮矩阵](../logs/capacity-20261116/matrix.json)保持原样。
- 本轮截图的JPEG原件与仅格式转换的PNG保留在docs/images/final-matrix-20261116。不同视口单独采集；可包含其他画板，只审核指定的完整画板。Previewer缩放仅用于人工看清文字，没有改变系统字体倍率。
- 实际切换的是已登记的规格专用WidgetCard.ets副本；其余工程文件逐字比较，九个快照共180次文件比较均一致。采集结束已恢复原示例源码；baseline-card未修改。
- IDE首次预览超时，停止并重新打开后恢复；最终18项均已渲染，不把这个可恢复故障记为尚未执行。

在backend目录执行：

```sh
uv run --locked python -m opencard.orchestration.report_cli \
  --root ../runs/regression-evidence-20261116 \
  --task-id task_regression --request-id req_r1 \
  --matrix ../docs/logs/final-matrix-20261116/matrix.json \
  --observations ../docs/logs/final-matrix-20261116/observation-refs.json
```

实际返回exit 1，输出status=FAIL、planned=18、rendered=18、passed=16、failed=2、blocked=0、notRun=0；这是保留两个真实负例的预期结果。M03产物库在本机runs目录，不随Git提交；仅克隆文档不能重建接受凭据或重新获得真实预览结果。

本轮没有新增HAP构建、付费模型调用、SDK安装或设备操作。代码未变，未重复运行完整测试；最近一次代码验收仍为上一轮297项pytest、Ruff/Mypy通过，不能视为本轮新增测试结果。
