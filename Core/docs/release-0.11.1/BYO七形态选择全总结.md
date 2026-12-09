# BYO 七形态选择全总结 · 0.11.1

> 2026-12-09；Build `0.11.1+3291070039760bcd`；Tiga / Dyna 0.5.0。以本仓库实际策略与执行源码为准。数值是内部配置或演示输入，不是实测速度、质量或费用承诺。`release_approved=false`。



## 一、源码依据与选择规则

路径以仓库根目录为准。原文中旧平铺导入路径、Gaia 私有基准、媒体专家的旧协议清单不再作为公开版本依据。

- `Tiga/policy.json`、`Dyna/policy.json`：策略原始权重、思考、Worker、复核门槛；`Core/src/kiro_byo/cardinal/mode_router.py`：实际候选评分与执行计划。
- `Core/src/kiro_byo/cardinal/reasoning_control.py`、`cardinal/cardinal_reasoning.py`、`cardinal/form_decision.py`：思考、力度及封闭选项 AI 决策。
- `Core/src/kiro_byo/session/session_affinity.py`、`learned_tiers.py`、`models/connection_health.py`：连续性、运行证据与连接健康。
- `Core/src/kiro_byo/specialist_router.py`、`specialist_contracts.py`、`cardinal_modules/tool_layer/`：专项协议、独立工具配置及执行边界。
- `Core/tests/test_0103_form_decision.py` 与 Core 其他公开回归测试；Gaia 私有基准不随公开源码发布。

正常会话与 Crew 会话选择当前安装并启用模式的形态 + 具体模型；Tiga 默认 Multi，Dyna 默认 Flash；无策略插件的 Core 仅暴露具体模型。AI Decision 不是第八形态。Local / AI 是形态决策引擎；具体模型直选不执行 AI 形态选模。旧 auto ID 在兼容层迁移，不是新选项。

## 二、七形态底牌

基础权重不等于最终分数；任务偏置、复杂度漂移、能力资格、模型先验、运行证据及连续性还会参与。Fast / Strong 为偏好而非普遍硬性门槛。


| 形态 | 模式 | 质量 | 速度 | 经济 | 思考 Auto | 力度 Auto | Worker | 总 Agent / 并行上限 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sky | Tiga | 0.12 | 0.62 | 0.26 | prefer_off | lowest | none | 2 / 1 |
| Multi | Tiga | 0.5 | 0.25 | 0.25 | adaptive | adaptive | adaptive | 5 / 2 |
| Power | Tiga | 0.76 | 0.14 | 0.1 | prefer_on | highest | adaptive | 5 / 3 |
| Glitter | Tiga | 0.94 | 0.04 | 0.02 | adaptive_per_call | adaptive_per_call | always | 6 / 4 |
| Miracle | Dyna | 0.35 | 0.45 | 0.2 | adaptive_per_call | adaptive_per_call | adaptive | 6 / 4 |
| Flash | Dyna | 0.45 | 0.3 | 0.25 | adaptive | adaptive | adaptive | 4 / 2 |
| Strong | Dyna | 0.8 | 0.12 | 0.08 | prefer_on | highest | adaptive | 5 / 3 |



