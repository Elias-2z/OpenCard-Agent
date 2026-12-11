# OpenCard Agent

基于多 Agent 的自然语言生成 OpenHarmony 服务卡片项目。

主要工程位于 [OpenCard-Agent/](OpenCard-Agent/README.md)，保留本地已有目录结构。

- [可运行后端与检查命令](OpenCard-Agent/backend/README.md)
- [架构和 Agent 协议](OpenCard-Agent/docs/design/README.md)
- [模块分工与开发顺序](OpenCard-Agent/docs/development/README.md)
- [真实构建基准工程](OpenCard-Agent/examples/baseline-card/)

当前后端实现契约解析、产物/事件存储及首版确定性卡片生成器，已实现DeepSeek适配器和两个角色，真实API因缺密钥待验证；尚无网页。基准2×2卡片已有独立的真实编译和实际预览证据。SDK、安装包、虚拟环境、本机配置、签名和许可全文不上传。

[第一份生成卡片源码](OpenCard-Agent/examples/generated-study-card/)已真实编译通过；[复现方式与证据](OpenCard-Agent/docs/development/generator-report.md)。
