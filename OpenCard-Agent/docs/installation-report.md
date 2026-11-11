# 当前安装结果

2026-11-10：**安装已完成，实际编译与两次 clean build 均 PASS。**

DevEco Studio 6.1.0.860 Mac ARM 已安装至 /Applications/DevEco-Studio.app；Node 18.20.1、JBR 21.0.8、ohpm 6.1.1.830、Hvigor 6.23.7 已实测。官方 ZIP 的 SHA-256 验证、应用签名完整性及 macOS 公证检查均通过。首次 IDE 协议由用户亲自接受，可选统计共享未勾选。

OpenHarmony SDK 五组件均为 API 20 / 6.0.0.47，位于 ~/Library/OpenHarmony/Sdk/20。首次只装 ets/js/toolchains；实际 Hvigor 检查要求 native/previewer 后，已从同一官方校验匹配包补齐（分别约 2.97GB / 0.54GB 文件内容），并随后构建通过。未下载替代 SDK、未改写 license 标记或 Beta1 元数据。

安装包保留于 ~/Downloads/OpenCard-installers，应用约 9.4GiB、ZIP/DMG 约 6.9GiB、独立 SDK 约 3.9GiB。未使用 sudo、未修改全局 PATH/系统代理、未连接开发板。

[当前环境报告](environment-report.md) · [构建报告](build-report.md) · [IDE 安装证据](images/deveco-ready.png)

以下保留早期安装过程记录，里面的“待完成/等待登录”等是历史状态，以本节与构建报告为准。

---

# 开发工具安装记录

2026-11-10，Asia/Shanghai。用户已同意安装上轮提出的开发软件与构建依赖。

## 已完成：OpenHarmony SDK

- 安装根目录：`/Users/2zelias/Library/OpenHarmony/Sdk`。
- API 目录：`20`。
- 安装组件：ets、js、toolchains，均为 6.0.0.47；包内原始 `releaseType` 均为 `Beta1`，未改写。
- 三组件文件内容合计 578,650,388 字节，约 552 MiB；未安装 native、previewer 或模拟器。
- 已设置基准工程本机 `local.properties` 指向 SDK 根目录；该文件在 `.gitignore` 中，不作为可移植工程配置提交。
- 检查 `hdc` 与 `restool` 为 Mach-O arm64；`hdc -v` 返回 `Ver: 3.2.0b`。未枚举或连接设备。

### 官方来源校验

本地旧文件名不包含原始下载版本，先前曾按包内 Beta1 标记对照 6.0 Beta1 发布说明。进一步检索发现 **6.0.0.47 对应 OpenHarmony 6.0 Release 官方发布 SDK**。

从官方仓库成功获取的 Release 校验值：

```text
https://repo.huaweicloud.com/openharmony/os/6.0-Release/L2-SDK-MAC-M1-PUBLIC.tar.gz.sha256
d4b0c942cbc8dfc7f28f49c0f33648f332d43c3a51399f2463655c2ef1f2c659
```

本地压缩包在解压前重新计算 SHA-256，与该值完全一致。因此确认它与官方 Release 下载包相同，复用本地包，不重新下载。**发布标签与包内 Beta1 元数据不一致仍被保留记录**，后续用真实构建判断工具兼容性。

对照用的 6.0 Beta1 官方 Mac ARM 包 SHA-256 为 `efc1d3e7ff18eef5c07be1d06800ac52d846796d3a81817aa25e161c0f110b36`；与本地包不同是因为发布包不同，不能据此认定本地包损坏。

安装前验证 tar 中选定 ZIP、拒绝路径越界/符号链接，目标目录不存在才解压，保留执行权限；没有覆盖旧 SDK。

[机器可读安装记录](logs/sdk-install-20261110.json)

## 待完成：DevEco Studio

候选仍为官方 **DevEco Studio 6.1.0 Release（6.1.0.860）Mac ARM** 及其配套 JBR/Node/ohpm/Hvigor。官方版本说明已核实版本存在。

官方下载中心跳转华为账号登录；已在本聊天浏览器打开并请用户自行登录。当前没有下载或安装 IDE，没有接触用户密码、验证码或凭据。

用户完成登录后，继续选择对应安装包、校验、安装 IDE，再核实实际工具版本与 API 20 支持。若出现必须接受的 EULA，将在实际协议步骤请用户确认/自行处理。

当前剩余磁盘约 172 GiB，下载及安装仍按上轮 25 GB 整体预算执行。不修改系统代理、全局 PATH 或 shell 启动配置，不使用 sudo。

## 当前构建状态

BLOCKED：SDK 阻塞已解除，仍缺 IDE/Hvigor/ohpm 和适配的 Java/Node。未执行 ArkTS 编译，不产生 PASS 记录。

## 官方参考

- [OpenHarmony 6.0 Release 发布说明](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/release-notes/OpenHarmony-v6.0-release.md)
- [SDK 官方下载包](https://repo.huaweicloud.com/openharmony/os/6.0-Release/L2-SDK-MAC-M1-PUBLIC.tar.gz)
- [SDK 官方 SHA-256](https://repo.huaweicloud.com/openharmony/os/6.0-Release/L2-SDK-MAC-M1-PUBLIC.tar.gz.sha256)
- [DevEco Studio 6.1.0.860 配套说明](https://developer.huawei.com/consumer/en/doc/harmonyos-releases/deveco-studio-new-features-610/)
- [华为官方下载中心](https://developer.huawei.com/consumer/cn/download/)
