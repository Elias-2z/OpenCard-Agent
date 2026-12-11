# 固定输入三规格生成与真实构建

日期：2026-11-12。阶段：A2固定输入纵向样例。当前并非A0～A6全部完成。

## 行为与实现

确定性生成器已支持CardSpec中的2×2、2×4、4×4规格集合，校验每一个布局变体及必需信息；各变体节点ID全局唯一、每规格最多64节点。生成form配置的supportDimensions/defaultDimension与请求规格一致，同一张卡片仍只有一个form名称和UI入口。

多规格时，FormExtensionAbility.onAddForm读取formInfo.FormParam.DIMENSION_KEY，通过createFormBindingData传入dimension。UI用LocalStorageProp接收数字规格，2/3/4分别对应2×2/2×4/4×4，选择独立的Column/Text布局。未匹配值走最后一个已声明变体；不据此宣称未知规格受支持。单规格保持直接布局路径。

固定样例共享任务/截止时间字段，2×2使用较紧凑间距，较大规格增加留白；4×4额外展示备注，小规格明确记录备注省略原因。没有以缩小字号代替适配。当前仍只实现Column/Text和非空类型约束下的字符串快照，Row/复杂组件暂未开放。

平台依据：

- [OpenHarmony 6.0卡片配置](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/zh-cn/application-dev/form/arkts-ui-widget-configuration.md)：同一form的supportDimensions、默认规格与UI入口。
- 本机独立API20的ets/api/@ohos.app.form.formInfo.d.ts：DIMENSION_KEY及FormDimension枚举；FormExtensionAbility的onAddForm和绑定接口经本轮真实编译检查。

## 可复现输入与工程

输入：backend/tests/fixtures/static_three_sizes/card-spec.json与layout-spec.json，使用既有0.1.0 Schema，不修改协议。完整源码：examples/generated-three-size-card，按构建源码manifest逐文件复制，未附加密钥、缓存或local.properties。

在backend执行：

```sh
uv run --locked python -m opencard.bootstrap \
  --card tests/fixtures/static_three_sizes/card-spec.json \
  --layout tests/fixtures/static_three_sizes/layout-spec.json \
  --template ../examples/baseline-card \
  --template-manifest ../schemas/examples/v0.1/source-manifest.json \
  --output ../runs/three-sizes-reproduce-001 \
  --deveco-contents /Applications/DevEco-Studio.app/Contents \
  --sdk-root "$HOME/Library/OpenHarmony/Sdk" --timeout 180
```

输出目录须不存在；工具路径按本机安装位置设置。原baseline-card未修改。可在IDE打开新样例，按原基准说明配置本机SDK路径。

## 实际验证

- 实际构建：PASS，compiler_executed=true，exit_code=0；Hvigor6.23.7，独立OpenHarmony SDK6.0.0.47/API20。
- 新unsigned HAP及包核验：PASS，检查OpenHarmony目标、卡片扩展、widgets.abc、三规格注册与源码配置一致。
- 证据：[build-report](../logs/three-sizes-20261112-a2/build-report.json)、[原始日志](../logs/three-sizes-20261112-a2/build.log)、[源码manifest](../logs/three-sizes-20261112-a2/source-manifest.json)。报告记录本机HAP路径/hash；二进制在忽略的runs目录，不提交Git。
- 离线：259项pytest通过，Ruff通过，Mypy通过（41个源码文件）。新增测试检查三分支、尺寸传值、4×4独有内容、后续变体缺失/漏信息/重复ID拒绝，既有2×2回归通过。
- Previewer/视觉矩阵/设备：NOT_RUN。本轮没有调用付费模型或连接开发板。

## 尚未完成与下一步

任务SubmitCommand、显示目标准入及模型提示仍只开放2×2；三规格目前通过固定输入生成/构建入口使用，不能宣称自然语言任务已经支持三规格。A0的另外两规格实际视口、字体/主题控制与评测阈值仍需真实探测；A3预览矩阵和A4角色扩展尚未完成。

下一步针对本工程采集三规格真实预览，核对尺寸参数分支在宿主中的选择以及长文本/空态，再逐步接入模型目标。编译PASS不能替代这一步。
