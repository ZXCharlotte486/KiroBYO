# 0.11.0 Account Module 扩展候选（2026-12-08）

## 当前接口基线（2026-12-08，优先于下方历史记录）

- Anthropic：仅使用官方新版 Usage and Cost Analytics API `GET /v1/organizations/analytics/usage` 与 `/cost`，附 `anthropic-beta: analytics-usage-cost-2026-08-24`、`anthropic-version: 2026-10-21`；继续使用既有独立 Admin/Enterprise Analytics Key 环境变量授权。解析平铺 `data[].usage` / `data[].cost`，成本以美元分转美元，属于组织折后、抵扣前报告成本，不等同于现金扣款。请求最近七个结束 UTC 日；仅展示完整页及刷新时间覆盖该日期范围的数据，延迟、分页未完成或旧结构不冒充完整统计。无旧 Usage/Cost API 网络回退。未提供 OAuth 授权流程；普通推理 Key 不尝试管理员接口。
- MiniMax：M Plan 中国区只查询 `https://www.minimax.cn/v1/token_plan/remains`，国际区只查询 `https://www.minimax.io/v1/token_plan/remains`。已配置的 `api.minimaxi.com` 推理域名仍识别为国内实例，不再查询旧财务域名；不自动变更推理地址或凭据。优先使用服务端返回的剩余百分比；原始 `usage_count` 字段实际为剩余计数，正数总量下才推导已用计数；零计数占位不显示，非有效窗口不画环。新 M Plan 更复杂的积分及团队身份仍需实测，不凭产品名称推断。
- 当前接口优先，不对已废弃或已有完全替代方案的查询地址做网络回退。不同计费产品、地区及仍在使用的响应结构不等于废弃接口。保留既有账户 ID、凭据和隐藏的配置识别；不增加价格库、永久账本、后台服务或额外依赖。
- 依据：https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api ；https://platform.minimax.cn/subscribe/coding-plan ；https://platform.minimax.io/subscribe/coding-plan ；https://github.com/MiniMax-AI/cli/issues/70 。
- 旧记录只用于审计，不作为当前配置说明。仍未实测商业账户，缺少可信接口的供应商/套餐保持未支持。

## 当月官方账单补充（2026-12-08）

- 阿里百炼：采用当前 ModelStudio `GetBillingOverview`（2026-02-10），GET `/modelstudio/billing/overview`，复用 ACS3 签名。`include_billing=true`、`management_region=cn-beijing` 或 `ap-southeast-1`；独立 AK/SK 需具备相应只读权限。按中国时区当月查询，过滤 inference / postpaid / billing，SDK 同款 JSON 查询参数。只接受匹配的 inference 分组与合计金额；不是云全账户总账、单 Key 费用或现金实付。余额和账单独立成功或失败。
- 腾讯 TokenHub：`mode=payg` 且 `include_billing=true`，复用 TC3 调用 `DescribeBillSummaryByProduct`（2018-07-09，文档更新 2026-11-27），当月 `PayType=consume`，只显示国内人民币费用中心明确匹配的 TokenHub 产品折后消费汇总。不是整个云账户费用、单 Key 账单或仅在线 API 的净扣费；可能含其他 TokenHub 消费。不从缺失产品、准备中或不匹配账期推导零值。余额查询不受账单权限不足影响。
- 两个查询均为可选，复用既有配置与网络机制，不增加 SDK、账本、价格库和后台任务。小米公开个人套餐余量接口仍仅允许 tp-；团队 ttp- 不使用个人路径。MiniMax 团队、Kimi 团队、百度账单仍未确认可用接口契约。
- 依据：https://help.aliyun.com/en/model-studio/api-modelstudio-2026-02-10-getbillingoverview ; https://github.com/alibabacloud-go/modelstudio-20260210/blob/master/client/client.go ; https://cloud.tencent.com/document/api/555/35761 ; https://cloud.tencent.com/document/api/555/19183 ; https://cloud.tencent.com/document/product/1823/131726 ; https://mimo.mi.com/docs/zh-CN/api/asset/credits-get 。

