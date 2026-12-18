# 开发者接口验收复现

沿用静态 JSON、双角色、CLI 和现有证据登记，不增加宿主集成或动态刷新。测试输入仅使用模拟或脱敏数据。

## 独立项目与真实模型

在独立 Git 项目安装同一份项目 Skill，按 Skill 的 execution.md 设置指向 OpenCard 工程的绝对路径。输入 JSON 留在消费项目，任务库独立保存；可以从其子目录使用相对 data-file 提交，再跨进程通过 requestId 查询、advance 和 export-bundle。配置工具链后推进原 RECEIVED 任务即可，无需重提。

每任务 max-calls=2、max-active-seconds=360；复用已获授权的进程凭据，不写入命令参数、仓库或日志。失败保留原任务，排查后确需复测才建新任务，不能重置预算。先确认 state=COMPLETED、build=PASS、包 integrity=PASS，再做截图。

## Windows 后台 SDK 截图

使用锁定的现有 DevEco 6.1.0.860、API20 / SDK6.0.0.47，以及已准备好的 Python 环境。设置 PYTHONPATH 为本工程 backend/src 的绝对路径，从工程根执行：

```text
python scripts/developer_preview.py --project-root <工程绝对路径> --task-root <任务库绝对路径> --request-id <已完成任务ID> --output <全新且独立的输出目录> --deveco-contents <已有DevEco目录> --sdk-root <包含20的SDK根目录>
```

输出目录必须与工程、任务库分离且尚不存在；失败保留诊断，不覆盖重跑。脚本不启动 IDE、桌面控制器或模拟器。每批最多 600 秒，单个采集最多 120 秒。源码副本只增加 @Preview 和确定性尺寸默认值；生产源码、数据、HAP 和任务预算保持不变。现有 attach-preview 重新派生预览快照校验哈希，只接受这两种确定性副本，不接受任意改源或锁错尺寸的图。

SDK 在副本上实编及 PreviewBuild，通过隐藏 Previewer 的 LoadDocument 图像流返回截图。采集核对目标 vp 尺寸，dpi=160、中文、浅色、默认字体。每图的源码、输入、目标、采集时间、PNG 和原始流保留。capture-state.json 记录逐项结果，registry 存放已接受证据；evidence-captured.zip 包含挂接后的结果。采集成功仅证明 render，visualStatus 默认 NOT_RUN；历史检查项 checks.preview 与设备运行状态不会被改成 PASS。

## 评审与交接

逐图核对必需字段、数值、单位、日期、趋势点序、截断、重叠和可读性。用已有 register_manual_preview / preview_cli 或 PreviewObservation 的已接受记录登记明确的 reviewer、带时区时间和逐图结论，然后用 PreviewSelection 挂接同一任务并导出新 ZIP。保留先前的 NOT_RUN 或 FAIL 报告，不覆盖历史。所有原始图仍可独立查看。

助手实际看图后的结论必须标明“助手视觉复核”，不能填写为独立人工签字。独立人工评审需实际评审者提供结论；未取得时保持 NOT_RUN。本轮生成的评审模板和总览仅用于复核，不会自动批准。正常样例六视口的通过也不覆盖长文本、空数据、其它字体、独立机器或设备运行。
