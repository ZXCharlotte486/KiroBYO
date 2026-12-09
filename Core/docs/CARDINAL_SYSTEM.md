# Cardinal System · 统一架构与开发边界

Core 0.8.8，安装验收候选，`release_approved=false`。Cardinal System 是一个持续演进的整体，不划分 V1～V7 代际。V1 / V2 / SV / SSV 专属于 Gaia × RSI 的研究演进阶段。内部 schema_version、ABI 版本、历史字段、历史回执和正式软件版本不属于阶段命名，不做破坏性迁移。之前的开发记录原文随独立验收证据归档。

## 0.10.1 · 模块化第七阶段（历史候选）

Cardinal 的 Tool Layer 包含所有工具，不等于可选专业工具 ZIP。稳定的执行接口仍为 `native_tool_contract.py`，基础工具运行与 Schema、文件流式读取、网页读取与搜索、进程管理、代码解析、Crew 文档解析迁入 `src/kiro_byo/tooling/`（默认内置），原导入名保持模块对象兼容。可选 `cardinal_modules/tool_layer/` 继续包含 9 个专业入口 / 14 类能力，Gaia 仍提供条件注册的研究查询。26 个原生定义保持；实际广告和调用数量受配置、宿主审批、插件与依赖限制。MCP 仍复用 Crew；不增加任何工具、网关或依赖。BYOM 完整保留。

基础文本工具支持显式 UTF-8、UTF-8 BOM、UTF-16 LE/BE、CP932、GB18030、CP949、CP1252 及 Windows ANSI。普通 read、流式 read、write 和 edit 使用共同编码契约。自动文本识别仍只认可 Unicode BOM 或严格 UTF-8；未标 BOM 的旧文件须明确编码。edit 保留原 BOM 和 CRLF，不可无损往返或不能编码时拒绝写入。批量 read_files 与 grep 仍用原保守自动策略。终端 stdout/stderr 使用 UTF-8/BOM 或 Windows 活动输出/OEM/ANSI codepage 的尽力解码，非文件写入依据。Windows PowerShell 命令优先使用 UTF-16LE EncodedCommand，过长命令保留原路径，不改变原始审批参数或进程隔离。没有运行真实 Windows PowerShell；见 WINDOWS.md。

图片仍通过原生多模态附件或获准的 analyze_image 使用，read 明确拒绝当文本读取常见图片后缀。未扩展 BMP/TIFF/GIF 等视觉输入协议。基础模块没有独立安装包或热插拔承诺；原 Tool_Module.zip 仍指专业工具可选扩展。

## 0.10.1 · 模块化第六阶段（历史候选）

BYO 独立发展，不以官方收编为目标。BYOM 与 Tool Module 默认完整安装；模块化为了独立维护、升级和演进，不是为了剥离自定义模型能力。Tiga、Dyna、Gaia 的内部实现、Crew ACP 集成、宿主授权均不变。

十个既有 Chat wire 实现和 19 个传输注册统一迁入 `providers/wire/`，旧 `providers` 导入名保留兼容。它是共享协议库，不是模型网关、共享模型池或新增调度层。主模型入口仍要求 BYOM 存在；文本、视觉和结构化工具通过 Tool Module 的专用 scope 使用共享编码器，强制无工具调用，仍使用独立配置、原凭据安全与 Crew 审批。模块缺席是隔离测试，不是默认安装方案。共享协议库随 Core 发布，模块 ZIP 须与本构建配套。尚未验证 Windows Crew 权限投影、真实付费 API 或所有协议的独立执行。

## 0.10.1 · 模块化第五阶段（历史候选）

遵循 [核心研发原则](RESEARCH_PRINCIPLES.md)。本轮修复独立工具配置仍共享 OS 凭据引用所产生的生命周期耦合：BYOM 删除连接或清空配置时保留仍被工具层引用的凭据；BYOM 不得覆盖该引用（更新、创建或旧明文迁移），共享引用应先通过管理员配置分离。配置元数据无法确认时拒绝可能破坏凭据的操作。即使 Tool Module 被卸载，持久化的工具配置仍受到保护。只检查引用，不读取工具层密钥，不引入第二套凭据库或服务。工具配置继续只允许离线维护；不提供并发编辑保证。此修复不是独创智能机制，Chat 型工具的协议依赖仍未解除。