## 账户工作区布局修订

- 仅调整 Account 页面：顶部四项统计为一个横向连续窗口，窄容器允许两行；供应商列表和详情共用一个外框及内部细分隔线。内部独立滚动，页脚保持可见。继承 Crew 的颜色与边距，不修改其他页面。
- 空白、非数字和越界百分比不画虚假额度环；剩余计数与已用计数明确标记，补齐每日额度的五语言文案。新增布局结构测试。
- 供应商查询逻辑保持上一候选版。复核火山、百度财务文档，暂不在无法可靠限定模型产品范围及确认返回契约时将云总账当成模型账单。未知团队余量不做硬适配。
- 原始报错截图附件未能取得（收到的是历史优先级表），不宣称该报错已修复。浏览器布局使用独立模拟数据验证，不是 Crew 实机或真实商业账户验收。

## 安装及授权

使用同品牌现有连接；不新增供应商预设、不改推理凭据。普通 Key 可查的供应商不需要额外配置。高级管理查询为可选功能。将 `config/account_authorizations.example.json` 参考复制为 BYO 数据目录下的 `config/account_authorizations.json`，用现有供应商实例 ID 替换示例 ID，只配置需要的条目。必须设置独立环境变量供 Crew Gateway 进程继承（而非在文件中填写秘密）；OpenAI Admin Key、Anthropic Admin Key、OpenRouter Management Key、xAI Management Key 分开绑定对应实例及官方域名。xAI 须填所属 team_id。腾讯云个人或团队需显式选择管理资源（不是新增品牌入口）：个人 `mode=personal`、`product_type=personal` 或 `personal-hunyuan`；团队 `mode=team`、`team_id`；region 填实际地区。腾讯的环境变量内容为 JSON，例如 `{"secret_id":"...","secret_key":"...","session_token":"..."}`（临时凭据才需要 session_token）。仅授予所需查询权限，不建议全管理员凭据；OpenAI/Anthropic 如果官方仅提供 admin key，则由用户自行决定是否授权。没有授权时正常推理及本地近期统计不受影响。配置文件不会打入 Core 发布包。

管理报告默认读取最近七个已结束自然日（UTC 请求范围；MiMo 使用官方日期参数），不是实时扣费，也不是单 Key 消耗；组织、团队、账户范围均显示。MiMo 区分折后消耗与现金实付；OpenRouter 单 Key 预算与账户余额分开；xAI 预付余额符号映射参考社区实现，现金余额仍待真实联调，绝不将预付余额当作后付费可用预算。报告若分页未结束、截断或字段不明，则不汇总为完整金额；错误提示不清除成功的其他查询。空记录不是未经确认的零余额。腾讯企业专业版为 Credits、轻享版为 Tokens；主包、共享池、已分配独占池仅按字段显示，API Key 数量不是员工席位。腾讯个人总额度不是本周期单独余额；当前周期结束单独展示。

## 能力矩阵（当前候选代码，不是实机联调结果）

