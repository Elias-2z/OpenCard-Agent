# 板端与模拟器版本选择（2026-11-11）

用户提出先确认板端兼容性，模拟器下载暂停。未连接开发板、未刷机。

## 当前结论

- 厂商资料说明 AtomPi-CA1 支持 OpenHarmony，但当前公开页面没有提供足以核实“具体稳定版本 + 4GB/64GB + ATK-MD0550M V1.4 屏幕和触摸 + 服务卡片”的版本矩阵。
- 不能仅依据 RK3568 芯片相同，便把 DAYU200/Toybrick 镜像当作 CA1 镜像。
- 查到社区 rkoh/openhm 的 6.1 LTS 板级适配，仓库明确记录已构建，但 CA1 的实际显示/触摸等未完成实机验收；只能作为候选研究资料，不能作为已验证可刷结论。
- 应先选 CA1 实际稳定可用的完整标准系统镜像，再确认 API 和服务卡片宿主，最后定应用 SDK/最低 API 与模拟器版本。
- 当前工程最低 API=20，源于先使用本机可用 SDK 建立编译基准，尚未证明板端支持 API 20。若板端只有 API 12，当前 HAP 不能直接用，应评估 API 12 SDK 并重编译、验证所用能力。
- HarmonyOS 模拟器是辅助演示环境，不能替代 OpenHarmony 板端兼容验收；两者版本号不要求相同，主要对齐所用 API 和卡片能力。

## 模拟器下载现状

用户已明确同意模拟器相关协议并授权下载。官方 CLI 已列出 HarmonyOS 6.0.0(20) Phone Release，软件版本 6.0.0.48；安装命令日志返回“Currently, this capability is available only in the Chinese mainland.”，没有下载成功。用户随后要求先讨论板端版本，暂停后续下载动作。

## 资料

- 厂商简介：https://wiki.alientek.com/docs/category/第一章-产品概述-3/
- 厂商资料盘入口：https://www.openedv.com/docs/boards/AtomPi/AtomPi-CA1.html
- 社区候选（非厂商实机验证保证）：https://gitcode.com/rkoh/openhm
- OpenHarmony 5.0 / API 12：https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-5.0.0-Release/zh-cn/release-notes/OpenHarmony-v5.0.0-release.md
- 最低兼容 API 与 runtimeOS：https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/quick-start/start-with-ets-stage.md

## 2026-11-11 用户恢复模拟器安装

用户明确要求安装原定 HarmonyOS 6.0.0（API 20）Phone 镜像。重试官方 CLI，输出仍为 `Currently, this capability is available only in the Chinese mainland.`，没有开始下载（命令虽退出 0，不能视为安装成功）。日志：`docs/logs/emulator-install-resume-20261111.log`。

通过 DevEco Studio 欢迎页 → 更多操作 → 设备管理器 → 安装，官方界面报错：`找不到下列组件：emulator 请验证网络连接并重试。` IDE 日志另有远端 OpenHarmony SDK 请求读取超时。当前状态 BLOCKED，未安装镜像；没有改动代理、地区或系统网络配置。

用户转述正点原子客服：早期宣传已删除，资料盘鸿蒙镜像仅可演示运行、不支持二次开发，外设适配未完善。因此撤回将旧宣传文案作为 CA1 具备可用 OpenHarmony 开发支持的依据；现阶段不以该板为可靠验收设备。

## 2026-11-27 · CA1 原生服务卡片验收

