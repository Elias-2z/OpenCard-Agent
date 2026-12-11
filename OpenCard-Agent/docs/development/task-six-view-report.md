# 当前普通数据任务六视口验收完成

日期：2026-11-16。补齐req_cff5fe10ba9f413aa846df0a59f84496自身缺少的2×2 Minimum/Default真实观察，并通过已有任务关联入口形成完整六视口报告。本轮没有改业务代码。

## 结果

[当前六例矩阵](../logs/task-six-view-20261116/matrix.json)：planned=6、rendered=6、passed=6、failed=0、blocked=0、notRun=0，R1 PASS。仅覆盖该任务的normal静态数据、默认系统字体、当前主题、OpenHarmony API20 Previewer。

| 规格 | Minimum vp | Default vp | 结果 |
|---|---|---|---|
| 2×2 | 132×132 | 140×140 | PASS / PASS |
| 2×4 | 285×132 | 300×140 | PASS / PASS |
| 4×4 | 285×293 | 300×312 | PASS / PASS |

新增[2×2 Minimum](../images/task-six-view-20261116/normal-2x2-minimum.png)和[2×2 Default](../images/task-six-view-20261116/normal-2x2-default.png)均完整显示“本周学习”“完成数据库实验”“周五 20:00”，未发现可见裁切、重叠或圆角冲突，字号仍16/14/12fp。画布缩放只用于人工看清文字，没有改变系统字体设置。

## 源码与登记

在采集前，使用任务自己的生产manifest和source，经seed_preview_snapshot建立2×2副本，确认其源hash与上一轮任务报告中两项缺口的预期身份相等。冻结六例计划、沿用已接受R1规则；完整同步受控工程，重载Previewer并在实际渲染完成后采集两张新截图。采集后逐文件核对，并恢复原示例全部文件。

另外四份观察是此前同一任务、同一输入和预览副本的实际记录，不追认其他源码截图。六份输入/源/PNG和接受凭据已重新复核，见[引用索引](../logs/task-six-view-20261116/registered-references.json)。JPEG原件与仅格式转换的PNG保留。预览副本仅调整LocalStorage默认规格，不证明onAddForm宿主生命周期。

新两份观察登记在原独立库runs/typography-evidence-20261116的task_typography / req_preview。以[完整六份选择](../logs/task-six-view-20261116/selection.json)调用attach-preview后，程序重新核对整个任务的输入、源、目标和同请求接受凭据，将证据复制到任务自己的产物库。

## 任务入口验收

实际关联结果为raw_log revision 11，SHA-256 70c6a5aadfb6a4bae0a793e250999a6ba9e42e2c2bb7f1d975bbfe0a1dddfcd5。[报告查询](../logs/task-six-view-20261116/preview-reports.json)同时保留：

- 旧附件：4 PASS、2 NOT_RUN，不覆盖或篡改当时结果。
- 新附件：6 PASS、0 NOT_RUN，原六目标分母不变。

[任务查询](../logs/task-six-view-20261116/task-after.json)的previewReports有两份引用。[新报告实际导出](../logs/task-six-view-20261116/exported-attachment.json)经原export命令读取，字节SHA与接受引用一致。重复关联完整选择返回同一引用，没有新增重复报告。

source_build任务仍为原COMPLETED，build PASS；modelCallsReserved仍2，updatedAt、原HAP和source_archive引用不变。TaskCheck.preview/device仍保留原NOT_RUN：当前人工验收通过记录在独立附件，不伪称已实现任务状态自动升级或设备运行。任务视图和报告必须分别解释。

复现操作沿用[关联入口说明](task-preview-link-report.md)的全局参数，将selection替换为docs/logs/task-six-view-20261116/selection.json；preview-reports查询全部报告，export显式选择新附件raw_log revision 11。此前4/6选择与结果保留。

## 范围与下一步

本轮新增两项真实渲染与六份登记复核，没有新HAP构建、业务代码或付费API调用，未重复跑完整测试。最近代码验收仍为前轮353项pytest、Ruff/Mypy通过，SDK真实编译证据来自此前相同生产源码。

六视口normal通过不代表所有输入和设备适配通过。独立较大规格十二例回归仍有效；历史十八例仍16通过、2失败，2×2长文本容量问题保留。没有将长文本改写为短文本来消除失败，没有新增系统大字体、其他主题、设备/模拟器或真实DeepSeek三规格验证。

下一步进入工作流交付的薄封装：将已验证的任务、构建、报告和导出入口组织成可复现流程，明确环境依赖、输入范围、容量等待及失败处理；不重写已有业务模块，不用包装结果代替实际证据。Git证据副本不等于本机M03接受凭据，跨电脑复现仍需真实工具链和独立验收。