| 供应商 | API / 余额 | 套餐 | 当前状态 |
|---|---|---|---|
| DeepSeek | 普通余额 | — | 官方 |
| MiMo | 余额、日用量及现金账单 | 个人 Credits；团队只识别 | 官方 |
| Kimi | 普通余额 | Coding 多周期；团队待验证 | 官方余额 / 兼容额度 |
| MiniMax | 按量余额待验证 | M Plan；团队待验证 | 当前官方额度路径，未实测 |
| GLM | 国内余额兼容 | 个人多周期、指定团队项目 | 兼容候选 |
| StepFun | 余额兼容 | 待验证 | 兼容候选 |
| Tencent TokenHub | 云账户余额、TokenHub 当月产品消费 | 个人/企业主包、共享/独占池、指定子 Key | 官方管理面 |
| OpenAI | Admin 组织成本及 completions 用量 | 消费端订阅不接入 | 官方 |
| Anthropic | 新版 Analytics 组织成本及用量 | 消费端订阅不接入 | 官方 |
| xAI | 管理 Team 预付余额及 USD 用量 | 消费端订阅不接入 | 余额符号社区证据 |
| OpenRouter | 单 Key 限额、Management 账户 Credits | — | 官方 |
| OpenCode Go | — | API Key 多周期 | 兼容候选 |
| 阿里百炼 | 云余额、百炼后付费模型调用当月账单 | 个人控制台授权；团队类型、席位、共享包 | 官方 / 个人兼容候选 |
| 火山方舟 | 云余额；账单待接入 | 个人 Agent/Coding、团队指定席位；共享待验证 | 官方 / Coding 兼容候选 |
| 百度千帆 | 云现金余额；账单待接入 | 待验证 | 官方余额 |
| Gemini / AWS Bedrock | 可选云账单 | — | 官方，可能产生查询费用 |
| Mistral | 月度组织预算及计入限额消耗 | 独立 Vibe 额度待验证 | 官方 Beta |
| Cohere / Groq / 自定义 | 近期本地用量（已知聚合平台例外） | — | 无已确认官方账户接口 |

外部依据（2026-12-08 查阅）：
- MiMo: https://mimo.mi.com/docs/en-US/api/asset/consumption-get ; https://mimo.mi.com/docs/en-US/api/asset/daily-bill-get ; https://mimo.mi.com/docs/zh-CN/api/asset/credits-get
- OpenAI: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs
- Anthropic: https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api
- OpenRouter: https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits
- xAI: https://docs.grok.com/developers/rest-api-reference/management/billing ; https://github.com/robinebers/openusage/issues/391 （符号约定）
- Tencent: https://cloud.tencent.com/document/api/1823/140967 ; https://cloud.tencent.com/document/product/1823/132270 ; https://cloud.tencent.com/document/product/1823/132279 ; https://cloud.tencent.com/document/product/213/30654
- OpenCode Go: https://github.com/steipete/CodexBar/blob/main/Sources/CodexBarCore/Providers/OpenCodeGo/OpenCodeGoUsageFetcher.swift
- 待接入: https://docs.bailian.console.aliyun.com/en/model-studio/cli/installation ; https://github.com/volcengine/ark-cli/blob/main/skills/arkcli-usage/references/arkcli-usage-plan.md ; https://docs.mistral.ai/admin/admin-api/usage-metrics

本轮不增加常驻 CLI、Cookie 采集、全局账户刷新进程，不触碰模型协议与七形态。现有前端 30 秒缓存及每次最多四路并发保持；未实现持久化缓存/长期价格账本及七形态决策联动。当前授权配置需手工设置，未提供 GUI 写入。真实 API、Windows/Crew、视觉验收未完成，`release_approved=false`。

## Cardinal Account Cloud 扩展（2026-12-08）

本轮新增以下只读路径，继续使用同一 Account 模块、同一供应商入口和既有 HTTP 客户端；不改 Runtime、Provider、策略插件和 Crew 补丁。

- 阿里云按量：BSS `QueryAccountBalance`，RPC HMAC-SHA1 签名；`mode=payg`，`billing_host` 必须显式指定 `business.aliyuncs.com` 或 `business.ap-southeast-1.aliyuncs.com`，独立环境变量内容为 `{"secret_id":"...","secret_key":"..."}`（可附 `session_token`）。云账户范围并非百炼专属余额；保留授信与现金区分，不根据余额推断推理可用状态。
- 阿里团队：ModelStudio `GetSubscriptionStats`，ACS3-HMAC-SHA256，`mode=team`，`management_region=ap-southeast-1`，使用同样的独立 AK/SK JSON，按官方域名及实例绑定。依据 2026-12-04 官方接口，显示各席位类型额度和已分配数量；不合并各组 Credits，不当成当前 Key 的个人额度。尚未接入单席位详情、共享包明细或个人套餐查询。推荐最小权限 `AliyunTokenPlanReadOnlyAccess`（或更窄自定义策略）。
- 腾讯按量：复用 TC3，`mode=payg`，`DescribeAccountBalance`，`billing.tencentcloudapi.com`，版本 `2018-07-09`，分转人民币元。不是 TokenHub 专属账户账单，也不是信用限额。个人和团队查询继续保持原实现。
- Mistral：管理 Key 读取 Beta Admin `GET /v1/admin/spend-limit`，展示组织月度支出限额与计入限额的用量。不是现金余额、不是最终发票，不能据此确认个人 Vibe 套餐。

