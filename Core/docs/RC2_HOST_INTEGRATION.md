# BYO 0.5.5 × KiroCrew 0.13.0-rc.2 — 兼容候选（未批准）

- 上游发布：`v0.13.0-rc.2` / `2fae50a`（2026-11-16）。既有 RC1 参考：`0740c4d`。
- **安全状态：** 不宣称 RC2 整体兼容，`release_approved=false`。以下结论只来自可读取的公开源码片段与本地模拟/契约测试，不是用户 Windows 实机 17 接缝 E2E。

## 本轮旧补丁更新

1. `src/kiro_byo/host/crew_current_patch.py::_load`：旧补丁依赖单行 `from kiro_crew.acp.types import ...` 文本。RC2 使用多行括号 import；现改为 AST 解析定位导入和唯一的 `load_session` KAS 投影分支，严格验证调用形态后只加入 `kiro-byo` 守卫。未知 AST、重复导入或权限相关投影变化拒绝。
2. `integration/kiro_crew/current/compatibility.json`：记录 RC2 作为“部分官方源码检查候选”，**没有**追加到 `verified_versions`。
3. 新增 `tests/test_055_rc2_semantic_patch.py`：验证旧/新格式、不重复打补丁和拒绝可疑调用；保留 RC1 导入闭包、事务回滚、插件隔离及五语言回归。
4. 原有 `integration_manager.py` 语义预检 + 安装快照、交易回滚和宿主拒绝机制保持。适配不改 KiroCrew 原始仓库/发行物；只有用户明确选择“宿主集成”且预检通过后才会修改其本机安装文件。

## 使用与验收边界

```text
KiroCrew 设置 -> 代理运行框架（后端选择、会话启动属于宿主）
                |
        可选的 BYO 集成安装：宿主源码预检 → 用户确认 → 备份 → 有界补丁 → 验证 → 需重启
                |
        BYO 多 Provider / ACP / Session / Tiga / Dyna / Gaia（保持独立）
```

**不可直接承诺 Bot 兼容。** RC2 `backends_members.py` 对 Member saved spec、dispatch、worker kit、工具限制有独立能力约束；添加选择项或 EXE 成功启动，不自动证明 BYO 支持这些能力。尤其不得仅为通过测试而放宽 worker 的工具禁用、MCP 权限、人工批准或 host sandbox 限制。

### Windows 实机逐项验证（均未完成）

- 确认实际安装的 RC2 Python 源码可被读取；在目标 Crew Python 环境运行 `python install_crew.py probe --app-home <实际BYO App数据目录>`；检查 `source_contract=pass`，绝不通过 `--apply` 跳过。
- 安装前备份真实宿主；完整退出 Gateway/Worker；在 BYO 设置页经 owner gate 人工确认安装；不满足任一源码/权限锚点立即拒绝。
- 完全重启 Gateway，确认新会话是真正 `kiro-byo` ACP；验证 Bot/member 独立准入、Stop/Cancel、权限审批、实际 Provider 调用与模型选择器刷新。
- 原始文件及变更所有权校验后回滚；旧 BYO App 卸载后若独立后端残留，先查清宿主来源、所有权和快照，不强删其他来源的注册文件。

### 为什么无法承诺“一次补丁永久兼容”

当前兼容层涉及 **17 个宿主源码接缝 + 1 个 BYO 自有创建模块**，而官方仍在变化。AST 语义检查能避免轻微排版变化带来的误报、提高版本复用率，但**无法保证结构性 API、权限和 Bot 能力变化后的可用性**。长期最优选项是与上游协作取得正式的第三方 backend register/launch/capability 扩展支持，使集成点减少到受支持 API。