| 形态 | 实际策略描述 |
| --- | --- |
| Sky | 空中型：面向所有任务兼容的 Agent 模型开放选择，优先低延迟和低成本，以最快的安全路径完成任务。Fast 是偏好而非门槛；普通任务单 Agent，只有高风险才考虑复核。思考 Auto 时偏关闭，力度由形态按模型真实支持档位决定。 |
| Multi | 复合型：默认灵活适应，不锁厂商或等级。根据每次任务的复杂度、模态、工具、上下文与运行证据，从所有合格模型选择主模型；必要时动态委派只读 Worker 或复核，不为多模型而多模型。思考 Auto 和力度都按具体调用自适应。 |
| Power | 强力型：面向所有任务兼容的 Agent 模型开放选择，质量、工具可靠性及复杂问题处理优先；Strong 是偏好而非硬门槛。必要时由不弱于主模型的合格模型复核，质量缺乏可信证据时谨慎比较。思考 Auto 倾向开启，力度由形态决定。 |
| Glitter | 闪耀型：积极扩大合格模型与独立证据的搜索面，Leader 负责最终判断与唯一写入，只读 Worker 优先跨模型探索并汇总不同证据，Reviewer 独立核查；探索不直接替换高风险主模型，也不绕过权限或接口能力。 对纯问候等明确低价值请求，启用本地单模型免协作；实质任务仍按质量优先协作。 |
| Miracle | 奇迹型：借鉴戴拿的多样超能力，侧重特殊任务、非常规解法及跨专长协调。全部合格模型均可参与，优先让具备实际能力的模型承担对应只读研究任务；由唯一主 Agent 统筹并按风险选择复核。 |
| Flash | 闪亮型：借鉴戴拿的攻防均衡基础形态，在全部合格模型间选择兼顾质量、速度与成本的稳定方案；任务执行过程中避免没有明显收益的无谓切换，必要时轻量协作及复核。与 Tiga Multi 的逐任务灵活切换不同，Flash 更重视稳定推进。 |
| Strong | 强壮型：借鉴戴拿的强大力量与防御，重视复杂攻坚、抗失败、错误恢复和交付可靠性。全部合格模型可参与，质量与可靠性优先，不用 Strong 标签作硬门槛；对复杂、代码或高风险任务实施有界复核，Worker 默认只读。 Strong 是执行形态名，不代表模型质量获评 strong。质量证据须区分原始评测、质量候选、SV 独立评测、SSV 人工审批和正式生效；只有 Core 返回与当前模型部署匹配、已人工批准且正式生效、未过期、未撤销、未回滚的质量证据，才可用于 strong 质量偏好。RSI 研究建议、模型名称、Token、延迟或速度、厂商榜单及历史可靠性均不能自行晋级。缺失或失效时保留原有软回退，不重标质量、不绕过 Core 的工具授权。 |



### 场景选择（建议，不是必然路由结果）

| 场景 | 推荐形态 | 原因 |
|---|---|---|
| 闲聊、短翻译、简单改写、轻量文件查询 | Sky | 低延迟与成本优先 |
| 混合任务、日常代码、长文档、尚不清楚难度 | Multi | 按任务动态适配模型及控制 |
| 同一项目连续工作、笔记整理、短摘要 | Flash | 均衡与连续性保护 |
| 多种解法、看图分析、跨领域探索 | Miracle | 专业能力匹配、灵活只读协作 |
| 关键代码重构、难题攻坚、技术查证 | Power | 能力与质量优先 |
| 并发故障、可靠性风险、失败恢复 | Strong | 稳定性与风险控制 |
| 重大审计、证据交叉核查 | Glitter | 实质任务协作及独立复核优先 |

Multi 是完整动态 Auto 的设计方向；Flash 并非同一个 Auto 换名。Power 与 Strong 的区别是难题质量与可靠性侧重；Miracle 与 Glitter 的区别是探索广度与最终复核。不得宣称与任何厂商 Auto 的真实表现等价。

## 三、思考与力度：能力抽屉及用户硬锁

`reasoning_control.py` 将思考与力度作为两轴。可切换模型的显式 on/off 优先于形态建议；固定常开不能关闭，不支持则 off，未知则不猜测。形态只在 Auto 内建议，力度从模型实际有序档位中取值。具体模型会话的合法力度硬锁优先；无该档位时不发送非法值。显式会话控制不会泄露给 Worker/Reviewer 或决策模型。

需求分 = clamp(复杂度 + 代码 0.08 + 图片 0.03 + 工具 0.03 + 逐调用修正, 0, 1)。逐调用：review/verify 角色 +0.14，planning/analysis/synthesis/review/verification/modification 阶段 +0.12；gathering/lookup/read/fetch 阶段 −0.22。adaptive 开启阈值 0.56；adaptive_per_call 为 0.54。力度自适应用 `round(score × (档位数−1))`（Python 半档取偶数）；lowest/highest 直接选首/末档。思考 off 时通常不带力度，独立力度例外。协议不能安全表达用户硬锁时不得伪造。

