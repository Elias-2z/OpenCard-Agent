# 设计契约验证报告

日期：2026-11-11。结论：**PASS（限定为本轮实际执行的规范校验）**。

## 实际执行

```sh
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/validate_design_contracts.cjs
```

使用本机已安装的 Ajv 8.18.0，Draft 2020-12、strict 模式；strictRequired=false 仅允许在条件子 Schema 中引用外层已声明字段，没有关闭 required 或未知字段检查。未下载或安装新依赖。

- 11 份 Schema：元 Schema 校验和编译通过，本地解析全部引用。
- 16 个结构正例：按各自 Schema 校验通过。
- 27 处 ArtifactRef：路径受本示例目录限制，引用文件实际 SHA-256 一致。
- 读书 LayoutSpec：尺寸集合、节点 ID、绑定、必需信息与省略记录的局部语义校验通过。
- 7 个反例：未知字段、未知组件、必需信息遗漏、绑定不存在、伪造构建 PASS、尺寸缺失、重复节点 ID，均在指定层被拒绝。

原始机器结果：[design-contract-validation-20261111.json](../logs/design-contract-validation-20261111.json)。

## 修正与边界

首次严格编译 Schema 发现条件分支的 minItems 未重复声明 array 类型；已补充并重新运行，最终退出码 0。未来程序必须实现文档列出的 S01～S14 全部语义规则；当前校验器并非完整运行器。

“结构正例”不保证生产语义全部成立：例如 code-change-set 明确只演示文本变更，其需求覆盖不足，应被未来完整业务门禁拒绝；profile 中候选能力也不代表已验证。失败报告/修复示例是协议测试数据，不是实际编译记录。

本轮没有模型调用、产品代码生成执行、ArkTS 构建、截图或设备操作。没有修改 baseline-card 业务源码；既有实际编译和预览结论仍以原构建/预览报告为准。
