# 云端作品库实现与验收

日期：2026-12-10。分支 `feat/cloud-library`，基线为 `feat/user-auth` 的 `557f1ab`。
依据用户已确认的 [TRD](../superpowers/specs/2026-12-10-cloud-library-trd.md) 实施。
本次源码与本机验证完成；新增原生页面仍待 SDK 编译和设备验收。

## 已实现的用户流程

登录后从“我的空间 → 我的作品”进入。列表展示标题、需求摘要、完成时间与实际尺寸，
支持标题/需求搜索、分页和刷新。点击作品查看完整需求、构建状态、各尺寸预览，并通过
系统文件选择器保存该作品的源码 ZIP。时间由后端保存 UTC，App 按本地时间展示。

符合既有真实构建门禁的联网任务在完成后自动入库；不要求点击保存，同一个任务对应
稳定的 workId。失败、取消、等待输入和环境阻塞仍是任务，不会冒充作品。所有卡片类型
均可入库，查看及下载不再调用模型。详情为查看页，本轮未加入编辑、版本记录或桌面应用。

预览优先使用通过现有附件校验的同源 SDK 截图，并保留渲染/视觉检查状态；受控预览副本
通过已有映射关联生产源。阅读卡可以退回明确标注的 App 渲染；其余显示“暂无预览”。
列表仅对可见项加载预览，最多两个预览请求同时执行。源码 ZIP 上限 10 MiB、PNG 上限
5 MiB；二进制通道独立于原来 256 KiB 的 JSON 通道，关闭请求缓存，核对长度、类型与
SHA-256 后才展示或保存。下载使用应用内有界私有缓冲区，不创建公开静态资源地址。

## 数据与补偿

每用户 `users/<userId>/tasks/tasks.sqlite3` 新增以下表：

| 表 | 用途 |
| --- | --- |
| request_inputs | 原话与任务同事务保存；幂等重放不覆盖首次输入 |
| library_works | 唯一 requestId/workId、排序/搜索字段和 Work JSON 快照，内含固定产物引用 |
| library_index_issues | 有界错误码、持久重试时间与次数；30 秒起退避，最长 1 小时 |
| library_meta | 独立 schema 版本 1；未知版本拒绝访问，不覆盖升级 |

列表从本账号尚未入库的已完成任务补偿，每次最多 100 个候选，错误候选退避后继续处理
其他候选。返回 READY/SYNCING/ERROR 与待同步数量。分页将最大索引 seq 固定为快照，
后续新增/回补作品通过刷新出现，避免插入造成当前翻页重复。搜索使用参数化 instr 和
Unicode casefold，`%`、`_` 为普通字符。

入库核验已接受的 CardSpec、LayoutSpec、manifest、ZIP、HAP 和执行证据；确认真实工具
编译标记、退出码及 manifest/HAP hash，逐项验证 ZIP 与 manifest。不会依赖已清理的构建
目录，也不会重新编码 buildLog 推算原始日志 hash。索引失败不改变生成任务结果或预算；
之后读取作品库可补偿。索引完成后固定引用，不随 latest revision 改变内容。

历史当前账号任务只在完全匹配已知 READING_HINT 尾部时还原规范化需求，标记
LEGACY_NORMALIZED；未知历史输入显示缺失。CLI 共享目录不扫描、不自动认领。

## 启动、接口与备份

从 `backend` 目录运行，沿用账号功能的数据根目录，否则将得到一套空账号/作品库：

```sh
uv sync --locked --group dev
uv run --locked python -X utf8 -m opencard.api --project-root .. --state-root ../runs/user-auth
```

默认监听 `127.0.0.1:8812`。注册登录和读取已有作品无需 SDK/模型凭据；真实生成仍需
既有 `DEEPSEEK_API_KEY`、`OPENCARD_SDK_ROOT`、`OPENCARD_DEVECO_CONTENTS` 配置。
App 的 `ApiConfig.ets` 指向同一后端。真机地址转发、HTTPS、签名、商用 HarmonyOS
适配及应用市场上架继续单独验收，本次未执行部署或安装工具链。

全部作品接口使用 `Authorization: Bearer <token>`，响应 `Cache-Control: no-store`。

| 方法与地址 | 行为 |
| --- | --- |
| GET /v1/me/works?q=&limit=20&cursor= | 默认 20、最多 50；查询最长 100 字符，稳定快照游标 |
| GET /v1/works/{workId} | 详情、需求来源、源码可用性/长度/hash |
| GET /v1/works/{workId}/previews?size=2x2 | 对应尺寸的截图描述、App 渲染数据或 NONE |
| GET /v1/works/{workId}/previews/{previewId}/content | 经认证与同源检查的 PNG |
| GET /v1/works/{workId}/source | 固定引用的 ZIP；长度和 X-Content-SHA256 |

其他用户访问作品或任何子资源统一 404；资源损坏/缺失 409，超限 413，参数错误 422，
作品库不可用/未知 schema 503。下载/截图不会绕过会话失效检查。退出/换号清理私人状态，
迟到搜索、预览解码、文件选择器返回均有 epoch/请求序号门禁；只读作品库不依赖桌面清理。
用户主动保存到外部位置的文件保留；保存取消或短写不会报告成功。

备份应停止 API 后复制完整 state-root，包括 auth.sqlite3、用户 tasks.sqlite3、registry
及接受凭据/产物，而不是只备份作品表。保留原始输入表，避免丢失原话后只能恢复历史描述。
“云端”在本版指同一服务端持久化；跨设备登录必须连接同一部署。

