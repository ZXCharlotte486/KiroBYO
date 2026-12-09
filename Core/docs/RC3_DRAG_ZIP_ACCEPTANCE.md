# BYO 0.5.5 / RC3 — 拖拽排序、插件 ZIP 文件选择增量修复验收

本候选基于 `BYO_Source_RC3_OAuth_Bridge_Candidate.zip` 增量修改，保留 `Core/Tiga/Dyna/Gaia`、Windows KiroCrew v0.13.0-rc.3 宿主源码补丁方案、原有 ACP/Bot/OAuth/RSI 运行边界。没有独立 ACP EXE。`release_approved=false`。

## 实际代码问题和变更

- `Core/ui/index.mjs` 的 `ModelsPage` / `moveRowHold` / `finishRowHold`：原先没有自动滚动；在移动中每次读取元素位置；结束后 `placeModel` 等待 `PUT /providers/{provider_id}/models-reorder` 和全量 `onReload()`。现在源卡片使用 CSS `translate3d`，位置由 Pointer Events 写入 CSS 变量，目标计算与自动滚动由 `requestAnimationFrame` 调度，缓存布局避免相邻卡片动画反复影响命中。
- `Core/ui/model_order.mjs`：只重排**可见模型占据的槽位**，不触碰隐藏模型、其他供应商或附加元数据；本地排序立即更新 UI，同一供应商串行提交并合并未提交的新意图，失败恢复最后一次已持久化的排序。改变后不全量刷新模型目录。
- `Core/backend/routes.py::reorder_models` 与 `Core/src/kiro_byo/models/provider_admin.py::reorder_provider_models`：增加**可选** `expected_model_ids` 并在文件写入事务锁内对比，避免其他浏览器/客户端的旧提交覆盖新顺序；不传该字段的旧客户端兼容。
- `Core/ui/index.mjs` 的 `SettingsPage` / `PluginZipField`：原有原生 `input[type=file]` 没有前端错误原因和显式的重选/清除流程；现在真实 DOM 文件控件保持可见、接受 `.zip`、按文件名/大小/ZIP 标头检查，选择成功显示文件名，拖放同一路径作为备用方式，并允许清除/重选。
- `Core/ui/plugin_zip_picker.mjs`：前端轻量检验；**不是**安全授权。最终安装仍由 `mode_plugin_install.py`、`rsi_extension.py` 和 `plugin_archive_names.py` 做 Manifest、SHA-256、固定文件清单、路径/文件类型等检查。Gaia 仍默认禁用。

## 测试范围

- `node --test tests/test_062_model_order_and_zip.mjs`：模型短/长、上下、隐藏槽位、速度曲线、乐观更新、后端失败回滚、连续拖拽队列、跨供应商隔离，以及 ZIP 文件校验。
- `pytest tests/test_062_windows_ui_plugin_order.py`：实际 Python 配置序列化、旧接口兼容、Mode/Gaia 安装、拒绝无效 Manifest/ZIP/路径、重复安装和卸载的数据边界。
- `pytest tests/test_062_native_file_picker_chromium.py`：Linux Chromium 文件窗口事件、ZIP 文件选择、显示、非法文件、清除。该测试仅通过 DOM 仿真挂载**生产 Picker 函数**，并不代表真正的 Crew App SDK 或 Windows WebView。
- `pytest` 原有整套测试，以及 `scripts/verify_locales.py` 和 `scripts/package_clean_source.py --check`。

## Windows 安装/更新

1. 完全退出 Windows KiroCrew 0.13.0-rc.3，备份当前 BYO Core App ZIP、BYO 应用状态和 KiroCrew 配置，记录现有宿主补丁状态。
2. 通过 KiroCrew 的 **App 安装/更新**界面导入新 `BYO_Core_RC3_UI_Drag_ZIP_Fix.zip`，保持原数据目录，不卸载后重新初始化 Core；按内置只读预检和所有者确认执行已有宿主补丁的升级（如提示需要），不得绕过预检。
3. 完全重启 KiroCrew，打开 BYO → 模型管理执行长按/跨行/边缘滚动/松手瞬时显示/退出重入；打开 BYO → 设置 → 数据与记录 → 插件管理，选择对应的 Tiga.zip、Dyna.zip、Gaia.zip，检查文件名、安装状态和 Gaia 默认禁用。
4. 如已安装 Tiga/Dyna/Gaia，不需要为了验证文件选择而卸载它们；不要将完整 Source ZIP 当作 App ZIP 导入。

## 回滚

1. 关闭 KiroCrew，备份刚变更后的 BYO 数据和日志；使用升级前保存的 Core App ZIP 在 KiroCrew 中恢复**App 程序文件**。若需要恢复宿主修改，使用 BYO 宿主集成页面的受保护“恢复/回滚”流程，不要直接覆盖官方 Crew 源码。
2. 对模型排序，若回到旧版本仍需要恢复此前的排序，使用升级前保存的供应商配置备份；App ZIP 回滚不会自动回退此前已经持久化的模型顺序。
3. 保留原有 `providers`、凭据、模型设置、Session、Tiga/Dyna/Gaia 插件数据以及 Gaia 历史记录；**不可删除整个 BYO data/ 根目录**。

## 必须在真实 Windows 宿主上验收，当前未通过

- Electron/KiroCrew 0.13.0-rc.3 是否允许 App 内的原生 `<input type=file>` 弹出 Windows 文件选择对话框；如果宿主自身阻断，前端控件无法解除权限限制。
- 实机长列表上下自动滚动的速度、指针捕获、DPI/缩放比例、跨越超多条目时的帧率与卡片变换连续性。
- 实际安装 App ZIP 后 Core API/权限/热更新缓存与 Crew 的实时模型选择器一致；安装/卸载后菜单状态，及宿主 Bot/OAuth 行为。

全部结果完成前，保持 `windows_e2e=not_verified`、`release_approved=false`。

## 后续去冗余与 Bug 排查（仍为 RC3 候选）

- `ui/model_order.mjs`：模型 ID 可见性集合从重复线性 `includes()` 改为集合查找；当同供应商队列空闲而上游 Provider 已刷新（模型新增、删减、外部重新排序）时，自动同步 CAS 基线，避免把旧 ID 列表提交给后端。
- `ui/index.mjs`：预览位置使用 ID→索引 Map，替代逐行 `indexOf()`；拾取时仅缓存当前供应商的拖拽目标几何，减少跨供应商长列表的无关计算。
- `src/kiro_byo/governance/rsi_extension.py`：Gaia ZIP 的额外目录条目不再被忽略；启用后第一次导入代码前重新核对固定文件清单和 SHA-256，并在禁用、卸载和相同版本重新安装时清理本进程旧模块缓存。最终安装校验与历史数据保留规则保持不变。
- 更新 `README.md`、`docs/INSTALLATION.md`、`docs/WINDOWS.md`、`docs/ARCHITECTURE.md` 中遗留的 RC1/RC2、EXE/`KIROCREW_KIRO_BIN` 路线描述，统一为 RC3 源码补丁交付；保留历史开发工具及历史测试，不强行删除兼容代码。
- 新增针对上述边界的 Node/Python 测试；旧版发布许可未改变。测试数量以本次最新执行结果为准，不沿用上一候选的统计。

- Core App 构建排除两份仅供历史对照的 RC2 验收文档；**完整 Source 保留**它们及旧构建工具，避免丢失可追溯的兼容测试依据。
