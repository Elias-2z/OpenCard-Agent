# 测试与真实编译记录

日期 2026-12-17。所用分支 `feature/developer-data-interface`，基线 `217d304`。

外部接入定向测试实际结果为 21 通过、5 跳过。课程、预算、项目、运动、待办五例均使用两个固定响应，通过本地任务入口、需求与布局验证并获得三规格源码。构建状态为 `NOT_RUN`，任务因 `TOOLCHAIN_NOT_CONFIGURED` 停在 `BLOCKED_ENVIRONMENT`。五个真实 SDK 用例因为缺少工具链而跳过。修改的 Python 源文件通过定向 Ruff 和 Mypy。

生成记录中的选型为：课程及预算以文字布局展示；项目小卡命中原生通用进度，其余规格使用普通布局；运动样例保留历史点，但横卡与大卡走现有文字回退；待办横卡与大卡命中清单，小卡走文字回退。这些是源码生成决策，组件视觉和实际设备显示尚待核验。

旧 CLI、任务服务及多规格流程定向回归为 170 通过、1 失败。失败项 `test_symlinked_control_paths_are_rejected` 在测试准备阶段创建符号链接时遇到 Windows `WinError 1314`，尚未运行应用断言。未执行全仓库回归。

从 backend 运行：

```sh
uv run --offline --locked pytest tests/orchestration/test_external_data.py -q
uv run --offline --locked pytest tests/orchestration/test_cli.py tests/orchestration/test_service.py tests/orchestration/test_multisize_flow.py -q
uv run --offline --locked pytest tests/orchestration/test_external_data.py -m requires_sdk -k course -q
```

第一条使用固定模型响应，仍经过真实的任务门禁、两个角色解析、CardSpec/LayoutSpec 校验和 ArkTS 工程生成。第二条需要已配置 `OPENCARD_DEVECO_CONTENTS`、`OPENCARD_SDK_ROOT`。去掉 `-k course` 执行五例。保留测试工作目录可用 `--basetemp` 指向一个尚不存在的目录。任务证据位于用例下的 `requests/<request-id>/flow/`，已真实完成的任务才验收 HAP 和导出交接包。

真实 SDK 编译、真实外部模型、设计稿视觉验收和真机运行在本轮均未执行。当前机器缺少已知工具链路径与模型凭据，旧版项目的实编结果不计入此次外部接口验收。
