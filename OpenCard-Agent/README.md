# OpenCard Agent

比赛课题：基于多智能体的自然语言生成服务卡片。最终让需求理解、布局规划、代码生成和编译验证通过统一协议协作，输出完整 OpenHarmony 服务卡片工程，并支持有限自动修复。

**第一阶段构建目标已完成：OpenHarmony API 20 的 2×2 基准卡片已实际编译 PASS，最终配置下两次 clean → assembleHap 均成功。** 当前产物为 unsigned debug HAP；已完成 OpenHarmony Previewer 的 2×2 实际显示；未做签名或真机运行验收。

## 规范设计（2026-11-11）

已完成 [多 Agent 与卡片协议设计 v0.1.0](docs/design/README.md)：数据语义、布局规范、消息与版本协议、生成边界、验证修复、实施验收，以及 [11 份 JSON Schema 与示例](schemas/README.md)。这是后续开发指导，后端已开始实现，需求/布局角色已开始实现，前端尚未实现。规范校验结果见 [设计验证报告](docs/design/validation-report.md)。

## 模块化开发与多人协作

已补充 [开发协作指南](docs/development/README.md)，包含九个模块的职责与接口、开发先后关系、多人分支协作、无SDK开发方式、模块任务卡和六份AI开发提示模板。目标是单仓库模块化开发，后端已按模块开始实现，前端尚未实现。

## 首批后端代码

已实现契约、存储、确定性生成、构建、需求/布局角色与首批任务管理，222项测试及Ruff/Mypy通过。安装与验证命令见 [backend/README.md](backend/README.md)。目前不是完整Agent系统。

## 当前实现

卡片显示“今日任务”“完成软件工程作业”“明天 18:00”，使用 Column/Text 原生布局、固定文案与基础颜色资源。包含 FormExtensionAbility、module 注册、form_config、ArkTS 卡片 UI、应用入口、资源和构建配置。只支持 2×2 静态卡片，不接 API。backend已有契约、存储与首版生成器，schemas已有正式协议；已实现需求/布局角色，尚无网页。

```text
OpenCard-Agent/
├── docs/                    环境、技术决策、安装与构建报告、原始日志
├── examples/baseline-card/   已通过真实编译的完整源码工程
├── scripts/                 当前 shell 工具链配置与构建入口
├── tests/                   卡片配置链检查、手工验收说明
├── backend/                 后端预留
├── frontend/                前端预留
└── schemas/                 协议预留
```

## 已验证环境

macOS 26.7.1 / Apple M5 arm64 / 16GB；DevEco Studio 6.1.0.860 Mac ARM；配套 Node 18.20.1、JBR 21.0.8、ohpm 6.1.1.830、Hvigor 6.23.7。Python 3.11.16、uv 0.13.4。

独立 OpenHarmony SDK：API 20 / 6.0.0.47，ets/js/native/previewer/toolchains 五组件，安装在 `~/Library/OpenHarmony/Sdk/20`。原始压缩包已与官方 **6.0 Release** SHA-256 对上，包内 Beta1 标记未改写。IDE 内置的 HarmonyOS 6.1.0 / API 23 SDK 未用于本工程。

## 编译方法

在项目根目录执行：

```sh
cd /Users/2zelias/Documents/ChatGPT/OpenCard/OpenCard-Agent
source scripts/toolchain-env.sh
python3.11 tests/check_baseline.py
python3.11 scripts/build_baseline.py
```

`source` 只影响当前终端，不修改全局 PATH 或 shell 配置。自定义安装位置可先设置 `OPENCARD_DEVECO_CONTENTS` 和 `OPENCARD_SDK_ROOT`；将 `examples/baseline-card/local.properties.example` 复制为 `local.properties`，令 sdk.dir 与 OHOS_SDK_HOME 指向同一个 SDK 根目录。当前本机 local.properties 已配置，并被 Git 忽略。

配置检查不能替代编译。构建脚本实际调用：

```sh
"$HVIGORW" --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap
```

重复干净构建：

```sh
cd examples/baseline-card
"$HVIGORW" --mode module -p product=default -p module=entry@default clean
cd ../..
python3.11 scripts/build_baseline.py
```