官方依据：
- https://www.alibabacloud.com/help/en/user-center/developer-reference/api-bssopenapi-2017-12-14-queryaccountbalance （2026-12-07）
- https://www.alibabacloud.com/help/en/user-center/developer-reference/request-structure
- https://www.alibabacloud.com/help/en/model-studio/get-subscription-stats （2026-12-04）
- https://docs.modelstudio.console.alibabacloud.com/en/model-studio/token-plan-api-authentication
- https://cloud.tencent.com/document/api/555/20253
- https://docs.mistral.ai/api/endpoint/beta/admin/billing

上述新增能力为离线测试候选，不代表真实商业账户验收通过。授权继续通过示例 JSON 中的实例引用，不写入秘密，不增加常驻进程。火山、百度、Gemini、Bedrock、个人 Token Plan 和更多团队接口、统一后端缓存和长期账本仍待接入；前端已有缓存保留。所有未知字段保持缺失，不伪造额度。`release_approved=false`。

## Cardinal Account Ark 扩展（2026-12-08；覆盖上方旧矩阵中的对应缺口）

- 火山方舟：同一 `volcengine` 品牌入口；仅北京官方数据面 HTTPS 主机，路径必须与所选产品匹配。`account_authorizations.json` 绑定实例 ID、`provider=volcengine`、`host=ark.cn-beijing.volces.com`、独立 `env:` AK/SK JSON 引用。支持 `mode=payg`（`/api/v3` 或 `/api/compatible`，显式 `currency=CNY`，`QueryBalanceAcct` 云账户余额）、`agent-personal`（`/api/plan[/v3]`，`GetAFPUsage`）、`agent-team`（同 Agent Plan 数据面，明确 `seat_id`，`GetSeatAFPUsage`）、`coding-personal`（`/api/coding[/v3]`，`GetCodingPlanUsage`，官方 CLI/社区兼容候选）。AK/SK 可带 session_token；V4 签名、只读动作白名单；不传推理 Key。团队席位结果与明确配置的 SeatID 不一致时拒绝展示。Agent Plan AFP 不是 Token；5 小时/日/周/月窗口按真实返回展示，零总额或未知字段不伪造环形。个人 Coding Plan 只展示比例，秒级重置转换为毫秒；团队 Coding Plan、共享池和实际消费账单未接入。管理身份与推理 Key 的归属仍由用户明确绑定，不能仅凭 Base URL 自动区分个人/团队。
- 阿里个人 Token Plan：`mode=personal`，独立 `env:` Console access token（不是 sk-sp 推理 Key），`management_region` 与推理主机一致，`console_site` 为 domestic 或 international；固定官方 CLI 网关，仅调用个人用量查询。官方 CLI 的比例字段为已用小数 [0,1]，按真实返回的月、周、日或 5 小时窗口显示，不自动填补缺失的周期。CLI 网关兼容候选；不读取浏览器 Cookie，不自动登录或刷新控制台凭据；到期后用户需更新授权。现有团队统计、余额不变。示例配置已更新。
- 不新增后台进程或 SDK；共享 Account HTTP 客户端和现有四路并发。后端统一缓存、长期账本、GUI 管理授权、七形态联动尚未实现。

