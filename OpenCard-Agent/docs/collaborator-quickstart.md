# 同门试跑指南

这轮测试是为了确认：新同学在自己的电脑上从干净仓库开始，能否按文档生成三种尺寸的服务卡片、真实编译 HAP，并判断预览是否完整。也请记录在哪一步卡住，这能帮助我们改进交接说明。

## 1. 下载和准备

- 接受 GitHub 仓库邀请，安装 Git 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。用 Python 3.11 跑下面的命令。Codex 用于从 Skill 发起任务，也可以直接运行 CLI。两种方式都可以使用固定响应，无需 DeepSeek 密钥。
- 先只跑 Python 测试时，准备上面这些就够了。要真实编译和预览，当前已验证的环境是 **Apple Silicon Mac、DevEco Studio 6.1.0.860 Mac ARM、独立 OpenHarmony SDK API 20 / 6.0.0.47**。从[华为 DevEco 下载中心](https://developer.huawei.com/consumer/cn/download/deveco-studio)选择对应 IDE，从 [OpenHarmony 6.0 Release 下载目录](https://repo.huaweicloud.com/openharmony/os/6.0-Release/)获取 `L2-SDK-MAC-M1-PUBLIC.tar.gz` 并核对同名 SHA-256 文件。
- SDK 安装后，`Sdk/20/` 下应包含 `ets`、`js`、`native`、`previewer`、`toolchains`。下文的 SDK 路径填 `Sdk` 这一层。若使用 Windows、Intel Mac 或其他版本工具链，先跑 Python 测试并记录环境，实际构建按探测和编译结果报告。[已验证环境](environment-report.md)

## 2. 克隆并做轻量测试

```sh
git clone -b codex/agent-output-diagnostics https://github.com/Elias-2z/OpenCard-Agent.git
cd OpenCard-Agent/OpenCard-Agent/backend
uv sync --locked --python 3.11 --group dev
uv run --locked pytest -q
```

如果想从 Codex 发起，用 Codex 打开克隆出来的外层仓库目录，对它说：

> 使用 `$opencard-agent`，按同门试跑指南离线复现三尺寸旅行卡，核验交接包，并报告编译和预览状态。

如果 Skill 没显示，可以显式附上仓库内的 [SKILL.md](../skills/opencard-agent/SKILL.md)，或继续使用下列 CLI。

## 3. 跑旅行卡的真实构建

在 `backend` 下运行。按本机实际安装位置改前两行，重跑时换一个尚未存在的输出目录。

```sh
OPENCARD_DEVECO_CONTENTS=/Applications/DevEco-Studio.app/Contents
OPENCARD_SDK_ROOT="$HOME/Library/OpenHarmony/Sdk"
mkdir -p ../runs

uv run --locked python -m opencard.execution.doctor \
  --deveco-contents "$OPENCARD_DEVECO_CONTENTS" --sdk-root "$OPENCARD_SDK_ROOT"

uv run --locked python -m opencard.workflows.reproduce \
  --example travel --project-root .. --output ../runs/peer-travel-01 \
  --deveco-contents "$OPENCARD_DEVECO_CONTENTS" --sdk-root "$OPENCARD_SDK_ROOT"

uv run --locked python -m opencard.orchestration.bundle_cli ../runs/peer-travel-01/evidence.zip
```

环境检查通过后再运行构建。预期 `result.json` 的状态是 `PASS`，交接包核验返回 `integrity: PASS`。环境缺工具记 `BLOCKED`，编译失败保留 `tasks/requests/<请求ID>/flow/build/build.log`。初次安装依赖需要网络，固定响应运行无需模型服务。

## Windows 本机验收

在 PowerShell 中进入仓库的 `OpenCard-Agent/backend`。使用非可编辑安装，把包直接装入虚拟环境，避开部分 Python 3.11 环境读取中文源码路径时遇到的 editable 导入问题。

```powershell
uv sync --locked --no-editable --python 3.11 --group dev
uv run --locked --no-editable pytest -q tests/execution/test_process.py
uv run --locked --no-editable pytest -q tests/orchestration/test_service.py -k "worker or interrupted"

$devEco = Read-Host 'DevEco Studio 安装根目录'
$sdk = Read-Host '独立 OpenHarmony SDK 根目录（包含 20 子目录）'
uv run --locked --no-editable python -m opencard.execution.doctor --deveco-contents "$devEco" --sdk-root "$sdk"
```

环境检查通过后执行实际构建。Hvigor 会拒绝含中文的构建工作区。仓库目录可以包含中文，构建输出请选择不含中文的可写绝对路径。重跑时使用新的输出目录。

```powershell
$buildRoot = Read-Host '构建输出父目录的绝对路径（不含中文）'
New-Item -ItemType Directory -Force $buildRoot | Out-Null
$output = Join-Path $buildRoot 'peer-windows-travel-01'
uv run --locked --no-editable python -m opencard.workflows.reproduce --example travel --project-root .. --output "$output" --deveco-contents "$devEco" --sdk-root "$sdk"
uv run --locked --no-editable python -m opencard.orchestration.bundle_cli (Join-Path $output 'evidence.zip')
```

已有交接包时，直接在最后一条命令中填入该 ZIP 的实际路径。原生 Windows 端到端构建待实测。请分别记录进程与任务锁测试、doctor、实际编译和交接包核验的结果。

## 4. 看适配并反馈

- 旅行卡预览时检查 2×2、2×4、4×4 的最小和默认画板，逐一看杭州、G1234、周六08:30、东站2号口是否完整。可以让 Codex 使用仓库的 `seed_preview_snapshot` 为各规格准备独立预览副本，再用 DevEco 打开该副本的 `entry/src/main/ets/widget/pages/WidgetCard.ets`。预览器切换画板与源码选中布局分支是两件事，二者都要对应目标。只做了编译时填「预览未运行」。[预览操作及采集说明](development/task-preview-review-report.md)
- 有时间再跑[学习卡恢复演示](../workflows/card-generation/demos.md)。预期 44 字正文在 2×2 暂停并提示超限，保留原文的 2×4 与重提精简样例的 2×2 都能真实编译。这项测试验证工作流能处理空间不足，而不是静默截掉正文。

反馈时发下面几项即可。日志和截图请移除密钥及个人信息。

```text
系统 / 芯片 / Git 提交号：
Python 测试 / 工具链检查 / 真实编译 / 交接包核验：
预览了哪些尺寸和画板，是否看到裁切或缺字：
卡在哪条命令、首条错误、日志或截图：
哪一步说明不清楚：
```
