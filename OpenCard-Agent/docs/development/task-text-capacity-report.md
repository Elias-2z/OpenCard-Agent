# 任务链中的文字容量反馈

日期：2026-11-16。A3容量问题接线及两项真实回归；不是通用澄清恢复框架。

## 行为变化

任务明确提供displayTargets时，在布局候选返回后、生成源码前运行已有有界文字估算。超出行数/空间预算时进入WAITING_INPUT，errorCode=TEXT_LAYOUT_NEEDS_CLARIFICATION；保存阻塞问题，提示用保留关键信息的简短文字提交新任务。当前没有自动恢复/替换原需求，也不静默截断或缩字。

若布局结构不在当前平铺Column/Text估算规则内，返回TEXT_LAYOUT_REVIEW_REQUIRED请求人工核验，而不是假定通过或错误声称数据一定过长。估计可行时采用程序提出的LayoutSpec候选，保留CardSpec引用与需求，继续既有生成/真实构建门禁；估算结果不能生成视觉PASS。

保存layout-agent-candidate.json、text-capacity.json以及输入/拟议布局SHA-256；容量记录通过M03原子接受审计发布。可行候选随后仍经过生成器语义校验。只有layout/source经实际校验后才登记；容量不足时不生成源码/HAP，也不接受layout/source_manifest产物。

此检查只对显式displayTargets生效，旧任务/无目标入口保持原兼容行为，不能宣称所有入口已完成文字容量保护。模型任务仍仅开放2×2，三规格固定输入入口沿用现有范围。等待状态支持查询/取消，重复advance不重发模型；通用回复恢复仍未实现，问题文字明确要求新任务。

## 验证

297项pytest、Ruff、Mypy通过（52个源码文件）。新增服务级MockTransport测试覆盖：

- 2×2超长文字→WAITING_INPUT，源码/构建/HAP缺省未执行；已用两次模型尝试预算保留；问题重启后可读，重复advance不新增调用。
- 可行文字→有界调整、原候选与hash留痕、引用保持；没有真实SDK时不能COMPLETED。
- 不支持的估算结构→请求人工核验，不假定容量通过。

本轮模型响应为测试替身，未进行真实/付费模型调用或新的HAP编译；真实构建门禁未被替身替代。

## 新增真实回归

沿用本轮前已冻结的静态可读性R1，对normal/empty的2×4 Default(300×140 vp)采集新截图，字段或明确空态完整、没有可见裁切/重叠、保留现有字号，均记本条件下visual PASS：

- [正常数据](../images/capacity-20261116/normal-2x4-default.png)
- [合法空态](../images/capacity-20261116/empty-2x4-default.png)

保留JPEG原件，PNG仅格式转换；结束后恢复原示例UI。未修改基准或安装工具。

[更新矩阵](../logs/capacity-20261116/matrix.json)经M03同请求接受凭据复核：N=18，rendered=6，P=6/F=0/B=0/U=12，整体NOT_RUN。6项只覆盖当前Default条件，12项未完成，不能从F=0推断缺陷全部消除；2×2长文本容量诊断仍存在，旧失败矩阵仍保留。

[登记索引](../logs/capacity-20261116/registered-references.json)及观察/源码manifest可复核。产物库继续使用runs/regression-evidence-20261116，task_regression/req_r1。R1只覆盖默认字体/主题的静态可读性，不涵盖美观、全部设备或宿主生命周期。

下一步补齐Minimum和其余数据/视口的R1验收，再决定三规格任务准入与展示入口。A3整体未完成。
