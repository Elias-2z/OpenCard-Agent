# 作品继续编辑与版本记录：实现报告

日期：2026-12-10。分支：`codex/peer-windows`。状态：**仅后端契约与 CLI 层实现并离线验收**；不含账号、云服务、HTTP 或网页。

## 1. 范围与边界

实现「打开旧作品 → 修改需求 → 重新生成 → 对照不同版本，且不覆盖旧作品」的最小纵向切片。按[项目方向](../project-direction.md)与[开发顺序](03-roadmap.md)的暂缓清单，本轮不引入登录、云盘、网页入口，也不做自动续跑（resume）：修改只是**显式新建一个版本**，模型调用仍按新任务的独立预算执行。

## 2. 数据模型

| 概念 | 位置 | 说明 |
|---|---|---|
| `ModifyCommand` | `contracts/tasks.py` | 只含新描述、幂等键与本次预算；尺寸、显示目标、交付级别强制继承父请求 |
| `TaskView.modify_of_request_id` | `contracts/tasks.py` | 版本父链；与既有 `retry_of_request_id`（容量重试）区分 |
| `TaskView.version` | `contracts/tasks.py` | 展示用序号，根作品为 1；旧记录缺省按 1 读取 |
| `VersionNode` / `VersionChain` | `contracts/versioning.py` | 版本链输出，`relation` 为 `root`/`modify`/`retry` |
| `ArtifactDifference` / `VersionComparison` | `contracts/versioning.py` | 逐产物对照：`same`/`changed`/`only_left`/`only_right` |
| 结构差异 | `orchestration/versions.py` | 有界 JSON 指针式 diff，最多 200 条，键排序稳定 |

这些是**新增的服务输出**，不改变 CardSpec/LayoutSpec 字段，也没有提升 JSON Schema 版本。

## 3. 不变量

- **父作品不可变**：父请求目录、产物登记库、已接受载荷一律不写；新版本是独立 request、独立目录、独立 SQLite 登记库。
- **不允许静默扩大范围**：尺寸与显示目标继承父命令，修改只能改文字与本次预算。
- **不重放付费工作**：`modify` 只登记任务，`advance` 才执行；预算按新任务预留，不继承、不重置父任务已用额度。
- **只有可继续的作品能改**：父请求须为终端且未取消（`COMPLETED` 或 `BLOCKED_ENVIRONMENT`），并且已有被接受的 `card_spec`、`layout_spec`、`source_manifest`；否则拒绝为 `MODIFY_PARENT_NOT_EDITABLE` / `MODIFY_BASELINE_MISSING`。
- **不推翻历史结论**：版本链只读取既有 acceptance 记录，不把旧 `BLOCKED` 追认为新 PASS。
- **错误码不混用**：父链成环报 `VERSION_CHAIN_CYCLE`，超过 `MAX_VERSION_NODES` 报 `VERSION_CHAIN_TOO_DEEP`；两者都在遍历时检测，不合并成一个错误。
- **并发幂等**：`modify` 依赖任务库的 `idem` 唯一约束与 `BEGIN IMMEDIATE`，同一幂等键并发只会产生一个版本；不同键各自产生版本，父作品始终不变。

## 4. CLI

```powershell
# 新建下一版（不调用模型）
python -m opencard.orchestration.cli --root <任务根> --profile <profile> \
  --template <模板> --template-manifest <清单> \
  modify <父请求ID> --description "改为两周学习计划" --idempotency-key v2 --max-calls 2

# 执行该版本
python -m opencard.orchestration.cli ... advance <新请求ID>

# 版本链与对照
python -m opencard.orchestration.cli ... lineage <新请求ID>
python -m opencard.orchestration.cli ... compare <父请求ID> <新请求ID>
```

`compare` 只读已接受载荷的哈希与 JSON 结构，不重新生成、不读取截图；`truncated: true` 表示差异条目被截断。

## 5. 已知限制

1. `cardId` 由需求文本派生，改文案会得到新的 `cardId`；作品身份应使用版本链的根请求，而不是 `cardId`。这是"下一版是否复用同一 CardSpec 身份"的待定设计，需要同时改生成与引用校验。
2. v1 不把父 `CardSpec`/`LayoutSpec` 作为提示种子，重新生成仍从新描述出发；报告与对照中不得声称"在原布局上微调"。
3. `compare` 只覆盖结构化产物；截图/像素级视觉对照属于适配矩阵范围，不在本功能内。
4. 没有网页入口；`modify`/`lineage`/`compare` 的 JSON 即为未来网页层的接口面。

## 6. 验收证据

### 6.1 离线

- `backend/tests/orchestration/test_versions.py`：15 项通过（父作品字节不变、幂等与跨父冲突、拒绝不可编辑/无基线父、`COMPLETED` 父可继续编辑、三规格继承、并发同键/异键、版本链顺序与 retry 关系、链深与成环错误码区分、对照 same/changed、diff 有界、CLI 全链路）。
- 全量离线测试：**655 通过、10 失败、1 跳过**；10 个失败与实现前基线一致，均为本机 Windows 平台原因（9 个符号链接权限 `WinError 1314`、1 个 `test_doctor` 子进程次数），无新增回归。
- `ruff check src tests` 与 `mypy`（strict，83 个源文件）通过。

