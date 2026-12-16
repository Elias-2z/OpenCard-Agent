# 手机端能力接入交接（2026-12-16）

## 1. 接手目标与分支

本阶段用户要求手机 App 复用已经验证的 Skill/网页生成能力，逐步补齐所有类型的生成、预览、桌面和导出。不要将“通用输入能提交”理解为已经完全等价。

仓库：https://github.com/Elias-2z/OpenCard-Agent

工作分支：`codex/mobile-unified-generation`。从该分支接手；本轮提交不会自动合入 `master`。本地本轮开发在 `/Users/2zelias/Documents/ChatGPT/OpenCard-release-prep`，它是 Git 工作树。原始 `/Users/2zelias/Documents/ChatGPT/OpenCard` 不代表当前开发分支内容，不要从旧目录覆盖新代码。

已有两个先行提交：

- `4ed7e34`：手机通用生成入口、原话编辑、稳定作品交付、校验后下载 HAP。
- `a18258a`：趋势作品三规格 App 数据预览、当前登录期间任务恢复与请求标识校验。
- 本文所在提交：关键数值、条目/清单、通用进度的有界 App 数据预览。用 `git log -3 --oneline` 查看精确提交号。

协作者获取：

```sh
git fetch origin
git switch --track origin/codex/mobile-unified-generation
```

若本地已有该分支，改用 `git switch codex/mobile-unified-generation`、`git pull --ff-only`。保留自己的未提交内容，不能使用强制重置覆盖它。

## 2. 已完成的数据链

登录 → 我的空间 → 继续创作 → 原话提交 `/v1/card-tasks` → 复用现有两个模型角色及真实构建门禁 → `/v1/tasks/{requestId}/delivery` → 稳定作品详情 → 版本编辑、反馈、源码/HAP 下载。

同一输入的网络重试复用幂等标识；查询、返回页面恢复、取消不自动新增模型调用。任务草稿只保存在当前登录的内存里，App 重启后不能找回，账号退出即清除。返回已完成作品的创作页不会自动再次打开作品。

下载 HAP 是包文件交付，不代表自动安装；当前本机构建产物 unsigned，需要目标系统认可的签名与安装流程。

## 3. 本轮新增预览如何工作

### 3.1 证据和旧作品兼容

`library/previews.py` 的优先级：

1. 已登记并通过产物来源校验的真实 SDK 截图。
2. 新增的 `face` 数据预览。
3. 原阅读 `card` 数据预览。
4. 原趋势 `trend` 数据预览。
5. `NONE`。

所有数据预览仍标为 `APP_RENDER`，客户端保留“App 渲染示意 · 非 SDK 截图”的说明。不能把数据绘制截图称为生成工程的实际 SDK 截图，也不能宣称与网页截图像素级相同。

新增 `library/presentation.py` 只读取当前作品已接受的 CardSpec、LayoutSpec、原任务冻结的 DisplayTargets，以及最多 32 份已登记 raw_log（每份最多 256 KiB）。必须找到 `kind=text_capacity_estimate` 且 `proposedLayoutSha256` 对应当前已接受布局的记录。

该记录中的 `presentation[size]` 和 `metricFields[size]` 决定投影类型，不再次调用模型，不再从用户原话选择组件。无法匹配记录、旧日志格式、未覆盖模式保留旧预览或 NONE；禁止为增加覆盖率而猜测组件。可选新元数据损坏不会压掉原本合法的阅读预览。

### 3.2 已接入类型

| 生成记录中的模式 | 新 App 数据类型 | 复用规则 |
|---|---|---|
| metric | metric | 已选字段、精确数字字符串/单位、最终布局绑定的额外信息 |
| entry_list | entries | `entry_list` / `entry_list_fits`，保留名称与取件码/状态配对、每尺寸信息取舍 |
| native_activity_progress | progress | `activity_progress_face` 的原始分子、分母、单位、目标说明 |

新模型在 `model/MobileFace.ets`，渲染在 `components/UniversalPreview.ets`。两端都有字段长度/数量约束，客户端另检版本、尺寸、类型和有限进度范围。小进度卡不强制显示进度条，横卡左右布局，大卡强调百分比与目标。

这是第一轮数据预览接入，尚未视觉验收；长名称、多行地点、很多条目、大字体等仍可能拥挤或截断。不要因编译通过就认为布局美观和全部适配已经通过。下一位应优先实际预览并修正容量规则，不用在此时重做卡片设计。

