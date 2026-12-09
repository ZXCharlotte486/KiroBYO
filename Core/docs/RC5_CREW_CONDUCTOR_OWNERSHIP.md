# Kiro BYO 0.5.5 RC5 — Crew 编排所有权保护

## 来源与版本边界

本补丁在 `TaskReceipt_GraphDependency_Fix10` 完整 Source 上直接修改。目标宿主仍是 **KiroCrew v0.13.0-rc.5**。用户提供的 **0.13.0-rc.7** 发行说明说明 Conductor mode 已能管理 Worker、Board、子团队 Pause/Resume，但这**不代表**本补丁已在 rc.7 运行或完成 Windows 验收；未经宿主源码契约验证不得自动切换目标版本。

## 不重叠的职责

| Crew 所有 | BYO 保留 |
|---|---|
| Conductor 的目标拆分、跨会话 Worker、嵌套子团队、原生 Board、Pause/Resume、配额和审批 | 本 ACP Turn 的模型/Type 选路、Provider/专项工具执行、Crew 审批结果、Durable Run、产物校验、Gaia 只读证据 |

BYO 的 `AgentRegistry` 与 `AgentTeamRegistry` 属于本地 Turn 逻辑，不拥有 Crew 的外部 Worker/Board，也不能把 BYO 任务 ID 当作 Crew Work Ledger ID。

## 安全阻断点（离线验证）

- 在投射到 BYO 会话的宿主 Agent ID 是 `kirocrew-conductor`、`kirocrew-worker`、`kirocrew-mate-conductor` 或 `kirocrew-mate-worker` 时，保留已有主模型/Type 选路；执行计划只保留 lead，关闭 BYO 内部 Worker/Reviewer、relay 和第二份 Team Board。
- 已由 Crew 关联、明确具有 worker/conductor/background 角色的 `host_work_link` 只用于**拒绝** BYO 调度，不是权限证明。
- Crew 首方 MCP **经现有验证的** `spawn_run` 目录存在时，同样优先让宿主拥有子任务；只检查工具名，不调用它，也不跳过权限审批。
- 内部 `_run_isolated_subagent`、`_run_parallel_subagents`、`_resume_agent_task` 和 ACP 手动 `agent/resume`、`team/spawn` 均进行运行时阻断；Cancel/Stop 的清理入口保留。
- 自己没有 Crew 归属正证据的普通 BYO Turn 原行为保留，防止无依据地破坏现有七形态协作功能。

## 未验证与仍存在的风险

- 本轮为 Linux 隔离合同测试，不代表 rc.5/rc.7 Windows 实机、原生 Conductor 控制链、实际 Bot/Worker 消息和权限已通过。
- rc.7 的 `agent.crew_mode_agent` 允许使用自定义 Agent 身份。如果宿主未将 Conductor 角色、Work Link 或已验证 `spawn_run` 目录投射给 BYO，则 BYO 无法从任意自定义 ID **可靠推断**当前正在 Conductor mode；本轮不得宣称此边界已实现 100% 的全版本覆盖。下一次真实宿主适配应将 Crew 当前编排所有者作为已验证的宿主事实提供，而非猜测 prompt、UI 文案或进程名称。
- 不创建新的调度器、工作账本、Board、权限引擎或专用状态存储；不向 Crew Board 写入 BYO 虚构进度。真实 Crew Board 只由 Crew 控制。
- `release_approved=false` 保持不变。
