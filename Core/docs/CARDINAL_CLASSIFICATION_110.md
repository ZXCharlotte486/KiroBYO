# Cardinal System · 0.11.0 Architecture Candidate（2026-12-08）

Cardinal System 是整个 Kiro BYO，不是七形态决策器，也不是单个 Python 类。Core 是共享基础设施和宿主接缝。五大分类是逻辑职责归属，不是新增五个服务、进程或框架，也不是替代已有八个物理包层。实际物理路径继续兼容，新的 `cardinal/module_registry.py` 记录唯一所有者，`scripts/verify_layers.py` 校验源码归属，构建脚本写入 `BUILD_INFO.json`。`cardinal/system.py::CardinalSystem` 是既有协调门面，旧名称和导入路径不变。

| 分类 | 模块 | 职责和当前边界 |
|---|---|---|
| Resource | Provider | 共享传输、认证适配、连接和供应商产品目录；不拥有余额服务 |
| Resource | Model | 模型发现、部署能力、资格和证据；不提供执行授权 |
| Resource | Account | 余额、账单、套餐、近期用量；现行 `accounts/` 原样保留，后续扩展 |
| Runtime | Agent Harness | 单回合执行、预算、受控循环、运行时恢复策略 |
| Runtime | Session | 会话投影、持久事件、Run 回执及恢复、上下文预算 |
| Runtime | Task | 本地 AgentTask/ExecutionPlan/Team，宿主所有权优先 |
| Decision | Decision Engine | 选择、形态、推理控制、动态交接；不拥有审批 |
| Decision | Tiga / Dyna / Gaia | 既有独立策略、研究插件；Gaia 仍是证据研究和治理，不授予执行权 |
| Capability | Format / Tool | 格式读取转换、工具注册和调用；Crew 审批、工作区边界优先 |
| Management | BYOM / Diagnostics | BYOM 既有可选连接配置组件及其生命周期不变；诊断、观测、记录 |
| Core（不计入十四项） | 共享基础 | ACP、Crew 集成、配置、凭据、模块注册、进程边界、协调门面 |

`BYOM` 的分类不改变实际安装依赖：当前主模型接入仍依赖 BYOM；供应商传输随 Core 共享。注册表是静态工程所有权，不是插件安装清单；可选模块的真实性仍由既有 `cardinal_module_manifest.json` 和 `cardinal_modules/catalog.py` 检验。Tiga/Dyna/Gaia ZIP 继续独立，Core 内的策略桥接代码不等于插件本体。

## Harness / Loop 的本轮真实改造

- 将 `TurnRunnerMixin._run_provider_tool_loop` 移到 `runtime/agent_loop.py::AgentLoopMixin`，保持同一个 ACP 对象、回合状态、回调、请求计数与权限门；无新线程/进程/循环实例。入口签名及继承调用兼容。
- 保留原 10 条显式继续分支和正常工具批次的隐式继续。原逻辑步号（重试/无副作用 fallback/失败 Worker handback 同一步；正常工具、Steering、已完成 Worker handback 新一步）不变。异常 provider directive 进入原内部错误收尾，不能进入成功路径。
- 保留 `turn_state.py` 单一相位状态机、`cardinal_budget.py` 唯一权威请求预算、`provider_round_invocation.py` 的调用和上下文边界、`tool_batch_execution.py`、`provider_loop_terminal.py`，以及原 Durable Run 封存、取消、Steering、权限、子任务共享预算。并非重新开发一套 Harness。剩余 TurnRunner orchestration helper 还未进一步拆分。
- 未实施新的自动评审循环、新模型额外调用、跨会话调度器、动态任意插件、通用热插拔。模型成本、缓存、执行质量收益须测量，不能由目录重构推出。

```text
Crew (identity / permission / scheduling / work graph)
  -> Core ACP v1 transport & session admission
  -> Runtime Agent Harness: AgentLoopMixin
     -> Decision: route / existing policy / runtime feedback
     -> Resource: model eligibility / provider codec (Account stays read-only management)
     -> Capability: tools via existing Crew gate
     -> Runtime Session: persist / recover / finalize
     -> Management: existing governed telemetry
  -> Core ACP stopReason (after existing terminal checkpoint)
```

## 上游对照（公开资料，2026-12-08 查阅）

