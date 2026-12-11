# M06：DeepSeek 适配器与需求/布局 Agent

日期：2026-11-11。**真实 DeepSeek API 两角色调用通过，生成工程的 OpenHarmony API20 实际编译 PASS；新卡片预览 NOT_RUN。**

## 实现范围

- `contracts.model` 定义ModelRequest/ModelResponse/ModelAttempt与ModelClient协议，`contracts.ports`重导出ModelClient。
- `agents.DeepSeekClient` 调用官方 `https://api.deepseek.com/chat/completions`；使用HTTPX，不依赖OpenAI SDK。
- `agents.AgentRunner` 实现requirements、layout两种角色和不同提示词；其余角色尚未实现。
- `opencard.model_flow` 串行执行需求候选→布局候选→本地Schema/已实现能力检查→确定性工程生成→可选真实构建。
- 当前能力仍为2×2、Column/Text、非nullable字符串快照，不因接入模型自动获得其他组件/交互/数据接口。

这是可运行的线性组合入口，不是完整M07编排器。暂未接入ArtifactStore接受状态、消息信封调度、状态重放、自然语言修改或自动修复循环。

## 本机配置与运行

在**运行CLI的同一终端**配置环境变量。密钥只在本机填写，不发送到聊天/PR，不提交GitHub：

```sh
export DEEPSEEK_API_KEY='在本机填写自己的密钥'
export DEEPSEEK_MODEL='deepseek-flash'
```

backend/.env.example仅说明变量名称；CLI不自动读取.env。不要误以为在另一个终端export会改变当前Codex进程的环境。

在项目根OpenCard-Agent下先安装锁定依赖：

```sh
cd backend
uv sync --locked --group dev
cd ..
```

只生成源码（不要求SDK）：

```sh
backend/.venv/bin/python -m opencard.model_flow \
  --description '做一张暖色学习任务卡，显示完成数据库实验，周五20:00截止' \
  --profile backend/tests/fixtures/smoke_static_2x2/profile.json \
  --template examples/baseline-card \
  --template-manifest schemas/examples/v0.1/source-manifest.json \
  --output runs/deepseek-first \
  --max-calls 4
```

需要生成后实际编译时，在同一命令追加：

