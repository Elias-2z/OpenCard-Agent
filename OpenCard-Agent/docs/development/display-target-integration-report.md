# 显示目标接入任务链

日期：2026-11-12。阶段：A1接线子任务。基于上一批内部DisplayTargets接口，实现提交→持久化→两角色上下文→正式输入快照的传递。

## 本批实现

SubmitCommand新增可选displayTargets，规格须与sizes一致。LocalTaskService在创建任务前执行当前能力准入；拒绝目标不会调用模型。当前仍仅OpenHarmony API20、2×2、Previewer声明目标；声明来源不是运行证据，具体适配效果仍待实际采集。

目标与请求一同持久化，重启后按已保存输入执行；相同幂等键换目标产生冲突。旧请求没有目标时不补造目标；序列化排除新增null字段，保留旧幂等比较字节。恢复/读取不启动新模型调用。

任务流把目标传给需求、布局两角色，并写入user-input.json，由已有M03正式输入登记保留。两角色只能读取目标上下文，不能把声明升级为预览通过。生成器仍使用既有2×2实现；显示宽高目前作为规划约束传递，不表示已实现运行时按视口重排。

Task CLI的submit新增--display-targets，读取内部JSON配置；严格解析拒绝重复键和超大/过深输入。示例：backend/examples/display-targets-2x2.json，包含既有132×132 vp预览记录的目标声明。按现有任务CLI用法，在submit参数后追加：

```sh
--display-targets examples/display-targets-2x2.json
```

上述相对路径以backend为当前目录。仅submit不会调用模型；advance沿用既有模型凭据/预算要求。本批没有扩展0.1.0 Agent wire Schema，SubmitCommand是本地任务接口的兼容增量。

## 验证与边界

在backend运行：uv run --locked pytest -q，255项通过；uv run --locked ruff check src tests，通过；uv run --locked mypy src，41个源码文件通过。服务级检查覆盖持久化、两角色上下文、输入快照、幂等冲突、拒绝前无任务/调用、旧输入兼容；CLI子进程检查正常配置与重复JSON键。模型使用MockTransport，未付费调用；没有运行新ArkTS编译、预览或设备验收。

A0仍待核实：2×4/4×4的真实视口和多规格布局选择机制、字体/主题控制及首轮视觉阈值。A1还需随这些决策补三规格能力映射与后续生成/预览一致性；本报告不表示A0～A6完成。下一步优先补齐这些决策，再推进A2固定输入多规格生成。