## 0.10.1 · 模块化第四阶段（历史候选）

- **Cardinal 是完整运行体系，不是某种固定 Agent loop。** ACP 是当前宿主接入契约，不是系统内部技术范式的上限。稳定基础应维持身份、授权、取消、状态、执行结果和预算的公共语义；不同的未来原生交互、事件驱动执行或新型智能运行机制可以按实际协议和实证演进。不预设文本推理、模型数量、思考形式或工作流是永恒假设。不在缺少实际新后端时虚构第二套 Runtime。
- BYOM 的运行和只读主目录直接排除按现有能力声明识别的非 Agent 模型（未知未来通用模型仍按旧有保守准入）；通用模型的原生多模态不因附带专业任务被移除。保留旧持久化库存供用户迁移，UI 的旧库存管理与发现仍待收敛。旧专业连接凭据缺失不再阻塞主模型加载。
- Tool Module 使用独立 `config/tool_layer/providers.json`，不存在时无专业工具池，不再回退。可显式 `export-legacy-tools` 导出旧非 Agent 模型配置，不覆盖已有配置、不修改旧文件、不读凭据。导出复用旧凭据引用，独立凭据需用户设置。
- 工具选择在工具池内执行：明确 pin 优先；否则配置顺序、资格及既有冷却边界优先。ACP 工具派发不再传入 Tiga/Dyna 形态选模策略。工具的存在/可见性仍取决于真实配置、实现协议及 Crew 投影；不通过关键词授权或自动执行。旧意图提示和七形态通用模型策略仍保留，本轮未全面移除旧关键词逻辑。
- 直接 HTTP 专项可脱离 BYOM，Chat 类三项仍需当前共享的 BYOM transport，真实 Crew 权限投影、Windows 和 Provider 计费未验收。维护模块仍须完全重启，尚未统一五个模块的管理界面。

## 0.10.1 · 模块化第三阶段（历史候选）

Cardinal System 指 BYO 完整的内部运行系统与设计哲学，不只是 `cardinal.CardinalSystem` 这个协调类。稳定基础（Cardinal Core）包括现有 Runtime、ACP 执行端、模型／工具契约、预算、状态和故障边界。宿主 Crew 的 Gateway、身份、权限、工作空间、记忆及跨会话编排不归 Cardinal 所有。

- `src/kiro_byo/cardinal_modules/catalog.py`：固定可信模块库存；不扫描第三方任意代码，不增加服务。模块变更须停止 Crew 和 ACP 进程后重启。
- `cardinal_modules/byom/`：10 个现有原生协议实现、19 个传输注册、通用模型接入与主模型目录入口。连接记录验证由两模块共享 `connection_configuration.py`；公共模型类型、通用传输、目录／管理辅助代码暂留 Core，以保持现有配置与 UI 兼容。
- `cardinal_modules/tool_layer/`：全部 14 类现有专业能力的 9 个入口定义和执行转发，以及具体执行实现。通用工具安全门禁、预算、共享数据契约及部分候选判定留 Core。原专业模型排序和七形态行为未重写。
- Tiga、Dyna、Gaia × RSI：仍是 Cardinal 内部独立插件，源码和插件 ZIP 不变。

