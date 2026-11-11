# OpenCard Agent 后端：第一批可运行代码

需要 Python 3.11 和 uv；无需鸿蒙 SDK、模型密钥或数据库。

```sh
cd OpenCard-Agent/backend
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked ruff check src tests
uv run --locked mypy src
uv run --locked opencard card-spec ../schemas/examples/v0.1/card-spec.json
```

首次同步会下载本项目依赖到 .venv；版本固定在 uv.lock，不修改全局Python环境。

## 当前实现

- 11份原始Schema中的10种独立契约（common是引用库）可离线结构校验。
- CardSpec、LayoutSpec、CapabilityProfile、TaskRequest返回Pydantic强类型对象；其他类型暂返回经过Schema校验的JSON结构。
- 严格JSON入口拒绝重复键、NaN/Infinity、非法UTF-8、超过2MiB输入和超过64层嵌套。
- 稳定UTF-8序列化，以及opencard命令行检查入口。
- `check_layout_coverage`：尺寸集合、实际字段绑定、进度字段顺序、必需信息、容器假覆盖和省略规则。
- 28项离线测试，Ruff与Mypy检查通过。

## 公开入口与范围

`opencard.contracts.parse_contract(kind, raw, schema_dir=None)`：kind使用Schema文件名前缀，例如card-spec；可显式注入Schema目录。默认从已安装wheel内资源或源码相对位置读取，不依赖当前工作目录。不为解析引用联网。

`serialize_contract(value)` 按实际字节生成可哈希JSON；它不接受/登记正式产物，不证明语义合法。

`opencard.validation.check_layout_coverage(layout, card)` 返回CoverageIssue列表。它是M02局部纯函数，不是完整check_layout；尚未实现能力准入、全部字段/派生语义、资产安全、源码与证据核验。不要将其空错误列表直接当产品PASS。

## 后续开发

M01仍需补全消息及其他产物的强类型入口、公共Issue/CheckResult与内部Protocol/DTO；这些接口尚未冻结为代码，其他模块不可假设已存在。接着补齐M02、M03存储，再推进工程生成与真实构建链。

没有实现API服务、LLM调用、工程自动生成或修复循环。本次测试不代表新卡片编译/预览通过。设计与分工见[开发指南](../docs/development/README.md)。
