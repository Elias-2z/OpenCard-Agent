# A4 第二部分：三规格持久任务与真实编译

日期：2026-11-16。三规格静态Column/Text的任务链已接通，使用离线模型响应完成真实OpenHarmony SDK编译；尚未验证真实大模型的三规格生成表现。

## 实现与准入

SubmitCommand和任务CLI支持选择2×2、2×4、4×4的唯一子集，默认仍为2×2。非默认选择必须显式提供规格集合一致的displayTargets；无目标、重复规格、未知规格或集合不符仍被拒绝。新的选择沿SQLite输入快照→run_model_flow→需求/布局Agent→容量估算→生成/注册→构建→正式产物登记/导出贯穿全链。源输入记录保留请求sizes与目标，不能在阶段间悄悄改变规格。

角色和模型流程复用require_model_scope：OpenHarmony API20、SDK Previewer目标、verified Column/Text以及请求规格的verified能力。新任务非默认选择在入库前核对；执行时基于持久化能力快照再次核对。保留旧require_current_display_targets的2×2兼容守卫，实际新任务使用完整scope检查。

新增[限定能力配置](../../backend/examples/profile-static-three-sizes.json)，只声明现有静态生成与真实HAP编译支持三规格，来源引用已有编译和R1报告。旧能力配置及其candidate状态不变，用旧配置提交较大规格会拒绝。verified尺寸不表示内容容量无限、视觉适配通过或所有设备可运行；新配置明确保留R1两项失败。新增[目标示例](../../backend/examples/display-targets-three-sizes.json)，六个实测Previewer视口、normal单数据案例，目标声明不代表已经执行预览。

需求规格和布局变体集合必须与请求一致。生成器继续检查信息覆盖与绑定，并生成实际supportDimensions及规格分支；HAP检查继续核对源码注册、OpenHarmony/API、form扩展和widgets.abc。任何所选规格容量不足都会停止整项任务，进入WAITING_INPUT；不会只交付较大规格、减少原请求分母或删除必需正文。

三规格仍只用需求/布局各一次调用，统一消耗同一请求预算，不按尺寸重置或增加预算。取消、幂等、M03引用与原子接受凭据、source_build完成条件、HAP导出门禁保持原义。容量重提入口继承完整规格和显示目标。可读的旧输入/任务不补造目标、不重发模型。外部schemas/v0.1未修改，SubmitCommand仍是内部任务边界。

## 使用

在backend目录，创建新任务（不调用API）：

```sh
uv run --locked python -m opencard.orchestration.cli \
  --root ../runs/my-three-size-tasks \
  --profile examples/profile-static-three-sizes.json \
  --template ../examples/baseline-card \
  --template-manifest ../schemas/examples/v0.1/source-manifest.json \
  submit --description '本周学习：完成数据库实验，周五20:00截止' \
  --idempotency-key 'three-size-001' \
  --sizes 2x2 2x4 4x4 \
  --display-targets examples/display-targets-three-sizes.json
```

之后通过原任务CLI的advance执行，真实模型执行仍需操作者提供凭据与预算授权，真实构建仍需deveco-contents和sdk-root。直接model_flow CLI也支持--sizes和--display-targets；本轮没有执行付费入口。

## 验证

337项pytest、Ruff、Mypy（52个源码文件）实际通过。新增11项测试覆盖三规格持久输入、两角色上下文、正式引用、源ZIP和注册集合、重启幂等、错误候选不发布源码、全规格共享单次模型预算、容量等待及重提、旧能力配置拒绝、取消零花费、无凭据CLI以及仅4×4/仅2×4+4×4子集生成。原有326项回归仍通过。

真实验收使用[可复现脚本](../logs/multisize-task-20261116/reproduce.py)，本地HTTPX MockTransport提供两份固定模型响应，不访问DeepSeek；之后调用未替换的真实构建器与包校验，并按普通M03接口读回全部正式产物。

```sh
uv run --locked python ../docs/logs/multisize-task-20261116/reproduce.py \
  --output ../runs/my-new-offline-three-size-build \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk"
```

输出目录必须不存在。复现需本机工具链；源码基准、受控模板、示例配置及依赖锁文件均从本仓库读取。不同新请求/路径会生成不同身份和哈希，脚本验证新产物，不要求新请求的二进制哈希与历史请求相同。

本轮实际结果：

| 检查 | 结果 |
|---|---|
| 模型 | 两次离线测试响应，execution_kind=test，无外部API调用 |
| 实际编译 | PASS，exit 0，compiler_executed=true，execution_kind=tool |
| 工具链 | OpenHarmony API20/6.0.0.47、Hvigor6.23.7、Node18.20.1、JBR21 |
| 持久任务 | COMPLETED，source_build；modelCallsReserved=2/maxModelCalls=2 |
| HAP | 未签名，包含widgets.abc和三规格注册，真实字节与接受记录哈希一致 |
| 当前任务预览/设备运行 | NOT_RUN / NOT_RUN |

证据：[最终任务](../logs/multisize-task-20261116/final-task.json)、[编译报告](../logs/multisize-task-20261116/build-report.json)、[原始日志](../logs/multisize-task-20261116/build.log)、[源工程ZIP](../logs/multisize-task-20261116/delivered-source.zip)、[HAP](../logs/multisize-task-20261116/delivered.hap)、[哈希索引](../logs/multisize-task-20261116/evidence-hashes.json)。日志保留pkg-sdk-info-path与未签名警告，没有通过删除form配置解决编译问题。

完整M03数据库及接受凭据保留在本机runs/multisize-task-20261116，Git只提交证据副本；克隆这些JSON不是重新执行构建或重建接受凭据。

## 尚未完成

没有真实DeepSeek三规格调用，没有为该新任务源码新增预览PASS，也没有改写历史18例R1结果（16通过、2失败）。当前COMPLETED只表示source_build完成。下一步为该任务建立受控预览副本并验收目标视口，继续A5适配/排版改进；真实模型的格式、token长度和生成质量另以授权预算验证。没有安装SDK、连接设备或修改全局配置。
