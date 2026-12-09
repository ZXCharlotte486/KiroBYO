# Kiro BYO 0.5.5 / KiroCrew v0.13.0-rc.3 — 源码补丁路线

**候选代码，不是 Windows 实机已通过版本。** 复用 Crew 自带 Python 环境，不安装独立 `kiro-byo-acp.exe`。

```text
KiroCrew 0.13.0-rc.3 → 17 处语义补丁（预检、所有者确认、备份、回滚）
                  → kiro-byo Harness → sys.executable -I -u -m kiro_byo acp
                  → BYO Core 的 Provider / Model / Session
```

应用内 `/integration/install` 要求宿主 owner gate；预检失败或宿主源码非完整可编辑源码将拒绝，不强制打补丁。`runtime_session_load.py` 的 AST 修改支持语义相同的多行 guard，未知语义拒绝。历史 `/engine-panel/install` 已改为只读错误，不再写 EXE 或本地启动配置。

## Windows 用法

1. 在 Windows 安装官方 KiroCrew v0.13.0-rc.3，导入此 BYO App ZIP。
2. BYO → 设置 → 宿主集成 → 检查宿主兼容性，要求本机 17 接缝及权限预检通过。
3. 确保没有活动聊天和 Worker，备份个人数据，确认安装/更新补丁，完全退出并重启 Crew。
4. 在 Crew 官方「设置 → 代理运行框架」选择 `kiro-byo` 并新建普通会话，检查真实 Provider 调用、权限审批、Stop 和恢复。
5. 卸载使用 BYO 宿主集成恢复入口；不会清空供应商凭据、Session 或 Gaia 私有数据。

**Bot 的 RC3 继承门禁已按源码补齐，但仍须实机验收：** 上游 RC3 要求 `ACP_BACKENDS_MEMBER_CAPABILITIES`、`ACP_BACKENDS_MEMBER_DISPATCH`、`ACP_BACKENDS_MATE_WORKER_KIT` 同时包含 BYO。现在安装后的补丁会声明这三项；在 `session/new` 和 `session/load` 上，BYO 必须收到 Crew saved Agent 定义，并在返回的 ACP `modes` 中报告同一身份，否则关闭会话、拒绝第一轮提示。BYO Harness 在会话发出之前调用 Crew 的 `confirm_consumed_projection` 来验证 saved-spec 摘要，并把确认模板写入 Crew `AcpSessionHandle` 供 `loaded_stamp` 使用。**这只是代码级兼容候选；并不代表 Windows RC3 的 Bot、Worker、所有工具授权已通过实机验证。**

之前安装过旧补丁的用户可以从 BYO 设置→宿主集成执行「检查/安装更新」：安装器只接受语义证明属于 BYO 的旧 member 能力集合，并保留宿主备份；发现不受支持的第三方改动会拒绝，不会强行覆盖。更新后必须完全退出重启 KiroCrew，旧会话的运行框架不会自动变更。

开发者可以用 `install_crew.py probe` 进行只读排查；普通用户不需要命令行。打包版如无法读取可编辑 KiroCrew Python 源码，预检会拒绝。
