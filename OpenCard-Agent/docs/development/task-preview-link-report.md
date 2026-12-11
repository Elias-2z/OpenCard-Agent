# 人工预览证据与任务交付关联

日期：2026-11-16。新增任务内的预览证据关联、查询与JSON导出，复用现有M03存储，不改变source_build完成条件。

## 可执行入口

任务CLI新增attach-preview与preview-reports；get的TaskView新增previewReports引用列表。关联完成后，原有export可导出对应raw_log版本，并按报告中的引用导出任务内截图。没有网页、自动截图或自动视觉判定。

预览关联要求任务状态为 `COMPLETED` 或 `BLOCKED_ENVIRONMENT`，并且已登记生产源码、CardSpec 和显示目标。环境受限的任务可以记录已查验的渲染证据，构建状态和 HAP 交付条件仍按原记录判断。每个任务只关联一个已声明的数据用例，且必须对应任务接受的 CardSpec 输入。

PreviewSelection包含证据库的task/request ID、已接受的规则引用和观察引用，路径通过CLI单独提供。程序执行以下检查：

- 外部观察、规则、输入、source manifest和截图具有同请求接受凭据，内容哈希正确；重复/旧引用不能混入。
- 观察的业务输入哈希等于任务实际CardSpec字节哈希；显示profile必须与原提交逐字段匹配。
- 校验原生产源码快照，从它重建仅改变LocalStorage默认规格的预览副本，验证观察的完整源manifest身份；不是只比较WidgetCard.ets或几个文字。
- 汇总分母从原任务的全部目标profile建立。即使只导入四份通过观察，六视口请求仍有两项NOT_RUN；调用者不能靠选择少量案例让程序缩小分母。

验证后把规则、输入、预览manifest、PNG和观察复制到任务自己的M03上下文，并发布task_preview_attachment内部raw_log。关联后的查询重新检查任务内接受凭据、文件哈希并计算汇总，不依赖原独立证据库。报告保留原证据ID/引用及生产source/card引用，便于追溯。

每份依赖和最终附件分别使用已有原子接受凭据；不是跨所有文件的大事务。中断可能留下已接受依赖，但没有最终附件就不会列入previewReports；相同选择重试复用引用，不重复关联或追加生命周期历史。不同选择产生独立报告，不自动合并或覆盖旧报告。

## 状态与兼容

previewReports是证据索引，不会把TaskCheck.preview改成PASS，不会重新打开已完成任务。state、stage、updatedAt、原预算、模型调用计数、源ZIP和HAP保持原值。预览副本manifest使用追加版本，生产manifest原版本及source_archive不替换。旧任务缺少previewReports字段仍可读取；无原输入/源码或无显式目标的旧完成任务拒绝关联。

FAIL观察保留FAIL，execution_kind=test保留BLOCKED，缺少观察保留NOT_RUN。查询命令exit 0只表示读取成功，不能当作报告PASS。模型不能自行调用关联入口或提供产物接受凭据；本功能不调用模型、不增加付费预算。

程序检查来源、身份及哈希，仍依赖已登记的人工作出的视觉判断；不能仅凭PNG或规则引用证明截图真值、人工判断正确或规则在采集时被正确应用。操作员必须选择对应的冻结规则，报告保留引用供复核。外部schemas/v0.1未修改，新DTO与linkVersion=1是内部附件格式，不冒充ValidationReport。

## 本机真实关联验收

使用已有真实编译完成任务req_cff5fe10ba9f413aa846df0a59f84496，以及此前真实Previewer观察。独立十二例矩阵包含normal/long/empty；本任务是normal输入，只选择其中匹配源/输入的四份较大规格观察。没有把另外八份不同输入的结果挂到该任务上。

实际结果：原任务六profile分母，rendered=4、PASS=4、NOT_RUN=2，整体NOT_RUN；两项缺口为当前源码的2×2 Minimum/Default。原COMPLETED、build PASS、preview/device NOT_RUN及已用模型预算2保持不变。原HAP/source_archive接受引用未变，重复关联只保留一份附件，报告JSON经现有导出入口读回并核验哈希。

证据：[选择文件](../logs/task-preview-link-20261116/selection.json)、[任务查询](../logs/task-preview-link-20261116/task-after.json)、[报告查询](../logs/task-preview-link-20261116/preview-reports.json)、[关联引用](../logs/task-preview-link-20261116/attach-ref.json)、[实际导出](../logs/task-preview-link-20261116/exported-attachment.json)。本机M03库是runs/typography-task-20261116/registry，Git只保存证据副本，不能仅克隆JSON重建接受凭据。

在backend目录，沿用已有任务的全局参数：

```sh
uv run --locked python -m opencard.orchestration.cli \
  --root ../runs/typography-task-20261116 \
  --profile examples/profile-static-three-sizes.json \
  --template ../examples/baseline-card \
  --template-manifest ../schemas/examples/v0.1/source-manifest.json \
  attach-preview req_cff5fe10ba9f413aa846df0a59f84496 \
  --evidence-root ../runs/typography-evidence-20261116 \
  --selection ../docs/logs/task-preview-link-20261116/selection.json
```

用同一组全局参数将子命令替换为preview-reports加request ID查询；get查看previewReports引用；export按引用artifactId/revision读出本地报告，输出文件仍禁止覆盖。关联时原生产源码缓存必须存在且通过快照校验。

## 验证与后续

353项pytest、Ruff、Mypy（55个源码文件）通过。新增13项测试覆盖部分/完整计划、来源/输入/目标拒绝、重复/未接受引用、缺少规则凭据、多输入范围拒绝、未完成/旧任务拒绝、幂等和生命周期不变、外部测试证据库移除后仍可查询、FAIL/test状态不升级，以及无模型凭据的CLI。测试的PNG/完成视图是明确标注的替身，不构成新的真实编译或预览证据；本机集成使用此前实际任务和实际观察。

本轮没有新编译、实际渲染或付费模型调用。独立十二例回归仍通过，历史十八例仍16通过、2失败，2×2长文本仍需澄清或用户精简。下一步补齐这个任务自身缺少的2×2普通数据观察，再封装带明确范围与失败处理的工作流导出/复现入口；不能因包装而降低适配标准。
