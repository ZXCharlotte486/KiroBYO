# Core 0.8.8 — Cardinal 上下文协同候选

基于 0.8.7。所有上下文预算投影由 CardinalSystem.fit_context 统一进入既有实现；不新增独立服务或运行账本。目标为充分利用实际模型窗口，而非虚报容量。128K / 1M 仅为离线合成配置场景。

- 取消历史工具结果的固定 4096 字符缩减策略，改为按剩余预算寻找可保留的最长统一摘录上限（局部启发式，优先近期完整组）；当前回合和系统指令保持完整，原始会话不改写。小窗口也可能保留原来放不下的工具组。
- Crew 仍控制自动压缩阈值及时间上限。Cardinal 负责预算安全、执行、状态回传。rc.6 的 COMPACT、INLINE_COMPACTION 保留；不注册 HARNESS_MANAGED_COMPACTION（否则全局阈值可能被宿主忽略）。无自动付费压缩请求或双重触发。
- 压缩提交后记录文本估算前后大小，不包含下次请求的工具/系统指令开销；遵守原诊断策略。压缩完成帧增加 rc.6 读取的 conversationSummary 字段，旧 summary 别名保留，不额外发送生命周期帧。
- 设置 → 上下文：协同控制，五语言；记录 → 执行详情：压缩提交估算。
- 后续仍需验证 Crew 实际处理 BYO 帧、阈值及超时同步、精确的压缩后仪表盘、上下文检索、模型真实容量及计费。未进行 Windows 实机、实际 API 和真实长任务比较；release_approved=false。插件不变。

来源（固定版本）：https://github.com/kirodotdev/KiroCrew/blob/v0.14.0-rc.6/src/kiro_crew/agent_sdk/backends_turns.py 和 https://github.com/kirodotdev/KiroCrew/blob/v0.14.0-rc.6/src/kiro_crew/acp/session_handle_kas.py 。该后者为 KAS 处理路径，字段兼容不代表 BYO 路径已经联调成功。

## 离线验证结果

- 新增 5 项上下文回归测试；全量 Python 回归 1726 passed, 2 skipped, 110 subtests passed。
- UI 相关 Node 测试 9 passed；两个修改的 UI 模块语法检查通过；五语言资源完整性检查通过。
- 合成 128K 场景（8K 输出预留、45 万 ASCII 字符工具结果）：本地估算输入预算 120000，投影后 120000，保留 359697 字符（含截取标记），无消息组省略；0.8.7 固定摘录仅约 4139 字符。合成 1M 场景（32K 输出预留）保留 150 万 ASCII 字符工具结果，未触发裁剪。局部优先近期工具结果，可能挤占更旧历史的预算；尚无实际任务质量、费用或压缩频率实测。
