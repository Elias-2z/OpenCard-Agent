# 三规格真实预览与尺寸测试副本

日期：2026-11-16。本轮解除工程打开阻塞，并首次观察到生成工程的三规格真实渲染；完整适配验收仍未通过。

## 实际操作与发现

通过CUA逐步设置路径、读取状态、确认目录后，成功在新窗口打开generated-three-size-card。工程同步成功，sdk.dir指向独立OpenHarmony/Sdk；IDE PreviewBuild实际BUILD SUCCESSFUL，退出0。未升级IDE或安装工具。

Previewer切换到4×4时，原源码仍显示小卡片的三条文本，缺少本规格requiredIn备注。实际观察与源码dimension默认2一致；据此推断IDE预览未经过onAddForm的规格注入，不能仅凭切换画板就判定对应分支被测试。未获取生命周期执行追踪，不能断言生产桌面宿主也存在此问题。

原图：[原源码4×4预览](../images/preview-20261116/4x4-before.png)。记录为本次Previewer用例视觉FAIL，不修改历史编译PASS，也不扩大为设备运行失败。

## 预览测试副本

新增generation.preview.seed_preview_snapshot：复制已校验工程，只改变LocalStorage维度初始值，保留全部生产布局、字段和注册；输出新manifest。输出必须全新且与源隔离，原快照不变。

本轮将4×4副本的UI临时加载到已打开的生成样例中，执行磁盘重载/预览重载，确认源码dimension=4后切回4×4画板。备注已真实显示，见[固定规格副本](../images/preview-20261116/4x4-seeded.png)。采集后已恢复原生成样例UI。测试副本位于runs/preview-seeded-4x4-20261116/source，可由函数重新建立。

此方式显式模拟初始化状态，仅验证指定布局的渲染；不能证明生产onAddForm、尺寸变更或桌面添加。未通过无条件改生产默认值来掩盖问题。副本视觉仍记NOT_RUN，因为完整评分阈值/长文本/空态/所有视口尚未验收。

## 实际观察到的视口

下表来自当前SDK Previewer界面标签，单位vp，不是截图像素。

| 规格 | Minimum | Default | Maximum |
|---|---|---|---|
| 2×2 | 132×132 | 140×140 | 152×152 |
| 2×4 | 285×132 | 300×140 | 324×152 |
| 4×4 | 285×293 | 300×312 | 本轮未读取 |

[目标计划](../logs/preview-20261116/target-plan.json)冻结每规格Minimum/Default与normal/long/empty三种内容，共18槽位。长文本/合法空态的源快照尚未建立，不填假hash，也不从18个计划槽位中删掉。两份截图是同一normal业务的原版/测试副本对照，不是18项已完成适配结果；没有计算整组通过率。

## 证据登记与验证

两张截图已通过manual_preview登记入口进入M03，有截图/观察引用与原子接受凭据。见[引用索引](../logs/preview-20261116/registered-references.json)、[原源码观察](../logs/preview-20261116/original-observation.json)、[测试副本观察](../logs/preview-20261116/seeded-observation.json)及对应source-manifest。产物库在忽略的runs/preview-evidence-20261116。源码hash、输入hash和285×293目标逐项绑定。

CUA返回的原始截图为JPEG，保留同目录.jpg原件；使用系统sips仅转换为PNG以满足现有登记格式，不裁切、重绘或改变显示内容。登记引用hash对应PNG，原件可独立复核。

离线检查：285项pytest、Ruff、Mypy通过（46个源码文件）。新增测试覆盖三规格种子、来源不变、只改变UI默认值、新manifest和拒绝覆盖。真实新验证仅IDE PreviewBuild及上述渲染；没有新HAP构建、模型调用、设备运行。

## 下一步

以显式状态副本建立每规格/数据用例，登记其真实源码身份；补齐长文本和合法空态渲染。进一步验证真实桌面宿主的生命周期传值后，才能开放生产三规格任务并提升能力profile。A3、A4和Skill交付仍未完成。
