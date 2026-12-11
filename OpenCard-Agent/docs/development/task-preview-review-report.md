# 新三规格任务的真实预览验收

日期：2026-11-16。承接[三规格持久任务及真实编译](multisize-task-flow-report.md)，补齐该任务普通数据的人工Previewer证据；本轮未修改生成器或排版。

## 范围与结果

源请求req_15e647a840374f81acd76a6abaf53930，生产源码manifest SHA-256为08a78a35643b7dd6d3124ed92670c3915ce26654c589ba95a395da2c0566f22c。本次使用该任务实际CardSpec、已编译源码及规格专用预览副本，没有复用历史截图。

采集前冻结六项计划及[R1静态可读性规则](static-visual-review-v1.md)，正式登记规则原文，再逐项采集。结果见[矩阵](../logs/task-preview-20261116/matrix.json)：planned=6、rendered=6、PASS=6、FAIL=0、BLOCKED=0、NOT_RUN=0，**本任务普通数据、默认字体与当前主题下R1通过**。

| 规格 | Minimum vp | Default vp | 本次结果 |
|---|---|---|---|
| 2×2 | 132×132 | 140×140 | PASS / PASS |
| 2×4 | 285×132 | 300×140 | PASS / PASS |
| 4×4 | 285×293 | 300×312 | PASS / PASS |

三规格均完整显示“本周学习”“完成数据库实验”“周五 20:00”；4×4还完整显示补充说明“先整理需求，再完成实现与测试”。没有可见文字裁切、重叠或圆角冲突，保留title16/body14/caption12fp及现有主题。

本次六例只覆盖新任务normal数据，不是从历史18例中删除长文本/空态，也不替代历史矩阵：原18例仍为16 PASS、2 FAIL。既有失败为2×2长文本正文截断。不能把两套不同源码/范围的结果合并成“全部适配成功”。本次亦未验证系统大字体、其他主题、真机/模拟器、交互或onAddForm生命周期。

## 源码身份与登记

Previewer不执行onAddForm，因此用已有seed_preview_snapshot从生产源码建立三份受控副本，仅设置LocalStorage默认规格，并生成各自manifest。plan中的sourceSha256对应预览副本；productionSourceManifestSha256另外记录原编译源身份，不能混用。

采集时发现原IDE示例工程的应用标识及form注册名与新任务不同，故完整同步受控源文件，重新加载预览并重采2×2。同步前的两张截图未登记、未计入结果，留在本机runs目录。最终每个规格采集后逐文件核对完整受控工程内容，之后切换下一副本。结束后全部恢复原示例文件；生产请求、基准工程及原HAP均未修改。

[登记索引](../logs/task-preview-20261116/registered-references.json)包含每例PNG、观察、规则引用。JPEG原件及仅格式转换的PNG保存在docs/images/task-preview-20261116；每例使用独立实际截图，画布缩放只用于看清内容，没有修改系统字体。默认画板截图可能包含其他画板片段，只审核目标标签下完整画板。

本次独立登记在runs/task-preview-evidence-20261116，task_preview / req_normal，保留同请求原子接受凭据及源/输入/截图哈希。原source_build任务的TaskCheck.preview仍是历史NOT_RUN，程序尚未自动把人工sidecar验收合并进任务视图；本报告不能冒充该接口已实现。克隆Git中的证据副本不能重建本机接受凭据。

复核命令（backend目录）：

```sh
uv run --locked python -m opencard.orchestration.report_cli \
  --root ../runs/task-preview-evidence-20261116 \
  --task-id task_preview --request-id req_normal \
  --matrix ../docs/logs/task-preview-20261116/matrix.json \
  --observations ../docs/logs/task-preview-20261116/observation-refs.json
```

实际exit 0，汇总PASS=6、FAIL=0、NOT_RUN=0。截图/源码/输入均由同请求正式登记引用复核。本轮没有新HAP编译、付费API或业务代码修改；最近代码验收仍为此前337项pytest、Ruff/Mypy通过，未重复运行完整测试。

## A5排版改进的具体起点

本轮观察明确了“读得全”之后的质量问题：各规格仍使用同一组字号；较大卡片内容整体居中、留白较多，标题/正文/补充说明的视觉层级仍较简单。R1不包含美观评分，不能以本次PASS声称视觉质量已经改善。

下一项可验收任务为有限的分规格文字策略：保留2×2现有下限，为较大规格试验更清楚的标题和正文层级、主次色与对齐。具体数值是待验证候选，不是已通过标准。字号、间距、边距必须由生成器和容量估算器共享同一策略，避免源码变大而估算仍用旧值；保留必需信息、既有预算与有限修复边界。

实施时先生成独立候选，真实编译，再对受影响规格重采Minimum/Default并进行前后比较；容量不足继续澄清，不靠缩字或删必需字段通过。原18例及本次六例证据保持不变，候选不能直接继承旧视觉PASS。暂不扩展复杂组件、网页或自动截图平台。