外部参考：
- https://docs.volcengine.com/docs/ark/get-afp-usage-api?lang=zh
- https://docs.volcengine.com/docs/ark/get-seat-afp-usage-api?lang=zh
- https://docs.volcengine.com/docs/billing-center/query-balance-acct-query-user-account-balance-information?lang=zh
- https://github.com/volcengine/ark-cli/blob/main/skills/arkcli-usage/references/arkcli-usage-plan.md
- https://github.com/lordqyxz/dsh-ark-quota/blob/main/lib/index.js
- https://github.com/modelstudioai/cli/blob/main/packages/commands/src/commands/usage/token-plan.ts
- https://github.com/modelstudioai/cli/blob/main/packages/commands/src/commands/usage/quota-box.ts
- https://github.com/modelstudioai/cli/blob/main/packages/core/src/console/gateway.ts

验收：28 项 Account Python 专项、190 项 Node、架构及五语言通过。真实商业账户、原版 Crew、Windows 实机、浏览器视觉及全量 Python 尚未验收，release_approved=false。

## Cardinal Account Billing 扩展（2026-12-08；覆盖上方对应旧缺口）

- AWS Bedrock：使用官方 Cost Explorer `GetCostAndUsage`，SigV4（ce / us-east-1），独立 AK/SK JSON（可含 session_token），至少授予 `ce:GetCostAndUsage`。必须绑定实例、官方 Bedrock runtime host、12 位 `linked_account_id`；按 `SERVICE=Amazon Bedrock` 与 `LINKED_ACCOUNT` 过滤，查询最近七个已结束 UTC 日的 UnblendedCost。官方数据可能仍为估算，不是最终发票、余额或当前推理 Key 的专属成本。返回分页、日期缺漏、重复日期或不明币种时拒绝汇总，不自动发第二页。
- Google Gemini：使用 Cloud Billing 标准/详细 BigQuery 导出表与 `jobs.query`。必须先启用账单导出，并配置独立 OAuth access token、执行查询的 `billing_project`、费用所属 `usage_project`、`export_table`、实际 `service_id`、`location` 及正整数 `maximum_bytes_billed`（上限 1 TB）。需要 BigQuery jobs.create 和目标数据集读取权限；由用户确认 service ID 对应 Gemini API，而非其他 Google 服务。固定 SELECT、严格校验表名、日期/项目/服务全部参数化；统计最近七个已结束 UTC 日的费用加 credits（净费用），按币种分开。未完成、分页或空记录不当作零费用。不会自动启动新作业轮询、刷新 OAuth 或启用导出。导出存在延迟，不是实时扣费。
- AWS Cost Explorer 每个分页请求可能收费（官方说明 $0.01）；BigQuery 扫描也可能收费。两家默认关闭，只有配置 `allow_paid_queries: true` 才执行。复用 Account 的 `QueryCache`，同进程同工作区/实例/凭据/配置/日期范围最多六小时复用一次结果（含失败），同 Key 并发合并，不同 Key 可并行；最多 128 个有效条目，满时不发起新付费请求。密钥只参与进程随机 HMAC，不保存到缓存/日志；返回投影深拷贝。日期变更、凭据变更、进程重启可重新发起查询；不是跨进程或永久费用上限。保留原查询更新时间，不将缓存伪装成实时数据。
- 腾讯团队：可选 `api_key_id` 精确绑定，先读取主包，复用 TC3 签名调用脱敏 `DescribeTokenPlanApiKeyList`（TeamId + ApiKeyId EXACT 过滤，Limit=1）；仅接受唯一匹配的团队、Key 和套餐类型。按照产品区分 Credits/Tokens，展示有明确总量的独占/共享子额度；`-1` 不限额度不画百分比，不将指定 Key 当成席位。列表不返回 Balance 或权限不足时保留团队主包并提示部分查询失败；不调用明文密钥接口，不保存脱敏/明文 Key 字段。指定 Key ID 与实际推理 Key 的归属由用户确认。
- MiniMax：当前官方将 Token Plan 文档迁移至 M Plan；仍使用 `/v1/token_plan/remains`。大陆新域名 `api.minimax.cn` 对应 `www.minimax.cn`，旧 `api.minimaxi.com` 推理配置映射到当前国内查询域名，不再请求旧财务域名。仍仅接受已有明确订阅前缀 `sk-cp`，不猜测其他 Key；有周额度但无短周期额度时不补造。团队/个人归属、积分包余额及更多 M Plan 响应字段仍待验证，不声称已完整适配新版套餐。

