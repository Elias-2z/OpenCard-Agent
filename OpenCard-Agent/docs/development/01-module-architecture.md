# 模块结构与依赖边界

## 1. 九个模块，一个代码仓库

以下是未来目标目录，当前除了占位目录和既有文件外均**未创建实现**。不移动 examples/baseline-card；它是稳定基准，生成任务写入独立 runs 目录。

```text
OpenCard-Agent/
  schemas/                         # 已有跨 Agent JSON 契约，负责人维护
  docs/design/                     # 已有产品设计与协议
  docs/development/                # 本套协作文档与提示词
  examples/baseline-card/           # 已验证基准，普通模块任务只读
  backend/
    pyproject.toml                 # M00/M01 创建；统一 Python 依赖声明
    uv.lock                        # 实际解析生成并提交，禁止手写
    .env.example                   # 变量名称与无秘密示例
    src/opencard/
      contracts/                   # M01 数据模型、内部 DTO、Protocol
      validation/                  # M02 纯校验与报告汇总策略
      artifacts/                   # M03 文件产物、事件与源码快照
      generation/                  # M04 模板、组件映射、变更应用
      execution/                   # M05 构建/预览适配器
      agents/                      # M06 LLM 适配与四种角色
      orchestration/               # M07 状态机、预算、调度、恢复
      api/                         # M08 本地 HTTP 服务
      bootstrap.py                 # 负责人接线；唯一组装具体实现的地方
    tests/
      contracts/ validation/ artifacts/ generation/
      execution/ agents/ orchestration/ api/
      integration/                 # 负责人维护跨模块验收
      fixtures/                    # M01 管理公共样例；模块私有样例放自己测试目录
  frontend/                        # M09 简单网页与 API client
  tests/                           # 已有基准/设计检查，继续保留
  scripts/                         # 已有构建脚本；新增跨模块入口由负责人维护
  runs/                            # 运行产物，后续加入忽略规则，不进入 Git
```

保留单一 Python 包，首版不拆九个 PyPI 包、不分别发布模块、不引入子模块仓库。Python 项目根为 backend；前端保留自己的依赖锁文件。路径说明均相对 OpenCard-Agent，不得把开发者用户名写进业务代码。

## 2. 责任与可独立工作范围

| 模块 | 负责 | 明确不负责 | 可否无 SDK/密钥开发 |
|---|---|---|---|
| M01 contracts | JSON 模型、内部接口、错误类型、共同样例 | 业务流程与外部 I/O | 可以 |
| M02 validation | 数据/布局/能力/需求校验，证据一致性与状态汇总 | 运行构建、调用模型、读取任意文件 | 可以，证据读取通过端口 |
| M03 artifacts | 不可变产物、hash、事件、路径隔离、快照 | 决定需求是否合理、调用 LLM | 可以，临时目录测试 |
| M04 generation | 模板生成、组件映射、受限代码变更应用、工程链检查 | 自动修改 SDK/依赖、调用 LLM、运行构建 | 可以；最终需 M05 验证 |
| M05 execution | 环境检查、真实构建、日志和产物收集、预览采集 | 判断用户意图、改源码修错 | 模拟执行层可以；真实验收需要 SDK |
| M06 agents | 模型供应商适配、角色提示词、受控候选输出 | 接受最终产物、写应用工程、决定 PASS | 可以，用 FakeModelClient |
| M07 orchestration | 状态、版本、预算、验收决策、取消与修复调度 | 拼接 ArkTS、HTTP 细节、供应商响应解析 | 可以，用全部端口替身 |
| M08 api | 请求/状态/澄清/产物 HTTP 映射 | 业务状态机、在请求线程直接编译 | 可以，用 FakeTaskService |
| M09 frontend | 输入、进度、报告、截图、下载、修改 | 直接访问 SDK/模型密钥、根据 UI 推断成功 | 可以，用 Mock HTTP |

M02 负责“规则”，M03 负责“保存事实”，M07 负责“何时检查并接受”。这三者不要相互越界。M04 的确定性生成与 M06 的代码 Agent 互补：常规布局可直接生成，确需模型的源码候选仍受相同文件所有权限制。

## 3. 依赖方向

```mermaid
flowchart TD
  FE[M09 frontend] -->|HTTP 契约| API[M08 api]
  API -->|TaskService 接口| C[M01 contracts]
  OR[M07 orchestration] -->|端口接口| C
  V[M02 validation] --> C
  A[M03 artifacts] --> C
  G[M04 generation] --> C
  E[M05 execution] --> C
  L[M06 agents] --> C
  B[bootstrap 组装] --> API
  B --> OR
  B --> V
  B --> A
  B --> G
  B --> E
  B --> L
```

M07 在运行时调用注入的具体端口对象，但源码只导入 contracts 中的协议，不导入 `generation.internal` 等实现。模块内文件如何组织由实现者决定；跨模块不能导入私有 helpers。contracts 不依赖 FastAPI、ArkTS SDK、模型 SDK 或任何业务模块。

所有公开入口集中在各模块 `__init__.py` / `service.py`；内部类型不自动变成公共接口。禁止为了方便新建一个承载全部职责的 utils.py、manager.py 或全局可变单例。少量重复私有工具不需要立刻抽成公共框架。

## 4. 三种边界

- **跨 Agent JSON**：已有 schemas/v0.1，版本和结构按既有设计管理。
- **进程内 Python**：contracts 中 Protocol/DTO，见接口文档；无需把每次函数调用包装成消息信封。
- **HTTP**：M08 发布的 API/OpenAPI 与 TS 类型，只有前后端使用。它不是 Agent message 协议的直接透传。

对外 Schema 字段仍为 camelCase；内部 Python 可用 snake_case，但必须在统一序列化层定义 alias。禁止各模块用临时字典和 `.get()` 自行推测另一层字段。

## 5. 共享文件与单一维护者

负责人维护 schemas、contracts/ports.py、contracts/internal.py、公共错误注册表、公共 fixtures、pyproject/uv.lock、bootstrap、根配置、API 契约和集成测试。模块贡献者可以提出修改，但不在自己的功能 PR 中顺手重写它们。

这是文件归属约定，不要求日常每一行代码都审批。任务卡明确授权某共享文件后，实现者可以按授权修改；不能因规则反复向用户确认已授权内容。

## 6. 进一步拆分的触发条件

只有实际出现独立部署、多人高并发构建、不同安全域或版本发布需求时，才考虑将 execution 变成独立 worker 服务。届时保留 BuildRunner/PreviewRunner 端口，用网络实现替换本机实现。现阶段跨电脑协作通过 Git 分支与契约实现，不通过暴露本机 SDK 服务实现。
