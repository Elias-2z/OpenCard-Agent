# A6 固定响应工作流复现入口

日期：2026-11-17。本轮新增 `python -m opencard.workflows.reproduce`，从工作流自带示例响应开始，实际执行环境探测、持久任务、源码生成、SDK编译和交接包导出。它是source_build复现入口，尚不自动完成预览验收或宿主Skill安装。

## 输入与执行

CLI显式要求project-root、output、deveco-contents、sdk-root。仓库根目录用于查找只读基准、能力/显示目标和[工作流拥有的示例响应](../../workflows/card-generation/example/requirements-response.json)；不再读取backend/tests或历史docs/logs脚本。示例布局见[布局响应](../../workflows/card-generation/example/layout-response.json)。需要仓库资源，只有Python wheel不足以运行该复现案例。

本入口固定为“本周学习：完成数据库实验，周五20:00截止”，三规格、normal生产数据，不能将该固定响应案例当作任意自然语言请求的大模型生成结果。响应候选保留现有Agent契约，程序元数据和正式引用仍由原角色模块注入；不改公共schemas/v0.1。

依次执行：

1. 拒绝已有输出或符号链接、模板/示例目录内输出；复用doctor检查锁定环境。环境BLOCKED时返回退出2，不读取示例、创建目录或消费调用预算。
2. 严格读取有大小上限的JSON，拒绝重复键并验证候选信封。只在检查后建立新输出目录；父目录需已存在。
3. 将两份固定响应交给实现ModelClient端口的本地回放器，严格按requirements→layout顺序，每次attempts=1、execution_kind=test，取消时不消费下一份响应；第三次或乱序请求拒绝。不实例化模型提供商客户端，不读取密钥，不使用网络传输。
4. 普通LocalTaskService提交并advance，预算上限2；原角色/容量/生成/源快照、M03登记和真实构建门禁全部保留。若环境在探测后变化或构建失败，保存任务与结果，不导出成功包、不重试。
5. 仅COMPLETED任务调用已有export_bundle，验证全部接受产物并导出evidence.zip；计算包SHA-256。生成前的环境报告保留NOT_RUN，最终真实构建结果读TaskView.checks，两者对应不同执行时点。

输出environment.json、fixture-inputs.json（两份示例原字节哈希）、tasks/持久库与独立构建目录、final-task.json、result.json，成功后另有evidence.zip。失败后保留诊断目录，不覆盖/清理用户文件；一般设置异常CLI返回固定错误码，已创建的中间文件保留供检查。PASS/FAIL/BLOCKED/WAITING_INPUT/CANCELLED分别退出0/1/2/3/1，PASS只指当前source_build与交接完成。再次执行必须选新输出目录，不能用该命令恢复旧付费任务。

## 实际新构建与交接

在仓库外新建干净工作目录，移除子进程模型密钥、PYTHONPATH/PYTHONHOME，执行已安装环境的Python `-I -m`；原始命令见[执行记录](../logs/workflow-reproduce-20261117/command.json)。产生新请求 `req_b48c36112b6a4b638e18af6f60f0af71`，输出保留于本机runs/workflow-reproduce-20261117。

| 检查 | 本轮结果 |
|---|---|
| 固定响应 | requirements/layout各一次，明确execution_kind=test，非真实API |
| 持久任务 | COMPLETED，modelCallsReserved=2/maxModelCalls=2 |
| 实际编译 | PASS，compiler_executed=true、execution_kind=tool、exit0，约3.9秒 |
| 工具链 | OpenHarmony API20/6.0.0.47、Node18.20.1、Java21.0.8、Hvigor6.23.7 |
| 产物交接 | 9份已接受产物，包含新的源码ZIP和未签名HAP |
| 独立离线核验 | 第二个干净工作目录，包内部完整性PASS |
| 新任务预览/设备 | NOT_RUN/NOT_RUN，previewReports为空，无旧截图继承 |

证据：[完整工作流结果](../logs/workflow-reproduce-20261117/result.json)、[最终任务](../logs/workflow-reproduce-20261117/final-task.json)、[编译报告](../logs/workflow-reproduce-20261117/build-report.json)、[原始构建日志](../logs/workflow-reproduce-20261117/build.log)、[M03执行证据副本](../logs/workflow-reproduce-20261117/execution-evidence.json)、[包索引](../logs/workflow-reproduce-20261117/bundle-manifest.json)、[离线核验](../logs/workflow-reproduce-20261117/offline-verification.json)。构建日志保留ArkTS/未签名/pkg-sdk-info-path警告，没有删除form核心配置来通过构建。实际HAP/ZIP/完整M03库在本机runs，不将索引副本冒充新环境的接受凭据。

新HAP SHA-256为`d15cf1e023e53b6107ca3bec69b70a0c1f774b14a46aa1dc25c0e093fa2a6ff4`。不同新请求与输出路径会产生不同引用和二进制哈希；复现应校验自己的新产物，不要求与历史字节相同。

## 验证与后续

395项pytest、Ruff、Mypy（60个源码文件）通过，见[原始检查结果](../logs/workflow-reproduce-20261117/code-checks.json)。新增10项测试覆盖前置阻塞不写目录、不覆盖已有输出/符号链接、模板内输出拒绝、重复JSON键拒绝、回放顺序与上限、取消不消费响应、真实生成/登记配合明确的阻塞或失败构建不导出成功包、CLI缺工具返回2。离线测试没有替代真实构建成功，成功路径以上述未替换SDK构建器的本机运行单独验收。

本轮0次付费模型请求，未连接设备/刷机/安装SDK/修改全局配置；未变更历史18例16 PASS、2 FAIL或上一任务六视口通过证据。新任务的普通数据预览还需独立受控采集。下一步围绕实际宿主交付最小Skill封装，复用当前入口，明确何时使用固定复现、何时需要授权的自然语言调用与人工适配验收；不扩展成任意Skill元生成器。
