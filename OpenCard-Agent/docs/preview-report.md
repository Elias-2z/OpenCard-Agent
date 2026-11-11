# 基准卡片预览验证

2026-11-11，通过 DevEco Studio 6.1.0.860 打开 examples/baseline-card，使用独立 OpenHarmony API 20 SDK（6.0.0.47）的 Previewer，打开 entry/src/main/ets/widget/pages/WidgetCard.ets，在右侧启用“预览器”。无需下载完整模拟器。

IDE 执行 PreviewBuild（pageType=card、previewMode=true），BUILD SUCCESSFUL，退出码 0。渲染结果显示 2×2 卡片的 Minimum（132×132）、Default（140×140）、Maximum（152×152）三个预览，均显示今日任务、完成软件工程作业、明天 18:00；较小尺寸任务文字自动换行。未修改卡片业务源码或核心配置。

截图：images/baseline-card-preview.png。预览初次加载较慢，刷新后显示正常。静态卡片预览不支持交互事件；本次仅验证界面，不代表模拟器、桌面添加或开发板运行验证。

再次打开：在 IDE 打开基准工程，打开 WidgetCard.ets，点击右侧“预览器”，等待构建与渲染，必要时点击“重新加载”。
