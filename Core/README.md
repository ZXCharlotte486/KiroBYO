# Kiro BYO Core 0.11.1 · Cardinal System

**0.11.1 Cardinal 审计候选版**：最低宿主基线为 Crew 0.15.0-rc.6；后续版本仍需通过源码和权限预检，不设精确版本白名单。修复知识库独立后端及模型选择契约，保留 Cardinal、六大来源、后台预算、用户数据及安全回滚。Windows 实机、商业 API 及全量回归未完成，`release_approved=false`。

Cardinal System 是 BYO 完整的内部运行体系与设计哲学；Core 提供稳定基础，BYOM、Tool Layer、Format Module、Tiga、Dyna、Gaia × RSI 是其内部可选组件。Tiga 和 Dyna 提供七种策略，Gaia xRSI 管理演进证据。Crew 继续负责后端切换、身份、记忆和工具授权。

既有八个物理层保持兼容；新增五大逻辑分类 Resource / Runtime / Decision / Capability / Management 和十四个模块归属注册表，独立 `runtime/agent_loop.py` 复用现有执行与回执路径。`scripts/verify_layers.py` 检查源码归属和静态导入，构建同样执行该检查。不新增进程。详见 [本轮分类及上游对照](docs/CARDINAL_CLASSIFICATION_110.md)。

本包以用户提供的 Crew RC6 源码为适配依据，不再维护旧宿主版本；已有 BYO 用户配置及安全升级、回滚逻辑继续保留。



新增高级协议配置见 [安装说明](docs/INSTALLATION.md#高级可选声明式媒体协议)。


Phase 4：主模型运行池仅保留通用 Agent 候选；14 类专业能力继续属于独立 Tool Module。工具配置缺失时不再回退至主模型池；升级后需要独立配置或显式导出旧配置（见安装说明）。Cardinal 不以传统 Harness 循环为长期技术上限，也不重复 Crew 的宿主职责。现阶段仍使用既有 ACP 运行机制，未来新执行范式需要独立真实协议与验证证据。

## 统一组件

Cardinal Scheduler 与 Cardinal Runtime 属于同一 Cardinal System。V1、V2、SV、SSV 仅用于 Gaia × RSI 的研究阶段；接口版本与历史记录不改。当前生产与开发主线使用 Python；原生计算实验已从主源码移除。详见 [统一架构与开发边界](docs/CARDINAL_SYSTEM.md)。

## 安装与更新

1. 在 Crew 的 App 安装页导入 `Kiro_BYO_0.11.1-release.zip`。
2. BYO → 设置 → 宿主集成：只读检查本机 全部语义接缝（原生继承契约只读核验，不计入改写所有权）、所有者权限和备份/回滚条件；不满足就拒绝修改宿主。
3. 关闭正在使用的会话与 Worker，经所有者明确确认后执行源码补丁安装/更新，退出并重启 KiroCrew。
4. 从 Crew 官方「代理运行框架」选择 `kiro-byo`，新建会话验证真正的 ACP/Provider/工具审批；界面显示“已选择”不代表运行链路已验证。
5. 可在 BYO → 设置 → 数据与记录 → 插件管理中分别安装 `Tiga.zip`、`Dyna.zip`、`Gaia.zip`；Gaia 安装后**默认禁用**。

运行链路：`KiroCrew (受保护的源码补丁) → Crew Python: sys.executable -I -u -m kiro_byo acp → BYO Core runtime`。**当前方案不依赖 `KIROCREW_KIRO_BIN` 环境变量，也不运行 `kiro-byo-acp.exe`。**

## 能力和安全边界

- Core 自身负责 Provider/模型、会话、受控 Agent Runtime、工具请求前校验、可选七形态路由及只读 RSI 语义查询。
- Tiga（四形态）和 Dyna（三形态）是 Cardinal 内部策略模块，以独立纯策略 ZIP 分发；Gaia × RSI 是 Cardinal 内部可选研究模块，以插件分发，不能自动审批、提升 Strong 质量档位或更改生产配置。
- KiroCrew 保留 Gateway、Bot/Worker、原生审批及 Trust Mode 权限；BYO 不会凭插件安装绕过宿主权限。
- 模型排序只变更当前供应商完整模型列表的 ID 顺序，隐藏模型占据原槽位；客户端乐观更新，后端 CAS 防止旧顺序覆盖新配置。
- 插件 ZIP 最终以服务端文件名/Manifest/摘要/路径及文件类型校验为准。卸载只删除受控插件文件，保留 Core 配置、Session 和 Gaia 研究账本。

## 开发、构建与回归

从仓库根目录执行 `python Core/scripts/build_release.py --output-dir ./dist --skip-wheel`，模式插件分别运行 `python Tiga/build.py` 和 `python Dyna/build.py`。公开源码的测试和构建见[仓库 README](../README.md)。完整私有验证门槛仍需要合法取得的 Gaia 插件与 Crew 源码，由 `scripts/verify_all.py` 执行，不将缺少私有材料当成通过。

`Core/scripts/build_release.py` 构建 Core App ZIP；`Core/scripts/package_clean_source.py` 生成四目录私有完整源码 ZIP；`Core/scripts/package_public_source.py` 生成不含 Gaia 私有实现的公开源码 ZIP。打包时排除缓存、个人配置、用户数据和内嵌插件归档；开发测试工具仅随 Source 提供；RC2 历史接入验收文档也仅保留在完整 Source，不占用 Core App 包体。`Core/tools/` 中的独立 EXE/旧式桥接脚本属于**历史兼容与测试资料**，不是当前用户安装路径。

当前构建指纹见 `BUILD_INFO.json`，实际验收见独立证据包。历史指纹设计：`docs/RC5_RUNTIME_FINGERPRINT_AND_ACCEPTANCE.md`。历史集成说明：`docs/RC3_SOURCE_PATCH_PLAN.md`、`docs/RC3_ACP_BOT_ACCEPTANCE.md`、`docs/INSTALLATION.md`、`docs/RC3_DRAG_ZIP_ACCEPTANCE.md`。

首个七形态离线 RSI A/B 实验仅作为完整 Source 的开发工具提供：`Gaia/tests/offline_rsi_policy_trial.py`；说明见 `docs/RC3_GAIA_SEVEN_FORM_OFFLINE_TRIAL.md`。它不会装入 Gaia 插件或改变生产模式。

**验收与文档**：统一门槛原始日志 + 交付回执 + bug 红绿复现是完成条件；见 [工程不可变规则](docs/ARCHITECTURE.md) 和 [交付要求](docs/INSTALLATION.md)。Conductor mode 不是第五种审批模式。

### 0.8.5 语言适配
- 界面、最终回答、可见推理三项语言偏好保持独立，后台提取使用原文语言。
- Crew RC.5 共享知识提取路径增加保守语言异常检测、一次限时重试及字段级修复，不覆盖原实体和关系。
- 不自动迁移既有知识条目或模型持久化 ID。实际 Windows、API 和计费仍待验证。
