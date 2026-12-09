# 0.11.0 账户查询候选版（2026-12-08）

历史记录（非当前接口清单）：最新查询及授权以 `ACCOUNT_MODULE_110.md` 顶部当前接口基线为准。

本轮以 Task Card Alignment Full 为基线，仅更改 Core。保留 Crew 0.15.0-rc.6、策略插件、开发维护模块及既有配置。`release_approved=false`。

## 账户适配证据

- 已保留：DeepSeek、Moonshot API、MiniMax Token Plan 的原查询路径。
- 新增官方文档路径：MiMo API 余额和个人 Token Plan 中国区、OpenRouter 当前 Key 消耗及 Key 限额（自定义连接，非账户余额）。MiMo 新加坡/欧洲同区域查询作为兼容候选；团队 ttp- 仅识别，不调用个人查询。
- 新增社区兼容：Kimi Code 中国/海外（各自同域）、GLM 国内/海外套餐（国内明确无套餐才回落按量余额）、StepFun 国内站账户余额。GLM 团队额度没有确认，不能把套餐响应判定为个人或团队。
- 所有已配置且启用的连接均可显示，未支持查询的连接不伪造余额；本地用量是已保留 runtime trace 的完成 provider round 记录，不等于完整账单、全部 HTTP 请求或永久累计账本。仅按实际 provider_id 归属，不使用最终模型归属整个 turn。
- 尚未实现独立只读管理凭据、云账单签名查询、官方日账单/日用量查询、长期成本账本与价格目录、团队管理、路由决策联动。未对这些功能宣称支持。

| 现有注册表入口 | 本轮查询能力 |
|---|---|
| deepseek | 余额（已有） |
| moonshot | API 余额（已有）；Kimi Code 额度（新增兼容） |
| xiaomi / xiaomi-tokenplan | 按量余额、个人套餐；团队识别 |
| qwen / qwen-tokenplan | 保留连接；管理授权待实现 |
| zhipu | 套餐、国内按量回落（兼容） |
| volcengine | 管理/套餐待实现 |
| hunyuan | 管理/套餐待实现 |
| qianfan | 管理/套餐待实现 |
| minimax | 套餐（已有） |
| stepfun | 国内余额（兼容） |
| openai / anthropic / grok / mistral | 管理授权待实现 |
| bedrock / gemini | 云账单待实现 |
| cohere / groq | 本地近期用量 |
| custom | OpenRouter 官方 Key 查询；其他自定义连接仅本地近期用量 |

参考：MiMo 官方财务文档 https://mimo.mi.com/docs/zh-CN/api/asset/balance-get 、https://mimo.mi.com/docs/zh-CN/api/asset/credits-get （2026-11-03）；OpenRouter https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key ；CC Switch 查询实现 https://github.com/farion1231/cc-switch/blob/main/src-tauri/src/services/coding_plan.rs 、https://github.com/farion1231/cc-switch/blob/main/src-tauri/src/services/balance.rs 。社区参考为本轮查询所见，未使用真实账户验证。

## 结构及验收

`providers/account_queries.py` 负责新增查询策略与字段投影；`providers/account_status.py` 保留原有查询入口及旧适配器；`models/account_status.py` 共用有界并发 HTTP 查询及汇总；`models/account_usage.py` 读取既有本地诊断证据；`ui/account_view.mjs` 独立于主页面文件，负责列表、详情及环形渲染。无新增常驻进程；页面仍按需查询，保留原 30 秒内存缓存，不引入网页 Cookie。阻止账户查询重定向；不向其他域发送推理 Key。计费/订阅/限额数据不进入现有路由策略。

验收：41 项 Python 专项、190 项 Node 测试、五语言及八层静态检查通过。未完成真实账户、Windows/Crew 联调、浏览器视觉及 Python 全量回归。
