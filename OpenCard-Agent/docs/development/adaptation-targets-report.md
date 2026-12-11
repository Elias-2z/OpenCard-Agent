# 适配目标首批代码与A0核对记录

日期：2026-11-12。分支：codex/adaptation-targets。范围：A0只读核对及A1内部目标接口第一批；A0/A1整体仍未完成，不宣布三规格生成或适配通过。

## 本机核对

独立SDK的previewer/oh-uni-package.json仍为API20、6.0.0.47、Beta1。ets/api/@ohos.app.form.formInfo.d.ts包含Dimension_2_2=2、Dimension_2_4=3、Dimension_4_4=4。这只证明类型定义存在，不能证明实际宿主能运行。

已有预览记录提供2×2的132/140/152 vp三个视口。本轮未运行Previewer；另外两规格的实际视口、字体/主题控制及多规格布局选择机制仍待探测。没有安装软件或连接开发板。

## 已实现接口

- contracts.display.TargetDisplayProfile：平台/API/宿主、规格、明确vp宽高、版本与来源说明；拒绝未知字段、空来源、非有限/非正尺寸、px冒充vp及隐式类型转换。
- contracts.display.DisplayTargets：不可变目标集合、数据案例ID及矩阵预算；请求/目标规格集合一致，ID唯一，案例乘积不超过上限32。
- validation.display_targets.require_current_display_targets：当前准入仅OpenHarmony API20、2×2、SDK Previewer来源；其他规格可在内部设计中表达，但当前准入拒绝。校验不会产生预览或适配PASS。

这些是Python内部DTO，不增加0.1.0 Agent JSON字段，不修改SubmitCommand持久格式。使用model_validate_json/model_dump_json可往返保存内部配置；来源说明仍需后续执行器验证，不是可信截图凭据。

示例：profile_id=oh20-2x2-min，revision=1，runtime_os=OpenHarmony，api_version=20，host=Previewer，size=2x2，width_vp=132.0，height_vp=132.0，provenance=sdk_previewer，evidence=docs/preview-report.md。一个profile配normal/long/empty三个data_case_ids，得到三个计划组合；此定义不是三次已执行观察。把unit改成px会结构拒绝；把规格改成2x4虽可表达，当前准入仍拒绝。

## 验证

在backend执行：uv run --locked pytest -q，248 passed；uv run --locked ruff check src tests，通过；uv run --locked mypy src，41个源码文件通过。新用例覆盖目标来源、单位、数值边界、候选规格、重复/缺失目标、矩阵预算、JSON往返、不可变性及旧SubmitCommand默认/拒绝行为。

没有运行真实模型、ArkTS编译或新预览；这次修改不改变生成器输出，不产生新的编译/适配结果。

## 下一任务

完成A0剩余探测：多规格布局选择机制、另外两规格的真实视口及可控显示设置、试点阈值。之后把本次DTO接入唯一目标输入/能力检查并传递到生成与预览，补服务级回归；目前尚未接入任务CLI或模型主链，不能对外声称已支持选择目标。AdaptationCase、源码/截图观察及结果汇总留在对应后续阶段，不提前实现空壳执行器。