旧模块导入名保留轻量兼容桥；实现只存于对应模块，避免双份执行代码。物理移除模块目录后，在新进程中验证注册、工具发现、模型目录和旧请求拒绝；恢复目录后恢复注册，不改写用户配置。第二阶段新增 `BYOM.zip` 与 `Tool_Module.zip`，可信 Core 清单校验具体文件 SHA-256 与 API 版本。离线 `manage_cardinal_modules.py` 支持检查、物理拆装；不提供运行中热插拔或网页上传任意 Python。默认安装 ZIP 同时包含两模块，原安装流程不变。模块改变后须通过现有宿主集成更新复制运行端、完全重启；空旧目录不能触发 namespace 包误注册。没有独立 GUI 安装器。BYOM 移除后没有任何获准的替代推理后端，不能推定可调用 KAS 商业模型；Tool Module 支持独立 `config/tool_layer/providers.json`，只供九个工具入口使用；缺省时兼容旧共享配置，存在但为空或无效时不回退。共用连接验证、凭据存储与安全门禁；直接 HTTP 专项协议不依赖 BYOM，文本、视觉及结构化提取仍需 BYOM 的 Chat 适配器。独立工具配置不能进入主模型池。没有获得官方收编许可。本轮没有放宽 Crew 工具投影、审批或宿主补丁规则。生产路径的 Windows/API 验收未完成。

以下原有运行机制的文档继续保留，供行为兼容和历史研究追踪。

## 组件及实际职责

| 组件 | 当前实现 | 权威边界 |
|---|---|---|
| Cardinal System | `cardinal.CardinalSystem`（旧 `Cardinal` 别名兼容） | 现有统一入口，不新增服务 |
| Cardinal Scheduler | `mode_router`、`adaptive_routing`、`cardinal_scheduler` | 复用选模、运行证据、预算保护、连接反馈、首轮机会分配；不授予执行权 |
| Cardinal Runtime | `cardinal_budget`、`turn_runner`、Agent Runtime、Provider adapters、ConnectionHealth | 现有 session lock、TurnState.provider_rounds、RecoveryPolicy、Durable Run；唯一权威资源计数 |
| Tiga / Dyna | 独立插件，七形态 | 策略归插件，模型 hard lock 与 Crew 否决优先 |
| Gaia × RSI | 独立可卸载插件；V1、V2、SV、SSV | 只读观测、研究、独立验证与外部签名治理；未批准草案不参与生产路由 |
| BYO UI | 现有 JS 静态入口，三个 TS 源模块 | 语言、Thinking 写入、重入缓存；无运行时编译器 |

Crew 负责身份、工具审批、跨会话图及原生 Worker/Conductor。不存在新的全局调度器、后台 daemon、Team Board、外部 API 或用户设置。现有 24 条不可变规则继续有效。

## 动态调度与执行顺序

`CardinalSystem.plan` → 现有路由/计划准入 → 本地可选 Worker 批次 → 冷却、预算及 peer 检查 → 权威准入 → Provider → 现有生命周期/回执。每个新判断只能在对应安全接缝起效；工具、模型、部署资格、取消、Steering、隐私、宿主所有权优先。以下能力是同一系统内的机制而非独立代际：

