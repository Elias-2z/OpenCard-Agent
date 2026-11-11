# 模块验收、替身与集成测试

## 1. 三类结论不要混淆

1. 模块测试PASS：证明当前实现满足指定离线用例。
2. 集成测试PASS：证明模块按固定接口可以衔接，可能使用Fake外部依赖。
3. 产品验证PASS：真实构建/真实预览等门禁有本轮证据。

前两项通过不会自动产生第三项。FakeBuildRunner可以用于测试“构建通过后状态如何转移”，但它的结果不能被生产证据登记器接受。

## 2. 测试分层

| 层级 | 重点 | 外部依赖 |
|---|---|---|
| 契约 | Schema、Python模型、别名、序列化、正反例 | 无 |
| 单模块 | 本模块正常/错误/边界行为 | 临时目录或注入Fake |
| 端口一致性 | 同一组行为约束对Fake和真实适配器成立 | 真实适配器按条件运行 |
| 离线集成 | 版本、引用、状态、修复上限、取消、幂等 | 不联网、不启动SDK |
| 真实LLM | 供应商输出/超时/usage | 明确授权的密钥和预算 |
| 真实构建 | 新工程与HAP、日志、目标版本 | SDK工具链 |
| 真实预览 | 源快照与实际截图绑定 | Previewer或明确目标设备 |

后续pytest登记 `requires_sdk`、`requires_model`、`requires_previewer`，未知marker作为配置错误。标记是选择测试的方法，不是自动安装工具的授权。[pytest官方说明](https://docs.pytest.org/en/stable/how-to/mark.html)

日常无工具机器可以明确skip对应测试并报告数量；发布/里程碑在承担真实验收的机器上运行时，缺少必需依赖必须失败或BLOCKED，不能因整组skip而发绿色发布结论。

## 3. 公共样例策略

已有schemas/examples/v0.1主要验证结构，包含候选能力和有意不完整的代码变更。**它们不能全部作为端到端成功样例。** M01必须另外建立 `backend/tests/fixtures/smoke_static_2x2/`，覆盖CardSpec/LayoutSpec/Profile、数据、模板及必要引用，全部语义与当前实现能力一致。

Fake产物使用固定虚构数据、临时时间、明确test来源，不嵌入真实凭据。公共fixture由一个owner维护，更新时同步所有引用hash。模块私有反例放自己测试目录。

Golden测试应比较有意义的规范化输出：生成的注册链、资源键、布局结构、必需文本和绑定；不把构建时间戳、随机ID或整个ZIP字节一致当作必要标准。对所有Node/属性做模板逐字镜像测试会掩盖真实问题，应加行为/失败检查。

## 4. 各模块最低测试要求

| 模块 | 必须覆盖 |
|---|---|
| M01 | 未知键、重复JSON键、bool误当int、别名往返、NaN、大小限制 |
| M02 | 缺字段、错误类型、重复ID、尺寸缺失、错误绑定、必需信息假覆盖/被省略 |
| M03 | hash不匹配、重复写入、路径穿越、符号链接越界、事件半行、临时写入失败 |
| M04 | 数据文字转义、注册引用完整、禁止修改路径、两个文件之一hash不符整批拒绝、基准不变 |
| M05 | 缺工具、退出非零、退出0无新HAP、旧产物、超时、取消和日志保留 |
| M06 | 正常JSON、截断/拒绝/错误JSON、供应商异常、预算内重试、密钥不入日志 |
| M07 | 正常链、需要澄清、迟到结果、幂等冲突、修复上限、取消/恢复、预算不被重置 |
| M08 | 参数验证、状态映射、请求归属、ID下载而非路径下载、409/422与任务FAIL区别 |
| M09 | 运行/失败/阻塞/待澄清/未运行显示、旧请求数据、空结果、真实/示意预览区分 |

M03符号链接测试在平台能力不足时可明确skip，但至少一台支持的验收机器要执行；不能捕获异常后无条件return使测试假通过。

## 5. 第一条纵向集成链

固定合法2×2输入 → M02校验 → M04新目录生成 → M03源码manifest → M05实际assembleHap → M03日志/HAP登记 → M02报告汇总。

必须断言：原基准目录内容未变；输出包含form扩展/profile/ArkTS卡片入口；工具真实退出0；HAP属于本轮；目标OpenHarmony/API正确；source_build级别PASS但preview/device仍明确NOT_RUN。

再接M06自然语言候选和M07状态机，不要一开始用四个FakeAgent、FakeBuild、FakePreview拼出全绿界面当成真实链路。

## 6. 多电脑验收报告格式

```text
Task ID / commit SHA / contract version：
OS / architecture / Python / Node / relevant tools：
Checks executed（原始命令和退出码）：
Offline unit / integration result：
Real model result：PASS / FAIL / BLOCKED / NOT_RUN
Real build result：PASS / FAIL / BLOCKED / NOT_RUN
Real preview result：PASS / FAIL / BLOCKED / NOT_RUN
Skipped checks and reason：
Source manifest / log / artifact references：
Known limitations / follow-up owner：
```

只有SDK机器的结果可以补齐HAP构建证据；Core机器的模块通过不需要等待每个PR都跑完整截图，但合并相关生成/执行变化前或对应里程碑必须补验。

## 7. CI的渐进路线

本轮不创建CI。后续G0先提供统一离线命令；团队接入代码托管后让通用CI跑契约/模块/离线集成。没有授权SDK和可靠图形环境时不强行在公共CI上模拟“真实鸿蒙构建”。真实验收先由指定本机执行，保留可重复命令与证据，未来再评估专用runner。

最终是否完成以门禁与证据为准，不设置任意覆盖率数字替代关键行为测试。轻量文档/命名修改只检查链接或受影响契约，不要求每次全量编译。
