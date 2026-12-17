# 测试与真实编译记录

日期 2026-12-17。所用分支 `feature/developer-data-interface`，基线 `217d304`。

外部接入与进度、趋势、清单的定向回归共 51 通过、5 跳过。课程、预算、项目、运动、待办五例均使用两个固定响应，通过本地任务入口、需求与布局验证并获得三规格源码。构建状态为 `NOT_RUN`，任务因 `TOOLCHAIN_NOT_CONFIGURED` 停在 `BLOCKED_ENVIRONMENT`。五个真实 SDK 用例因为缺少工具链而跳过。修改的 Python 源文件通过定向 Ruff 和 Mypy。使用正式 CLI 提交预算样例后，`get` 返回同一请求，状态为 `RECEIVED`，模型预算消耗为 0。

生成记录中，课程使用文字布局。预算横卡和大卡使用原生通用进度，小卡因容量保留准确的文字金额。项目三个规格均使用通用进度。运动横卡和大卡使用折线，小卡显示今日与目标步数。待办横卡和大卡使用清单，小卡显示文字。这些是源码生成决策，组件视觉与实际设备显示尚待核验。

旧 CLI、任务服务及多规格流程定向回归为 170 通过、1 失败。失败项 `test_symlinked_control_paths_are_rejected` 在测试准备阶段创建符号链接时遇到 Windows `WinError 1314`，尚未运行应用断言。未执行全仓库回归。

从 backend 运行：

```sh
uv run --offline --locked pytest tests/orchestration/test_external_data.py -q
uv run --offline --locked pytest tests/orchestration/test_external_data.py tests/generation/test_reading_progress.py tests/generation/test_trend_preview.py tests/generation/test_entries.py -q
uv run --offline --locked pytest tests/orchestration/test_cli.py tests/orchestration/test_service.py tests/orchestration/test_multisize_flow.py -q
uv run --offline --locked pytest tests/orchestration/test_external_data.py -m requires_sdk -k course -q
```

第一条使用固定模型响应，仍经过真实的任务门禁、两个角色解析、CardSpec/LayoutSpec 校验和 ArkTS 工程生成。第四条需要已配置 `OPENCARD_DEVECO_CONTENTS`、`OPENCARD_SDK_ROOT`。去掉 `-k course` 执行五例。保留测试工作目录可用 `--basetemp` 指向一个尚不存在的目录。任务证据位于用例下的 `requests/<request-id>/flow/`，已真实完成的任务才验收 HAP 和导出交接包。

用交接记录中的路径运行环境探测，结果为 `BLOCKED`，报告缺少 SDK 组件及 DevEco 配套的 Node、Java 和 Hvigor。当前环境未发现模型凭据。真实 SDK 编译、真实外部模型、视觉验收和真机运行均未执行。旧版项目的实编结果不计入此次外部接口验收。Windows 若使用非 UTF-8 的 Python 默认编码，可在当前终端执行 `$env:PYTHONUTF8 = '1'` 后复现本报告的测试。

本机已将五个模拟样例的输入、CardSpec、LayoutSpec、源码、展示审计、模型替身记录和任务状态保存到本机项目的 `runs/developer-integration-evidence-20261217/`。该目录另含 `toolchain-doctor.json`，记录此次探测失败原因。其他成员可用上述命令在各自的测试工作目录重新生成。
