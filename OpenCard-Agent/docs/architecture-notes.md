# 第一阶段技术决策

> 本文保留第一阶段历史构建决策。已有[实际预览](preview-report.md)及后续后端实现；以下“占位/未实现”等仅描述当时阶段。2026-11-12当前方向为[可复用生成与适配工作流](project-direction.md)，模块增量与下次任务见[代码调整计划](development/08-adaptation-code-change-plan.md)。本文不作为最新开发排序。

## 范围与结果

采用单一 ArkTS Stage entry 模块，服务卡片与应用共包。第一阶段只实现静态 2×2 基准，不开发 Agent、后端接口、网页或数据库。当前真实编译 PASS，最终配置已两次 clean build 成功；签名与运行显示仍未验收。

工程在当前仓库的 OpenCard-Agent 下，未删除已有用户文件。backend/frontend/schemas 是后续占位说明。

## 版本选择

- 独立 OpenHarmony API 20 / 6.0.0.47 SDK；compileSdkVersion、compatibleSdkVersion、targetSdkVersion 均为整数 20，runtimeOS 为 OpenHarmony，deviceTypes 为 default。
- 最低 API 暂设 20，避免未经板端确认宣称支持更旧系统。
- SDK 原始压缩包与官方 6.0 Release 校验值一致；包内 Beta1 标记保持原样，HAP 也保留此标记。
- 固定 DevEco Studio 6.1.0.860 的 Node 18.20.1、JBR 21.0.8、ohpm 6.1.1.830、Hvigor/plugin 6.23.7，已实测能构建此 OpenHarmony 工程。IDE 内置 HarmonyOS API 23 SDK 未用于该构建。
- 根 oh-package.json5 和 hvigor/hvigor-config.json5 的 modelVersion 均为 6.1.0，来自实际生成的官方 Empty Ability 模板。modelVersion 是构建模型版本，不是 SDK API 版本。
- 无业务三方依赖；ohpm install --all 成功且未生成锁文件。构建工具由完整性已验证的固定 IDE 安装包提供，不虚构 lockfile 或官方 wrapper。

## 卡片注册链

```text
AppScope/app.json5                    应用标识与资源
entry/src/main/module.json5
  ├─ abilities: EntryAbility          普通应用入口，提示从桌面添加卡片
  └─ extensionAbilities
      ├─ type: form
      ├─ srcEntry → EntryFormAbility.ets
      └─ metadata: ohos.extension.form → $profile:form_config
          └─ resources/base/profile/form_config.json
              └─ src → ets/widget/pages/WidgetCard.ets
```

EntryFormAbility 继承 FormExtensionAbility，onAddForm 返回 FormBindingData，onAcquireFormState 返回 READY。普通 main_pages 路由没有注册卡片 UI。最终 HAP 包含 form 扩展、form_config.json、ets/widgets.abc 和 ets/modules.abc，构建产物层面确认了服务卡片结构。

## 最小 UI 与静态数据

Column + 三个 Text 显示“今日任务”“完成软件工程作业”“明天 18:00”，只声明 2*2，isDynamic=false、updateEnabled=false。不加网络权限、定时器或复杂交互。“明天”是固定示例文案，不做日期计算。

2×2 是宿主逻辑网格尺寸，不是固定像素；使用百分比宽高、基础 padding 与浅/深色资源。布局、系统字体缩放和深色模式的真实显示仍须预览或宿主验收。没有使用 API 20 已废弃的 colorMode，也未配置只对 JS 卡片生效的 window 字段。

## 官方模板核对方式与限制

已通过 DevEco Studio 的 Application → Empty Ability 向导，在 `/tmp/OpenCardBaselineTemplate-20261110` 生成对照工程（Compatible SDK 选 6.0.0(20)）。该新 IDE 默认输出 HarmonyOS 项目，因此只用作结构/模型配置对照，未将其默认 SDK 设置复制进基准。

已在 IDE 菜单确认“文件 → 新建 → 服务卡片 → 静态卡片”入口。GUI 卡片向导操作未完成；改为直接读取已安装官方 Hello World 静态卡片、FormAbility、form_config 与 module 模板来核对当前最小实现，不声称卡片由 GUI 自动生成。模板文件及 SHA-256 见 [template-provenance.json](logs/template-provenance.json)。

基准的根/模块 hvigorfile 与官方生成模板一致地使用 appTasks/hapTasks；业务文案与配置按第一阶段要求精简。真实编译结果来自独立 OpenHarmony SDK，优先级高于对语法或模板兼容性的推测。

## 构建、签名与运行

unsigned debug HAP 保留所有卡片核心配置，只省略签名配置。两次 clean build 验证的是命令可重复成功，不承诺 ZIP 时间戳等因素下字节逐位一致。最终 HAP 校验和已保存。

开发板系统/API/Launcher 卡片入口未知；编译 PASS 不代表开发板安装或显示 PASS。下一阶段先确认宿主，再做签名及实际显示验收。后续 Agent 修复循环按最多三轮有依据的修复设计，不盲目重试。

## 官方资料

- [OpenHarmony Stage 项目创建及配置转换](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/quick-start/start-with-ets-stage.md)
- [创建 ArkTS 卡片](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-ui-widget-creation.md)
- [ArkTS 卡片配置](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-ui-widget-configuration.md)