```sh
--build \
--deveco-contents /Applications/DevEco-Studio.app/Contents \
--sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

输出目录必须不存在。默认model可通过环境变量或`--model`设置，不写死到业务协议。当前官方文档列deepseek-flash和deepseek-v4-pro，模型与参数仍应以实际官方账户可用情况为准。

## 输出与状态

输出包含用户原文、profile、CardSpec、LayoutSpec、source-manifest和完整source工程，以及model-flow-report.json；有build时额外产生独立构建工作目录、原始日志与build-report.json。model-attempts.json记录实际HTTP尝试，不写API Key、请求头、供应商原始错误体或reasoning_content。

卡片标识由程序按本次输出任务分配，引用/hash/revision等元数据也由程序注入；模型若输出这些保留字段会被拒绝。这样不同输出任务不会都使用相同应用包名。

- GENERATED：源码生成完成，build_status=NOT_RUN，不是编译PASS。
- PASS：请求了build且真实构建门禁通过，仍不代表已预览。
- WAITING_INPUT：返回最多3个结构化澄清问题，不继续生成；当前需用户补充描述后用新目录重新运行，尚无自动恢复会话。
- FAIL：模型结构/能力/引用或布局检查失败，不通过放宽Schema修复。
- BLOCKED：认证、余额、环境、网络、超时、预算等阻塞。

CLI退出码：GENERATED/PASS=0、FAIL=1、BLOCKED=2、WAITING_INPUT=3。preview_status始终NOT_RUN；尚未接线预览器。

model_calls列已成功返回候选/澄清的角色摘要；model-attempts列所有已发起HTTP尝试，包括失败尝试。因此model_calls为空不能独自证明没有API调用。缺密钥时在CLI启动阶段退出，没有发起HTTP请求。

## 结构、预算与异常

JSON输出模式只保证格式方向，不等于符合我们的Schema。空白content、截断finish_reason、代码围栏、重复JSON键、超大响应、未知字段、错误绑定和模型篡改元数据都会失败。卡片不支持的必需能力由提示词要求澄清，且本地能力检查仍强制拒绝不支持的生成；自然语言理解是否准确仍需真实模型及人工评测。

默认全流程最多4次HTTP调用，每个角色最多2次尝试，每次max_tokens=4096、角色请求总超时90秒。预算在请求前扣减，失败也计入；不是按人民币设置的费用上限。只有供应商实际返回的usage会被记录，缺失时为null，不推测费用或token。

只对明确429/500/503响应做有界重试，并遵守可解析Retry-After与剩余期限；401/402/400/422和重定向不重试。网络/超时中断可能已经计费，默认不自动重发。无自动提高模型等级或预算。可取消HTTP等待和重试退避；取消客户端等待不保证服务端不再执行或计费。

地址固定为官方HTTPS端点且禁止跟随重定向，不接受模型指定URL/工具/命令。用户数据仅作为需求文本和已检查的CardSpec发送，不自动上传整个工程或本机文件。

## 实际验证

- 176项测试通过，Ruff通过，Mypy对33个源码文件通过。
- HTTPX MockTransport验证请求参数、认证头、JSON模式、token usage、401/402/429/503、预算、网络中断、空白/截断/超大响应、取消与超时。
- 模拟DeepSeek响应通过真实适配器、两个角色和真实确定性生成器，产生完整卡片工程；结果明确execution_kind=test，build/preview NOT_RUN。
- 验证元数据篡改、重复澄清ID、非法JSON、缺字段、不支持尺寸和错误字段绑定均不会进入成功源码路径。
- wheel构建并在仓库外验证角色示例和原始Schema可读取；后续代码调整均通过完整测试。
- [真实API入口检查](../logs/deepseek-live-check-20261111.json)：BLOCKED/MISSING_API_KEY，退出2，real_api_executed=false。

### 首次真实端到端测试（19:52）

用户授权后，通过官方端点调用 `deepseek-flash`，关闭思考，整个流程最多2次请求。密钥仅保存在本次Python进程中的客户端对象，没有写入文件、环境变量或构建子进程。

输入：暖色2×2静态学习任务卡，标题“本周学习”，任务“完成数据库实验”，截止“周五20:00”。

| 阶段 | 实际结果 | 输入 / 输出 tokens |
| --- | --- | --- |
| requirements | SUCCEEDED，一次HTTP调用 | 2808 / 337 |
| layout | SUCCEEDED，一次HTTP调用 | 4149 / 254 |
| Schema与确定性生成 | 通过 | — |
| OpenHarmony真实构建 | PASS，编译执行、退出码0，3710ms | — |
| 新卡片预览/设备运行 | NOT_RUN | — |

供应商返回模型名为 `deepseek-flash`，共6957输入tokens、591输出tokens、7548总tokens。费用未查询，不推算人民币金额。没有触发重试或自动修复；本次单例成功不代表所有自然语言描述均可成功。

证据保存在 [本次记录目录](../logs/deepseek-live-20261111-195237/model-flow-report.json)，包括两次真实调用审计、CardSpec/LayoutSpec/profile、源码manifest、实际构建报告和原始构建日志。此前缺密钥记录仍保留为历史检查结果。

完整源码位于本机 `runs/deepseek-live-20261111-195237/source/`，构建副本与unsigned HAP在该次运行的build目录；runs不提交Git。构建确认SDK五组件6.0.0.47、Node18.20.1、Java21.0.8、Hvigor6.23.7，HAP SHA-256为 `ba904a347b55858bcc707e34ecd8336f4cf52d9257543f34956b9dd4d6aefb89`。

## 官方依据（核对日期同上）

- [首次API调用](https://api-docs.deepseek.com/)：端点、模型标识和认证。
- [Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)：消息和返回格式。
- [JSON输出](https://api-docs.deepseek.com/guides/json_mode/)：json_object及空白输出处理。
- [错误码](https://api-docs.deepseek.com/quick_start/error_codes/)：认证、余额、限流和服务错误。

下一步：预览本次真实模型生成的卡片，再扩充自然语言评测样本；完整M07编排与有限修复循环尚未实现。
