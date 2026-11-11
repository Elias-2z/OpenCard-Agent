# 构建验证报告

**最终状态：PASS。最终配置下，两次 clean → assembleHap 均实际成功，退出码均为 0。**

日期：2026-11-10，Asia/Shanghai。工具链：DevEco Studio 6.1.0.860 / Node 18.20.1 / JBR 21.0.8 / ohpm 6.1.1.830 / Hvigor 6.23.7；独立 OpenHarmony API 20 / 6.0.0.47 五组件 SDK。未使用 IDE 内置 HarmonyOS API 23 SDK。

## 实际执行记录

| 时间 | 状态 | 结果与日志 |
| --- | --- | --- |
| 18:10:42 | BLOCKED | 缺工具链，编译未执行；[预检日志](logs/build-20261110-181042-489820.log) |
| 18:39:36 | FAIL | Hvigor 执行，00303024：根 oh-package 缺少 modelVersion；[日志](logs/build-20261110-183936-949422.log) |
| 18:40:10 | FAIL | 00308018：缺 Native/Previewer，触发 SDK 许可/下载检查；[日志](logs/build-20261110-184010-027065.log) |
| 20:24:40 | PASS | 补齐五组件后首次真实编译成功；[日志](logs/build-20261110-202440-135392.log) |
| 20:26:07 / 20:26:09 | PASS | 显式 targetSdkVersion=20 后 clean + build 成功；[clean](logs/clean-20261110-202607-1.log)、[build](logs/build-20261110-202609-202078.log) |
| 20:26:12 / 20:26:13 | PASS | 最终同一配置第二次 clean + build 成功；[clean](logs/clean-20261110-202612-2.log)、[build](logs/build-20261110-202613-294595.log) |

失败后只进行了两项有依据修复：按官方模板补齐构建模型版本；按实际 SDK 检查补齐同一官方包的 native/previewer。没有伪造许可标记，没有删除 form 配置，没有换用 HarmonyOS SDK。之后显式设置 targetSdkVersion 消除目标 API 未声明警告。

## 命令与重复构建

从项目根目录：

```sh
source scripts/toolchain-env.sh
python3.11 scripts/build_baseline.py
```

真实 build 命令（工作目录 examples/baseline-card）：

```sh
"$HVIGORW" --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap
```

两轮复验每轮先在同目录执行：

```sh
"$HVIGORW" --mode module -p product=default -p module=entry@default clean
```

clean 和 build 均保存原始日志；构建脚本还输出同名 JSON，含 compiler_executed、exit_code 和产物路径。配置检查 tests/check_baseline.py 是单独的静态检查，不被算作编译成功。

## 产物验证

路径：`examples/baseline-card/entry/build/default/outputs/default/entry-default-unsigned.hap`，90,289 字节。

```text
SHA-256: 77ea9c8d3dde677b3d8b43ac8847f53ae844c52a7a785fc4ad8d46117fc92a81
```

已直接打开 HAP 验证：

- module.json 的 compileSdkType=OpenHarmony，compileSdkVersion=6.0.0.47，minAPIVersion/targetAPIVersion=20，deviceTypes=[default]。
- extensionAbilities 有 EntryFormAbility，type=form，metadata 中有 ohos.extension.form 与 $profile:form_config。
- resources/base/profile/form_config.json 为 arkts、isDynamic=false、updateEnabled=false，默认与支持尺寸均为 2*2，并指向 WidgetCard.ets。
- 包含 resources.index、app_icon.svg、ets/widgets.abc、ets/modules.abc。

[机器可读 HAP 核验证据](logs/hap-verification-20261110.json)。固定三段文案同时经源码配置检查确认；未通过实际渲染截图验证显示。

## 非阻断警告与未验证范围

- ArkTS 提示 createFormBindingData 可能抛异常；基准与官方简单生命周期模板一致，目前未扩展错误处理。
- API 20 BundleTool 提示 `--pkg-sdk-info-path is invalid!`；真实打包及 PackingCheck 均成功，关键卡片配置与字节码已验证。仍保留这条警告，不宣称工具组合无任何警告。
- No signingConfig found：预期产物为 unsigned HAP，未伪造签名成功。
- apiReleaseType 保持原包 Beta1 标记；官方 Release 压缩包校验已匹配，不改 SDK 元数据。

首次 Hvigor 初始化安装 pnpm 10.27.0，npm 输出过一条高危依赖审计提示；未用 npm audit fix --force 擅自改动厂商工具链。当前应用无业务三方依赖。

没有签名、设备连接、安装、启动、卡片列表发现或显示验收。开发板系统和卡片宿主仍未知。

## 状态标准

PASS：真实 Hvigor 命令退出 0，且本轮新 HAP 通过基础结构校验；FAIL：实际执行后失败或产物校验失败；BLOCKED：缺工具/权限等而未执行。当前达到的是实际编译与同机重复构建 PASS。
