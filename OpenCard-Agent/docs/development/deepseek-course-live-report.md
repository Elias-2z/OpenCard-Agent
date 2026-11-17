# 真实DeepSeek课程作业卡测试

日期：2026-11-17。用户本轮明确授权使用此前提供的API凭据尝试效果。按本次最多两次调用、无自动重试执行真实需求/布局角色，模型使用当前项目的deepseek-flash；其调用名称与端点已对照[DeepSeek官方说明](https://api-docs.deepseek.com/)确认。凭据只通过不回显的进程输入进入运行内存，未写入命令文本、文件或报告，进程结束前移除环境值。

## 本次输入与原始结果

测试输入为标题“课程作业”，课程“软件工程”、作业“课程设计报告”、截止“周五18:00”，要求2×2、2×4、4×4都完整保留三个字段。使用现有限定能力配置和六个已确认Previewer视口，无网络数据或交互组件。请求ID：req_3334c2f01ed243bcb52b28e79299a9cf。

| 阶段 | 结果 |
|---|---|
| 需求API | 真实响应，executionKind=tool，1次尝试，4385 tokens |
| 布局API | 真实响应，executionKind=tool，1次尝试，6667 tokens |
| 预算 | 已预留2/上限2，共11052 tokens，无追加调用 |
| 原任务 | FAILED，INVALID_LAYOUT |
| 原任务实际编译/预览/设备 | NOT_RUN / NOT_RUN / NOT_RUN |

模型正确给出了课程、作业、截止三字段及三个规格变体，内容/绑定覆盖检查为空错误，容量估算为可容纳；生成器在节点身份校验拒绝。证据：[最终任务](../logs/deepseek-course-live-20261117/final-task.json)、[真实模型调用与流程结果](../logs/deepseek-course-live-20261117/model-flow-report.json)、[CardSpec](../logs/deepseek-course-live-20261117/card-spec.json)、[原布局](../logs/deepseek-course-live-20261117/layout-agent-candidate.json)、[容量结果](../logs/deepseek-course-live-20261117/text-capacity.json)。原任务没有改为成功，没有绕过HAP导出门禁。

## 根因

三个变体重复使用root/title/course_text/assignment_text/deadline_text。设计规范要求整个LayoutSpec节点ID全局唯一，生成器执行同一要求；但角色提示写“各变体内节点ID唯一”，而提示构造的多尺寸示例也直接复制同名节点。因此这是项目提示与实际接受规则不一致，不能归因为凭据失败或编译失败，也不应通过放宽生成器的全局唯一校验来消除。

诊断确认生成器实际消息为`Node identity or layout limits violated`，具体冲突为跨变体节点ID重复。见[诊断记录](../logs/deepseek-course-live-20261117/diagnostic.json)。

## 独立本地修正及效果查看

为了检查真实模型产生的业务布局能否运行，在独立local-id-repair目录为各变体节点ID增加v2x2_/v2x4_/v4x4_前缀，并递增派生布局revision。只修改节点身份及派生版本，不修改CardSpec、业务文字、字号、间距或核心配置；原布局和原失败任务保留。未追加模型请求，也没有在原任务中重新advance。

使用普通bootstrap/生成器及真实SDK构建门禁，派生副本实际编译PASS，compilerExecuted=true、executionKind=tool、exitCode=0，产出未签名三规格HAP。证据：[变更索引](../logs/deepseek-course-live-20261117/local-id-repair/changes.json)、[派生布局](../logs/deepseek-course-live-20261117/local-id-repair/layout-spec.json)、[编译报告](../logs/deepseek-course-live-20261117/local-id-repair/build-report.json)、[原始日志](../logs/deepseek-course-live-20261117/local-id-repair/build.log)、[源码manifest](../logs/deepseek-course-live-20261117/local-id-repair/source-manifest.json)。这不是原任务全自动完成，也不是新付费模型生成结果。

随后在DevEco独立打开该受控构建工作副本，实际PreviewBuild成功，并查看2×2 Minimum（132×132vp）卡片；会话中已展示截图，标题、课程、作业和截止文字完整可见，浅蓝背景、蓝色截止时间。没有把截图保存并登记为M03适配观察，也未验收另外五个视口，所以不产生正式六视口适配PASS。UI保持该预览，原示例和baseline工程未改写；构建副本仅增加IDE缓存/预览构建文件，原生成source快照保留。

本地完整运行目录为runs/deepseek-course-live-20261117；实际HAP和工程留在其中，Git保存证据副本与[哈希索引](../logs/deepseek-course-live-20261117/evidence-hashes.json)。没有签名、安装到设备或操作开发板。

## 下一次代码修改

1. 将角色提示统一为全部变体节点ID全局唯一，给出带尺寸前缀的例子；同时修正提示中的多尺寸示例构造，避免示例自己复制同名节点。
2. 在候选/布局前置检查中补有定位的重复ID诊断，避免容量检查通过后才返回笼统INVALID_LAYOUT；保留生成器原门禁，不静默重命名模型输出。
3. 以本轮已保存响应做离线回归，验证提示示例自身可通过全局唯一性及生成器检查，验证错误响应被准确定位；不追加付费调用、不将离线回放冒充真实API。
4. 原任务仍FAILED；下一次真实验证需新请求及明确的新预算。保持历史18例16 PASS/2 FAIL，不因本地修正副本编译和单视口查看改变原评测。

本轮未修改Python/ArkTS生产实现或公共Schema，也未重跑后端测试；最近代码验证仍为此前395项pytest、Ruff/Mypy通过。本轮新增的是2次真实模型调用、1次派生副本实际HAP构建及1个尺寸的实际预览查看；这些结论分开记录。