- **预算保护**：可选只读 Worker 的每次 attempt 在既有 `session.state_lock` 内读取并唯一提交 `TurnState.provider_rounds`。保护位为 `1 + int(required_review)`；当余量不大于保护位拒绝可选投入。必要/混合批次维持原路径。Lead 自身仍可能耗尽预算，复核机会不是复核成功保证。
- **连接感知**：fresh optional read-only model Worker 的首轮及既有安全重试在发送前复核 ConnectionHealth。仅允许共享运行证据时读取，继承 App home，非阻塞锁；未知/忙锁沿用既有路径。已产生工具续接、恢复、必需节点、显式绑定、知识库/专项路径不改变。不增重试、不自动切换模型、不缩短冷却。
- **主动候选分配**：仅在尚未绑定模型、fresh planned 的本地可选只读 model Worker 批次中，利用允许共享的 ConnectionHealth 路由快照优先选择未观察到冷却的候选。单次非等待磁盘锁观察、无新状态；继续遵守已有候选资格、tier、声明能力偏好和评分/探索策略。如果优先池全部冷却或证据未知，保留原选择，由实际发送前的连接和预算门槛复核。不重绑已执行模型、不接管 Crew；可能恢复一个原本被冷却跳过的已计划请求，实际请求数可能因此增加但计划容量和共享预算不变。
- **协作机会与进度分配**：`OptionalWorkerBatchAdmission` 使用同一有界成员表追踪 2–64 个本地已分配的可选 Worker 的首次机会、执行中及工具响应后待续接状态，不是队列/账本。设保护位 P、余量 R、待首次准入 peer 数 N、已准备续接 peer 数 C；安全重试若 `P < R <= P + N` 则按既有契约拒绝，否则若 `P + N < R <= P + N + C` 则为已取得执行进展的 peer 保留一次续接机会。只有完整且未中断的工具响应批次、至少一个 native 调度返回、尚有后续回合、当前任务仍合法且未取消/Steering 才可标记；native 返回可能是权限拒绝或错误，不代表工具成功或发现有效证据。标记在实际续接准入或任务结束时消耗，取消、恢复、宿主否决等使其失效。必要/非只读/恢复任务保持原路径，不节流已发生工具调用的续接，不保证续接成功，也不改变初次请求的准入顺序。新进度拒绝只写内容无关的 `cardinal.scheduler.progress`，与历史 schema 3 分离，Gaia 只读计数不参与执行质量、签名或晋级。
- **动态推理投入**：fresh 本地可选只读 model Worker 在一次完整、未中断、全部由 native 调度返回的工具响应批次后，才考虑将下一轮推理意图从 gathering 改为 analysis；仅适用于插件已声明 `adaptive_per_call` 的 Auto Effort、有效 Generic Chat Completions Transport、当前分支没有已见或原始 opaque Provider Context、无 pending host options、显式 Effort 锁、续接/恢复或 Steering 的情形。必须保持当前 Thinking 和具体模型绑定不变，只有现有能力/策略解析确实产生不同非空 Effort 才采用新阶段。原预算、准入及工具权限不变，不增 Provider 调用；更高 Effort 可能增加真实延迟和费用，不保证质量收益。协议协商仍保留调整时，在既有 `agent.subagent.provider_started` 记录 `reasoning_adjusted`，回合返回后在 `agent.subagent.provider_completed` 记录对应标记、analysis 阶段及尝试编号。Gaia 保留有界本地返回次数 `scheduler_reasoning`，并以同一窗口中 Session/Turn/Run/Task/Step/Attempt 的唯一有序开始与返回关联生成 `scheduler_reasoning_lifecycle` 聚合计数；缺失、重复、逆序及旧记录不推定为成功、失败或账单。只投影计数、不暴露关联标识，不混入旧质量/结果摘要、不授予 SV/SSV 资格。工具返回不证明工具成功；不是通用动态推理预算或原生续接参数切换。
- **安全交接**：仅在既有 RecoveryPolicy 允许的 pristine fallback 边界，在模型交接前对冻结的合格候选执行当前连接观察；非等待批量读取，观察未知保留原序，所有候选确认冷却则保留原失败，不新增同模型重试。取消/Steering 优先；不扩展模型锁、权限、输出或工具副作用后的跨模型切换。
- **等待控制**：在符合上述多 Worker 批次资格时，原安全重试等待使用非阻塞的当前预算观察。已耗尽则提前结束等待，仍走正式冷却、取消和准入检查。peer 可能变化，不能仅因 peer 优先结束等待。可用预算时原延时不变。
- **准备节流**：fresh pending Worker 确认预算无法准入时，复用拒绝回执，避免无效子会话、工具目录和上下文准备；忙锁/未知状态、恢复、取消及所有权变化交回原路径。实际发送前的正式准入始终保留。
- **运行性能**：静态登记的 Provider codec 按需加载；一次初始选模复用 route-local 冷却快照，不创建新的持久健康库。后续路由重新观察，Worker 执行前继续独立检查。无额外模型调用。

## 内部技术契约（非架构阶段）

| 语义 | 既有兼容类型 | schema_version |
|---|---|---|
| 预算保护 | `ScheduleRequestV1` / `ScheduleDecisionV1` / `AdmissionResultV1` | 1 |
| 连接感知 | `WorkerConnectionRequestV2` / `WorkerConnectionDecisionV2` | 2 |
| 协作机会 | `WorkerRetryRequestV3` / `WorkerRetryDecisionV3` | 3 |

