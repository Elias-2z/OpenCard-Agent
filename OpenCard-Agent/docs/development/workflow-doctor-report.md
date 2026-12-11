# A6 环境探测薄入口

日期：2026-11-17。本轮新增 `python -m opencard.execution.doctor`，在执行生成任务前检查当前构建器锁定的工具链探测项；不创建任务、不调用模型或构建、不安装 SDK。

## 检查范围

入口直接调用 `HvigorBuildRunner.probe`，共享其版本规则：OpenHarmony API20的ets/js/native/previewer/toolchains五组件元数据均为6.0.0.47 Beta1；实际执行指定目录下的 Node `--version`、Java `-version`，各5秒超时，要求v18.20.1/21.0.8；读取Hvigor6.23.7元数据并检查hvigorw.js存在。Python运行版本要求3.11或3.12，与项目依赖范围一致。返回系统内核、架构及Python版本，内核release不是macOS营销版本。

`--require-model-key`仅在显式传入时检查执行进程的DEEPSEEK_API_KEY是否非空白，采用与模型适配器相同的规则。输出NOT_CHECKED/PRESENT/MISSING，不打印密钥、长度或哈希，不建立模型客户端，不验证账号/余额/模型名/网络或API有效性。默认离线探测不要求密钥。

报告为内部 `workflow_environment_probe / probeVersion=1`，scope固定 `locked_source_build_prerequisites`。status PASS、退出0，仅表示本次已实现检查项满足；BLOCKED、退出2，表示缺少/不匹配的工具或显式要求的密钥。保留结构化issues及固定错误码，不返回工具原始stderr或异常文本。报告始终注明buildStatus/modelRequestStatus/previewStatus/deviceStatus为NOT_RUN，不建立编译或适配PASS。

本轮将原构建环境过滤提取成共享小函数，版本探测子进程现在也移除NODE_OPTIONS、NODE_PATH、JAVA_TOOL_OPTIONS、JDK_JAVA_OPTIONS和DEEPSEEK_API_KEY；构建执行仍使用原过滤集合，不改变全局环境或版本门禁。这是已有执行逻辑的复用，没有新增SDK或工具版本规则。

该命令**不检查整个开发环境**：IDE UI启动与应用版本、ohpm/hdc、磁盘余量、完整SDK二进制、依赖下载可达性、模板/输入合法性和实际渲染能力不由本入口认证。SDK五组件元数据通过不等于Previewer已经可渲染，工具探测通过也不等于后续编译一定成功。模板/能力/目标及HAP的门禁继续由原提交、生成和构建流程负责。缺SDK时如实BLOCKED，不自动下载安装或切换到HarmonyOS SDK。

## 用法

在backend目录：

```sh
uv run --locked python -m opencard.execution.doctor \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

若准备执行本次已获预算授权的真实模型任务，在同一终端自行配置密钥后，可追加`--require-model-key`；该选项本身仍无API请求、无费用。命令不保存报告文件，如需保存可以将stdout重定向到自行指定的新文件；它不初始化M03、任务数据库或工作目录。`uv run`可能按uv自己的规则同步Python依赖，doctor模块本身只做上述本地检查。

## 本机实际验证

使用当前安装环境的Python，从仓库外干净临时目录执行`python -I -m`，移除子进程的模型密钥和PYTHONPATH/PYTHONHOME，完成三个真实CLI场景；命令、退出码与工作目录无写入断言见[执行记录](../logs/workflow-doctor-20261117/commands.json)。

| 场景 | 结果 | 含义 |
|---|---|---|
| 当前已安装工具链 | PASS、exit0、密钥NOT_CHECKED | 已实现的锁定工具检查通过 |
| 不存在的IDE/SDK目录 | BLOCKED、exit2 | 5个SDK元数据及Node/Java/Hvigor检查缺失，未创建传入目录 |
| 现有工具链且显式要求缺失密钥 | BLOCKED、exit2、MISSING_API_KEY | 仅环境配置检查，无外部调用 |

证据：[本机结果](../logs/workflow-doctor-20261117/installed.json)、[工具缺失](../logs/workflow-doctor-20261117/missing-tools.json)、[密钥缺失](../logs/workflow-doctor-20261117/missing-key.json)。实际Node/Java均在限定版本环境下响应，SDK及Hvigor元数据匹配；未重新编译、预览、运行模拟器或操作开发板。

## 代码验证与下一步

385项pytest、Ruff、Mypy（58个源码文件）通过，见[原始代码检查输出](../logs/workflow-doctor-20261117/code-checks.json)。新增16项离线测试涵盖共享probe调用、版本/组件/入口缺失、非法元数据、超时与不可执行、Python版本范围、默认跳过密钥、空白密钥拒绝、只报告配置存在且不传递凭据、全局环境不变、无构建/模型客户端、源文件无变化和CLI无目录创建。离线测试的元数据/版本响应是明确替身，不视为SDK真实执行证据；实际探测记录单独保存。

下一步补工作流拥有的固定响应复现入口：先doctor，再用已有生成/构建/任务模块产生新的受控任务与交接包，不将旧包当作新构建。继续保留人工预览接入边界，再确定宿主Skill格式。历史18例仍16 PASS / 2 FAIL，真实DeepSeek三规格、其他字体/主题和设备宿主未由本轮验证。
