# 原生作品版本与反馈验收

2026-12-12，基于 master 6854052。

## 已实现

- 修复 ArkUI 属性重名、注册返回参数及空 POST 请求问题。
- 原生作品详情接入继续编辑、历史版本、版本对比和按尺寸反馈。
- 新接口通过当前认证用户解析作品和任务，保留原作品及分支版本。
- 新版本继承父任务尺寸和显示目标，每次生成最多调用模型两次。
- 反馈绑定被查看作品已接受的布局，重复提交相同反馈不会重复保存。

## 验证

- 后端账号、作品库、版本及反馈定向回归 100 passed、1 skipped。跳过项为 Windows 环境无法创建符号链接。
- 原生客户端逻辑测试 27 passed。
- DevEco Studio 6.1.0.860、API 20 原生 App 编译及模拟器安装启动成功。
- 固定模型响应配合真实 SDK 构建三个版本，模拟器验证继续编辑、分支保留、版本对比和反馈读回。
- 三种尺寸的版本预览数据正确，反馈仅出现在被反馈版本。
- 单次真实 DeepSeek 初始作品生成完成，真实 SDK 构建成功并进入账号作品库。真实模型的版本编辑尚未专项验收。
- Ruff、相关后端文件 Mypy 和 git diff --check 通过。

## 本地复测

在 OpenCard-Agent 目录运行以下命令，TempParent 使用已有的可写短路径。

```powershell
.\scripts\test-native-windows.ps1 -TempParent D:\Doc
```

本地 API 入口为 python -m opencard.api。需要配置 DEEPSEEK_API_KEY、OPENCARD_SDK_ROOT 和 OPENCARD_DEVECO_CONTENTS 后才能在线生成。密钥只在服务进程环境加载，不随源码提交。

## 验收边界

已验证本地后端及鸿蒙模拟器。公网部署、物理设备、无障碍和大字体适配尚未专项验收。App 中的 APP_RENDER 预览为示意，不能代替生成工程的 SDK 渲染截图。
