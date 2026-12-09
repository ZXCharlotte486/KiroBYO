# RC5 — 运行版本指纹与只读宿主验收

> 本文档针对 KiroCrew v0.13.0-rc.5 候选源码补丁。该版本尚未取得 Windows 桌面、ACP、Bot/Worker 或真实 Provider API 的端到端认证；`release_approved=false`。

## 为什么需要单独检查运行代码

BYO 的 Core App ZIP 与复制到 Crew Python 环境中的 `kiro_byo` 运行代码不是同一个位置。多个修复包使用相同公开版本 `0.5.5`。只有 `VERSION` 相同，并不能证明运行的是本次构建；运行端的 `_bootstrap_state.json` 必须同时具有与 App 源码匹配的 `kiro_byo_build` 指纹。缺失或不匹配时，UI 的集成状态应显示需要重新受控安装，不应显示 `runtime_current=true`。

新检查不改动旧数据、不读取 Provider 凭据，也不在 Crew 启动时增加扫描。沿用原有 `quick_integration_status` 与完整 `integration_status` 的按需状态读取。不会自动更新宿主源码。

## 只读验收摘要（可选）

在 Crew 实际使用的 Python 环境中运行 `install_crew.py acceptance --app-home <实际的 BYO 应用数据目录>`；若正在使用其他 Python，传入 `--crew-python <实际的 Crew Python 可执行文件绝对路径>`。本命令**不**接受 `--apply` 或 `--crew-stopped`，不会安装、修复、启动服务或改变任何文件。

该命令检查已有的 17 处受保护修改接缝与 1 处创建文件的宿主源码语义前提，然后只读查看运行端版本指纹与磁盘安装状态。摘要只允许有限字段：固定状态、平台、是否为精确的 rc.5 目标、受检接缝数量、App/Runtime 是否一致以及明确的未验收状态。不会输出用户目录路径、错误堆栈、Provider Key、Prompt、工具参数、模型回答或会话记录。

`source_and_disk_runtime_match` **只表示磁盘契约与运行代码版本匹配**。外部 CLI 不在活跃 Gateway 内，因此一律标记 `host_acp=not_attestable_from_external_cli`。需要在 Windows Crew GUI 内执行新建/恢复会话、工具拒绝/批准、Bot/Worker、Stop/Cancel 和真实 API 用例，才能取得后续证据。这个只读摘要**永远不会将** `windows_desktop_e2e`、`real_provider_api` 或 `release_approved` 标为通过。

## 出现异常时

- `source_contract_refused`：宿主的真实源码不满足本版受控补丁契约；**停止安装**，不要手工强制覆盖。
- `rc5_version_mismatch`：当前 Crew 版本不是预期的 `0.13.0-rc.5`，本验收不能替代相应版本的适配审查。
- `runtime_stale_or_missing`：运行端不具有与 App 对应的构建指纹。使用原有宿主集成 UI 按流程核对更新/备份，重启后再查。
- `host_install_incomplete`：部分宿主接缝或复制的 Runtime 尚未与当前构建一致；先执行受控预检和安装事务，勿修改用户数据。

该摘要可作为人工验收附件，但不是 Gaia SV/SSV 的独立质量认证，也不能自动推动正式发布。
