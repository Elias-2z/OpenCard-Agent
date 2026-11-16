# 适配案例与证据汇总基础

日期：2026-11-16。A3首批基础代码，尚未完成预览执行器、登记CLI或实际适配验收。

## 实现

contracts.adaptation增加内部AdaptationCase、PreviewObservation、AdaptationSummary。案例绑定完整目标profile、dataCase ID、源码manifest与输入SHA-256；观察包含采集方式、工具、审核者、带时区时间、渲染/视觉状态和截图ArtifactRef。

validation.adaptation.plan_cases根据有来源的DisplayTargets及每种数据的源码/输入hash建立矩阵，拒绝缺失或多余的数据身份；最多32个案例。summarize_adaptation使用调用者提供的read_verified读取正式引用字节，核对hash及PNG文件头，检查观察身份与计划一致，拒绝重复观察、跨案例复用截图。PNG文件头检查不是完整图像解码或视觉检测。

缺失观察保持NOT_RUN并保留分母；FAIL优先于BLOCKED和NOT_RUN；空矩阵不是PASS。test观察和synthetic目标不进入真实适配通过数。汇总提供N/P/F/B/U、计划通过率与执行覆盖率。

人工观察仍是审核者提供的声明，程序无法仅靠hash证明截图实际由某源码渲染；调用者必须先核对采集来源、正确源码和核心信息可见性。该模块尚未接入产品交付门禁，不能将任意模型输出包装成可信观察，也不能把本轮离线测试当适配PASS。完整截图采集、M03接线和视觉规则还需后续实现。

## 工具尝试与阻塞

本轮通过CUA打开已安装DevEco Studio6.1.0.860，基准工程同步成功。打开三规格工程时，文件选择对话框的路径输入、粘贴、确认和关闭动作未产生预期状态变化，重复读取仍停留在路径选择浮层。停止进一步UI尝试；未更新IDE、安装SDK、连接开发板或调用付费模型。

真实三规格预览：BLOCKED；截图与适配结果：NOT_RUN。未保存无关桌面截图充作卡片证据，未填写另外两规格的虚构视口。工具窗口可能仍停留在路径选择界面，需要后续恢复操作。

## 验证

backend执行uv run --locked pytest -q：270项通过。uv run --locked ruff check src tests通过；uv run --locked mypy src通过，43个源码文件。测试图片为标记的fixture字节，部分模拟人工观察仅用于验证聚合算法，不产生真实登记或产品证据。

下一步：恢复IDE操作并取得三规格真实视口和渲染证据；按对应数据/源码分别采集，接入M03截图登记及命令行，再落实长文本/合法空态的视觉检查。现有三规格编译PASS仍是此前证据，任务/模型入口仍限2×2，Skill尚未封装。
