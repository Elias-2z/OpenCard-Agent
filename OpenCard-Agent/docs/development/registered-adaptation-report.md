# 已登记适配报告与长文本跨规格验证

日期：2026-11-16，A3增量。未进行视觉美化、自动修复或模型调用。

## 新增代码

orchestration.adaptation_report.report_registered_cases从同请求M03产物和原子接受凭据读取观察，拒绝未接受记录、其他请求记录和未接受截图，然后执行原有案例/源码/数据/图片hash校验及矩阵汇总。观察记录使用raw_log内部格式，未改0.1.0外部Schema。

新增orchestration.report_cli，参数为root、task-id、request-id、matrix、observations；observations文件是观察ArtifactRef数组。严格JSON解析，拒绝未知引用/重复案例/过期观察；只打印计算结果，不修改原计划，也不触发模型、编译或渲染。PASS退出0，FAIL退出1，NOT_RUN/BLOCKED或输入错误退出2。FAIL退出1是矩阵结论，不表示报告工具崩溃。

AdaptationSummary新增内部rendered计数，含义为有可验证证据的真实/人工render PASS案例数。visual仍NOT_RUN时可计rendered，但不计passed或视觉执行覆盖。旧内部报告缺此字段仍可读取，默认0；重算时按实际观察恢复数值。

## 实际新增采集

加载上一轮矩阵的long/2x4及long/4x4显式规格副本，逐次磁盘重载、预览重载并选择对应画板。两规格的Minimum/Default共四份新截图均缺少任务正文末尾的提交说明，保持visual FAIL，未降低必需信息要求。

- [2×4 Minimum](../images/matrix-20261116/long-2x4-minimum.png)、[2×4 Default](../images/matrix-20261116/long-2x4-default.png)
- [4×4 Minimum](../images/matrix-20261116/long-4x4-minimum.png)、[4×4 Default](../images/matrix-20261116/long-4x4-default.png)

4×4采集时滚动使Default完整进入视区；2×4两画板本就同时可见，分别人工核对并采集完整IDE帧。均为实际渲染，不裁切/重绘。保留JPEG原件，sips仅转换为登记所需PNG。另观察到4×4 Maximum为324×340 vp，该规格外视口没有加入已冻结18项分母。

截图经原登记入口写入同一task_scenarios/req_20261116产物库；新报告工具对原两份及新增四份记录的接受凭据重新核验。采集后恢复了原样例UI，基准未变。

## 当前结果

[矩阵与汇总](../logs/matrix-20261116/matrix.json)：N=18，rendered=6，P=0/F=5/B=0/U=13，整体FAIL。空态此前render PASS、visual NOT_RUN，故rendered比F多1；不把它提前计为适配通过。其余12案例没有观察，另1例空态尚缺完整视觉验收。

5项失败分别为long的2×2 Minimum、2×4 Minimum/Default、4×4 Minimum/Default。均指向固定maxLines=2导致核心正文丢失，不是SDK缺失或编译失败。此前构建PASS仍保留；本轮没有重新构建HAP。

[观察引用数组](../logs/matrix-20261116/observation-refs.json)、[登记索引](../logs/matrix-20261116/registered-references.json)、同目录观察JSON与源码manifest可复核。M03本机数据库在runs/scenario-evidence-20261116；跨电脑若没有该库，应明确缺少登记库，不能假装已校验接受凭据。

在backend复算（本机已有登记库）：

```sh
uv run --locked python -m opencard.orchestration.report_cli \
  --root ../runs/scenario-evidence-20261116 \
  --task-id task_scenarios --request-id req_20261116 \
  --matrix ../docs/logs/matrix-20261116/matrix.json \
  --observations ../docs/logs/matrix-20261116/observation-refs.json
```

实际输出整体FAIL，退出1，与已观察缺陷一致。离线291项pytest、Ruff、Mypy通过（50个源码文件）；新增测试覆盖接受凭据、跨请求拒绝、未接受记录拒绝、rendered与visual分开计数、CLI无证据不通过。

## 下一步

针对已有失败做最小的长文本布局规则修正，并在同一矩阵保存前后对照；保持核心信息和字号约束，不先搭通用修复Agent。继续补正常/空态及剩余视口的实际检查。A3未完成，生产宿主生命周期及三规格模型入口仍未开放。
