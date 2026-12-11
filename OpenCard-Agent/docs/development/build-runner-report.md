# M05：可复用构建器与一条命令生成编译

日期：2026-11-11。结果：**组合命令真实执行 PASS，预览/设备运行 NOT_RUN**。

## 可执行入口

在OpenCard-Agent目录、依赖已按backend/README.md安装的前提下：

```sh
backend/.venv/bin/python -m opencard.bootstrap \
  --card backend/tests/fixtures/smoke_static_2x2/card-spec.json \
  --layout backend/tests/fixtures/smoke_static_2x2/layout-spec.json \
  --template examples/baseline-card \
  --template-manifest schemas/examples/v0.1/source-manifest.json \
  --output runs/my-pipeline \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

这是结构化输入的确定性流程，不是自然语言生成。输出目录必须不存在；不会覆盖已有输出。组合入口写source和source-manifest.json，再构建独立build/workspace副本；原模板和source都不受构建器修改。

只构建已有快照可使用`python -m opencard.execution.cli --project ... --manifest ... --run-output ... --deveco-contents ... --sdk-root ...`。CLI退出码PASS=0、FAIL=1、BLOCKED=2。参数/路径等入口错误也退出2，不伪造编译成功。

## 模块与公共接口

- contracts.internal：ToolchainConfig、ToolchainProbe、RunContext、BuildObservation、CancellationToken。
- contracts.ports：BuildRunner.probe/build与CancellationToken重导出。
- execution.HvigorBuildRunner：只依赖公共数据类型和注入的快照校验函数，不导入生成器实现。
- execution.LocalProcessRunner：固定argv执行、进程组隔离、轮询超时/取消/日志阈值。
- bootstrap：组合生成器、快照校验器、构建器；不引入HTTP服务或任务状态机。

RunContext目前是单次构建上下文（run_id/output_dir/cancellation/deadline_monotonic），不代表已实现多用户任务调度。调用程序须提供可信本地配置与快照校验器；这不是接受任意远端工程的云编译沙箱。

## 真实构建判定

1. 校验源文件集/hash；复制到新目录，只复制manifest内源码，避免复用旧build输出。
2. 检查SDK五组件均为API20/6.0.0.47/Beta1原始元数据，Node18.20.1、Java21.0.8、Hvigor6.23.7匹配。保留SDK原Beta1标记，不改写版本。
3. 新副本目标必须为OpenHarmony、compile/compatible/target API20。local.properties只写在副本，SDK路径只影响子进程环境。
4. 固定Node+Hvigor argv；关闭daemon和incremental，不允许传任意shell。使用本次进程组，不停止用户其他项目daemon。
5. 退出非零为FAIL；启动失败、工具缺失、超时、取消等为BLOCKED。实际异常与日志保留，不把它们转成空界面成功。
6. 退出0仍检查源码未被修改、新HAP存在、HAP目标/包名、form metadata资源链、非空widgets.abc及卡片配置与生成源一致；不合格为FAIL。
7. BuildObservation包含真实工具版本、源manifest hash、命令、日志hash、HAP hash、退出码、耗时与issues；另写build-report.json。

Observation是内部工具事实，尚未自动登记到ArtifactStore，也不是完整ValidationReport的替代品。正式交付仍需按交付级别汇总全部门禁。

## 超时和取消边界

单构建默认180秒，上限180秒；可取request剩余单调时钟期限更小值。CancellationToken返回true会停止本次进程组，结果BLOCKED。外部asyncio任务取消会清理进程组并继续抛出CancelledError，不能假设一定拿到完整Observation；日志仍保留，编排器取消状态处理尚未接线。

日志16MiB阈值按轮询检测，不是字节级精确限流。当前实际运行器仅支持POSIX；Windows返回BLOCKED，不能宣称已验证其他平台SDK兼容。

## 实际运行证据

- 入口：opencard.bootstrap。
- 输出：runs/pipeline-smoke，execution_kind=tool，compiler_executed=true。
- 退出码0，status=PASS，约4735ms（报告含预检与准备耗时）。
- [机器报告](../logs/pipeline-build-20261111.json)、[原始工具日志](../logs/pipeline-build-20261111.log)。
- 源manifest SHA-256：e9e38f73109286cd650be417c7b0167b3f205b2e6743e7783ee8bd2e837c02d4。
- HAP SHA-256：29681d26af11aaa453ced5e6388c48c4a3393c018df2a0e0310cf8645351f3fd。
- 产物：runs/pipeline-smoke/build/workspace/entry/build/default/outputs/default/entry-default-unsigned.hap。

另单独运行过execution.cli，也真实PASS；上述证据选择最终组合入口。HAP仍未签名，当前卡片没有新增预览、桌面添加或设备验收。

## 测试

148项测试通过，Ruff通过，Mypy对27个源码文件通过。新案例覆盖：工具链不匹配、源篡改、隔离工作目录、退出0无HAP、错误SDK/注册/字节码/ZIP、旧产物不复用、超时/启动失败、输出保护、期限/取消、真实Python子进程输出/退出、进程组超时与子进程清理、组合入口保护。

构建器单测使用明确execution_kind=test的适配器，不当作真实HAP证据。另有无SDK的真实Python进程测试；真实OpenHarmony构建证据只来自上述tool报告。

本轮未新增依赖、未运行LLM、未安装SDK或连接开发板。下一步可以接入需求/布局候选流程，让模型输出经过相同校验后进入已验证生成构建链；实际预览仍需单独完成。
