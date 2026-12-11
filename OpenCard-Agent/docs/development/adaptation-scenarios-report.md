# 正常、长文本与合法空态测试矩阵

日期：2026-11-16。沿A3推进，未开展视觉美化或扩大模型能力。

## 已实现

新增orchestration.adaptation_suite.prepare_suite与suite_cli：读取严格内部输入配置，生成各数据状态的生产工程，再建立各规格的显式预览副本。每个案例绑定自身预览manifest hash和原始CardSpec输入hash；Minimum/Default复用同规格源码，但采集证据仍须逐案例核对。输出目录必须全新、与输入隔离，matrix.json最后写入，部分准备失败不得当成功计划。

本轮使用三规格×两个已观察到的真实视口×normal/long/empty三种输入，形成18案例。fixture位于backend/tests/fixtures/adaptation_scenarios；长文本明确包含较长任务/备注，空数据保持所有已声明字符串字段存在且值为空，不用缺必填字段或错误类型冒充空态。

生成器对“全部快照字段均为空白字符串”渲染已有variant.emptyState及标题。不会捏造任务、截止时间或备注；部分字段为空的情况尚未作为本轮空态处理，不宣称覆盖全部缺失数据情形。字段、requiredIn与布局定义保持，测试输入使用独立CardSpec/源码，不修改生产需求来通过检查。

## 复现准备命令

在backend执行：

```sh
uv run --locked python -m opencard.orchestration.suite_cli \
  --inputs tests/fixtures/adaptation_scenarios/inputs.json \
  --targets ../docs/logs/preview-20261116/target-plan.json \
  --template ../examples/baseline-card \
  --template-manifest ../schemas/examples/v0.1/source-manifest.json \
  --output ../runs/adaptation-suite-reproduce-001
```

准备命令只生成受控源码和计划，不运行模型、构建器或预览器；初始18案例全部NOT_RUN。原始执行产物在runs/adaptation-suite-20261116，每个dataCase/size目录内有source与manifest，dataCase目录保留实际card.json/layout.json和生产manifest。

## 实际验证

- normal/long/empty三份生产工程分别运行真实Hvigor构建，全部PASS、退出0，新unsigned HAP核验通过，均使用独立OpenHarmony API20 SDK。
- long的2×2 Minimum(132×132)实际预览：FAIL。任务正文被maxLines=2截断，关键语义未完整显示；没有放宽要求或缩小字号来消除失败。
- empty的2×2 Minimum实际渲染显示标题和“暂无学习任务”；render PASS、完整visual NOT_RUN。
- 18案例汇总：FAIL；P=0/F=1/B=0/U=17。已启动渲染的空态因完整视觉结论未完成仍属于U；不能将构建三份PASS当18案例PASS。
- 离线检查：287项pytest通过，Ruff通过，Mypy通过（48个源码文件）。

真实截图：[长文本](../images/scenarios-20261116/long-2x2.png)、[空态](../images/scenarios-20261116/empty-2x2.png)。保留CUA原始JPEG，PNG仅由sips格式转换；图像未重绘/裁切。两份观察已通过M03登记及原子凭据，见[引用索引](../logs/scenarios-20261116/registered-references.json)。

[当前矩阵与汇总](../logs/scenarios-20261116/matrix.json)、相同目录下每种输入的build-report/build.log/production-manifest及两份采集manifest/observation构成证据。原工程曾临时加载测试副本UI，采集后已恢复原始UI；基准未改动。没有调用付费模型或连接设备。

## 尚待完成

继续采集剩余目标，并定位长文本信息取舍/截断规则；适配改进需要保留既定信息要求和前后对照。视觉美化按后续阶段处理。任务/模型入口仍限2×2，预览副本不代表生产宿主生命周期通过，A3整体未完成。