## 本机验证

测试使用真实临时 SQLite、M03 文件登记与接受凭据。完成/编译/截图字段由显式离线 fixture
构造，测试的是门禁和资源分支；它们不能作为真实模型、SDK 编译或渲染成功证据。

```sh
# Windows PowerShell 先设置 $env:PYTHONUTF8='1'
uv run --locked pytest tests/api/test_library.py tests/api/test_library_previews.py tests/api/test_library_real_preview.py -q
uv run --locked ruff check src tests
uv run --locked mypy src
uv build --wheel
# 以下从项目根目录执行
node tests/native_library_logic.cjs
node tests/native_library_cancel.cjs
node tests/native_auth_logic.cjs
```

- 作品库 API/索引/预览及产物读取定向回归：39 passed、3 deselected；排除的是本机
  无法创建符号链接的既有测试。随后新增阅读 App 预览分支并明确 NONE 分支，相关 7 项通过。
- 客户端作品库逻辑 10 项、取消逻辑 5 项、原账号逻辑 11 项，合计 26 项通过。测试执行实际 `.ets` 服务与去掉
  ArkUI build DSL 的控制器，平台 API 用替身；不是 ArkTS 编译或 UI 截图验收。
- Ruff 全部源码/测试、Mypy 95 个源文件通过；wheel 构建、独立目录安装、新模块导入及
  wheel 内 Schema 校验通过。
- 首次直接跑既有产物测试遇到 3 个 WinError 1314 符号链接权限失败，筛选后通过；
  未修改系统权限。
- 大范围筛选回归：**671 passed、1 skipped、12 deselected**，耗时 549.45 秒；命令如下。
  该运行早于推送前的最终修复，最终改动由下一节定向测试、客户端测试及静态检查
  覆盖；未将它标为最终 checkout 的未筛选全量通过。

```sh
uv run --locked pytest -q --tb=short -k 'not symlink and not test_bundle_refuses_overwrite_and_missing_hap'
```

筛选排除符号链接相关用例及缺失 HAP/覆盖拒绝的既有符号链接分支；1 项跳过为当前环境
的外部 CLI 工具不可用，详见测试自己的 skip 原因。SDK、设备与真实模型验收均为 NOT_RUN。

## 推送前审查收口

独立代码与计划/覆盖审查发现并修复两项：

- 预览附件校验原先经旧报告工具读取 PNG，早于图片接口的大小检查。现在将每类资源上限
  传到附件发现、依赖检查和截图核验全链路，旧 CLI 调用默认行为保持。真实附件集成用例
  验证超过 5 MiB 的已登记 PNG 在打开文件前拒绝，同时保留其他有效截图的访问。
- 二进制请求原先只在结束后校验账号 epoch。现在订阅会话失效，退出/换号立即取消正在
  执行的请求；结束后解除订阅，HTTP 客户端只销毁一次。迟到成功不会打开文件选择器。

新增真实附件/固定引用/构建门禁集成测试 10 项（仍使用明确的离线构建与截图 fixture），
覆盖两个视口后补截图、服务重建后引用不漂移、超限及损坏附件共存和六个构建拒绝分支。
修复后，真实附件/预览接口/适配校验合计 **27 项通过**；客户端取消 5 项、作品库 10 项、
账号 11 项合计 **26 项通过**。Ruff、Mypy 95 个源文件通过；最终 wheel 重新构建、
独立目录安装、新模块导入及包内 Schema 校验通过。
推送阶段另跑 API、产物读取、既有附件及人工登记兼容回归：124 passed、5 deselected，
耗时 178.73 秒；其运行期间完成了最后的混合附件修复，最终该分支另由上述 27 项覆盖。
覆盖审查未发现剩余源码阻塞；逻辑覆盖估计不是工具测得的行/分支覆盖率。SDK/设备项仍
按以下清单交接，没有因离线测试而升级为通过。

## 尚待工具链与设备验收

1. 用已配置工具链编译新增页面/服务，确认 ArkTS 类型、生命周期和 PixelMap API。
2. 真机登录后生成一张作品，离开/返回列表，再次登录仍可读取；换设备连接同一后端读取。
3. 分别检查已有 SDK 截图、App 渲染和暂无预览，切换尺寸/视口、核对失败状态及长需求排版。
4. 下载 ZIP 大于 256 KiB、接近 10 MiB，验证系统选择器保存/取消、短写错误和实际解压内容。
5. 在搜索、分页、截图解码和文件选择器期间退出/换号；缓存页面不残留 A 的内容或导出 A 文件。
6. 桌面清理挂起时 B 可查看自己的作品，而创作/桌面保护仍保持。

本次开发与本机验证未安装 SDK、调用付费模型、连接设备或执行公网部署。
这份记录只描述本次可验证的源码和离线行为；旧原型的 SDK 截图不能代替新增页面验收。

API 选型参考锁定版本 [OpenHarmony 6.0 HTTP API](https://raw.githubusercontent.com/openharmony/docs/OpenHarmony-6.0-Release/en/application-dev/reference/apis-network-kit/js-apis-http.md)
的 ARRAY_BUFFER/maxLimit，以及 [摘要 API](https://developer.huawei.com/consumer/en/doc/harmonyos-references/js-apis-cryptoframework/)
的 SHA256 update/digest；引用文档不等于本机执行了 SDK 编译。