保留冻结 JSON 夹具、规范 ASCII sorted JSON、SHA-256 摘要、既有事件/原因枚举和 Gaia 读取字段 `scheduler_admission_v1`、`scheduler_connection_v2` 等。禁止将本地摘要当签名、计费、执行成功或独立质量证据。原字段不重命名、不回写历史账本。完整候选/策略/回执关联及超出现有安全 fallback 边界的跨模型切换尚未完成。

## 语言路线

Python 保留智能策略、Provider、ACP/Crew 适配、真实执行与唯一资源状态。Windows 原生计算实验曾通过独立差分验收，但标量 FFI 和完整回执批量路径慢于 Python；原始码批量不具备等价输出性能口径。用户授权移除该实验实现、独立原生验证工具及构建配置，不在主源码或安装包维护第二套内核。原始实验交付与历史报告独立保存。仅在未来有真实工作负载、等价输出的端到端收益及宿主验收证据时再评估语言选择；不预设必须采用某种语言，不为凑批量而等待或预分配预算。Python 数据契约、冻结向量及历史证据继续保留。

TypeScript 源码 `tools/typescript/{locale_gate,thinking_queue,perf_state}.mts` 编译为现有 `.mjs`。保留严格检查与可重复生成，不增加用户工具链。保留 20 秒状态缓存、单飞/写入失效、一小时组件重入内存快照、预览与完整状态并行加载、语言字典缓存、记录修订刷新、可见性轮询限制；不使用持久浏览器缓存，不在 Crew 启动时预热 Provider。WebView 完全重建会丢失模块内存，Windows 整页重入时间仍需实测。

## 继续验收

普通离线门禁、原始日志、源码 diff 与历史验收证据分开保存。过去的 Linux 局部微基准不代表 Windows 启动或真实质量/费用。Crew 完整宿主源及实机、真实 Provider、计费和独立质量证据仍未验证。主体改革已收敛，用户已授权升级 Core 0.8.6 并提供安装验收候选包。最新公开目标 Crew 0.14.0-rc.5；完整上游源码获取受阻，保持原有语义预检，未宣称完成最新宿主验证。旧构建元数据原文归档于独立验收证据。版本授权不等于发布批准；未完成 Windows 实机、真实 Provider、计费及宿主权限验收时继续 `release_approved=false`，必须列出未验证项。不得用离线回归或增加轮数替代外部证据。

## 工具执行质量维护

MCP 继续使用 Crew 投影和按需发现；公开名称发生规范化碰撞时拒绝歧义工具，不静默覆盖。同一会话内公开名称固定原始 server/tool 对，刷新后不允许改绑；有界身份表最多 16384 条，达到容量后不再发布未跟踪的新名称。它不是权限账本，不跨会话保存或授予批准。普通无冲突名称、Agent 可见性、实时 Crew 审批及原生工具契约不变。需在 Crew 中调整冲突的 MCP 配置后开启新会话；跨会话宿主授权与实际运行仍需联调。

同步 Shell 与已有后台进程工具复用有界字节尾缓冲和输出读取逻辑；保留两路输出、退出码、取消/Steering、超时及显式截断信息。每路缓冲上限沿用 shell_max_output_bytes，格式化时继续使用合并输出上限；清理阶段不无限等待管道。Windows Job Object 和 POSIX 进程组仍只用于生命周期管理，不是完整的 OS 安全沙箱。无新工具、依赖、后台服务或 Crew 安全规则。

## Crew 原生交互与 Bot 适配

RC5 宿主适配器复用 Crew 的 `is_member_session_key` 和 `is_crewmate_worker_session`，在可识别的 Bot DM/登记 Worker 会话中投影编排角色，并验证 ACP 回执。该角色只用于禁止 BYO 影子协作，不授予工具权限，不替代 Crew 模型绑定、生命周期、跨会话图或日程；未提供原生识别接口的旧宿主仍依赖原有角色识别，不能宣称覆盖所有自定义 Bot。角色不写入持久化会话策略。模型及工具硬限制不变。

