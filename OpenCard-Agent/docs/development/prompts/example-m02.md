# 完整分配示例：M02 必需信息覆盖校验

前提：M01已经提供CardSpec/LayoutSpec/CapabilityProfile/TaskRequest、CheckResult和Issue构造器，并落地对应接口。基准SHA与具体测试命令须由负责人开工时填写。本任务不是现在已经存在的代码。

```text
你负责 OpenCard Agent 的短任务 M02-LAYOUT-COVERAGE。
基准提交：{{负责人填写实际SHA}}
唯一目标：实现LayoutSpec中必需信息的真实绑定覆盖检查。

允许修改：
- backend/src/opencard/validation/layout_coverage.py
- backend/tests/validation/test_layout_coverage.py
- 若现有公开入口需要接入，仅允许负责人明确指定的validation导出文件。

只读：schemas/、contracts/、其他模块、examples/baseline-card/。
必读：
- docs/design/01-card-spec.md 第4节
- docs/design/02-layout-spec.md 第2、4节
- docs/development/02-module-interfaces.md M02接口
- contracts中已落地的相关模型和Issue工厂

使用M01冻结的内部接口，不自行新增公共DTO。如果check_layout已由其他任务实现，则本任务只实现它调用的私有coverage helper，具体接入点由任务负责人填写：{{接入签名}}。

行为：
1. sizes和variants的尺寸集合必须相等，重复尺寸报SIZE_COVERAGE_MISMATCH。
2. 每个尺寸中requiredIn包含该尺寸的信息必须被叶节点覆盖。
3. 节点声明informationId不等于覆盖成立：节点类型与信息kind、实际字段绑定必须匹配。
4. metric必须绑定对应一个数字字段；progress必须按“当前值/目标”顺序匹配两个数字字段，不能颠倒。
5. 容器不能提供信息覆盖；未知informationId、未知field需返回定位清楚的Issue。
6. 必需信息不能放进omittedInformation；可选但未展示的信息要写省略原因。
7. 本函数纯计算，不读写文件、不调用模型、不运行构建，不改CardSpec使输入看起来通过。

必须覆盖的测试：
- 合法2×2文字卡通过。
- 缺必需信息失败。
- 正确informationId但错误field失败。
- progress当前值/目标互换失败。
- 容器挂informationId不能假覆盖。
- 必需信息被声明省略失败。
- 可选信息有合理省略记录通过。
- 尺寸缺失或重复失败。

数据使用本任务构造的小型typed fixtures；已有读书例子含candidate能力，不要为了测试coverage去把能力清单改为verified。若整体check_layout包含能力门禁，把coverage单测与能力单测明确隔离。

检查命令（M01测试入口落地后）：
在backend下运行 uv run --locked pytest tests/validation/test_layout_coverage.py
以及负责人确认存在的类型/格式检查：{{实际命令}}

完成后给出实现摘要、真实检查结果和未验证项，不修改其他模块，不声称完成整个validation模块。
```
