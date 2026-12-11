# OpenCard Agent

基于多 Agent 的自然语言生成 OpenHarmony 服务卡片项目。

**第一次参与试跑？** 从[同门试跑指南](OpenCard-Agent/docs/collaborator-quickstart.md)开始，里面有下载项、复制即可运行的命令、验收标准和反馈模板。 本轮适配测试可直接把 [TEST.md](TEST.md) 交给 AI 助手，让它实跑并生成反馈。

主要工程位于 [OpenCard-Agent/](OpenCard-Agent/README.md)，保留本地已有目录结构。

- [可运行后端与检查命令](OpenCard-Agent/backend/README.md)
- [架构和 Agent 协议](OpenCard-Agent/docs/design/README.md)
- [模块分工与开发顺序](OpenCard-Agent/docs/development/README.md)
- [真实构建基准工程](OpenCard-Agent/examples/baseline-card/)

当前工作流已通过真实 DeepSeek 生成、OpenHarmony SDK 编译和旅行卡六视口人工预览。旅行卡与学习卡长文本恢复都可用固定响应复现，无需模型密钥。[演示与复现说明](OpenCard-Agent/workflows/card-generation/demos.md)

[第一份生成卡片源码](OpenCard-Agent/examples/generated-study-card/)已真实编译通过；[复现方式与证据](OpenCard-Agent/docs/development/generator-report.md)。