### 6.2 真实工具链（DevEco + OpenHarmony SDK API 20）

环境：DevEco Studio 6.1.0.860 便携版（`D:\Doc\OpenCard-Toolchain\DevEco-Studio-6.1.0.860-portable`）+ 独立 OpenHarmony SDK（`OpenHarmony-SDK/20`，6.0.0.47），`hvigor 6.23.7`、`node v18.20.1`、`Java 21.0.8`。

1. `opencard.execution.doctor` → `status: PASS`，工具链版本齐全，无 issue。
2. `opencard.workflows.reproduce --example travel` → `status: PASS`，任务 `COMPLETED`，`build: PASS`，产出真实 HAP；`bundle_cli evidence.zip` → `integrity: PASS`、9 个产物。
3. 以该 `COMPLETED` 作品为父，在同一任务根上执行 `modify` → 新请求 `version=2`，父作品产物数与状态均未变化。
4. 对 v2 执行 `advance`（固定模型响应，真实 hvigor 构建）→ `state: COMPLETED`，`build: PASS`，产物含 `hap`。
5. `lineage` → `v1 root COMPLETED` / `v2 modify COMPLETED`；`compare` → `card_spec`、`layout_spec`、`hap` 等 `changed`，`capability_profile` `same`。
6. v2 `export_bundle` → `bundle_cli` 核验 `integrity: PASS`，10 个产物。

### 6.3 仍未验证：真实渲染与设备（本轮尝试记录）

以下三项都已实际尝试，均未取得可登记的渲染证据，结论为 `BLOCKED`：

1. **独立 Previewer**：从 DevEco `idea.log` 的 `launchJsEngine` 记录还原参数（`-url ./ets/widget/pages/WidgetCard.ets`、`-arp .../res/default`、`-pm Stage`、`-pages form_config`、`-staticCard true`、`-or/-cr 132 132`、`-sm static`、`-lws 40123`），对 v2 的 `loader_out/default` 启动 `Previewer.exe`。进程存活但无窗口，stderr 报 `[JsEngine Crash] ErrorCode: 0xc0000005`，与 11-18 的 `preview-standalone.err` 完全一致。说明该 Previewer 需要 DevEco 的预览会话协议，不能只靠命令行独立渲染。
2. **`hvigor PreviewBuild`（无 IDE 会话）**：在 v2 源码副本上执行，`PreviewArkTS` 已产出 `loader_out`/`res`，但任务以 `COMPILE RESULT: FAIL` 和 `Please restart previewer` 收尾；无 IDE 预览器连接时该任务无法完成。
3. **模拟器**：按 IDE 日志的命令启动 `Emulator.exe -hvd OpenCardApi20 -path ... -imageRoot ...`，进程与虚拟化加速正常，但 `hdc list targets` 连续 6 分钟以上为 `[Empty]`，模拟器日志停在全镜像校验完成、且启动时 hdc server 尚未就绪导致连接被断开。已终止进程，避免占用本机资源。

因此真实渲染需要在 DevEco Studio 中由人完成（打开预览器会话采集三种画板，或由 IDE 启动模拟器后安装 HAP 加卡）。

### 6.4 真实预览采集（DevEco Previewer 会话，已取得截图）

2026-12-10 20:26–20:31，由项目成员在 DevEco Studio 6.1.0.860 中打开 v2 生产源码副本（`D:\Doc\OpenCard-Toolchain\acceptance\preview-v2`），IDE 内 `PreviewBuild` 成功（`BUILD SUCCESSFUL`），在预览器的 `2*2` / `2*4` / `4*4` 标签下分别取得三档画板：

| 规格 | 实际视口（vp） | 结论 |
|---|---|---|
| 2×2 | 132×132 / 140×140 / 152×152 | 五项信息完整，无截断、无重叠 |
| 2×4 | 285×132 / 300×140 / 324×152 | 五项信息完整，宽卡排版正常 |
| 4×4 | 285×293 / 300×312 / 324×340 | 五项信息完整、无截断；留白较多、字号偏小，观感待优化 |

五项必需信息为「周末出行 / 杭州 / G1234 / 周六08:30 / 东站2号口」。截图：[2×2](../images/preview-travel-v2-20261210/travel-v2-2x2.png) · [2×4](../images/preview-travel-v2-20261210/travel-v2-2x4.png) · [4×4](../images/preview-travel-v2-20261210/travel-v2-4x4.png)。

证据登记（第一轮，生产源码截图）：用 `register_manual_preview` 把三张 PNG 与三条 `PreviewObservation` 写入 v2 请求（默认视口），case 绑定生产源码 manifest 哈希与 CardSpec 哈希。这一轮只作为渲染记录留存，不构成预览结论，因为 `attach_preview` 要求来源是尺寸锁定副本。

### 6.5 尺寸锁定副本与正式预览挂接（summary PASS 6/6）

