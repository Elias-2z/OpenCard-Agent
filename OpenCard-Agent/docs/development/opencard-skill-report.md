# A6 最小 Codex Skill 分发包

日期：2026-11-17。本轮以当前使用的Codex作为首个宿主目标，创建仓库内的[opencard-agent Skill](../../skills/opencard-agent/SKILL.md)。这是可分发、可复制的Skill目录，复用已有可执行工作流；本轮没有安装到全局目录、注册宿主自动发现或完成UI触发验收。

## 包内容和职责

- `SKILL.md`：触发范围、仓库定位、路由、固定响应复现、证据解释及调用边界。
- `agents/openai.yaml`：Codex格式的名称、简述及显式提及`$opencard-agent`的默认提示。保持默认可自动选择的元数据语义，没有新增explicit-only限制；这不表示当前宿主已经发现它。
- `references/execution.md`：仅在自然语言任务、预览关联或导出时读取的详细操作与状态规则。

未复制后端实现、模板、Schema或大段设计文档，没有新增另一套生成器或构建器；Skill直接调用doctor、workflows.reproduce、原任务CLI和bundle_cli。Python运行依赖、只读模板、示例及能力配置仍来自完整项目仓库，因此单独复制Skill目录不等于安装了执行环境。

目录复制到仓库外后，内部引用保持相对有效；仓库资源通过用户/工作区明确的OPENCARD_PROJECT_ROOT定位，不依赖本机用户名或Skill安装位置。依赖与SDK路径需来自实际环境，不擅自下载安装。因这是项目交付包，选择保存在仓库skills目录，便于Git协作，没有修改宿主的全局Skill目录。

## 三条路线

| 用户意图 | 入口与约束 |
|---|---|
| 复现/测试工作流 | 固定两角色响应→真实SDK构建→交接；明确test响应，不把固定“本周学习”示例冒充任意用户需求 |
| 自然语言生成卡片 | 保留用户需求和显示目标，原submit/advance链；submit不调用模型，advance需本次运行授权、进程凭据及预算 |
| 查看/导出/核验现有证据 | 读取全部版本报告；已有包核验直接调用bundle_cli，不要求新模型调用、任务库或SDK |

Skill保留source_build、真实编译、适配和设备运行的区别；缺工具BLOCKED，缺预览NOT_RUN，部分和失败报告原样保留。容量等待不能靠丢弃核心文字、无限缩字或静默增预算消除。实际预览需同源、同输入、同目标及已接受观察，不继承其他任务截图。签名、部署、硬件连接/刷机不是Skill默认动作。

## 使用与验证边界

当前可在明确给出项目路径的协作会话中，要求编程助手读取该SKILL.md并按对应路线操作。例如：“读取项目skills/opencard-agent/SKILL.md，项目根是我当前的OpenCard-Agent，用固定响应路线复现到一个新目录；分别报告编译、预览和交接状态。”这依赖会话主动读取文件，不声称已经在当前宿主注册了`$opencard-agent`调用。UI默认提示仅在宿主实际载入该Skill后使用。

本轮应用[skill-creator规范](/Users/2zelias/.codex/skills/.system/skill-creator/SKILL.md)创建包，并运行其quick_validate。宿主Python缺少PyYAML，校验阶段仅复用本机已有uv缓存中的依赖；没有下载、安装或修改项目/全局依赖。

实际验证：

1. 原目录和复制到仓库外的临时Skill目录均通过quick_validate，检查内含名称/frontmatter和无未完成脚手架。
2. 内部Markdown引用存在，UI简述长度与默认提示合法；未改默认调用策略。
3. 在仓库外干净工作目录，按Skill引用的命令执行实际doctor，PASS且modelRequestStatus=NOT_RUN。
4. 同一位置使用bundle_cli核验此前真实构建的交接包，integrity PASS、previewSummaries为空；没有新编译或预览。

证据：[结构/复制/命令记录](../logs/opencard-skill-20261117/validation.json)、[环境命令结果](../logs/opencard-skill-20261117/doctor-result.json)、[包核验结果](../logs/opencard-skill-20261117/bundle-result.json)。结构与命令联通检查不证明模型在所有真实任务下都会正确路由；未做独立模型行为评估、宿主安装、发现或触发测试，记录中明确标为未执行。

本轮仅新增Skill与文档，没有改Python/ArkTS/Schema或重跑后端测试。最近代码结果仍为上一轮395项pytest、Ruff/Mypy通过；此前新请求真实编译与交接证据继续有效。本轮0次模型请求、0次新HAP构建、0次新截图，没有改写历史18例16 PASS/2 FAIL。

## 后续

下一步验证选定宿主的实际载入/调用方式，并按用户授权的安装范围完成触发验收；在此之前不能将分发包当作已安装Skill。主适配里程碑仍未全部通过，继续保留2×2长文本容量问题、真实DeepSeek三规格、其他字体/主题和设备宿主的验证缺口。Skill包装不能替代这些证据。
