# 为 OpenCard Agent 贡献

OpenCard Agent 是北京工业大学课题组的 OpenHarmony 年度课题项目。欢迎提交可复现的问题报告、文档改进和组件建议。源码的开源许可正在确认，请遵循当前仓库访问权限，并仅提交你有权贡献的内容。

## 提交问题

选择一个最小复现，说明预期和实际结果，附上对应代码版本。若问题涉及卡片外观，请注明 2×2、2×4 或 4×4，并区分 SDK Previewer、手机模拟器与实际硬件。工具链问题可同时提供 SDK 和 DevEco 版本、构建命令与脱敏日志。用合成示例替换私有需求、账号数据、签名证书和服务地址。

## 本地开发

从默认分支创建工作分支，把一次 PR 聚焦在一个可复核的改动。后端使用 Python 3.11 和 uv。可在 `OpenCard-Agent/backend` 运行：

```sh
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked ruff check src tests
uv run --locked mypy src
```

涉及协议、布局、卡片组件或原生客户端时，请说明兼容性与影响的规格。涉及真实 SDK、预览或真机的检查应分别报告执行条件和结果。可参考[本地工作流](OpenCard-Agent/workflows/card-generation/README.md)和[开发文档](OpenCard-Agent/docs/development/)准备复现。纯文档变更检查相对链接、图片、命令和所引用事实。

## 提交 PR

写清变更目的、关键设计选择和验证结果。视觉变更附上同规格、同视口的前后对照。素材须注明来源和许可，截图优先用项目自制的合成示例。请通过现有团队联系渠道私下报告安全问题，并在公开讨论前去除敏感内容。