交互作品仅将近期 assistant 的完整 `mcwidget` 标签对视为编辑提示，不将其当作宿主已登记或渲染的证明。解释性请求不预载作品编辑工具；生成作品由 Crew 原生完成登记，避免额外保存副本，交互只按宿主协议预填输入而不自动发送。MCP Apps 资源标记沿用现有 ACP 工具结果传递，宿主负责绑定校验及渲染。无新渲染器、工具、页面、Bot 服务或运行依赖。真实 Crew Bot 创建、调度、Widget/Artifact 渲染及交互仍待 Windows 联调。

## 七形态与混合模型执行

Agent Chat 准入与单次专项 Chat 准入分离，不修改 ACP 模型目录或任何 Agent 资格。原有 Agent 视觉/结构化候选继续受生命周期、有效 Transport 和编码器检查约束；非 Agent 只有明确声明相应任务及输入/输出模态、兼容 Chat API 且存在实际编码器时才可参与：视觉要求 text+image→text、multimodal_understanding 或 ocr_document_understanding；结构化要求 text→text、information_extraction 或 text_generation，并继续要求 structured_outputs=true 与已实现原生 Schema wire。普通非 Agent 文本咨询使用按需发现的 `consult_text`；不需要原生 JSON Schema，但必须是 ACP Agent 不合格且明确声明 text→text、text_generation / translation_summarization / code_generation 之一的 Chat 模型。通用 text_generation 可作为指定专项的备选，专项声明仍参与原形态任务匹配。显式 pin 不能绕过资格检查。显式不兼容 API 模式、生命周期、模型 Transport 或无法编码的硬 Off 拒绝；不提升普通 ACP Lead/Worker/Reviewer 资格。

视觉、结构化与文本咨询单次调用使用现有 Crew 门禁、专项去重及预算。模型硬 Thinking 偏好经现有解析器传入编码器；Auto 沿用已有默认行为，不能把 Lead 的固定 Effort 移给专项模型。三条执行路径均去除请求级工具 wire extras，返回工具调用拒绝，不会递归执行。专项图像及正文上传仍须获得 Crew 审批，不自动探测、不增加默认调用、不自动重试未知付费结果。

选模继续使用原七形态策略文件、Q/S/E 先验与资格池；视觉/结构化的自动专项选择在已有静态评分基础上复用插件的有界 task_match_bonus（手动声明按现有 0.75 系数），仅对当前实际工具任务匹配的候选生效；显式 pin 仍优先。Worker 的批次评分复用主路由已存在的任务匹配、补充能力偏好，显式 collaboration_routing 也使用自身 task_biases。父任务信号是共享近似，并非逐 Worker 子任务的互补性证明；原低风险探索、容量、冷却、绑定与 Crew 编排否决不变。没有强制轮换、额外队列或全局模型排名。Tiga/Dyna/Gaia 插件策略与历史冻结基准逐字节不变；新增行为属于 Core 实现变动，不得将旧离线质量结果冒充新实现的验证证据。真实模型专长、成本及多模型混合收益仍待实测。

文本咨询仅发送工具参数中的明确正文（1–12000 字符），不自动附带父会话、文件、凭证、工具或子 Agent 权限；非空返回正文最多 16000 字符，输出超限拒绝，不自动重试；实际网络流量与费用不由该长度检查保证。`consult_text` 默认延迟暴露，现有 native search 可按工具名或 text_generation 查找，普通请求不自动触发。Saved Agent 的 read 标签、零工具、侧只读及本地只读策略均不自动获得这项付费委托资格。Crew 当前调用裁决仍不可跳过。沿用专项请求意图去重/上限与隐私隔离；观察仅记录通用 text_generation 返回固定枚举，不等于模型质量、实际费用或经认证的专长。所有现有媒体专项路由也复用自身 task 声明参与评分。没有强制轮换、第二套预算、自动增加咨询或改变已绑定模型。

