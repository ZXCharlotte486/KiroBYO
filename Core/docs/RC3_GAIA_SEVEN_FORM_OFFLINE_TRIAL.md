# Kiro BYO 0.5.5 RC3 — Gaia 七形态第一批固定 A/B 路由实验

**性质：隔离、显式调用、离线、模拟输入的实验工具，不是正式 Gaia 插件能力，也不是真实模型质量测试。**

目标：在完全不改变现有 Core 执行循环、Crew 宿主、Tiga/Dyna 策略、七形态即时切换、能力抽屉和 Gaia 生产账本的情况下，验证「候选策略 → 固定基线对照 → 守门检查 → 人工后续评估」的最小可复现环节。

## 真实复用的现有代码

- `Core/src/kiro_byo/policy_packs.py` 的 schema-v4 `parse_policy_pack`：解析 Tiga/Dyna 原始 JSON，且用原始 SHA-256 锁定基线。
- `Core/src/kiro_byo/cardinal/mode_router.py` 的真实 `route_model`：进行候选资格、用户 hard-off、策略权重、模型排序及受限 cold-start 判定。
- 不引入新 Agent Runtime、Adapter、Scheduler、Gateway、测试数据库或第三套模式策略；仅在离线 CLI 的进程内为原有读取函数提供零遥测、零外部连接的**模拟数据**。
- Core 与 Tiga/Dyna/Gaia 插件的既有运行逻辑不变；新增文件仅在完整 **Source ZIP** 的 `Gaia/tests/` 中，**不会**自动在 Crew/Gaia 安装后启动或提供新 UI 控件。

## 运行方式

在完整 Source ZIP 解压的四目录父级执行（需要 Python 3 与 Core 现有依赖；不需要真实 API Key）：

```powershell
python Gaia/tests/offline_rsi_policy_trial.py --output seven_form_trial_result.json
python -m pytest -q Gaia/tests/test_offline_rsi_policy_trial.py
```

输出含固定基准及候选文件 SHA-256、涉及的 Core 算法文件 SHA-256、15 个合成情景 × A/B 结果、形态覆盖、被改变的主模型选择、hard-gate 失败和是否需要人工评测。每次运行都应产生**逐字节一致**的 JSON（基线与源码未变时）；脚本不会自动创建输出文件，只有显式 `--output` 才写入。

- 固定任务：`Gaia/tests/fixtures/seven_form_benchmark_v1.json`，覆盖 Sky、Multi、Power、Glitter、Miracle、Flash、Strong 七形态，另外有 thinking=off 的 hard lock 用例。该文件 SHA 固定在实验程序中，不能由候选替换评测集。
- 原始策略：`Tiga/policy.json`、`Dyna/policy.json`，SHA 与原插件 manifest 一致；若基线被改动，实验直接失败。
- 候选：`Gaia/tests/fixtures/seven_form_candidate_v1.json`，演示对 **Dyna Flash** 的微小偏好参数调整 `quality: .45→.39, speed: .30→.33, economy: .25→.28`。CLI 可通过 `--candidate <path>` 指定人工提出的其他数据候选；仅允许 1～2 个已存在 Type 的 quality/speed/economy 权重调整，单字段不超过 0.08，三个权重必须合计 1。其他配置、工具审批、单写者、安全约束和执行代码不能变。
- 合成模型：四个 `fixture-*` 假模型的路由质量/速度/经济性分数；没有真实 API、订阅、部署或模型认证。工具、模态等能力来自**合成声明**，不是通过供应商实测证明的 Feature Contract。

## 首次运行证据及限制

首批模拟结果：**15 个场景、7 形态、1 个模型路由选择变化、0 个 hard-gate 回退**。变化发生在 `flash-tool`，但其中涉及 Core 的 `bounded_cold_start` 选择规则；它**绝不代表**延迟降低、回答更好、模型能力升级或 RSI 自改成功。其他场景主模型选择保持原样。

本次没有调用任何模型，没有实际任务答案，也没有人工打分，所以没有可比较的真实任务正确率、延迟、价格或完成率。有限静态样例只用于可复现的机制烟测，不能当作真实策略收益。`requires_independent_human_evaluation` 只表示可以继续研究，**不是批准发布**。

后续由人选择真实任务集，并冻结每个任务的输入/上下文、模型账号与版本、Transport、工具授权、预算、随机性和评分规则；在 Crew 已有 Trust/审批机制下完成隔离的 A/B 运行；把实际运行证据和独立的人工结果录入已有 Gaia `GaiaLedger` / `RSIEvalStore`。**不要把离线模拟行插入 Gaia 的人工质量记录、候选审批或学习 Tier。** 对于真实执行证据，失败/取消/工具未生效等样本必须计入，不只挑成功结果；任务内容相同、评测者身份可信仍需要更强的独立验证。

**发布限制**：`release_approved=false`；Windows KiroCrew v0.13.0-rc.3、API、Bot/Worker、权限审批、WebView 与七形态即时切换均未进行新一轮实机 E2E。该实验不会给 Crew 挂钩，也没有自动应用或回滚生产策略的途径。