例：可切换五档 low/medium/high/xhigh/max 模型，用户锁开，代码复杂度 0.60（非逐调用分 0.68）。

| 形态 | 本地基线思考 | 本地基线力度 |
|---|---|---|
| Sky | 开（用户锁） | low |
| Multi / Flash | 开 | xhigh |
| Power / Strong | 开 | max |
| Miracle / Glitter | 开（用户锁） | 逐角色阶段计算 |

注意这只是本地基线；AI 决策在 adaptive / adaptive_per_call 合法报价中还可选择其他合法组合，不把旧阈值当作 AI 的硬输出承诺。若无模型可开启思考，Power/Strong 仍可在合格模型内选择；不支持工具、模态或上下文等实际任务资格仍可能排除模型。

混合模型池举例：复杂度 0.8、代码+工具，非逐调用分 0.91，全部模型 Auto。

| 模型能力 | Sky 本地基线 | Multi / Flash 本地基线 | Power / Strong 本地基线 |
|---|---|---|---|
| 可切换五档 | 关、不带力度 | 开、max | 开、max |
| 可切换三档 low/medium/high | 关、不带力度 | 开、high | 开、high |
| 常开两档 low/high | 开、low | 开、high | 开、high |
| 无思考、独立两档 | 关、low | 关、high | 关、high |
| 无思考、无档位 | 关、不带力度 | 关、不带力度 | 关、不带力度 |
| 有思考、无档位 | 关、不带力度 | 开、不带力度 | 开、不带力度 |

Miracle/Glitter 按实际角色与阶段调整，不能只用一张主模型表表示所有调用。复核还有独立的意图偏好；其本地兼容函数 economy 低档优先，balanced 当前档/medium/high 优先，high 优先 high/xhigh/max，maximum 优先 max/xhigh/high。合法档位与实际用户控制始终约束执行。

## 四、0.11.1 AI 形态决策：封闭选项而不是自由生成参数

只有已启用 AI、可执行且满足准入条件的新形态回合才使用决策模型。恢复、具体模型直选、显式会话控制、隐私不允许、取消、宿主后台或委派等路径跳过；侧边会话、线程等来源分类并不代表它们都能调用形态决策。决策模型使用自己的 ModelSpec 和思考设置，不继承主模型锁。已选形态不跨模式，连续性保护可能将候选限制为唯一主模型。

本地先完成候选资格、排序、合法思考与力度组合；决策模型收到短任务描述、任务信号、候选能力和编号，选择 `c2.1` 或 `{"choice":"c2.1"}`。只有候选存在唯一控制组合时才能简写 `c2`。兼容合法旧三字段对象；重复键、无效编号、额外 prose、非法控制、截断或意外工具均拒绝，不执行非法方案。AI 回退时继续使用原本地路线；取消不等于成功。调用是核心前置请求而不是系统辅助；不自动重试、不发第二个决策模型、不启动投机主模型请求。



| 形态 | 常规输出预算 Token | 总时间目标 秒 | 队列目标 秒 | 最多候选部署 |
| --- | --- | --- | --- | --- |
| Sky | 192–384 | 3–4 | 0.5–1 | 2 |
| Multi | 512–2048 | 5–8 | 1–2 | 4 |
| Power | 768–2048 | 6–9 | 1–2 | 3 |
| Glitter | 1024–4096 | 7–10 | 1–2 | 4 |
| Miracle | 512–2048 | 5–8 | 1–2 | 5 |
| Flash | 384–1024 | 4–6 | 0.75–1.5 | 3 |
| Strong | 768–2048 | 6–9 | 1–2 | 4 |



预算按需求分、风险、广度的最大值插值并取 32 Token 粒度；思考非 off 或有力度时至少提高到 1536，Power/Glitter/Strong 至少 2048，再受模型及有效用户上限约束。队列耗时扣除总预算；迟到结果不能覆盖本地方案，但阻塞传输不保证硬实时。请求体上限 6000 UTF-8 字节、任务文字上限 4000 字符；超大时保守回退。决策响应超过 2048 字符拒绝。原生 MiMo 使用 `max_completion_tokens`，其他协议按实际传输映射；能力明确声明 JSON 模式时仅在已审阅协议条件下自动使用（MiMo，或关闭思考的 OpenAI Chat/Compatible、Qwen Chat），保留显式响应格式。无法保证真实厂商接受所有组合。