- ACP [v1 prompt-turn](https://github.com/agentclientprotocol/agent-client-protocol/blob/main/docs/protocol/v1/prompt-turn.mdx) 与 [v2 migration](https://github.com/agentclientprotocol/agent-client-protocol/blob/main/docs/protocol/v2/migration.mdx)，[上游版本](https://github.com/agentclientprotocol/agent-client-protocol/releases/)。当前稳定 v1、v2 Preview。上传 Crew 的 `acp/harness/kiro_byo.py::protocol_version` 返回 1，BYO `protocol.py` 也是 1。v2 区分 prompt 接收和 idle 终态，需要双端契约验收，不能仅修改版本数字。本轮不升级 wire、不假冒 v2。
- OpenAI [Harness Engineering](https://openai.com/index/harness-engineering/)、[Agent Improvement Loop](https://developers.openai.com/cookbook/examples/agents_sdk/agent_improvement_loop)：采用可测试边界、回执和评估闭环的原则；不为每轮强制额外模型评审，也不复制 Codex 的产品控制面。
- Anthropic [Scaling Managed Agents](https://www.anthropic.com/research/managed-agents)、[Harness design](https://www.anthropic.com/research/harness-design-long-running-apps)：区分持久会话、执行驱动及隔离环境；保留 Crew 授权与 BYO 既有本地持久状态，评审只在已获准策略下执行。
- Google ADK [event loop](https://github.com/google/adk-docs/blob/main/docs/runtime/event-loop.md)、[cancellation](https://adk.dev/runtime/cancel/)：区分状态提交和事件投影，停止条件优先；不引入 ADK 运行依赖。
- DeepSeek DSH [architecture](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/architecture.md)、[agent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/core/agent/README.md)：参考循环驱动与代理服务分离、稳定插件边界。BYO 不直接采用 Cordis 或开放任意插件热加载。
- xAI [API pricing](https://docs.x.ai/developers/pricing)、[Grok model tool contract](https://docs.x.ai/developers/models/grok-4.7)：区分服务端工具和本地工具执行，不把 provider-side tool event 当作宿主授权，计费归属需按实际回执验证。本轮不改变 Grok wire 或 Account adapter。

上述是设计参考而非已移植各家完整实现。Crew 归属检查以实际提供的 2026-12-07 归档为准，归档已带 BYO 补丁。Windows、真实 API、未打补丁原版 Crew 的端到端验收仍独立进行。

## Runtime 边界第二轮（2026-12-08）

保留上一轮 Agent Loop、ACP v1 与五分类。将 TurnRunner 中的 21 个方法（673 行方法源码）迁至以下单一实现：

| 源码 | Cardinal 归属 | 职责 |
|---|---|---|
| `session/run_lease.py` | Runtime / Session | Durable Run 心跳及过期租约隔离 |
| `session/turn_recovery.py` | Runtime / Session | 会话回滚、保留可能的外部副作用、Steering 注入及回执 |
| `host/crew_capability_projection.py` | Core | Crew 工具权限投影、浏览器及 Memory 握手、能力目录同步 |
| `runtime/tool_projection.py` | Capability / Tool | 模型可见工具、专项能力目录及有界搜索 |

TurnRunner 通过继承组合这些实现，不增加运行实例或持久化服务。工具投影内部类级调用改用 classmethod 分派；外部既有 `TurnRunnerMixin._active_tools_for_turn(session)` 及实例调用仍可用。保留实际工具审批、重试、预算、ACP v1、账户和策略插件行为；不将模型可见性视为执行授权。不把 Crew 原生任务图或设置复制到 BYO。

专项回归 263 passed / 1 skipped / 7 subtests passed（包括上传宿主源码事务），Node 190 passed，五语言和架构检查通过。新增四项模块归属、拒绝工具、租约丢失和旧心跳隔离测试。旧治理测试在上一版也失败，原因是 mock 缺少 GuardDecision.repeated_count/cycle_length；替换为真实 GuardDecision，未改生产代码或原断言。跳过项需要可导入的 kiro_crew.memory_provider.render；仅上传源码未提供已安装运行环境。全量 Python、Windows、真实 API、原版 Crew 和浏览器视觉尚未验收，release_approved=false。

## Runtime 第三轮：Admission 与 Tool Effect（2026-12-08）

- `session/prompt_admission.py::PromptAdmissionMixin` 是 prompt admission 的唯一实现，拥有会话本地锁、跨进程 turn 文件锁及 ACP 终态缓冲的事务范围，仍调用既有 Harness 入口。Crew 负责排队、工作关联及会话权限；不新增队列、线程、循环或 ACP 协议。
- `runtime/tool_effect_policy.py::ToolEffectPolicyMixin`（Capability / Tool）拥有副作用分类、Relay 只读工具判定及批准后 dispatch 前的 cancel/steer gate。未授权外部工具的 readOnlyHint 不能成为幂等证明；取消优先于 steering；安全副作用集合统一由此模块提供。实际审批与执行仍由既有 Native/MCP dispatch 负责。
- 将上述五个方法移出 TurnRunner，主文件 2362 → 2159 行；基线与候选的所有 TurnRunner 方法 AST（含迁移方法）逐一相等，既有入口签名通过继承保持兼容。该轮是边界整理与回归保护，不是新的执行语义或性能承诺。
- 增加四项测试：归属/单一实现、外部只读提示不可信、审批后 cancel/steer、终态发送前两锁释放。账户与独立插件 payload 不改。继续维持 ACP v1 和 Crew 0.15.0-rc.6 契约。

验收：169 项专项 Python 全部通过（含上传 Crew 源码事务、Account 旧测试及 17 项辅助调用测试），Node 190 通过，五语言、架构和三策略插件离线集成 21 项通过。全量 Core/Gaia 初次尝试在 816 passed / 25 failed / 4 skipped / 18 subtests passed 时主动中断；9 个非辅助调用失败在上一版本逐项重现，另 16 个辅助调用失败源于旧 mock 指向 adapter_for 而生产调用已使用 _adapter_for_scope，修正 mock 后该文件 17 项通过，不改生产协议或断言。全量未重跑至完成，9 项历史失败仍未处理；Windows、原版 Crew、真实商业 API、浏览器视觉验收仍未完成。release_approved=false。

## Decision contract candidate

AI Decision is a virtual Crew/ACP selection for the existing seven forms, not an additional strategy or module. Reapply the integration after upgrade. Existing manual form/model pins are preserved; select AI Decision explicitly in an old conversation if needed. Route audit distinguishes local, AI, fallback and skipped. Existing execution and security gates remain. See source docs/CARDINAL_FORM_DECISION.md for limits.