目标是让 AtomPi-CA1（RK3568、4 GB、64 GB eMMC）的 OpenHarmony 桌面显示原生 2×2「今日任务」。本轮采用 HDMI 作为首个显示验证目标。板上上次实测启动的是 Debian 11.10。换装 Debian 之前，这块板曾启动 OpenHarmony 3.2.11.9，HDC 可识别，采集到的设备树标识含 `rk3568-toybrick-dev-linux`。OpenHarmony 3.2 对应 API 9，旧系统的 HAP 安装和桌面卡片能力无验收记录。现有备份为部分分区及文件级归档。[OpenHarmony 3.2 发布说明](https://github.com/openharmony/docs/blob/master/zh-cn/release-notes/OpenHarmony-v3.2-release.md)

| 候选 | 可确认 | 尚需验证 |
| --- | --- | --- |
| `rkoh/openhm` 的 CA1 适配 | OpenHarmony 6.1 LTS（API 23），明确列出 `rk3568-atompi-ca1`。维护者记录 RK3568 构建成功并导出约 4.14 GB 的镜像文件，包含引导件。 | 未找到可核实的公开成品下载链接。维护者记录中的 RK3568 串口样本为 Toybrick 设备树，CA1 启动、HDMI、HAP 和桌面卡片都待验证。 |
| Gitee 社区 CA1 移植 | OpenHarmony 5.0.0 Release（API 12）源码线索。 | 可获取的成品、CA1 外设及桌面能力待验证。当前 API 20 基准 HAP 超出该版本，若采用需用匹配 SDK 单独编译。 |

来源：[6.1 LTS 适配仓库](https://gitcode.com/rkoh/openhm) · [5.0.0 移植仓库](https://gitee.com/OpenHarmony_rk_equipment_transplantation/manifest) · [OpenHarmony 版本与 API 对照](https://github.com/openharmony/release-management/blob/master/OpenHarmony-RoadMap-en.md)

已经检查本机 `entry-default-unsigned.hap`。包名为 `org.opencard.baseline`，内含 `EntryFormAbility`（`type=form`），包内清单的最低和目标 API 都为 20，`apiReleaseType` 为 `Beta1`，当前文件未签名。获取目标固件后，应核对设备 API 和发行类型，再按目标的调试签名规则构建安装包。

最小实机验收顺序：

1. 获取明确适用于 CA1 4 GB/64 GB 的镜像、校验值和维护者的启动说明。优先核实是否支持从 TF 卡试启动。
2. 启动后检查板型、实际 API、发行类型、HDMI、HDC、包管理和 Launcher 的卡片入口。
3. 安装适用于该系统的已签名基准 HAP，从 Launcher 添加 2×2 卡片并截图。截图须显示「今日任务」「完成软件工程作业」「明天 18:00」。

当前状态 **BLOCKED**，缺少可核实且可取得的 CA1 候选成品镜像。板端连接、HAP 安装和桌面渲染均未执行。基准工程实编仍有独立记录。[构建报告](build-report.md) · [OpenHarmony HDC 安装指引](https://github.com/openharmony/docs/blob/master/zh-cn/application-dev/dfx/hdc.md) · [OpenHarmony Launcher](https://github.com/openharmony/applications_launcher/blob/master/README_zh.md)


## 2026-12-01 · 6.1 LTS CA1 候选预检查

用户选择尝试在 CA1 上运行当前原生 App，开始核验本机下载的 rkoh/openhm。检查对象提交为 9c36d237d3de453db346ee4675914e79c7d5897b，尚未执行系统源码同步、系统编译或板端烧录。

- 仓库自带 check_manifest.sh 执行成功，包含 manifest XML、板级元数据和 shell 语法校验。该结果只表示静态输入检查通过。
- RK3568 板级 README 和 SOURCE-INFO 明确说明，CA1 DTS/DTSI 源于旧 4.1r 适配，接入 Linux 5.10。HDMI 路由和双以太网节点存在，运行能力仍需实机验收。
- apply_alientek_board.sh 对 RK3568 复制 CA1 DTS/DTSI，并把所选 DTB 名写入 out/board 记录。当前尚未找到它修改实际 RK3568 DTB 构建入口的逻辑，55 个 patch 文件中也未搜到 rk3568-atompi 或 toybrick-dev 的目标替换。另查上游 device_board_hihope 的 master 构建脚本，调用 make-ohos.sh TB-RK3568X0。该 master 文件仅是风险线索，尚未获得目标 6.1-LTS 实际展开版本，不据此断言目标必然错误。全量构建前须验证最终内核采用 rk3568-atompi-ca1。
- 本机可用磁盘约 74 GiB，Docker CLI 存在但 daemon 未运行。候选 Dockerfile 引用本地 rk3588-ubuntu-base:24.04 基础镜像，并显式安装 amd64 libtinfo5 包，不能直接假定适合 Apple Silicon 原生容器。
- 本次查询仓库 releases API 返回空列表。README 的约 4.14 GB 产物记录仍没有可核实的公开下载地址。

下一步所需资源为维护者提供的 CA1 构建产物，或具备数百 GB 工作空间的 x86_64 Ubuntu 构建环境。先核对内核 DTB 和显示驱动组合，再构建系统。当前原生 App 最低 API 20，板端系统 API 足够后还须验证发行类型、安装、运行和桌面卡片框架。


## 2026-12-03 · 平台身份和 CA1 适用性复核

老师要求以 OpenHarmony 为目标，并允许更换开发板。本轮仅检查本机材料和公开资料，HDC 查询无连接设备，未重新运行模拟器或连接板子。

### 平台身份

本机用户下载镜像 sdk-pkg.json 明确标识 guestVersion=HarmonyOS 6.0.0.48(SP1)、apiVersion=20、releaseType=Release。因此此前模拟器运行证据属于 HarmonyOS 手机模拟器。工程 examples/native-card-app 和 examples/baseline-card 的 runtimeOS 均为 OpenHarmony，最低、编译和目标 API 均为 20。local.properties 指向 Library/OpenHarmony/Sdk，SDK 的 ETS 包标识 6.0.0.47 / API 20 / Beta1。

已证实 OpenHarmony SDK 实编以及该工程在 HarmonyOS 模拟器上的运行。OpenHarmony 板端兼容和华为手机真机兼容都没有完成验收。模拟器接受了未签名包，真机需按目标平台完成签名、设备授权和版本能力检查。华为手机应明确是支持相应 API 的 HarmonyOS 原生应用系统，不能外推到任意型号或旧版本。

### CA1 结论

CA1 硬件具备运行标准系统的基础，旧 3.2 系统运行记录也存在。学长项目提供的是 3.2 Release 镜像，不能直接安装当前最低 API 20 的包。6.1 社区适配仍无 CA1 上电、HDMI、第三方 HAP 与原生桌面卡片的实机证据。其编译记录明确说明已有 RK3568 串口样本对应 Toybrick。不能将此状态记为 CA1 硬件不可能运行，也不能认定它已具备当前 App 的部署条件。

在项目交付周期内，CA1 属于高投入、进度难估计的系统移植路线。老师允许换板后，建议优先选择厂家能提供匹配板型的 OpenHarmony 标准系统完整镜像、API 20 或以上、HDC 调试安装、ArkUI/ArkTS 原生应用和 Launcher 服务卡片演示的设备。API 数字满足只是必要条件，还需发行类型、系统能力、签名和实机功能验收。

参考：
- 华为应用兼容性说明：https://developer.huawei.com/consumer/en/doc/harmonyos-releases/app-compatibility-intro/
- 华为调试与签名：https://developer.huawei.com/consumer/cn/doc/app/agc-help-debug-overview-0000001955332054/
- CA1 6.1 候选：https://gitcode.com/rkoh/openhm
