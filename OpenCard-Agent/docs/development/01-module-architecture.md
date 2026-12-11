# 模块结构与依赖边界

当前交付目标是[卡片生成与适配工作流](../project-direction.md)。A0～A6表示开发顺序，M01～M09表示模块归属，两者不冲突。

## 1. 九个模块，一个代码仓库

更新：2026-11-12。继续沿用九模块归属，新增适配职责，不重建工程。下图混合现有目录与目标位置：contracts、validation、artifacts、generation、execution、agents、orchestration已有实现；api/frontend仍待开发。实际模块状态以代码和[进度](../PROGRESS.md)为准。基准只读，生成任务写独立工作目录。

```text
OpenCard-Agent/
  schemas/                         # 已有跨 Agent JSON 契约，负责人维护
  docs/design/                     # 已有产品设计与协议
  docs/development/                # 本套协作文档与提示词
  examples/baseline-card/           # 已验证基准，普通模块任务只读
  backend/
    pyproject.toml                 # 已有；统一 Python 依赖声明
    uv.lock                        # 实际解析生成并提交，禁止手写
    .env.example                   # 变量名称与无秘密示例
    src/opencard/
      contracts/                   # M01 数据模型、内部 DTO、Protocol
      validation/                  # M02 纯校验与报告汇总策略
      artifacts/                   # M03 文件产物、事件与源码快照
      generation/                  # M04 模板、组件映射、变更应用
      execution/                   # M05 构建/预览适配器
      agents/                      # M06 已有供应商与需求/布局两角色
      orchestration/               # M07 状态机、预算、调度、恢复
      api/                         # M08 目标目录；尚未实现，暂缓
      bootstrap.py                 # 已有固定输入组合入口；另有模型/任务CLI
    tests/
      contracts/ validation/ artifacts/ generation/
      execution/ agents/ orchestration/ api/
      integration/                 # 负责人维护跨模块验收
      fixtures/                    # M01 管理公共样例；模块私有样例放自己测试目录
  frontend/                        # M09 占位；可选网页，暂缓
  tests/                           # 已有基准/设计检查，继续保留
  scripts/                         # 已有构建脚本；新增跨模块入口由负责人维护
  runs/                            # 本地运行产物，已忽略，不进入 Git
```

保留单一 Python 包，首版不拆九个 PyPI 包、不分别发布模块、不引入子模块仓库。Python 项目根为 backend；未来如启动前端，再冻结其依赖和锁文件。路径说明均相对 OpenCard-Agent，不得把开发者用户名写进业务代码。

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

M02 负责“规则”，M03 负责“保存事实”，M07 负责“何时检查并接受”。这三者不要相互越界。当前M04确定性生成与M06需求/布局角色构成主链。代码Agent尚未实现；后续确需模型源码候选时仍受相同文件所有权限制。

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

上图是目标依赖方向；现有任务服务/组合入口仍有对公开具体实现的接线，不宣称已完全符合依赖倒置。新增适配逻辑优先通过contracts端口注入；不为本次适配进行无关的全仓重构，不导入 `generation.internal` 等私有实现。模块内文件如何组织由实现者决定；跨模块不能导入私有 helpers。contracts 不依赖 FastAPI、ArkTS SDK、模型 SDK 或任何业务模块。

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

## 7. 适配职责如何落入现有模块

| 职责 | 归属 | 独立开发边界 |
|---|---|---|
| 显示目标/案例/观察接口 | M01 | A0先冻结；A1实现兼容，不复制CardSpec |
| 必需信息、规格集合、适配结果汇总 | M02 | 纯规则，以带来源的观察为输入 |
| 多规格布局映射、空间和文字策略 | M04 | 固定输入生成，不自行推断平台能力 |
| 实际视口探测、构建/预览采集 | M05 | 提供工具事实，不自定业务通过标准 |
| 基于目标的信息组织与布局候选 | M06 | 同一目标上下文和预算，不写执行证据 |
| 案例矩阵、调度、状态和交付 | M07 | 复用任务服务，区分构建与适配完成 |
| 保存截图/报告及不可变引用 | M03 | 复用登记机制，新增类型按契约演进 |
| Skill/CLI封装 | 组合入口 | 薄调用层，不新建第十个业务服务 |

具体文件与验收见[代码调整计划](08-adaptation-code-change-plan.md)。HTTP/网页不是适配模块之间的通信前提。