外部依据：
- https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html
- https://docs.aws.amazon.com/cost-management/latest/userguide/ce-what-is.html
- https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-tables/standard-usage
- https://docs.cloud.google.com/bigquery/docs/reference/rest/v2/jobs/query
- https://cloud.tencent.com/document/product/1823/132275
- https://cloud.tencent.com/document/api/1823/132279 （2026-12-07 更新）
- https://platform.minimax.io/docs/m-plan/faq ; https://www.minimax.cn/m-plan

本轮 36 项 Account 专项、190 项 Node、8 层架构和 5 语言检查通过。普通余额查询尚未迁入新缓存；永久用量账本、GUI 授权、百度千帆、部分国内团队套餐及七形态联动仍待完成。无真实商业 API 或 Windows/Crew 实机证据，未完成全量回归和视觉验收。release_approved=false。

## Cardinal Account Provider 查询补充与范围收敛（2026-12-08）

Account 定位为轻量只读账户查询；不建设永久 Token 账本、统一模型价格库、独立财务面板或后台轮询服务。保留既有近期 Runtime Trace 统计、前端短期缓存和明确授权的付费查询限频。按供应商实际接口获取官方余额、消耗及套餐额度；额外管理凭据仅在确有必要时配置，普通推理接入不受影响。必要的配置示例保留，不引入独立授权系统。

- 百度千帆：仅绑定官方 `qianfan.baidubce.com` 实例，使用独立 BCE AK/SK 环境变量 JSON，`provider=baidu, mode=payg, currency=CNY`。POST `https://billing.baidubce.com/v1/finance/cash/balance`，只读现金余额（云账户范围，并非千帆专属余额）；未知币种、STS、非官方数据面不探测。不发送推理 Key。官方文档：https://cloud.baidu.com/doc/Finance/s/Skhtyytwu ；签名：https://cloud.baidu.com/doc/Reference/s/njwvz1yfu-en 。
- 阿里团队：支持与数据面匹配的北京、新加坡 ACS3 管理端点；可选 `seat_id` 查询指定已分配有效席位，`include_shared_packages=true` 读取有效共享包。按独立 Credits 窗口展示，不累计不同包或把团队额度当作当前推理 Key 的额度；不返回成员邮箱等个人数据。分页不完整时仅保留已确认的组统计，并标记部分查询失败。官方文档：https://help.aliyun.com/zh/model-studio/get-subscription-stats 、https://help.aliyun.com/zh/model-studio/get-subscription-seat-details 、https://help.aliyun.com/zh/model-studio/list-subscription-shared-packages 。
- 本轮 38 项账户专项、190 项 Node、五语言和架构检查通过；真实账户、Windows/Crew、全量回归及浏览器视觉仍未验收。小米、MiniMax、Kimi、GLM 团队及其他未确认接口不得伪造查询结果。release_approved=false。

## Cardinal Account Team 候选扩展（2026-12-08；覆盖上方对应旧缺口）

