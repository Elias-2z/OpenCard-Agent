# 修正后 Default 视口与数据回归

日期：2026-11-16。A3真实复验，本轮只增加采集证据与验收记录，没有修改业务代码或视觉风格。

## 预先确定的检查范围

本轮采集前写入[静态可读性 R1](static-visual-review-v1.md)。只检查默认主题/字体、指定输入与视口的源码身份、必需文字完整、无重叠裁切、既有字号下限及空态语义；美观评分、字体缩放和生产宿主生命周期不在本轮结论中。不能追认旧截图PASS。

R1文档SHA-256及全文已作为程序记录登记；每条新观察注明该文档hash，登记索引包含reviewCriteriaRef。视觉结论由明确的人工检查给出，现有报告器只验证引用和汇总，不自动识别截图语义。

## 四个新案例

| 数据/规格 | Default视口 | 本轮R1结论 |
|---|---|---|
| 修正后long / 2×4 | 300×140 vp | PASS，完整正文末尾和截止时间可见 |
| 修正后long / 4×4 | 300×312 vp | PASS，正文、截止时间及备注完整 |
| normal / 4×4 | 300×312 vp | PASS，原任务/截止时间/备注无回归 |
| empty / 4×4 | 300×312 vp | PASS，标题和明确空态，不伪造任务/时间 |

实际截图在[证据目录](../images/regression-20261116)。4×4采集前滚动使Default画板完整可见；长文本使用上一轮修正副本，正常/空态使用矩阵已有副本。所有捕获均是实际Previewer，原始JPEG保留，sips只转PNG供登记。结束后恢复原示例UI，未改基准工程。

## 新矩阵与历史结果

[新矩阵](../logs/regression-20261116/matrix.json)保留18槽位；long六项更新为修正版本各规格的正确source hash，normal/empty源码保持原身份。本轮只导入四条新R1观察：rendered=4，P=4/F=0/B=0/U=14，整体NOT_RUN，计划通过率4/18。F=0只表示新矩阵中尚无已登记FAIL，不能解释为所有缺陷已解决。

long的2×2仍有TEXT_LAYOUT_NEEDS_CLARIFICATION诊断；其他14项不得因为相近视口/旧截图成功而自动变绿。旧版本矩阵P=0/F=5/B=0/U=13原样保留，两份统计的源码和检查范围不同，不能用总通过率直接宣传提升幅度。

[登记索引](../logs/regression-20261116/registered-references.json)、[观察引用](../logs/regression-20261116/observation-refs.json)及每条observation/source-manifest可复核。M03本机库在runs/regression-evidence-20261116。报告CLI实际读取接受凭据、源码/输入/截图引用后得到同样结果；NOT_RUN按设计退出2。

```sh
# 在backend执行，本机需已有登记库
uv run --locked python -m opencard.orchestration.report_cli \
  --root ../runs/regression-evidence-20261116 \
  --task-id task_regression --request-id req_r1 \
  --matrix ../docs/logs/regression-20261116/matrix.json \
  --observations ../docs/logs/regression-20261116/observation-refs.json
```

本轮未改Python/ArkTS逻辑，未重复运行全量pytest或HAP构建；上一轮294项测试、Ruff/Mypy结果保留。新验证是四次人工预览、证据登记和真实报告复算，不是新增单元测试PASS。没有模型调用、安装或设备操作。

下一步继续Minimum及其余数据/规格的R1采集，并处理2×2超长内容的容量反馈。A3整体未完成，三规格模型入口和Skill封装仍在后续阶段。
