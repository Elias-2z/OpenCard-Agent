# 多场景真实服务卡片生成测试

日期：2026-11-17。用户要求测试课程作业之外的任务；按持续DeepSeek调用授权，使用同一普通工作流测试会议日程、阅读计划和旅行安排。不是复用课程卡的固定响应，也没有新增业务专用生成模板。本轮不修改生产代码。

## 冻结输入与预算

调用前保存[测试计划](../logs/deepseek-varied-cards-20261117/test-plan.json)：每个请求均选择2×2、2×4、4×4及已有六个实测Previewer目标，静态Column/Text，各2次模型调用上限，批次最多6次，无自动重试。业务输入：

| 场景 | 静态测试数据 | 必需信息 |
|---|---|---|
| 会议日程 | 项目评审、今天15:00、线上会议 | 三规格均保留主题、时间、地点 |
| 阅读计划 | 人月神话、80/200页、今晚读20页 | 三规格均保留书名、文字进度、本次目标；不给进度条或派生计算 |
| 旅行安排 | 杭州、G1234、周六08:30、东站2号口 | 三规格均保留目的地、车次、出发时间、集合点；空间不足应报告，不删除字段 |

所有描述直接交给真实DeepSeek需求/布局角色设计，沿用能力、输入、字段覆盖、节点ID、容量、生成、SDK及M03门禁。密钥只在本次进程中使用，未保存或输出。

## 实际结果

| 场景 | 生成/持久任务 | 真实编译 | 包核验 | 预览/设备 |
|---|---|---|---|---|
| 会议日程 | COMPLETED，三规格源码已生成 | PASS，exit0，约24.8秒 | PASS | NOT_RUN / NOT_RUN |
| 阅读计划 | COMPLETED，三规格源码已生成 | PASS，exit0，约20.1秒 | PASS | NOT_RUN / NOT_RUN |
| 旅行安排 | FAILED，INVALID_AGENT_OUTPUT，需求阶段 | NOT_RUN | 无成功包 | NOT_RUN / NOT_RUN |

会议请求`req_6e87dbb8b36b4a43a2f18d82369a32b8`，标题“今日会议”；模型生成meeting_topic/meeting_time/meeting_location字段。阅读请求`req_efb9cab87bb2410395c511970e3bcf6f`，模型生成book_title/reading_progress/session_goal字段。两份最终布局逐规格解析为实际Text字面量/字段值后，冻结的核心文字均存在，见[声明文字覆盖及结果](../logs/deepseek-varied-cards-20261117/verification.json)。该检查只证明布局声明，不证明实际渲染无截断或视觉美观。

两份编译均compiler_executed=true、execution_kind=tool，继续验证OpenHarmony API20及三规格form配置/widgets.abc；9份已接受产物各自导出交接包，并在仓库外干净目录使用原bundle_cli核验完整性及报告一致性。没有手动改模型输出来获得成功，没有沿用其他任务预览图。

旅行请求`req_b5f25d2f100b43e7b47d0e9575de8435`在需求响应的候选/澄清校验中失败。HTTP响应已返回，账本记录SUCCEEDED及4150 tokens，但候选未被接受，没有CardSpec、布局、源码或构建目录。不能把此结果归为SDK错误、空间容量不足或旅行类型不支持；这些阶段没有执行。现有通用INVALID_AGENT_OUTPUT只保留错误码，没有保留具体校验字段或原始无效响应，本轮无法准确归因；不猜测出错字段、不通过改少字段掩盖失败。

## 调用用量

[实际模型调用账本摘录](../logs/deepseek-varied-cards-20261117/model-usage.json)来自任务SQLite的只读查询，只保存请求ID、尝试状态、模型/执行类别及用量，不保存凭据/提示/原始响应：

- 会议：需求4420 + 布局6818 =11238 tokens，2次。
- 阅读：需求4445 + 布局6899 =11344 tokens，2次。
- 旅行：需求4150 tokens，1次；校验失败后未进入布局。
- 合计5次真实请求、26732 tokens，未超过预先冻结的6次上限，无追加重试。

