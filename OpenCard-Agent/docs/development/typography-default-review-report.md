# 分规格字号：较大规格回归补齐

日期：2026-11-16。承接[分规格排版改进](responsive-typography-report.md)，补齐long/empty在2×4、4×4的Default四项实际预览；本轮不修改业务代码。

## 当前结果

[扩展矩阵](../logs/typography-default-20261116/matrix.json)在采集前保留原八例、增加四例计划，沿用同一R1规则、static_type_v1策略、输入字节及受控预览源码。新四项截图逐项登记，并重新核验全部十二项观察的M03同请求接受凭据。

| 数据 | 2×4 Minimum | 2×4 Default | 4×4 Minimum | 4×4 Default |
|---|---|---|---|---|
| normal | PASS | PASS | PASS | PASS |
| long | PASS | PASS | PASS | PASS |
| empty | PASS | PASS | PASS | PASS |

整体为本范围R1 PASS：planned=12、rendered=12、passed=12、failed=0、blocked=0、notRun=0。较大规格三类数据的两个视口均有真实证据；原八例不是追认或重标，源码/输入身份未改变，观察仍通过其原始接受记录核验。

本轮新增：

- [long 2×4 Default，300×140vp](../images/typography-default-20261116/long-2x4-default.png)：44字必需任务和截止时间完整。
- [long 4×4 Default，300×312vp](../images/typography-default-20261116/long-4x4-default.png)：任务、截止时间及补充说明完整。
- [empty 2×4 Default](../images/typography-default-20261116/empty-2x4-default.png)与[empty 4×4 Default](../images/typography-default-20261116/empty-4x4-default.png)：标题和明确空态提示完整，没有伪造业务值。

均未发现可见文字裁切、重叠或圆角冲突，采用20/16/12fp与24/18/14fp的既有策略。画布缩放仅为看清文字；当前系统字体倍率及主题未改变。R1只验证静态可读性，不是美观评分、宿主生命周期、设备运行、系统大字体或其他主题认证。

## 复核及边界

[完整引用索引](../logs/typography-default-20261116/registered-references.json)包含十二份观察/截图及规则引用，新JPEG原件与仅格式转换的PNG保留。采集时完整同步受控工程，重新加载并在正确规格渲染完成后保存；切换前逐文件核对，结束后恢复全部原示例文件。生产源码/HAP、基准工程、历史八例和原十八例矩阵没有覆盖。

本机M03库仍为runs/typography-evidence-20261116，task_typography / req_preview。backend目录复核命令：

```sh
uv run --locked python -m opencard.orchestration.report_cli \
  --root ../runs/typography-evidence-20261116 \
  --task-id task_typography --request-id req_preview \
  --matrix ../docs/logs/typography-default-20261116/matrix.json \
  --observations ../docs/logs/typography-default-20261116/observation-refs.json
```

实际exit 0，输出P=12/F=0/B=0/U=0。Git证据副本不能重建本机接受凭据。

这十二项不包含2×2，不替代历史十八例矩阵：历史仍16通过、2失败，2×2长文本容量冲突仍需澄清或用户精简后重提。新字号下2×2未做新的六例采集，普通分支逐字回归证据保留；不能把十二例PASS写成全规格全部适配成功。人工sidecar尚未自动回填TaskView.preview。

本轮无新HAP编译、业务代码或付费模型调用，未重复运行完整测试。最近代码验证仍为前轮340项pytest、Ruff/Mypy及真实SDK编译通过；本轮新增的是四项实际观察和十二项登记复核。

下一步将人工预览证据与任务交付建立明确关联，便于从任务入口查看和复现范围，同时保留2×2容量边界与尚未验证的条件。不能因封装入口而自动宣称适配PASS或清除失败案例。
