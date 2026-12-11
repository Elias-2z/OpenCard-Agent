# 修正后的真实DeepSeek三规格重验

日期：2026-11-17。本轮用户明确要求再次真实调用，并持续授权本项目今后按需使用其提供的DeepSeek API，不再逐次请示。授权已记录到AGENTS.md，Skill参考流程也明确持续授权有效；仍保留每任务显式预算、原子登记和失败停止条件，不把授权扩展到其他付费平台、订阅/充值或其他协作者凭据。

## 本次结果

使用现有普通任务链、修正后的角色提示和同一课程作业需求，创建独立新请求`req_1d440457195d4fc2b7b8b33928df41fa`。没有重置或恢复上次失败任务。标题“课程作业”，数据仍为课程“软件工程”、作业“课程设计报告”、截止“周五18:00”，目标仍是2×2/2×4/4×4及六个原声明Previewer视口。

| 检查 | 结果 |
|---|---|
| 需求角色 | 真实deepseek-flash，executionKind=tool，attempts=1，4397 tokens |
| 布局角色 | 真实deepseek-flash，executionKind=tool，attempts=1，6827 tokens |
| 本次用量 | 共2次、11224 tokens，任务预算2/2，没有额外请求 |
| 原始模型节点ID | 全局唯一，根节点分别v2x2_root/v2x4_root/v4x4_root，无人工改名 |
| 必需信息 | 三规格均保留课程、作业、截止时间，数据未手动精简 |
| 容量阶段 | WITHIN_ESTIMATE，沿原有限确定性规则调整布局，不代表实际视觉通过 |
| 任务 | COMPLETED，errorCode=null |
| 真实编译 | PASS，compiler_executed=true，execution_kind=tool，exit0，约14.8秒 |
| 交接 | 9份已接受产物，含源码ZIP和未签名三规格HAP |
| 独立核验 | 仓库外干净临时目录执行bundle_cli，integrity PASS |
| 预览/设备 | NOT_RUN/NOT_RUN，previewReports为空 |

这次从真实模型响应到源码生成、真实SDK构建、M03接受和交接全部自动完成，没有使用此前的人工ID修正副本，没有用本地fixture替代模型。正常流程仍会注入程序元数据、正式引用并做一次有限容量调整；这些是已有实现，不是人工修补或新增模型修复调用。

## 证据

- [提交](../logs/deepseek-course-live-r2-20261117/submitted-task.json)、[最终任务](../logs/deepseek-course-live-r2-20261117/final-task.json)、[模型用量与流程](../logs/deepseek-course-live-r2-20261117/model-flow-report.json)。
- [CardSpec](../logs/deepseek-course-live-r2-20261117/card-spec.json)、[原始布局候选](../logs/deepseek-course-live-r2-20261117/layout-agent-candidate.json)、[容量结果](../logs/deepseek-course-live-r2-20261117/text-capacity.json)、[最终布局](../logs/deepseek-course-live-r2-20261117/layout-spec.json)。
- [编译报告](../logs/deepseek-course-live-r2-20261117/build-report.json)、[原始日志](../logs/deepseek-course-live-r2-20261117/build.log)、[源码manifest](../logs/deepseek-course-live-r2-20261117/source-manifest.json)。
- [包索引](../logs/deepseek-course-live-r2-20261117/bundle-manifest.json)、[实际独立核验](../logs/deepseek-course-live-r2-20261117/bundle-verification.json)、[证据哈希](../logs/deepseek-course-live-r2-20261117/evidence-hashes.json)。

本机完整任务与交接包：runs/deepseek-course-live-r2-20261117。包SHA-256为`4cb68f9b8c3cfb2ec02ecadf2865f5758c92cfc04a2222757f827a8ceed093e7`；HAP SHA-256为`0f3684b789b37166edfc162aafebdabf776c778495e9749d781682ec83032fb2`。新请求身份与源码/产物哈希独立于历史任务，不能将历史预览报告直接移用。

凭据仅通过不回显输入进入本次进程内存和执行环境，不写入脚本、命令文本、仓库或日志；构建器按原环境过滤不向工具进程传递DeepSeek密钥，调用结束后移除进程环境值。报告保存用量，不保存鉴权头或密钥。未签名、安装HAP或连接开发板，没有安装SDK/修改系统配置。

此前用户已在当前会话以Skill附件显式发起交接包核验，宿主注入Skill正文后，助手按对应路线执行了原bundle_cli，两个包均核验通过且无付费调用。这是显式使用的实际案例；隐式自动路由与界面点选没有因此完成独立评估。

## 验证边界与接续

本轮无生产Python/ArkTS/Schema修改；后端测试不重复运行，最近代码验证仍407项pytest、Ruff/Mypy通过。授权文档/Skill参考更新后quick_validate通过。新增的是本轮真实API与真实构建证据，不是新单元测试数量或适配通过数。

本轮单个真实案例证明改后的提示能得到合法全局ID并完成source_build，不代表模型永远正确或所有场景/设备均适配。上次真实任务仍FAILED/INVALID_LAYOUT，原2/2调用和11052 tokens不变；历史18例仍16 PASS/2 FAIL。

下一步针对本次新源码建立/冻结六目标预览案例并采集实际效果，检查课程/作业/截止文字、字号层级、留白与裁切，登记后按原入口关联新任务。当前预览、设备状态仍NOT_RUN，包完整性PASS不能代替这些结论。后续必要的DeepSeek调用按本用户持续授权执行，不重复请示；任务预算仍显式有界，不能用新请求掩盖失败或无限重试。