HAP：`examples/baseline-card/entry/build/default/outputs/default/entry-default-unsigned.hap`。构建日志和机器结果写入 docs/logs；脚本退出码 PASS=0、FAIL=1、BLOCKED=2。首次初始化构建工具可能访问官方依赖仓库；业务依赖为空，`ohpm install --all` 已成功且未生成锁文件，不手工伪造锁文件。Hvigor/plugin 由固定 IDE 安装包提供。

IDE 打开 `examples/baseline-card/` 即为本工程。另一个 `/tmp/OpenCardBaselineTemplate-20261110` 是官方模板对照工程，不是交付工程；其默认 HarmonyOS 配置未被用于本工程编译。

## 报告与遗留问题

- [环境报告](docs/environment-report.md)、[技术决策](docs/architecture-notes.md)、[安装记录](docs/installation-report.md)、[构建报告](docs/build-report.md)。
- 最终 HAP 已核验 OpenHarmony、API 20、form 扩展、卡片 profile、2×2 静态属性及 widgets.abc/modules.abc。
- 仍有非阻断警告：createFormBindingData 的异常处理提示、BundleTool 的 pkg-sdk-info-path 提示，以及未配置签名。详见构建报告。
- 包内 apiReleaseType 为 Beta1，与官方 Release 包中的原始元数据一致。不得将构建成功视作任意板端版本可运行。
- IDE 官方 Empty Ability 向导已使用；GUI 卡片向导未完成，卡片按已安装官方模板文件核对、精简实现，真实编译已通过。
- 2×2 静态实际预览已通过，见 [预览报告](docs/preview-report.md)；尚未验证签名、字体缩放、深色模式效果或板端卡片宿主。未连接开发板、未刷机。

## 下一阶段

当前已进入后端实现阶段，前端尚未开始。后续实现以 [设计规范](docs/design/README.md) 和 [分阶段验收计划](docs/design/05-implementation-acceptance.md) 为准，先实现契约、受控生成和真实构建，再逐步扩大组件、尺寸、修复和预览能力。

模拟器下载尚受网络/组件获取问题阻塞；CA1 客服反馈其鸿蒙镜像不适合作为可靠二次开发基础，详见 [板端兼容性记录](docs/board-compatibility-notes.md)。硬件运行另行验证，当前不连接开发板、不刷机。

## 第一份自动生成工程

固定结构化输入现可生成完整2×2服务卡片工程：[generated-study-card](examples/generated-study-card/)，显示“本周学习 / 完成数据库实验 / 周五20:00”。已使用OpenHarmony API20工具链真实编译PASS，新卡片尚未预览。生成命令、源码快照及证据见[生成报告](docs/development/generator-report.md)。

## 组合生成与构建入口

`opencard.bootstrap`已将固定specs生成、快照和隔离构建接通并真实执行PASS；工具缺失、编译错误等明确区分。使用方式见[构建器报告](docs/development/build-runner-report.md)。尚未接入LLM/API或预览器。

## DeepSeek 接入

DeepSeek适配器、需求/布局两个角色和自然语言组合入口已实现，保留本地校验、调用上限和可选真实编译。2026-11-11真实标准模型测试通过：需求/布局各调用一次deepseek-flash，总计7548 tokens，生成的OpenHarmony API20工程实际编译PASS；新卡片预览NOT_RUN。运行方式见[DeepSeek接入报告](docs/development/deepseek-report.md)。

## 持久任务管理

已实现单机TaskService与CLI：提交/查询/执行/取消、跨进程幂等、持久调用预留和中断标记。重复执行不会自动重发模型请求。只生成源码但未构建时不标记完成；真实构建通过后才允许source_build完成。本轮使用模拟模型响应通过真实OpenHarmony API20构建验收，没有付费模型调用。澄清恢复、自动修复和网页API尚未接入；正式产物登记已在下一批接线。见[任务生命周期报告与运行方法](docs/development/task-lifecycle-report.md)。

## 正式产物与导出

持久任务现在返回正式CardSpec/LayoutSpec/源码清单/源码ZIP/执行证据/HAP等引用，带不可变hash、原子接受凭据和审计事件。支持按requestId与产物ID读取/导出；HAP仅对已完成任务开放。真实SDK构建与8类产物读回验证通过，模型来自模拟响应，本轮没有付费调用。见[登记与导出报告](docs/development/registered-artifacts-report.md)。
