# 全局节点ID提示修正与前置诊断

日期：2026-11-17。依据[真实DeepSeek试验](deepseek-course-live-report.md)，修正角色提示/示例与LayoutSpec全局唯一规则之间的不一致。本轮没有请求模型、生成新HAP或改变历史失败状态。

## 修改

角色提示明确全部变体的节点ID全局唯一，并建议尺寸前缀。实际发送给模型的示例构造在复制变体时，为所有容器和叶节点添加v2x2_/v2x4_/v4x4_前缀；不只改提示文字。要求用户候选全局唯一，但没有在接收候选时自动改名，原来合法的无前缀ID仍可接受。

新增共享check_layout_identity，按变体及子节点顺序遍历，重复项产生DUPLICATE_NODE_ID Issue，location指向重复定义的/id，message指明节点名与首次定义位置，fingerprint可稳定复核。覆盖容器和叶节点、同变体和跨变体冲突。原coverage入口包含此检查；角色解析通过结构校验后，先检查身份，再进入原覆盖/主题门禁。生成器既有全局唯一和节点/深度限制继续保留，没有扩大能力或放宽接收规则。

遇到身份错误时，角色通过内部LayoutIdentityError返回结构化诊断。model_flow保存layout-id-diagnostics.json，并沿原on_artifact接口登记接受的raw_log，随后返回FAIL/DUPLICATE_NODE_ID。持久任务为FAILED，保留已消费调用预算，未进入容量分析，不接受布局或发布源码/HAP，不自动重试。报告不是外部ValidationReport，也不改变schemas/v0.1或任务协议版本。

诊断可通过get列出的raw_log引用，用原export命令按其artifactId/revision读出。不要将接受诊断日志理解为接受了错误布局。通用结构/绑定错误仍走原错误路径，本轮只给节点身份冲突增加定位。

## 验证

407项pytest、Ruff、Mypy（61个源码文件）通过，见[原始检查日志](../logs/layout-id-validation-20261117/code-checks.json)。新增12项用例涵盖：

- 保存的真实错误响应准确定位10个冲突、稳定指纹、检查不修改候选。
- 同层叶节点、跨尺寸根节点和嵌套容器重复ID；coverage也拒绝同样冲突。
- 既有合法三规格和独立人工修正布局保持可接受。
- 实际提示中的候选示例通过角色解析，再进入确定性生成器，覆盖2×2、仅2×4、全部三规格，实际生成注册集合匹配。
- 角色错误包含具体位置、不修改响应、不重试。
- 保存的真实响应以本地测试响应进入完整持久任务，失败前置、诊断正式登记/读取、预算不重置、无布局/源码/HAP发布。

此外，使用真实试验中保存的CardSpec和原布局候选，剔除程序拥有的元数据后，经本地ReplayClient（execution_kind=test）进入独立runs/layout-id-validation-20261117任务。结果FAILED/DUPLICATE_NODE_ID，检测10个位置，诊断在M03接受后按原读接口核对一致。没有创建source或text-capacity文件，重申没有新编译或付费API。见[回放任务](../logs/layout-id-validation-20261117/replay-task.json)、[诊断](../logs/layout-id-validation-20261117/diagnostics.json)、[输入哈希与接受引用](../logs/layout-id-validation-20261117/replay-verification.json)。

本轮修正的是提示与接受规则、诊断位置，不能把旧的错误响应回放判成成功。原真实请求req_3334c2f01ed243bcb52b28e79299a9cf仍FAILED/INVALID_LAYOUT；原两次真实调用及11052 tokens记录不变。此前独立ID修正版的真实编译和单视口查看仍属此前证据。

## 范围与后续

本轮0次付费API、0次新HAP构建、0次截图；未修改ArkTS模板、字号策略、SDK门禁、模型预算或公共Schema。完整回归通过不证明真实模型在新提示下必然返回正确ID；新一轮真实API验证需要明确的新预算与新请求，不消耗或重置旧请求。

已完成真实测试报告要求的本轮代码修改。接续仍按适配/工作流主线：宿主实际载入/触发验收、后续新请求的真实生成与同源视觉矩阵分别记录；历史18例仍16 PASS/2 FAIL，2×2长文本问题和其他设备/字体条件不因本修正通过。
