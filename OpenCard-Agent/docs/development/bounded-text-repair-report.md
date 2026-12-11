# 长文本布局的有界修正

日期：2026-11-16，A3已观察缺陷的最小局部修正。不是通用修复Agent，也未进行视觉风格改版。

## 规则与保护

generation.text_repair.propose_text_repair根据已声明视口、现有角色字号、字符宽度粗估和纵向预算提出一个LayoutSpec候选。只支持当前平铺Column/Text；增加必需正文行数至Schema允许的最多4行，必要时把间距调整为sm、边距为md(12vp)，不改变字号或业务字段。

字符宽度和1.2行高只是规划估计，不代表精确字形测量；字体缩放/主题和其他宿主需要独立验证。候选不是适配PASS。流程至多尝试原空间规则与紧凑规则，不自动循环或扩大模型预算。

长文本样例的2×4/4×4由两行变为三行；2×4同时收紧间距/边距。2×2估计需要超过当前4行上限，原变体保持不变，返回TEXT_LAYOUT_NEEDS_CLARIFICATION，提示需要更大规格或经授权的精简措辞。不静默省略requiredIn，不修改CardSpec/原LayoutSpec，不松开Schema上限。新候选revision增加1；再次处理同一候选不再重复递增。

orchestration.text_repair_cli读取严格输入、检查原CardSpec引用hash并输出候选，不接受产物、不修改原工程、不触发模型/构建。输出目录独占创建，PARTIAL表示仍有未解决问题，退出2；不把输出文件存在当作成功验收。

```sh
# 在backend执行；输出目录须不存在
uv run --locked python -m opencard.orchestration.text_repair_cli \
  --card tests/fixtures/adaptation_scenarios/long-card.json \
  --layout tests/fixtures/adaptation_scenarios/long-layout.json \
  --targets ../docs/logs/preview-20261116/target-plan.json \
  --output ../runs/text-repair-proposal-new
```

候选仍需原生成/编译入口和实际预览。当前规则未自动接入任务COMPLETED门禁，不把诊断直接变成用户澄清状态。

## 真实验证与对照

本轮候选实际OpenHarmony API20/SDK6.0.0.47编译PASS，Hvigor退出0，新unsigned HAP核验通过。[构建报告](../logs/text-repair-20261116/build-report.json)、[日志](../logs/text-repair-20261116/build.log)、[候选布局](../logs/text-repair-20261116/proposed-layout.json)与[诊断](../logs/text-repair-20261116/proposal.json)已保存。

使用与原矩阵相同的业务输入和目标，创建显式规格测试副本，执行实际Previewer重载：

| 目标 | 修正前 | 修正后实际观察 |
|---|---|---|
| 2×4 Minimum 285×132 | 正文末尾提交说明被截断 | 完整正文末尾与截止时间可见 |
| 4×4 Minimum 285×293 | 正文末尾提交说明被截断 | 正文、截止时间及备注可见 |

[2×4修正后](../images/text-repair-20261116/2x4-after.png)、[4×4修正后](../images/text-repair-20261116/4x4-after.png)，原图在同目录.jpg；PNG仅格式转换。原失败截图仍在docs/images/matrix-20261116，未覆盖。[前后案例身份与登记引用](../logs/text-repair-20261116/comparison.json)保留相同输入hash和各自正确的源码hash。新截图通过原M03登记流程获得接受凭据。

两份新观察render PASS、完整visual NOT_RUN：本轮只对已知截断问题做局部核对，未执行所有视觉标准/视口/数据回归，不能把原矩阵5个FAIL直接改成PASS。原18项矩阵仍为P=0/F=5/B=0/U=13；修正后的新源码需要逐项重验。生产桌面宿主生命周期仍NOT_RUN。临时加载的样例UI已恢复，基准未改动。

## 离线检查与剩余工作

294项pytest、Ruff、Mypy通过（52个源码文件）。测试包括保留原输入/必需信息与引用、候选Schema一致、较大规格行数、2×2未解决诊断、重复处理有界及CLI不覆盖已有目录。没有调用付费模型或连接设备。

下一步按新源码身份补齐Default与其他数据回归，完善小规格内容容量反馈；再接入适配状态与任务流程。视觉美化仍在后续适配质量阶段处理，A3并未整体完成。
