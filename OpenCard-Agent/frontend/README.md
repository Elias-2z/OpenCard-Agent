# 本地作品详情页

作品详情页使用现有任务库，支持打开旧作品、修改需求重新生成、切换版本、并排对比同一规格，以及给当前版本和尺寸保存反馈。重新生成沿用原有模型预算和构建校验，新版保存在独立请求中。

在 `OpenCard-Agent/backend` 下运行，把任务目录换成你手上的任务根目录。

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
uv run --locked python -m opencard.work_detail --project-root .. --task-root <任务目录>
```

浏览器打开 [http://127.0.0.1:8813](http://127.0.0.1:8813) 选择作品，也可从「按请求 ID 打开」直接进入某个版本。重新生成需要在启动服务的终端设置 `DEEPSEEK_API_KEY`。如需实编，在命令中同时传入 `--deveco-contents` 和 `--sdk-root`，指向已配置的 DevEco Studio 与 OpenHarmony SDK 根目录。

当两版都有同尺寸、同视口和同数据用例的登记截图时，页面并排显示截图。缺少匹配截图时，页面优先展示两版生成源码中的卡片文字，无法提取时使用已登记的布局和样例数据。反馈保存时绑定当前版本、尺寸和该布局修订。