## 4. 当前验证状态

- 新增后端投影测试覆盖：三规格关键数字精度与单位、按尺寸保留附加信息、日志 hash 不匹配/未知模式拒绝、旧阅读兼容、通用审核进度、取件码配对、清单状态、可选元数据损坏兼容。
- 客户端账号/作品库/取消/统一创作/新投影模型回归：39 项通过。执行真实 .ets 业务逻辑并替换平台接口，不能当作 UI 或设备运行证据。
- 后端 API 与相关生成器回归：122 项通过，1 项 Starlette 弃用提示；使用离线合成数据，不构成真实模型端到端成功率。
- library 8 个 Python 源文件 Mypy 通过，修改代码 Ruff 通过，Git 空白检查通过。
- OpenHarmony API 20 实际 `assembleHap --offline --no-daemon` PASS，约 3.7 秒。存在既有路由弃用、签名配置等警告。HAP 路径为 `OpenCard-Agent/examples/native-card-app/entry/build/default/outputs/default/entry-default-unsigned.hap`，构建产物不提交 Git。
- `hdc list targets` 无在线目标。本轮没有模拟器/板卡安装、实际界面截图或桌面更新验收，没有刷机。
- 没有运行新的真实自然语言生成实验。曾尝试一次有界辅助编程调用，在工具权限处停止，未产出代码；本轮实现由主助手完成并验证。不需要为了复现上述测试提供模型密钥。

## 5. 下一步明确顺序

1. 实际 SDK/模拟器检查新投影的三规格：余额、取件、清单、训练/审核进度；特别看长名称、长单位、多个条目、0%/100%、字体放大。区分内容校验、编译、视觉、运行四类结论。
2. 完善 App 预览容量规则。当前复用的是生成工程的容量规则，App 自身的字体/间距不同；不可直接引用工程矩阵作为 App 的适配证据。不适合放进小尺寸的内容应保留可查看的完整信息或明确拒绝该数据预览，不默默截断。
3. 在同一证据绑定方案上接入对照、日程、新文字兜底、完整阅读目标等模式。不要删除旧作品兼容路径，除非有对应迁移及验证。
4. 再扩展多类型桌面模板与 PNG 保存。当前任意生成 ArkTS/HAP 不能动态装载进已安装 App；阅读三规格、趋势 4×4 的既有桌面能力不等于所有类型的桌面能力。
5. 跨进程任务恢复、澄清提问/回答及应用错误提示仍需完善。现有通用页面显示任务状态，不代表已有完整澄清恢复交互。

不要新增无关业务功能；不要修改核心协议版本或绕过产物引用、预算、账号隔离、真实构建门禁。不得在文档中写“手机端已有 Skill 的全部能力”。

## 6. 复现命令

从 Git 仓库根目录运行：

```sh
uv run --offline --locked --project OpenCard-Agent/backend pytest \
  OpenCard-Agent/backend/tests/api \
  OpenCard-Agent/backend/tests/generation/test_metric.py \
  OpenCard-Agent/backend/tests/generation/test_entries.py \
  OpenCard-Agent/backend/tests/generation/test_reading_progress.py \
  OpenCard-Agent/backend/tests/generation/test_trend_preview.py -q

node --test OpenCard-Agent/tests/native_auth_logic.cjs \
  OpenCard-Agent/tests/native_library_logic.cjs \
  OpenCard-Agent/tests/native_library_cancel.cjs \
  OpenCard-Agent/tests/native_card_generation.cjs \
  OpenCard-Agent/tests/native_mobile_face.cjs
```

离线命令依赖本机已安装依赖；新机器按项目 README 配置。客户端测试需要支持 `node:module.stripTypeScriptTypes` 的 Node，本机用 Codex 附带的 Node，不能使用 DevEco 附带的 Node 18 跑这组逻辑测试。App 构建使用 DevEco 自带工具链：

```sh
source OpenCard-Agent/scripts/toolchain-env.sh
cd OpenCard-Agent/examples/native-card-app
printf 'sdk.dir=%s\n' "$OHOS_SDK_HOME" > local.properties
"$HVIGORW" --mode module -p product=default -p module=entry@default \
  -p buildMode=debug assembleHap --offline --no-daemon
```

`local.properties` 是本地文件，不提交个人 SDK 路径。真实模型调用、HTTPS 服务配置、账号、签名凭据和设备准备参照已有对应说明，不要从聊天记录复制密钥到源码。
