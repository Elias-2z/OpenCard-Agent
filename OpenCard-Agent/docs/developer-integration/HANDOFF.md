# 接力交接

开发分支为 `feature/developer-data-interface`。在包含该分支的工作区先执行 `git status --short --branch` 和 `git log -3 --oneline`，再读本目录。基线为 `217d304`。在本机仓库、远端分支和常用资料目录中未找到任务书提到的独立专项分析文件，因此以该提交的 `docs/development/mobile-handoff-20261216.md`、统一生成记录和源码核对基线。

关键文件包括 `backend/src/opencard/contracts/external.py`、`external_data.py`、`orchestration/service.py`、`orchestration/cli.py`、`agents/roles.py` 和 `model_flow.py`。五个输入文件在 `backend/examples/developer-integration/`。测试入口是 `backend/tests/orchestration/test_external_data.py`。

## 下一位优先做什么

1. 按 [TEST_REPORT.md](TEST_REPORT.md) 运行外部接入及旧入口回归。具体失败和预期状态见测试报告。
2. 真实编译由已有 DevEco 6.1.0.860 与 API 20 SDK 6.0.0.47 的成员接手。设置 `OPENCARD_DEVECO_CONTENTS` 和 `OPENCARD_SDK_ROOT`，按 [实编命令](TEST_REPORT.md#真实编译接续) 先跑课程三规格固定响应实编，再运行其他四例。用新目录保留任务、输入、CardSpec、LayoutSpec、构建日志、模型调用记录以及 HAP。核对交接包完整性。
3. 在进程环境中配置已有授权的 `DEEPSEEK_API_KEY`，对预算或运动样例用正常 CLI advance 验证。默认预算两次。重点复核真实模型是否保留字段标签和必显尺寸，以及进度条、折线图和清单的实际生成结果。不要把离线替身或旧版证据作为本分支的实编或真实模型结果。
4. 更新本目录进度、测试和交接记录，提交下一阶段 Git Commit。

如需从新机器准备环境，沿用项目锁定依赖与已有工具链。当前 Windows 工作区没有交接中所用的 D 盘工具链，环境中也没有可用的 DeepSeek 变量。可以先完成离线验证。

锁定版本可核对 [OpenHarmony API 20 SDK 发布说明](https://github.com/openharmony/docs/blob/master/zh-cn/release-notes/OpenHarmony-v6.0-release.md) 和 [DevEco Studio 6.1.0.860 发布说明](https://developer.huawei.com/consumer/en/doc/harmonyos-releases/deveco-studio-new-features-610/)。
