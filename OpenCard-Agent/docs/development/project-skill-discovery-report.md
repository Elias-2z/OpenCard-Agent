# Codex 项目级 Skill 发现接入

日期：2026-11-17。本轮将现有Skill分发目录接入当前仓库的宿主发现路径，实际验证本机Codex读取到一个已启用的repo Skill；尚未完成界面选择、自动路由或模型加载正文后的行为验收。

## 接入方式

Git仓库根是OpenCard（其下包含OpenCard-Agent项目目录），当前会话工作目录也在此。新增根目录`.agents/skills/opencard-agent`符号链接，目标为`../../OpenCard-Agent/skills/opencard-agent`。因此从仓库根或后端目录发现时，读取的仍是同一份SKILL.md及UI元数据；没有复制第二份指令，没有修改默认调用策略，没有安装到用户/系统全局Skill目录或修改config.toml。

[官方Skill说明](https://learn.chatgpt.com/docs/build-skills)规定，仓库发现沿当前目录向上扫描至Git根的.agents/skills，并支持符号链接。根目录入口用于覆盖当前会话与子目录；仅在OpenCard-Agent子目录放入口不能覆盖当前父目录工作区。

链接由Git保存为120000模式（符号链接），不是一份复制的SKILL.md。克隆后应保留链接与项目目录的相对层级；本轮在macOS验证，未验证不支持/不保留符号链接的平台。删除项目入口不等于删除Skill源，但本轮没有删除任何已有文件。

## 实际宿主验证

使用当前桌面应用附带的codex-cli 0.169.0-alpha.11.1，其app-server本机生成的JSON Schema确认initialize和skills/list结构。通过独立stdio连接只发送：

1. initialize（clientInfo.name=opencard-skill-discovery-check、version=1.0）。
2. initialized通知。
3. skills/list（cwds为仓库根及backend，forceReload=true）。

没有创建对话或发送turn/start，没有启动第二个模型Agent，没有发出DeepSeek/OpenAI模型请求。查询只保存opencard-agent的过滤结果，不保存其他用户技能目录或描述。

| 场景 | 实际结果 |
|---|---|
| 添加链接前：仓库根/后端目录 | 均0份opencard-agent，无相关解析错误 |
| 添加链接后：仓库根/后端目录 | 均恰好1份，scope=repo、enabled=true，无相关解析错误 |
| 宿主读取内容 | 名称、description、UI名称/简述/defaultPrompt及规范源路径均正确 |
| 临时最小Git仓库 | 复制Skill源、保留相对链接、建立空backend供cwd测试后，两处同样发现1份enabled repo Skill |

临时仓库只验证发现路径可迁移，不包含完整SDK/后端依赖或重新执行卡片构建，不等于第二台电脑验收。证据：[接入前](../logs/project-skill-discovery-20261117/before-discovery.json)、[接入后](../logs/project-skill-discovery-20261117/after-discovery.json)、[临时仓库](../logs/project-skill-discovery-20261117/copied-workspace-discovery.json)、[验证范围与版本](../logs/project-skill-discovery-20261117/verification.json)。这些是实际宿主服务的返回，不是本项目自写的YAML扫描器。

未来复核时使用本机受信任的Codex可执行文件，按该版本的app-server generate-json-schema确认请求结构，再执行上述只读方法。不要用codex exec或turn/start替代发现检查；那些会开始模型任务，不在本次零调用验证范围内。

## 尚未通过的触发验证

尝试检查桌面技能选择界面时，电脑控制工具返回：`Computer Use is not allowed to use the app 'com.openai.codex' for safety reasons.` 已结束该界面操作，没有通过别的输入/截图技术绕过限制。因此“宿主发现通过”不能写成“界面触发通过”，也不能证明隐式路由或正文注入已执行。

官方文档描述CLI/IDE可用`$`或`/skills`显式选择技能、桌面可在Skills侧栏查看技能。不同界面的实际交互需在对应宿主核验；本轮没有自动发送这类提示或额外消耗模型调用。当前可供用户在支持技能提及的环境尝试：

```text
使用 $opencard-agent 核验我提供的现有交接包，报告完整性和预览覆盖范围。不要生成新任务或调用付费模型。
```

提供实际包路径，宿主应选择“已有证据核验”路线，而不是重新生成示例；若技能选择未刷新，按官方说明重新检查或重启宿主。不要将纯文本提及直接当作已经附加了Skill，需确认宿主实际选中了它。显式读取项目skills/opencard-agent/SKILL.md仍可作为手动使用方式。

## 代码与后续范围

本轮只有项目发现链接和文档/证据，没有改Python、ArkTS、Schema或Skill正文；后端测试未重复运行，最近仍为407项pytest、Ruff/Mypy通过。本轮0模型调用、0新HAP、0截图；原真实API失败、2/2预算、历史18例16 PASS/2 FAIL及其他设备/字体缺口均保留。

项目级发现接入已完成。界面/自动调用验证因上述工具限制仍待宿主内实际操作；可并行规划后续新卡片的同源预览矩阵，但不要由发现PASS推导模型生成、适配或设备运行PASS。