## 0.8.6 协作资源互补

仅对既有 fresh、尚未绑定、可选只读本地 model Worker 的 placement 接缝启用能力互补偏好；Crew 已拥有编排、取消、宿主选项待确认时不启用。至少两个任务声明提示时，在原资格/能力优先/冷却池内，若尚有未被 Lead 和已选 Worker 声明覆盖的任务提示，则把既有有界 task_match_bonus 留给覆盖新提示的候选；不增加额外权重。没有可用互补候选时保留原序；明显更优的重叠候选仍可胜出；原探索优先，已绑定及恢复不启用。任务声明未验证，不表示该任务已完成，不强制轮换或新增调用。仅在当前路由内保留覆盖集合，不写新账本、不修改插件策略和历史基准。修复 relay 从实际工具批次生成的 task_intents 和 task_profile 在重建信号时被丢弃的问题。仍不是独立逐 Worker 子任务分解；真实收益、质量、延迟和费用待验收。


## Cardinal 上下文协同（0.8.8）

`CardinalSystem.fit_context` 统一普通请求与压缩阶段的预算投影，复用现有 `context_budget` 与 `session_compaction`，不增加状态账本或服务。已知窗口使用模型配置的真实容量声明（尚非实测证明），预留输出与当前回合；旧工具结果的摘要式截取按剩余预算动态计算，原始事件不变。Crew 继续拥有阈值、超时、压缩触发与权限；Cardinal 主模型占用及压缩生命周期通过 ACP 返回。压缩成功后的本地会话文本估算只写许可范围内的诊断，不伪装成实际 Provider 用量。详见 CONTEXT_CANDIDATE_088.md。

## Phase 8：Format Module（默认完整安装）
格式适配与工具层并列。原生 read/write/edit 等仍属于工具层。既有受限 Crew 文档解析适配移至 `cardinal_modules/format_module/`，保留旧导入；通用文本编码保留在稳定共享基础。现有 `read` 增加显式 `format`（有限签名和扩展名提示，不表示可解码）及 `media`（原始 PNG/JPEG/WebP 字节，非 OCR）模式，不增加工具入口。复用既有 ACP 宿主审批和 MCP transient media 的单轮、同部署、同角色及预算约束；不写入媒体内容日志，不绕过宿主上传限制。已实现的线协议只有原有 Responses、Anthropic Messages 及具备既有资格的 Gemini 3 Interactions；真实模型可用性须实机核验。ASS/SRT/VTT 等文本字幕使用原始文本读取，保留时间轴和样式文本，不执行字幕脚本。没有新增解码器、Office 引擎或依赖。其他格式暂仅有识别提示，绝不宣称完整读写；音频/视频/PDF 原生输入链路待另行适配。

## Phase 9：广覆盖目录与真实能力区分
Format Module 以 `FORMAT_COVERAGE.md` 为覆盖清单，不以扩展名数量作为解码能力。现有 `read(mode=format)` 返回有限头部信息及条件性现有读路径；无路径时明确不支持，绝不隐式调用 OCR、转换软件、代码执行、模型或新的服务。复合后缀和歧义后缀保留；二进制对象不反序列化，不展开归档。ASCII、Shift-JIS 显式编码补充到原共享文本接口。Crew 现有解析、权限、媒体投影和全部原有独立插件不变。未来通过真实输入/输出能力逐项补齐，新增适配优先复用宿主或本地现有安全能力，无必要不引入第三方依赖。

## Phase 11：独立模块、公共契约联动

Tool Layer 负责操作与执行、宿主授权对接及工具结果；Format Module 负责受限数据访问、格式识别、编码与保真；BYOM / 共享协议实现负责实际模型接口。共享 `data_encoding.py` 是无状态公共原语，不是新模块管理器。Format 不依赖工具执行或模型传输；工具调用 Format 的接口后进行结果投影。既有基础工具默认内置，BYOM、专业工具、Format 默认完整安装，独立模块化用于维护与演进，而非官方收编。详见 `CARDINAL_MODULAR_PHASE11.md`。