第一轮的截图来源是生产源码，不能通过 `attach_preview` 的来源校验。因此用 `seed_preview_snapshot` 从 v2 生产快照派生了三份**尺寸锁定副本**（仅改 UI 的 `LocalStorage` 默认 dimension），并逐个校验其文件与 `attach_preview` 内部重新派生的结果逐字节一致：

| 副本 | UI 默认 | 期望 manifest 哈希（前 16 位） |
|---|---|---|
| `preview-locked-2x2` | `dimension = 2` | `5001c9c9d74d9c24` |
| `preview-locked-2x4` | `dimension = 3` | `2fa167aa707d001b` |
| `preview-locked-4x4` | `dimension = 4` | `997cf5d568cd5f73` |

成员在 DevEco Previewer 中分别打开三份副本采集截图；随后把每张三档画板图按画板裁成独立 PNG（`attach` 拒绝同一截图复用于多个 case），登记 6 个 case：

| 规格 | Minimum | Default |
|---|---|---|
| 2×2 | 132×132 vp | 140×140 vp |
| 2×4 | 285×132 vp | 300×140 vp |
| 4×4 | 285×293 vp | 300×312 vp |

`attach_preview` 通过来源/输入/目标三重校验后，v2 得到 1 条 `TaskPreviewAttachment`，汇总为：

```
status=PASS  planned=6  rendered=6  passed=6  failed=0  blocked=0  not_run=0  rate=1.0
```

交接包重导出为 `evidence-v4.zip`：`bundle_cli` 核验 `integrity: PASS`，产物 34 个，`previewSummaries` 含上述 6/6 汇总。逐 case 截图见 `docs/images/preview-travel-v2-20261210/`。

需要保留的边界：
- 按仓库既有设计，`attach_preview` 只挂接证据、不改写任务 `checks`，所以 `checks` 里的 `preview` 仍显示 `NOT_RUN`；预览结论以 `preview_reports.summary` 与交接包 `previewSummaries` 为准。
- 该 6/6 是本卡（三规格 × 最小/默认两档视口）的适配结论，不等于全项目适配里程碑，也不覆盖最大档视口、长文本/空数据与设备运行。

### 6.6 真实大模型版本链（DeepSeek API，2+2 次调用）

2026-12-10 21:35–21:36，用真实 DeepSeek API 跑通「提交 → 修改」全链，默认 2×2 规格，真实 hvigor 构建：

| 阶段 | 结果 |
|---|---|
| v1 `submit` + `advance` | `COMPLETED`，模型预留 `2/2`，产物 8 类（含 `hap`） |
| `modify` v2 + `advance` | `COMPLETED`，`version=2`、父链正确，模型预留 `2/2`（独立预算，未重置 v1） |
| `lineage` | `v1 root COMPLETED → v2 modify COMPLETED` |
| `compare` | `capability_profile: same`；`card_spec`/`layout_spec`/`hap`/`source_*` 均 `changed` |
| 对照细节 | 真实差异包含 `~ /data/fields/0/id`、`~ /style/theme: warm_light -> neutral_light`、`+ /data/fields/2`、`~ /variants/0/root/children/2/style/role` 等 30 余处字段级变化 |
| 反馈 | v2 写入 `feedback r1`，任务状态仍 `COMPLETED` |
| 交接包 | `evidence.zip` 25,907 B，9 个产物，`bundle_cli` 核验 `integrity: PASS` |
| 模型调用 | 4 次，全部 `SUCCEEDED`（每任务 2 次，不重试） |

报告与产物：`D:\Doc\OpenCard-Toolchain\acceptance\runs\real-model-chain-01\`（`real-model-version-chain.json`、`evidence.zip`、`tasks/`）。

这条证据补齐了「版本链只有固定响应」的缺口，但仍是**单规格 2×2**；三规格真实模型下的 `modify` 尚未验证。

### 6.7 三规格真实模型版本链（2+2 次调用）

2026-12-10 23:02–23:05，同一链路改为三规格：父请求显式声明 `2x2/2x4/4x4` 并绑定六个显示目标，`modify` 必须继承尺寸与目标。

| 项 | 结果 |
|---|---|
| v1 | `COMPLETED`，预留 `2/2`，9 类产物（含 `hap`、`source_archive`） |
| v2（modify） | `COMPLETED`，`version=2`，继承三规格与显示目标，预留 `2/2` |
| v2 实际布局 | `layout_spec` 变体为 `['2x2', '2x4', '4x4']` |
| lineage | `v1 root COMPLETED → v2 modify COMPLETED` |
| compare | `capability_profile: same`，其余 7 类 `changed` |
| 交接包 | `evidence.zip` 30,166 B，9 个产物，`integrity: PASS` |
| 模型调用 | 4 次全部 `SUCCEEDED`（每任务 2 次） |

产物：`D:\Doc\OpenCard-Toolchain\acceptance\runs\real-model-3size-01\`。这说明「修改需求后仍保留三规格」在真实模型下成立，且 `modify` 没有把三规格退化成默认 2×2。