Jev、Kiro Auto、Grok Build Auto 及其他厂商作为设计参考，见 [发布审计](../RELEASE_AUDIT_0111.md)，不声称复刻其私有算法。没有新增用户偏好、并行准备开关或第八形态。

## 五、Worker 与复核

自适应 Worker 四道门必须同时满足；复杂不等于必然协作。Sky 不开 Worker；Glitter 默认 always，但极轻量问候可被其 lightweight guard 跳过。



| 形态 | 广度 ≥ | 可并行 ≥ | 工具强度 ≥ | 写入 ≤ | Worker 池 |
| --- | --- | --- | --- | --- | --- |
| Sky | — | — | — | — | fast |
| Multi | 0.5 | 0.38 | 0.55 | 0.28 | fast |
| Power | 0.48 | 0.4 | 0.55 | 0.38 | strong |
| Glitter | — | — | — | — | fast |
| Miracle | 0.32 | 0.3 | 0.48 | 0.28 | any |
| Flash | 0.52 | 0.46 | 0.55 | 0.25 | any |
| Strong | 0.45 | 0.38 | 0.5 | 0.32 | strong |



并行扩展还需可并行 ≥0.62、广度 ≥0.58、写入 ≤0.28；以 min(广度, 可并行) 决定 2/3/4 并行宽度（0.75/0.90 为后两级），再受总 Agent、Reviewer 占席和并行上限约束。例：广度 0.7、并行 0.65、工具 0.6、写入 0.1 的调研，宽度至多 2，不是旧文所说 Power 3 或 Glitter 4 必然启用。Worker 只读协助；主脑为唯一写者；审批与宿主权限仍优先。

复核触发器各配置条件为 **OR**（`_secondary_triggered`），不是“复杂度+代码”必须同时满足；触发也不保证真实 Reviewer 调用，须满足实质工作及预算、模型资格、权限等运行条件。



| 形态 | 配置复核触发器（OR） | 复核质量 / 速度 / 经济 / 可靠 |
| --- | --- | --- |
| Sky | complexity_gte=0.97, reasoning_any=['xhigh', 'max'], verification_value_gte=0.92 | 0.16 / 0.4 / 0.34 / 0.1 |
| Multi | complexity_gte=0.92, reasoning_any=['xhigh', 'max'], verification_value_gte=0.82 | 0.47 / 0.21 / 0.2 / 0.12 |
| Power | complexity_gte=0.5, code=True, reasoning_any=['high', 'xhigh', 'max'], verification_value_gte=0.54 | 0.82 / 0.0 / 0.0 / 0.18 |
| Glitter | always=True | 0.82 / 0.0 / 0.0 / 0.18 |
| Miracle | risk_gte=0.75, verification_value_gte=0.7, complexity_gte=0.9 | 0.52 / 0.22 / 0.16 / 0.1 |
| Flash | complexity_gte=0.85, risk_gte=0.82, verification_value_gte=0.72, reasoning_any=['xhigh', 'max'] | 0.48 / 0.2 / 0.2 / 0.12 |
| Strong | complexity_gte=0.55, risk_gte=0.55, verification_value_gte=0.55, code=True, reasoning_any=['high', 'xhigh', 'max'] | 0.81 / 0.0 / 0.0 / 0.19 |



Reviewer 优先不弱于主脑、合格不同供应商；没有合格独立 Reviewer 时可按策略自审。不同厂商并不证明训练栈独立或结果正确。不得将协作成功或决策成功当作模型真实质量证明。

## 六、专业工具与媒体任务

0.11.1 默认安装 BYOM、Format、Tool Module。Tool Module 的独立配置池 `config/tool_layer/providers.json` 是实际专业工具的边界；`config.tool_only` 路径按配置顺序与资格/健康选模，不由 Sky/Glitter 重新排序。`specialist_router.py` 仍保留旧形态评分路径用于非 tool_only 调用，不能将它描述成默认工具模块行为。显式专家 pin 在资格内优先，目录登记并非可执行协议或权限。



