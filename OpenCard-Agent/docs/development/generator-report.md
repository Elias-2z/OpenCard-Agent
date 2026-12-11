# M04：首条确定性生成与真实构建链

日期：2026-11-11。结果：**生成完成，真实编译 PASS；新卡片预览/设备运行 NOT_RUN。**

## 当前能力

输入为固定CardSpec/LayoutSpec（不是自然语言），从可信基准模板生成新的完整OpenHarmony API20工程。首版只允许2×2、Column/Text、非nullable字符串数据、sample/inline快照、plain格式和无交互布局；不支持的能力明确拒绝，不能静默降级。

样例：本周学习 / 完成数据库实验 / 周五20:00，暖色主题。包含真正服务卡片扩展、注册链、配置、资源和普通应用入口；普通应用提示也更新为新卡片标题。不是生成一张HTML图或普通ArkUI页面。

输入样例位于backend/tests/fixtures/smoke_static_2x2；可下载源码位于examples/generated-study-card。原examples/baseline-card未修改。

## 在项目根OpenCard-Agent下复现

先按backend/README.md安装锁定依赖。

```sh
mkdir -p runs
backend/.venv/bin/python -m opencard.generation.cli \
  --card backend/tests/fixtures/smoke_static_2x2/card-spec.json \
  --layout backend/tests/fixtures/smoke_static_2x2/layout-spec.json \
  --template examples/baseline-card \
  --template-manifest schemas/examples/v0.1/source-manifest.json \
  --output runs/my-generated-card > runs/my-generated-manifest.json
```

输出必须是不存在的新目录，存在时拒绝覆盖。stdout是SourceManifest，包含每个生成文件的SHA-256、大小和所有者。输入CardSpec字节hash必须匹配LayoutSpec引用；可信模板文件也必须匹配指定manifest。

有本机工具链时可执行（这里只影响当前shell和生成工程的本机配置）：

```sh
source scripts/toolchain-env.sh
printf 'sdk.dir=%s\n' "$OHOS_SDK_HOME" > runs/my-generated-card/local.properties
cd runs/my-generated-card
"$HVIGORW" --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap
```

这仍是命令行开发链，不是已实现通用BuildRunner服务；没有SDK的电脑只运行生成和离线检查。

## 实际编译证据

最终版本实际构建目录：runs/generation-smoke-v2/project。

- Hvigor退出码：0。
- [原始日志](../logs/generated-build-20261111-155554.log)。
- [机器报告](../logs/generated-build-20261111-155554.json)。
- [最终源码manifest](../logs/generated-source-manifest-20261111-v2.json)。
- HAP：entry/build/default/outputs/default/entry-default-unsigned.hap，92336字节。
- SHA-256：a95564f1ab6147538efa3fad63cd47e5aed9ee78d0b422bbb5a51a79fb8928b5。
- HAP内compileSdkType=OpenHarmony，SDK6.0.0.47，min/target API20，form扩展、widgets.abc、weekly_study及2*2配置均已核验。
- 发布的examples/generated-study-card和实际构建源文件经同一manifest逐项核验一致。

早先155252构建也是PASS，但普通应用提示还保留原基准标题；该提示已修正，最终证据使用155554构建。未把旧产物当最终版本成功证据。

SDK原始apiReleaseType=Beta1标记保留，未改写；HAP未签名。当前环境仍有基准已记录的构建警告，编译成功不等于安装或宿主运行成功。

## 实现与边界

- generation.generate_project返回WorkspaceSnapshot；verify_snapshot检查文件集与hash。
- 已知build/cache/IDE/依赖目录及根local.properties不属于源码快照。额外的.ets等源码仍会报文件集不一致；所有被检查源路径拒绝符号链接。
- 文本使用JSON字符串转义，不插入自由代码或命令。资源/应用标识/卡片名称由确定性规则生成。
- 新输出先在临时目录准备和验证，再在独占的新目录发布；失败清理仅触及本次生成的临时/新目录。该发布不是对不可信并发进程的OS级隔离保证。
- 生成器目前是受限入口，不是设计文档全部plan/materialize/apply_changes端口；没有CodeChangeSet自由代码修复或全量M02语义检查。
- 能力由本地已实现子集强制限制，完整CapabilityProfile准入、跨产物登记与accepted状态仍待接线。fixture中的profile引用不代表已运行完整编排器。
- 生成样例是明确的静态示例数据，不是实时任务服务。

## 实际检查

后端124项测试通过，Ruff通过，Mypy对20个源码文件通过。新增覆盖：完整工程/注册配置、模板保持不变、源码manifest结构、转义、输出保护、错误模板hash、无效绑定/尺寸/节点、引用hash、快照篡改/新增源码/符号链接、构建缓存排除和发布失败清理。

本轮没有调用模型或自动修复，没有新卡片截图。后续优先预览当前生成结果，再接需求/布局Agent；多尺寸及高级组件仍单独扩展验证。
