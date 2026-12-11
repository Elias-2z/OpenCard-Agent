# OpenCard Studio 原生应用原型

## 2026-12-11：作品库与账号界面统一

作品列表、详情、登录、注册及我的空间沿用创作页的紫色渐变、圆角卡片与主次按钮。
新增预览占位、对称导航和详情底部同排操作；源码成功/取消反馈与错误分开。
27 项客户端逻辑回归通过，新增界面仍待 ArkTS/SDK 编译及设备验收。
[界面说明与验收清单](../../docs/development/native-library-ui-report.md) ·
[HTML 视觉对照稿（非鸿蒙截图）](../../docs/design/native-library-ui.html)

## 2026-12-10：云端作品库

“我的空间 → 我的作品”可搜索/分页浏览已完成作品，查看需求、支持尺寸、已有同源截图
或 App 阅读预览，并下载固定源码 ZIP；其他情况明确显示“暂无预览”。
新增页面和二进制保存尚待 SDK 编译/设备验证。启动、数据备份与完整验证边界见
[作品库实现说明](../../docs/development/cloud-library-implementation-report.md)。

## 2026-12-10：注册登录接入（当前分支）

新增 Login、Register、MySpace，创作页联网生成使用认证后的任务接口。运行方式、账号
规则和退出/换号行为见[实现说明](../../docs/development/user-auth-implementation-report.md)。
本版 token 只在内存保存，App 重启需要重新登录。旧匿名 `/v1/reading-preview` 返回 410。
新增页面和服务尚未在本机执行 SDK 编译/设备验收；下文 2026-11-27 的记录是原型历史证据，
不能代替本次登录验收。以下保留已有卡片原型与工具链说明。

基于 OpenHarmony API 20 的 ArkTS Stage 应用。输入带书名和页数的阅读需求后，可以在应用内查看 2×2、2×4、4×4 的版式。小卡显示书名与页数，横卡加入进度条，大卡另外突出百分比和剩余页数。

- **应用到桌面**会保存当前阅读内容，并更新已登记的「阅读进度」桌面卡片。首次从系统 Launcher 添加时，在桌面长按 App 图标进入卡片列表，再选尺寸。所有阅读卡实例共享最近一次保存的阅读内容，各自保留所选尺寸。用早期原型添加的卡片需要在桌面移除并重新添加一次，才能登记到更新列表。
- **保存 PNG**截取当前尺寸的卡片区域，通过系统文件选择器保存到用户选定的位置。

## 离线体验

打开 DevEco Studio，选择本目录为工程，使用已配置的 OpenHarmony API 20 SDK。打开 `entry/src/main/ets/pages/Index.ets` 后可以使用 Previewer 查看界面。示例输入为「做一张阅读进度卡，《人月神话》已经读了 80/200 页。」。本地解析支持类似 `《书名》80/200 页` 的输入。书名上限为 24 字，页数最多六位，且已读页数须介于零和总页数之间。

从仓库根目录离线构建：

```sh
source scripts/toolchain-env.sh
cd examples/native-card-app
printf 'sdk.dir=%s\n' "$OHOS_SDK_HOME" > local.properties
"$HVIGORW" --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap --offline --no-daemon
```

产物位于 `entry/build/default/outputs/default/entry-default-unsigned.hap`，包名为 `org.opencard.studio`。

## 联网生成

「联网生成」将当前需求交给 Mac 上的现有工作流。后端完成两次模型调用和 OpenHarmony 实编后，从经过校验的卡片规范提取书名、已读页数和总页数。App 用同一份结果渲染三尺寸，随后可应用到桌面或导出 PNG。阅读卡是 App 当前支持的联网卡片类型。

在仓库的 `backend` 目录启动服务：

```sh
uv run --offline --locked python -m opencard.mobile_preview \
  --project-root .. --task-root ../runs/mobile-preview-tasks
```

当前命令转交认证服务，监听运行电脑的 `127.0.0.1:8812`。DeepSeek 密钥只从服务进程环境读取；缺少密钥或 SDK 时仍可注册登录，生成返回 503，不交互输入密钥。使用已经启用 HDC 调试的目标设备时，可用 `hdc rport tcp:8812 tcp:8812` 把设备的本地端口转到该电脑，在本分支 App 中注册登录后点击「联网生成」。[OpenHarmony HDC 反向转发说明](https://github.com/openharmony/docs/blob/OpenHarmony-6.0-Release/zh-cn/application-dev/dfx/hdc.md#创建反向端口转发任务)

本机验证原话为「我正在看《机械宇宙》，这本一共有 240 页，我刚看到第 68 页。帮我做一张只看书名、已读和总页数的阅读进度卡。」。Mac 端 HTTP 返回「机械宇宙，68/240 页」，真实 DeepSeek 的需求与布局调用各一次，OpenHarmony API 20 实编通过。记录保存在本机 `runs/native-app-live-20261127`。此请求从 Mac 端发起，App 客户端使用该真实返回重放校验。

## 验证状态

- 2026-11-27，OpenHarmony API 20 离线实编通过。包内具有正式的 ReadingFormAbility、三种尺寸的 form_config、应用和卡片字节码。应用页面与三个尺寸的桌面卡片页面均用 SDK Previewer 采集截图，保存在本机 `runs/native-card-widget-20261127/`。
- 阅读示例、零页、读完和非法页数等 12 项输入断言通过。
- 2026-11-27，HarmonyOS 6.0.0 手机模拟器（API 20，`6.0.0.48`）实测安装和启动通过。应用内检查了三尺寸预览，通过系统文件选择器保存 4×4 PNG，系统 Launcher 添加的 2×2 阅读卡从 80/200 页更新至 120/200 页。截图和构建记录在本机 `runs/native-app-emulator-20261127/`。
- 同日在模拟器点击「联网生成」，通过 HDC 反向转发调用 Mac 工作流。DeepSeek 的需求和布局调用各执行一次，生成工程经 OpenHarmony API 20 实编通过。App 显示《人月神话》80/200 页（40%），点击「应用到桌面」后，已登记的 2×2 卡片从 120/200 页更新为 80/200 页。截图和任务记录在本机 `runs/native-app-emulator-live-20261127/`。CA1 实机验收待完成。 [CA1 兼容性记录](../../docs/board-compatibility-notes.md#2026-11-27--ca1-原生服务卡片验收)
