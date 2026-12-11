# 契约与首批端口实现记录

日期：2026-11-11。范围：M01继续实现、M02诊断统一，不代表全部M00/M01工作结束。

## 当前可供协作者使用

- parse_contract：10种独立契约均返回Pydantic模型，不再回退到未类型化JSON；原有Schema仍先执行。
- messages.Message：RootModel包装按kind判别的六类消息，.root访问具体信封，JSON输出没有多余root层。
- internal.CheckResult、PortError、make_issue：统一诊断结构，稳定fingerprint，不虚构工具证据。
- internal.ArtifactDraft、StoredArtifact、RuntimeContext：M03首批存储参数。
- ports.ArtifactStore：put_proposed、read_verified、set_decision；只有接口，没有存储行为实现。
- check_layout_coverage返回公共Issue列表；其余布局校验范围不扩大。

所有具体产物模型可从contracts对应子模块导入；包入口导出常用模型。结构解析不代表角色授权、能力准入、证据真实性或完整跨文档语义检查，这些门禁尚待实现。

RuntimeContext当前仅task_id/request_id/input_revision/task_root。设计文档里执行阶段的deadline/cancellation、事件及其他端口是后续任务，不应现在导入不存在的符号。公共接口有变更时同步任务基准和调用方。

## 实际检查

- pytest：54 passed。
- Ruff：All checks passed。
- Mypy：13个源码文件通过。
- uv build --wheel：成功。
- wheel解包到临时目录，在仓库外以隔离Python进程加载：11份Schema存在，CardSpec强类型解析成功。

没有新增运行依赖，没有变更JSON Schema协议版本，没有修改基准卡片，没有运行LLM、真实HAP构建或预览。

下一项可独立分配任务是M03安全产物读写：实现ArtifactStore前三个方法，使用临时目录测试路径隔离、hash、原子写和决策状态；事件追加/恢复另开任务。
