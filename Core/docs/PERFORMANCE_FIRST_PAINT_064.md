# Kiro BYO 0.6.4 — 首屏与记录页响应修复候选

## 问题与修复

- 原首屏启动代码先 `await /status/preview`，预览返回后才发 `/status`，使完整状态加载串行。现在同一轮启动并行发起两者，已确认的完整状态不会被迟到的预览覆盖。
- 原记录页首次进入必须等待 Turn、Trace、Run 三类完整读取完成。现在新增只读 `/records/quick`，仅返回前台展示需要的**已保留 Turn 摘要和最多 50 条 Turn**，不读取 Run 文件与 Trace 事件，也不做凭证访问。完整 `/records/dashboard` 随后补充真实跨账本结果。`quick` 标记 `partial=true`，不应被用来推断完整历史已读完。
- 返回记录页时，优先沿用已加载的完整快照并检查 `/records/revision`，无变化不再做重复完整扫描。记录页只在可见时维持轻量变化检测。
- 旧记录页在每次 React 渲染时构建全部六个标签的组件树；现改为只构建当前标签，减少切换时的主线程工作。
- 历史清空依旧阻止迟到的初步读取与完整读取回写旧统计，记录真实账本仍为权威数据。没有修改 Provider API、七形态策略、Crew 权限或 Token 计费口径。

## 离线对照与限制

模拟 500 条 Turn、2,000 条 Trace、500 个 Run：在当前容器中，`quick_turn_snapshot` 8 次测量中位数约 4.8ms、完整 `records_dashboard_snapshot` 约 20.4ms，**不是 Windows WebView 的真实耗时或整页加速比例**。轻量与完整读取串行，首次最终完整报告不一定更快，但已保留请求可提前显示。

Windows 真实冷启动还有 Python import、凭证库、Crew 宿主验证、WebView JavaScript 与网络链路等未实测耗时。任何未完成的安全检查都不显示“已验证”。

## 需要的 Windows 验收

1. 完全关闭 Crew 再启动，进入 BYO。检查导航/语言即时响应，`/status/preview` 和 `/status` 正确完成，且最终健康状态真实。
2. 第一次点击记录：先出现最近请求与 Token 摘要，再补全运行/恢复数据；未读完期间显示加载状态，不能先报告“0 条完整记录”。
3. 切到其他页面再返回记录：若无新事件，不应触发全量文件重新扫描。
4. 在记录页清除记录、同时产生新请求、快速离开再进入，确认不存在已清空的旧统计回写。
5. 四档 Crew 权限、Conductor、七形态、模型调用次数保持不变。

`release_approved=false`；尚未在 Windows 0.13.1-rc.1 实机验证。
