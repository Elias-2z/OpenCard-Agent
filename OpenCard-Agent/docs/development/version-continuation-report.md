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

- `backend/tests/orchestration/test_versions.py`：10 项通过（父作品字节不变、幂等与冲突、拒绝不可编辑/无基线父作品、版本链顺序与 retry 关系、对照的 same/changed、diff 有界、CLI 全链路）。
- 全量离线测试：**645 通过、10 失败、1 跳过**；10 个失败与实现前基线一致，均为本机 Windows 平台原因（9 个符号链接权限 `WinError 1314`、1 个 `test_doctor` 子进程次数），无新增回归。
- `ruff check src tests` 与 `mypy`（strict，83 个源文件）通过。

### 6.2 真实工具链（DevEco + OpenHarmony SDK API 20）

环境：DevEco Studio 6.1.0.860 便携版（`D:\Doc\OpenCard-Toolchain\DevEco-Studio-6.1.0.860-portable`）+ 独立 OpenHarmony SDK（`OpenHarmony-SDK/20`，6.0.0.47），`hvigor 6.23.7`、`node v18.20.1`、`Java 21.0.8`。

1. `opencard.execution.doctor` → `status: PASS`，工具链版本齐全，无 issue。
2. `opencard.workflows.reproduce --example travel` → `status: PASS`，任务 `COMPLETED`，`build: PASS`，产出真实 HAP；`bundle_cli evidence.zip` → `integrity: PASS`、9 个产物。
3. 以该 `COMPLETED` 作品为父，在同一任务根上执行 `modify` → 新请求 `version=2`，父作品产物数与状态均未变化。
4. 对 v2 执行 `advance`（固定模型响应，真实 hvigor 构建）→ `state: COMPLETED`，`build: PASS`，产物含 `hap`。
5. `lineage` → `v1 root COMPLETED` / `v2 modify COMPLETED`；`compare` → `card_spec`、`layout_spec`、`hap` 等 `changed`，`capability_profile` `same`。
6. v2 `export_bundle` → `bundle_cli` 核验 `integrity: PASS`，10 个产物。

### 6.3 仍未验证

- **真实 Previewer 渲染/画板预览**：`preview` 与 `device_runtime` 检查均为 `NOT_RUN`；当前仓库没有稳定的自动预览采集，需在 DevEco 中人工采集并登记截图。
- 真机/模拟器运行与 CA1 开发板仍未验证。
- 网页层调用未实现。

