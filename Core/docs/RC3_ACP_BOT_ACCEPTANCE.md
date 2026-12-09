# KiroCrew RC3 · BYO ACP / Bot 兼容性边界

**状态：候选，release_approved=false；Windows RC3 实机未验证。**

## 当前启动链（0.5.0 风格宿主集成）

通过受控源码集成注册的独立 `kiro-byo` 后端由 KiroCrew 的 Python 解释器启动：

`sys.executable -I -u -m kiro_byo acp`

运行时位于 KiroCrew Python 的 `site-packages/kiro_byo`，配置目录由 `KIRO_BYO_HOME` 绑定。**这一条路径不需要** `kiro-byo-acp.exe`。独立 EXE 只属于可选的官方 `kiro` 环境变量换引擎方案。

## RC3 Bot 为什么回退，以及这次的修复边界

RC3 `crewmate_inherited_backend()` 要求同一个后端同时拥有以下三项独立的声明：

- `ACP_BACKENDS_MEMBER_CAPABILITIES`：成员 Saved Agent 配置被消费且能由 Crew 进行保存配置一致性确认
- `ACP_BACKENDS_MEMBER_DISPATCH`：受身份控制的成员会话工具分发
- `ACP_BACKENDS_MATE_WORKER_KIT`：按每次会话注入独立的 Worker Kit

旧 BYO 源码补丁缺少第一项，Crew 因此按设计回退 KAS。**候选补丁已经补上这一项**，并在 KiroCrew RC3 原始源码上校验了所有 17 处补丁的 AST 编译、语义变换和重复安装。

门禁声明只负责后端候选选择，不能代替运行时验证。RC3 的通用 digest 确认只在特定权限路由分支触发，BYO 的 `ACP_PERMISSION_GATE` 路由不会自动触发，所以 BYO Harness 在 `adopt_session_spec` 内显式复用 Crew 的 `confirm_consumed_projection`，在 `bind_session_handle` 将确认后的模板和投影缺口写入会话句柄，供 `loaded_stamp` 验证；同时在 BYO `session/new`、`session/load` 检查 Agent `modeId` 声明和响应；未知、缺失、冲突的 Agent 投影或不匹配的活动身份直接拒绝会话。BYO 仍使用 `Routing.ACP_PERMISSION_GATE`，不会改成 `Routing.AGENT_SPEC` 来骗过模式切换；缺少宿主所需的 per-tool Worker 限权仍受 Crew 原有拒绝门禁保护。

**限制**：尚未在用户 Windows 桌面 KiroCrew RC3 上完成真实 Provider+Bot+Worker+工具审批的端到端运行，因此 `release_approved=false`，Source Probe 的 `bot_worker_verified` 仍保持 False。它不能作为实机安全审计的替代物。旧补丁可以按已知 owned seam 原地升级，但不能绕过完整宿主预检和备份。

## 本轮新增的可观察证据

`host_acp_evidence.py` 在当前宿主关联的 BYO ACP 子进程内、收到 `initialize` 并发出成功的 `session/new` 响应后，最多记录 `data/acp_session_evidence.json`：当前构建指纹、Gateway 实例 ID / PID、ACP 子进程 PID、时间及事件类型。没有令牌、prompt、API Key、session payload。来源不匹配、非宿主子进程、符号链接、跨版本或超过 20 分钟均拒绝。

状态 API 的 `acp_child_response_observed` 仅代表**ACP 子进程发出响应**，不是宿主确认接收，更不是 `host_acp_verified=true` 或 Bot 认证。用户界面继续维持严格“未验证”状态，新增分级提示，以免要求用户反复重启。

## 需要 Windows RC3 实机验证

1. 只读预检真实 KiroCrew RC3 的全部 17 个宿主接缝，记录安装、备份与恢复证据。
2. 选 `kiro-byo`，新建普通聊天；分别记录 ACP `initialize`、`session/new`、模型选择、Stop/Cancel、Session restore 和 Gateway 日志。
3. 查看 `acp_child_response_observed`；如果未出现，需要核对子进程父 PID 与 Gateway 进程关系，不得把该状态强制写为成功。
4. 单独测试 Bot Profile 的明确 pin、继承、Worker Kit、工具权限和 Agent saved-spec；不得通过扩宽白名单替代验收。
5. 测试卸载、复原宿主文件和清理后端注册，不删除用户供应商凭据、Session 或 RSI 数据。

## 已有官方依据

- KiroCrew `v0.13.0-rc.3`, `agent_sdk/backends_members.py`，`crewmate_inherited_backend()` 三重门禁。
- KiroCrew `v0.13.0-rc.3`, `agent_sdk/backends.py`，每项能力独立声明与验证。

插件 Tiga / Dyna / Gaia 算法和 KiroCrew 官方源码均未在本轮更改。

## ACP 宿主确认状态（0.5.5 RC3 后续修复）

源码补丁模式不再将 `host_acp_verified` 永久写为 `false`。

* `acp_child_response_observed`：BYO 子进程成功发出了 `session/new` 响应（弱证据，不能替代宿主确认）。
* `host_acp_verified`：由 KiroCrew 宿主进程在接收到 `session/new`/`session/load` 响应、核对激活的 BYO Agent 身份并创建会话句柄后写入 `data/acp_host_acceptance.json`；仅接受当前安装构建指纹、当前 Gateway PID/实例 ID 的记录（随 Gateway 重启自动失效，不因空闲超时而失效）。
* 聊天模型回复：请求指标和运行事件单独衡量；不由 ACP 握手标记推断。
* Bot/Worker/工具审批：仍需独立 Windows E2E，不能由 `host_acp_verified=true` 推断。

记录不包含提示词、API Key、工具参数或会话 ID。证据记录失败不会影响真实会话，但 Dashboard 不会因此显示“已验证”。升级补丁后应新建/恢复一次 BYO 会话，使当前 Gateway 写入新的宿主确认记录。

Provider 的“测试连接”与“保存供应商”现在均使用完整的模型目录；测试 UI 同时显示总模型数和 Chat/Agent 候选数，非 Agent 模型不强制进入聊天下拉框。
