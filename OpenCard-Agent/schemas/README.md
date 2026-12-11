# OpenCard Agent 结构化契约

版本：0.1.0。10种独立契约已接入后端Pydantic及离线Schema校验，但不是所有协议都已有完整运行时执行。先阅读 [设计入口](../docs/design/README.md)。规范文件使用 JSON Schema Draft 2020-12，`$id` 的 opencard.local 是本地解析的标识，不是需要访问的网站。

2026-11-12的文档计划0.2不是协议升级。本轮不修改Schema/fixtures，三规格可表达不代表当前生成器支持。目标显示条件、适配案例与报告的拟议类型需先经[代码调整计划A0/A1](../docs/development/08-adaptation-code-change-plan.md)决定归属及兼容策略，不能直接塞入0.1.0严格载荷。

## 文件映射

| Schema | 用途 | 产生/维护者 |
|---|---|---|
| common | 公共 ArtifactRef/ID/路径/状态定义 | 维护者 |
| task-request | 用户请求、目标级别、模式、预算 | 编排器 |
| capability-profile | SDK 与本机已验证/候选能力 | 维护者/程序 |
| card-spec | 数据、用户意图、信息层级、验收项 | 需求 Agent |
| layout-spec | 各尺寸语义组件树 | 布局 Agent |
| source-manifest | 构建输入文件与 hash | 编排器 |
| code-change-set | 带前置 hash 的受控文件变更 | 代码 Agent |
| validation-report | 分门禁状态、真实工具与预览证据 | 程序/工具 |
| repair-proposal | 有证据的诊断和修复分派 | 修复 Agent |
| change-request | 自然语言修改解析后的受限 JSON Patch | 需求/布局角色提出，编排器执行 |
| message | 调度、结果、澄清、错误、决策、取消信封 | 编排器包装 |

Schema 主要校验结构；跨产物 ID、类型绑定、角色权限、能力、需求覆盖、证据真实性由 [语义规则](../docs/design/05-implementation-acceptance.md) 约束。不要将 `ajv.validate()==true` 当成任务可执行或卡片正确。

## 示例与验证

`examples/v0.1/index.json` 登记结构正例和预期失败反例。所有示例属于 **fixture**，不是模型执行记录、不是新卡片构建结果、不是用户数据。`“positive”` 仅指对应 Schema 合法。

- card-spec / layout-spec：读书数据的完整三尺寸设计表达；高级组件仍是 candidate。
- capability-profile：基于已验证基线描述当前能力；evidencePaths 相对项目根目录。
- task-request：明确 development 模式的虚构研发请求，不能当作用户对真实运行的授权。
- source-manifest：读取当前基准文件形成的源码快照，仅用于演示变更前置条件。
- code-change-set：有意只改文本的结构正例；缺少进度与多尺寸实现，必须被未来需求/布局一致性门禁拒绝。它说明“文件变更结构正确”不代表“代码完成设计”。本轮没有应用该变更。
- validation-report：读书工程的 build/preview/device 均 NOT_RUN。
- validation-failure-fixture / repair-proposal：对应 invalid-missing-required 反例的协议示例，不冒充实际编译失败。
- message-*：各类信封独立例子；不是按照文件名排序即可重放的完整真实会话。message-decision 示例使用 reject，避免把候选设计描述成已通过实际验收。
- change-request：修改强调色的前置条件与操作。

所有 ArtifactRef.path 相对本示例目录；hash 对应文件实际字节。编辑示例必须同时更新引用 hash。生产环境应由产物登记器完成，不手工维护。

校验命令（复用已安装 DevEco Studio 的 Ajv 8.18.0，不安装新依赖）：

```sh
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/validate_design_contracts.cjs
```

其他机器可提供 `OPENCARD_AJV2020_MODULE` 指向已安装的 Ajv 8 的 `dist/2020.js`。脚本只读取 Schema/示例，输出检查结果；不调用模型、不启动构建或预览、不写入应用工程。

格式正确的 Schema、实例正反例与局部语义验证已执行；具体范围见 [设计验证报告](../docs/design/validation-report.md)。后端已有Pydantic与Schema一致性检查；新增字段/版本须继续同步模型、Schema、样例和语义测试。
