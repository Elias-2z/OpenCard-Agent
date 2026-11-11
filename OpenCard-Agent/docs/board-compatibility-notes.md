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
