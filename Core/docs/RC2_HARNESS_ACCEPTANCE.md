# KiroCrew RC2 × BYO 0.5.5：Harness 契约验收清单

状态：**源码候选**（`release_approved=false`）；未在 Windows KiroCrew v0.13.0-rc.2 实机验证。

官方参考：
- [RC2 Harness Requirements](https://github.com/kirodotdev/KiroCrew/blob/v0.13.0-rc.2/docs/architecture/harness-requirements.md)
- [RC2 Harness Gap Analysis](https://github.com/kirodotdev/KiroCrew/blob/v0.13.0-rc.2/docs/architecture/harness-gap-analysis.md)
- [RC2 backends_members.py](https://github.com/kirodotdev/KiroCrew/blob/v0.13.0-rc.2/src/kiro_crew/agent_sdk/backends_members.py)

这些官方文档是**测量清单，不是 BYO 已通过认证的证书**。本地离线测试通过不代表宿主 Windows E2E 通过。

## 本轮已落实在代码里的改动

1. **双安装路径状态隔离**：`backend/routes.py` 的 `/status` 不再把宿主集成的 `installed/active` 覆盖成原生 EXE 激活状态；两种接入各有独立证据。
2. **旧版宿主集成优先呈现**：`backend/engine_panel.py` 只读检查应用包是否含适配资源；`ui/index.mjs` 优先呈现现有 17 接缝的只读预检与经用户确认的安装/回滚，**没有 EXE 不再阻止这一条路径**。资源存在不代表预检成功。
3. **RC2 Bot Worker 三门只读审查**：`crew_native_probe.py` 使用 AST 检查实际安装宿主的 `ACP_BACKENDS_MEMBER_CAPABILITIES`、`ACP_BACKENDS_MEMBER_DISPATCH`、`ACP_BACKENDS_MATE_WORKER_KIT`，结果仅为 `declared/not_declared/unknown`；即使三个都是 declared，`bot_worker_verified` 仍是 `false`。没有给 BYO 加权限。
4. **五语言契约**：新增“检查宿主兼容性”“预检尚未完成”等提示；任何语言包缺键均由 `scripts/verify_locales.py` 拒绝。

## RC2 对照矩阵

| 官方规则 | BYO 现有证据/回归 | RC2 真机剩余验收 |
|---|---|---|
| R-SUB-3 Bot Worker 授权工具 | `test_055_rc2_bot_source_evidence.py`、`test_055_gateway_host_integration.py`，只读三门诊断；安装和检查不授予工具权限 | Bot/member 实际启动、受限工具/MCP 拒绝、Worker Kit 能力，失败不得绕过 KAS 回退 |
| R-MOD-1 模型选择目录 | `test_acp_stdio_process.py` 与 Provider/模型路由回归，Core 不内置七形态；实时模型清单由宿主负责 | `kirocrew models --json` 与会话 `availableModels` 比对，旧模型/缓存安全回退；只读核查，不修改目录 |
| R-STR-3 Stop/Cancel | `test_acp_lifecycle_failures.py`、`test_session_snapshot_fencing.py` | 真实运行中的取消是否停止工具树、回执和 Session 状态一致 |
| R-LIFE-1 / R-LIFE-3 Session | `test_acp_v3_semantics.py`、`test_session_snapshot_fencing.py` | 宿主新建、加载、恢复、关闭及其文件清理 |
| R-ERR-1 等错误显示 | `test_provider_wire_roundtrips.py`、本轮状态分层 | 真机 Gateway 错误帧与面板不应误报“已安装=已生效” |
| App API 权限限制 | `backend/routes.py` 安装/卸载需 `ctx.require_owner`，历史路由保持拒绝非授权切换 | 在非 Owner 会话调用安装接口必须返回宿主拒绝，不得绕过审批 |

## 推荐验收顺序（不能在 Linux 容器冒称实测）

1. KiroCrew 0.13.0-rc.2：导入本轮 `BYO_Core.zip`，进入 **BYO 设置 → KiroCrew**。应优先显示 **宿主集成**，不再因无 EXE 而灰掉整页。
2. 点击 **检查宿主兼容性**，记录 17 处语义接缝、Dashboard、权限预检结果。**预检失败立即停止，不修改宿主。**
3. 仅在预检成功、明确接受宿主源码修改、备份/回滚可用时执行安装，重启 KiroCrew 后在官方后端页面选择 `kiro-byo`。
4. 完成普通 ACP `initialize/session/new`、Session、Stop/Cancel、Provider、多模态测试。另查 `native_registration.bot_worker_source` 三门，再独立测试 Bot/member。
5. 卸载时通过集成安装记录与原始文件校验恢复，不能清除来源未知的 `kiro-byo` 注册，不能清除凭据、Session 和 Gaia 账本。

## 本次不能保证的内容

- 0.13.0-rc.2 所有 17 个宿主源码接缝已经兼容（没有拿到目标机完整文件）。
- 宿主 Bot 实际运行 BYO 或 ACP 会话已实证，或已完成 EXE 的 Windows 构建和认证。
- RC2 提供无需补丁的通用第三方后端动态注册 API。当前恢复的独立 `kiro-byo` 集成依旧是**可选宿主源码补丁**，不是零补丁。