通用model-flow-report只在角色成功返回后追加角色摘要，因此旅行报告中的model_calls为空；这不代表零花费。这里用预算预留与底层model_calls权威账本计数，保留HTTP成功但契约失败的那一次调用。

## 工程与证据

完整本地运行在runs/deepseek-varied-cards-20261117；成功交接包分别为meeting/evidence.zip、reading/evidence.zip，任务库和源码在tasks/requests/<requestId>/flow。旅行原失败也保留在同一任务库，没有重置或创建重试请求。

- [整体结果](../logs/deepseek-varied-cards-20261117/results.json)、[环境](../logs/deepseek-varied-cards-20261117/environment.json)、[哈希索引](../logs/deepseek-varied-cards-20261117/evidence-hashes.json)。
- 会议：[任务](../logs/deepseek-varied-cards-20261117/meeting/final-task.json)、[CardSpec](../logs/deepseek-varied-cards-20261117/meeting/card-spec.json)、[布局](../logs/deepseek-varied-cards-20261117/meeting/layout-spec.json)、[编译](../logs/deepseek-varied-cards-20261117/meeting/build-report.json)、[原始日志](../logs/deepseek-varied-cards-20261117/meeting/build.log)、[独立核验](../logs/deepseek-varied-cards-20261117/meeting/bundle-verification.json)。
- 阅读：[任务](../logs/deepseek-varied-cards-20261117/reading/final-task.json)、[CardSpec](../logs/deepseek-varied-cards-20261117/reading/card-spec.json)、[布局](../logs/deepseek-varied-cards-20261117/reading/layout-spec.json)、[编译](../logs/deepseek-varied-cards-20261117/reading/build-report.json)、[原始日志](../logs/deepseek-varied-cards-20261117/reading/build.log)、[独立核验](../logs/deepseek-varied-cards-20261117/reading/bundle-verification.json)。
- 旅行：[失败任务](../logs/deepseek-varied-cards-20261117/travel/final-task.json)、[流程结果](../logs/deepseek-varied-cards-20261117/travel/model-flow-report.json)。

## 结论与后续

两个新业务场景通过真实source_build，说明同一入口已实际处理课程作业以外的内容；当前仍限静态文字，不将这些示例固定成只有几种卡片可选的封闭类别。3个样例不足以推导总体成功率或跨设备适配能力。

下一步优先补通用候选错误的结构化字段/类型诊断，避免类似旅行失败只能看到笼统错误码，再按有界预算复测；成功的会议/阅读及课程新工程仍需各自同源六视口预览。此前课程卡2×2曾在会话中实际查看，但没有正式矩阵；本轮两张新卡尚未预览，不能评价美观或赋予适配PASS。

本轮无Python/ArkTS/Schema改动，未重复后端单元测试，最近代码结果仍407项pytest、Ruff/Mypy通过；新增5次真实API调用和2次真实HAP编译。没有安装SDK、修改全局配置、连接或刷写硬件；历史18例16 PASS/2 FAIL及所有旧任务/预算不变。

## 补充：2×2真实效果图

用户随后请求效果图，已用 DevEco OpenHarmony API20 Previewer 分别加载这两份实际生成源码，保存[会议截图](../images/varied-card-preview-20261117/meeting-2x2.jpg)与[阅读截图](../images/varied-card-preview-20261117/reading-2x2.jpg)。两张各显示2×2的Minimum/Default/Maximum，核心四行文字可见；只调整IDE画布缩放，无源码排版改动。

打开新工程的路径对话框未正常跳转，因此备份当前课程构建工作区21份同名源文件，逐份同步新卡片完整源并核对字节，磁盘重新加载及Previewer重新加载后采集，结束后逐份恢复并验证备份。两份正式生产源、旧课程生产源及原构建证据未改动；临时工作区产生的预览缓存不作为旧课程证据。原始截图未裁切/重绘，源文件哈希及截图hash见[采集记录](../images/varied-card-preview-20261117/capture-record.json)。

本补充只提供实际2×2效果截图，未做2×4/4×4采集或正式M03登记/矩阵审核，原任务preview状态及交接包仍保留NOT_RUN。本次无模型调用。
