# 作品关联反馈：实现报告

日期：2026-12-10。分支：`codex/peer-windows`。状态：**后端契约、产物登记与 CLI 已实现并离线验收**；没有网页界面。

## 1. 为什么做成产物而不是新表

反馈必须能和"哪一件作品、哪个版本、哪个尺寸、哪个节点"绑定，并且可导出、可复核。仓库已有不可变产物登记、接受凭据与导出机制（M03），因此反馈作为**一种新的产物 kind** 写入同一登记库，而不是另建一套存储：载荷带哈希、修订号连续、写入即产生 result/decision 审计消息。

## 2. 契约

新增 `schemas/v0.1/feedback.schema.json` 与 `contracts/feedback.py`：

| 字段 | 说明 |
|---|---|
| `feedbackId` | `fb_` + 24 位十六进制；由 `taskId + requestId + 草稿内容` 派生，同一草稿重复提交幂等 |
| `taskId` / `requestId` | 由服务端写入，不接受调用方伪造 |
| `category` | `text_truncated` / `wrong_component` / `missing_required` / `layout_density` / `other` |
| `severity` | `blocking` / `major` / `minor` |
| `description` / `expected` / `actual` | 用户描述；`description` 必填且非空 |
| `size` / `viewport` | 出问题的规格与真实视口（vp），可选 |
| `informationIds` / `nodeIds` | 定位到信息项或布局节点，可选 |
| `artifactRefs` | 必须是**该请求已接受**的产物引用；伪造哈希或跨请求引用一律拒绝 |

`FeedbackDraft` 是调用方输入（CLI 文件 / 未来网页表单），`CardFeedback` 是落盘载荷。

## 3. 不变量

- **反馈不是交付判定**：写入不改变 `TaskView.state`、`checks`、`errorCode`，也不解锁 `hap` 的交付门禁。
- **只能锚定已接受产物**：`artifactRefs` 与当前请求的 acceptance 集合逐字段比对，不匹配即 `FEEDBACK_UNKNOWN_ANCHOR`。
- **不可变**：重复写入不覆盖历史；新内容产生新修订号，旧修订仍可读。
- **schema 校验**：发布前经过 `feedback.schema.json` 与 pydantic 双重校验；越界视口等结构错误被拒绝。
- **必须有可反馈的作品**：请求至少要有一个已接受产物，否则报 `FEEDBACK_WITHOUT_BASELINE`；空任务上写反馈没有定位意义。
- **并发幂等**：同一草稿并发写入由请求级锁（`requests/<id>/.feedback.lock`，最多等待 10 秒）串行化，保证只产生一条记录；取锁超时报 `FEEDBACK_BUSY`（可重试）。不同草稿并发写入得到连续修订号。
- **不占构建锁**：反馈使用独立锁，不会因为一次真实构建正在进行而失败或阻塞构建。

## 4. 兼容性说明

`ArtifactKind` 与 `common.schema.json` 的 kind 枚举新增了 `feedback`。这是**新增枚举值**，既有产物的字段与必填结构不变，`schemaVersion` 仍为 `0.1.0`；但 upgraded 之前的严格读取方会拒绝未知 kind，属于显式的向前兼容限制，需在交付说明中注明。

## 5. CLI

```powershell
# feedback.json 为 FeedbackDraft
python -m opencard.orchestration.cli --root <任务根> --profile <profile> \
  --template <模板> --template-manifest <清单> \
  feedback-add <请求ID> --file feedback.json

python -m opencard.orchestration.cli ... feedback-list <请求ID>
```

提交时使用所选作品版本的请求 ID，并填写 `size`。服务会将该请求已接受的 `layout_spec` 引用写入 `artifactRefs`。如已提供该请求的布局引用，则使用指定的布局修订。填写 `nodeIds` 时，所有节点必须属于同一目标尺寸。省略尺寸时，服务会从节点所在的尺寸推断。没有已接受布局、尺寸不存在、组件不在对应布局时会拒绝提交。

查看旧反馈时，用反馈内的 `requestId`、布局产物的 `artifactId` 和 `revision` 执行 `export`，再按反馈内的 `size` 找到对应的布局变体。有新作品版本时，旧反馈仍可用这组引用定位。既有反馈记录按原样保留。

导出证据包时，反馈作为该请求的已接受产物自动进入 `latest_artifacts`（`export-bundle` 仍要求任务 `COMPLETED`，与既有规则一致）。

## 6. 验收证据

### 6.1 离线

- `backend/tests/orchestration/test_feedback.py`：16 项通过（幂等写入、请求级反馈、必须存在已接受产物、伪造/跨请求/跨版本锚点拒绝、未知请求、草稿校验、发布期 schema 拒绝、同草稿并发只产生一条、不同草稿并发修订号连续、反馈进入交接包、反馈不影响任务判定与 HAP 门禁、CLI 全链路）。
- `schemas/examples/v0.1/feedback.json` 纳入 `index.json` 正例，由既有 `test_every_positive_is_typed` 覆盖 schema + pydantic 双重校验。
- 全量离线测试：**655 通过、10 失败、1 跳过**；失败项与实现前基线一致，均为本机 Windows 平台原因，无新增回归。
- `ruff check src tests` 与 `mypy`（strict）通过。

### 6.2 真实工具链（DevEco + OpenHarmony SDK API 20）

在真实构建出的 `COMPLETED` 版本（三规格旅行卡，`build: PASS`，含 HAP）上写入反馈：`feedback` 产物 `r1` 落盘成功，任务状态仍为 `COMPLETED`，检查项仍为 `['PASS', 'NOT_RUN', 'NOT_RUN']`；随后 `export_bundle` 的交接包经 `bundle_cli` 核验 `integrity: PASS`，产物数由 9 增至 10（新增反馈）。

### 6.3 仍未验证

- 网页表单与真实用户批量反馈。
- 按版本/尺寸的统计汇总与可视化。
- 反馈在 Previewer/真机上的实际展示与截图登记：v2 已完成三规格 × 最小/默认两档视口的真实预览挂接（summary PASS 6/6，见[版本记录报告](version-continuation-report.md#65-尺寸锁定副本与正式预览挂接summary-pass-66)），但反馈内容本身没有在画面上标注或验证。真机运行仍未验证。



## 7. 后续建议

1. 网页层接入时补充"按版本/尺寸筛选 + 状态（open/resolved）流转"，状态变更应作为新产物修订，而不是原地改反馈。
2. 若需要把反馈回灌到修复流程，必须在独立任务中显式引用反馈产物，不得让反馈直接改写已接受布局。