| 任务 | 已实现 wire ID（条件式） |
| --- | --- |
| image_generation | openai_images_generations |
| transcription | openai_audio_transcriptions |
| speech_synthesis | openai_audio_speech, chat_assistant_audio |
| video_generation | openai_videos_async, openai_videos_async_json, cmr_videos_async |
| embedding | openai_embeddings |
| rerank | openai_rerank, cohere_rerank_v2 |
| image_edit | byo_media_v1, media_json_v1, openai_images_edits |
| music_generation | byo_media_v1, media_json_v1 |
| audio_generation | byo_media_v1, media_json_v1 |
| video_edit | byo_media_v1, media_json_v1 |
| world_generation | byo_media_v1, media_json_v1 |



BYO 自有媒体 relay 是明确绑定的协议，不代表某个厂商所有模型原生支持。静态世界/GLB 不等于任意 3D 重建。看图问答属于通用模型的多模态理解，画图/转写/配音等属于工具执行；未配置合格专家时不得让 Chat 假装生成媒体。工具权限、费用审批、独立凭据、输出格式及任务边界仍需检查。真实媒体/检索联调尚有审计未通过项。例：会议录音→转写→报告→插画，主脑统筹、工具按各自配置执行、Worker/Reviewer 只在合法条件下参与。

## 七、会话连续性、模型学习与故障

- Flash 同形态连续性 margin 0.035；Glitter sticky 使用至少 0.035 容差。跨形态可在共享成功主脑及新策略容差内保留；高风险、写入、资格变化或显式具体模型选择不应盲目保留。仅成功结束提交连续性；失败/取消不能成为新偏好。健康冷却及失败回退按实际连接与候选执行，不能把未知故障统称整家厂商停用。
- 冷启动/低风险探索受策略开关、任务风险/写入、能力证据和候选评分约束。AI 决策重排不授予额外探测或执行权限。策略表的数值如下，未配置用 —，不是实测概率。


| 形态 | 冷启动 margin | 样本门槛 | 风险上限 | discovery_interval | continuity_margin |
| --- | --- | --- | --- | --- | --- |
| Sky | 0.02 | 4 | 0.18 | 18 | — |
| Multi | 0.028 | 4 | 0.18 | 12 | — |
| Power | — | — | — | — | — |
| Glitter | — | — | — | — | — |
| Miracle | 0.035 | 4 | 0.18 | 8 | — |
| Flash | 0.035 | 4 | 0.18 | 16 | 0.035 |
| Strong | — | — | — | — | — |



- `learned_tiers.py`：高置信才可改变档位；balanced 在 speed≥0.72、reliability≥0.90 时可变 fast；fast 在 speed≤0.30 或 reliability<0.80 时可回 balanced。运行证据永不自动晋升 strong；旧学习 strong 衰减，人工权威声明受保护；同一模型写盘间隔至少 600 秒。速度和可靠性不是智力证据。
- 上下文资格检查与实际请求预算分开；长窗口不是必然选中理由。不要用固定长度估计当成真实 Token 或供应商计费。持续对话缓存收益取决于真实上游协议和状态。

## 八、记录、账户与验收

记录六大来源包含“对话 / 决策”，`form_decision` 底层独立；不污染主模型执行质量学习。路由摘要六项，详细排队、调用阶段、失败及控制保留原始事件。决策用量归实际供应商；未返回不能伪造为零。账户与记录使用共同保留记录投影，历史无法分配的用量保留不确定性。官方账户余额/账单/限额独立。

详见 [账户界面对齐记录](账户界面对齐记录.txt)、[实际账户界面图鉴](Kiro_BYO_Account_Gallery_Aligned.html)、[架构图](Cardinal_System_目标架构.svg)、[决策契约](../CARDINAL_FORM_DECISION.md)、[0.11.1 发布审计](../RELEASE_AUDIT_0111.md)。未完成 Windows 实机、全厂商 API、最终全量回归与依赖安全审计；不可标记稳定版。
