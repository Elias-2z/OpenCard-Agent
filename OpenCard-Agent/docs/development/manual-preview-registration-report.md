# 人工截图登记与命令行

日期：2026-11-16。A3截图登记子任务，实际三规格预览尚未完成。

## 实现和边界

新增orchestration.manual_preview.register_manual_preview与ManualReview，在组合层复用现有RequestArtifacts，不让执行适配器依赖任务服务。登记前核对源码快照全部文件、规范化manifest的SHA-256、输入字节hash、目标来源和PNG结构/CRC。PNG不超过8MiB、像素总数不超过16777216，拒绝截断、重复头、非法尾部和非PNG；这些检查不是完整解码或视觉评测。

源码manifest、输入、截图和观察记录分别通过M03发布，包含原子接受凭据和可验证引用。截图kind=screenshot/media_type=image/png；观察以raw_log保存内部PreviewObservation JSON，不冒充0.1.0 ValidationReport。完全相同的重复登记复用既有引用和凭据，不覆盖产物。各产物分别提交，整个四产物流程不是单一事务；中途I/O失败可能留下已登记事实，不能将其视为完整交付。

ManualReview必须注明renderer、reviewer、带时区capturedAt、note；visualStatus默认NOT_RUN，只有操作者明确审查后才能填PASS/FAIL。采集属于manual声明，程序不能证明截图实际由对应源码/视口产生，调用者必须先核对实际采集对象。本轮没有自动截图服务，也未把登记接入任务的COMPLETED门禁。

## 使用入口

在backend执行，所有路径由操作者提供，输出为截图与观察的ArtifactRef：

```sh
uv run --locked python -m opencard.orchestration.preview_cli \
  --root ../runs/manual-evidence \
  --task-id task_preview --request-id req_preview \
  --case /path/to/case.json \
  --source /path/to/generated/source \
  --manifest /path/to/source-manifest.json \
  --input /path/to/exact-input.json \
  --screenshot /path/to/actual-capture.png \
  --review /path/to/review.json
```

case.json使用contracts.adaptation.AdaptationCase结构；review.json字段为renderer/reviewer/capturedAt/note及可选visualStatus。case中的sourceSha256来自serialize_contract(manifest)的规范字节，inputSha256来自实际输入字节。未知键/重复JSON键与资源超限均拒绝。代码入口不调用模型、不启动编译或模拟器、不覆写工程。

通过RequestArtifacts.files.read_verified读回观察与截图，再交给summarize_adaptation汇总；应只使用有接受凭据的登记引用。登记成功不等于视觉PASS，缺失案例继续留在矩阵分母。

## 验证结果

backend执行uv run --locked pytest -q：281项通过；Ruff通过；Mypy通过（45个源码文件）。新测试使用明确的1×1 PNG替身，验证正式登记/原子凭据、幂等读回、默认无视觉PASS、错误源码/输入/合成目标拒绝、PNG完整性和CLI正常/失败路径。测试替身不是实际卡片截图。

本轮重新检查DevEco：最近工程路径可被选择，但确认动作又使路径浮层回到根目录，未成功打开三规格工程。未更新工具、修改全局设置或连接设备。实际三规格预览BLOCKED，真实截图与视觉评测NOT_RUN；没有产生新编译结论或调用付费模型。

下一步：恢复IDE工程打开/预览采集，核对实际规格参数和视口，用本入口登记真实截图；再建立长文本/空态矩阵，接入任务的独立适配状态与导出。A3仍未完成。
