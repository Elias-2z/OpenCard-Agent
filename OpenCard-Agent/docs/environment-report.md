# 环境检查与安装结果

日期：2026-11-10，Asia/Shanghai。首次只读检查后已获得用户安装授权。未使用 sudo、未修改全局 PATH/系统代理，未连接开发板或刷机。

| 项目 | 状态 | 已核实结果 |
| --- | --- | --- |
| macOS / CPU / 内存 | 已安装 | 26.7.1，25G241；Apple M5，arm64，10 核，16GB |
| 磁盘 | 可用 | 首检约 178GiB；本轮结束检查约 113GiB，以实时 df 为准 |
| DevEco Studio | 已安装并启动 | 6.1.0.860，Mac ARM；`/Applications/DevEco-Studio.app` |
| OpenHarmony SDK | 已安装、构建已验证 | API 20 / 6.0.0.47，五组件齐全；`~/Library/OpenHarmony/Sdk/20` |
| HarmonyOS SDK | 已安装，未用于基准构建 | IDE 内置 HarmonyOS 6.1.0 / API 23 / 6.1.0.105，含 hms 与 openharmony 组成部分 |
| Java | 配套版本已可用 | IDE JBR 21.0.8；系统 java_home 初检没有运行时；其他 IDE Java 25 未用于构建 |
| Node.js | 配套版本已可用 | IDE 18.20.1；全局 Homebrew 26.6.0 保留，未用于构建 |
| ohpm | 已可用 | 6.1.1.830；空业务依赖安装成功 |
| Hvigor | 已可用 | 6.23.7；真实 assembleHap 成功，最终配置两次 clean build 成功 |
| hdc | 已可用 | 独立 SDK toolchains/hdc，arm64，3.2.0b；仅查版本，未操作设备 |
| Python / uv | 已安装 | Python 3.11.16、uv 0.13.4；默认 python3 另为 3.14.6 |
| 开发板 OpenHarmony 与卡片宿主 | 待确认 | 本阶段没有连接；不能确认系统、API、Form Manager、卡片渲染及 Launcher 支持 |

## 来源、完整性与安装位置

DevEco Studio 来自登录后的[官方下载中心](https://developer.huawei.com/consumer/cn/download/deveco-studio)，选择指定历史版本 6.1.0.860 Mac ARM，页面显示 3.4GB，实际 ZIP 3,694,738,017 字节。SHA-256 与官网一致：

```text
3aa16cf07f9cb54800ce72d82eaccf2e6eda5d3a14967850f84c0985d95c609d
```

`codesign --verify --deep --strict` 通过，`spctl --assess` 返回 accepted / Notarized Developer ID，签名 Huawei Device Co,. LTD，TeamIdentifier TZEA3TN37Q。用户亲自接受首次启动协议，统计数据共享未勾选。

OpenHarmony SDK 复用本地原有压缩包：

```text
/Users/2zelias/Documents/Codex/2026-11-10/wo/work/openharmony-mac-arm64-sdk.tar.gz
SHA-256: d4b0c942cbc8dfc7f28f49c0f33648f332d43c3a51399f2463655c2ef1f2c659
```

与[官方 6.0 Release Mac ARM 校验文件](https://repo.huaweicloud.com/openharmony/os/6.0-Release/L2-SDK-MAC-M1-PUBLIC.tar.gz.sha256)完全一致。先前依据 Beta1 标记对照 6.0 Beta1 的判断已经修正；真实来源是官方 6.0 Release 下载包。其内部元数据仍标 Beta1，保持原样且如实记录，未伪造兼容性。

先解压 ets/js/toolchains；真实 Hvigor 校验要求 native/previewer 后，再从同一已验证压缩包补齐。没有下载另一套 SDK，没有改写 license 接受文件。五组件版本一致，并已通过真实构建。

IDE 约 9.4GiB、安装 ZIP/DMG 约 6.9GiB、独立 SDK 约 3.9GiB，合计约 20GiB，符合先前 25GB 预算；安装包保留供复用。详见[安装记录](installation-report.md)。

## 使用方式与边界

`source scripts/toolchain-env.sh` 仅在当前终端选用 IDE 配套工具与独立 OpenHarmony SDK，不修改全局环境。IDE 内置 SDK 目录即便包含 openharmony 子目录，也不能据此替代独立 OpenHarmony SDK；最终 HAP 的 compileSdkType 已验证为 OpenHarmony。

官方当前安装文档列出 macOS ARM 26 支持；本机 M5 已实测 IDE 启动、命令行构建通过。不能将这些结果推广为开发板运行兼容保证。

## 官方参考

- [macOS ARM 安装要求](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/ide-software-install)
- [DevEco Studio 6.1.0.860 配套说明](https://developer.huawei.com/consumer/en/doc/harmonyos-releases/deveco-studio-new-features-610/)
- [OpenHarmony 6.0 Release 发布说明与 SDK](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/release-notes/OpenHarmony-v6.0-release.md)