- 智谱 GLM 团队：使用现有推理 Key，按实例在 `account_authorizations.json` 绑定 `provider=zhipu, host=open.bigmodel.cn`（或 `api.z.ai`）, `mode=team, organization_id=org-..., project_id=proj-...`，不需要额外管理员 Key。固定同源 `GET /api/monitor/usage/quota/limit?type=2`，发送 `Bigmodel-Organization` 与 `Bigmodel-Project`；无效/不完整选择器直接报错，不尝试其他账户。个人原路径保持，团队失败不回退按量。兼容积分和 Token 字段及总额/剩余推导，不把未知时长标为 5h/周。社区接口，未实测商业团队 Key；多团队自动发现尚未实现。
- 火山 Coding Plan 企业席位：复用 V4 签名和同一 `volcengine` 入口，`mode=coding-team`、独立只读 AK/SK、指定 `seat_id`，`GetSeatInfoUsage(SeatID, Scene="")`。官方 CLI 文档描述该调用及比例语义，但原始完整返回结构尚无实测证据，当前仅接受匹配 SeatID 的 `Result.QuotaUsage` 中已用 Percent 及已知周期；其它形态报查询失败，不猜测。属于兼容候选，不代表团队共享池已支持。
- 小米及阿里内部历史预设 `xiaomi-tokenplan` / `qwen-tokenplan` 已由 `public_presets()` 分组隐藏，保留旧配置兼容，不重复展示品牌；增加回归测试确认。
- 不增加依赖、缓存系统、持久账本、价格库或常驻进程。保留现有架构与前端。42 项账户专项、190 项 Node、八层架构及五语言检查通过。未进行真实账户、Windows/Crew、全量 Python 或视觉验收，release_approved=false。

参考：
- https://github.com/baozhadepiqiu/dsh-usage-dock/blob/main/zhipu-coding-plan-balance-query.md
- https://github.com/steipete/CodexBar/blob/main/docs/zai.md
- https://github.com/volcengine/ark-cli/blob/main/skills/arkcli-usage/references/arkcli-usage-plan.md

## Account workspace layout refinement

The account workspace keeps its single summary strip and unified border. Refresh is always in the supplier-list header, including empty/error states. A single chart-and-facts template renders balance, individual and team quota windows; sparse detail content is centered while long data remains scrollable. Recent local usage is labeled as such, without a repeated disclaimer. No account query or authorization semantics changed. The side navigation SVG viewport and path bounds are centered; the current-mode card has a consistent responsive outer height, with scrollable translated descriptions. Mode detail/report panels share the same frame sizing.


## Account Gallery Alignment candidate

The actual account service emits local_usage for all configured account rows, including errors and unsupported queries. Six counters remain visible; missing tokens are unknown, not zero. A zero completed count refers only to retained local trace, not a billing period. Tracing off is disclosed. Field coverage is shown if only part of the retained calls reported a counter. Worker and judge responses use their actual provider IDs; returned review/compaction responses use content-free auxiliary events in the existing bounded trace. No persistent ledger, new provider endpoints, background process, credential access or automatic paid requests are introduced. Historical auxiliary events without token facts cannot be reconstructed; external Crew-owned calls and media specialist calls are not comprehensively covered.

The account renderer groups explicitly scoped team pools, seats and configured keys; one chart uses the shared chart/facts row, multiple independent windows use a detail-width-responsive grid, money without composition and quota without ratio use amounts. The 43 simulated account fixtures plus one empty workspace are in tests/fixtures/account_gallery_110.json (not runtime data). Browser preview checks cover 44 cases at 1500, 1024 and 600 px in light and dark themes; no JS errors or horizontal detail overflow in the preview. 132 targeted Python tests and 53 account Node tests passed. Live vendor accounts, Windows/Electron, final all-suite regression and complete billing accuracy are not certified; release_approved=false.


### RC6 record usage alignment

Local usage and Records share a retained-record projection combining per-provider Turn receipts and correlated runtime events. Completed provider rounds are not Turn counts. Unknown token values are not fabricated; ambiguous historical multi-provider usage remains explicitly unassigned. New completed calls persist bounded provider receipts with Turn metadata under existing recording/retention rules. Local account refresh is independent of official queries, checks revisions every five seconds while visible, and preserves official query timestamps. This is not a billing ledger or unlimited historical reconstruction. External calls, missing provider counters and aged-out receipts may remain unavailable.
