# Kiro BYO 0.11.1

Provider-neutral ACP Harness for KiroCrew · Cardinal System

**发布审计候选 / release audit candidate** — KiroCrew 0.15.0-rc.6 最低宿主基线。未完成 Windows 实机及商业 API 验收，不能标记为稳定版。

## 目录

- `Core/` — App、ACP Runtime、Provider、能力抽屉、账户、记录、宿主适配和测试。
- `Tiga/` — Sky、Multi、Power、Glitter 策略插件（0.5.0）。
- `Dyna/` — Miracle、Flash、Strong 策略插件（0.5.0）。
- Gaia × RSI 为原项目明确标注仅限私有环境的可选插件，本公开源码包不包含其实现或安装包。现有私有安装不受本次 Core 更新影响。

## 构建和更新

本地与 GitHub 使用同一份源码；详见 [统一开发工作流](DEVELOPMENT.md)。在根目录执行（Python 3.11+）：

```sh
python repo.py check
python repo.py build
```

统一输出至 `dist/0.11.1/`：Core 安装包、Tiga/Dyna 策略插件、BYOM/Format Module/Tool Module 三个维护 ZIP、公开源码 ZIP 与 SHA-256 清单。维护模块的源码始终位于 `Core/src/kiro_byo/cardinal_modules/`，不另建重复源码。`dist/` 不提交 Git。若使用本地 `Kiro BYO/GitHub/` 工作区，可运行 `python repo.py build --releases`，将六个公开 ZIP 和校验清单直接生成在同级 `GitHub Releases/`；不覆盖已有目录，不包含源码 ZIP 或私有插件。构建过程在临时目录执行，不改变工作区源码；元数据过期时使用 `python repo.py refresh` 明确更新并审阅。

`dist/0.11.1/core/Kiro_BYO_0.11.1-release.zip` 为 Core App 安装包，在 Crew 的 App 安装/更新入口导入。`dist/0.11.1/plugins/Tiga.zip`、`Dyna.zip` 为模式插件；已安装同版本无需重装。旧数据保持原地更新。关闭活动会话并经所有者确认后，重新应用 BYO 宿主集成，再重启 Crew。

宿主适配必须通过实际版本的只读语义预检和权限检查；本项目不保证将来的云端微服务接口兼容。

详细文档：[Core README](Core/README.md)、[安装与回滚](Core/docs/INSTALLATION.md)、[架构与工程规则](Core/docs/ARCHITECTURE.md)、[本次审计](Core/docs/RELEASE_AUDIT_0111.md)、[变更记录](CHANGELOG.md)、[安全说明](SECURITY.md)。

## 运行开发测试

```sh
python -m pip install -e './Core[dev]'
python Core/scripts/verify_layers.py
python Core/scripts/verify_locales.py
python Core/scripts/verify_ui_typescript.py --stamp-check
node --test "Core/tests/*.mjs"
```

Python 测试从根目录运行，Linux/macOS 下设置 `PYTHONPATH="$PWD:$PWD/Core/src:$PWD/Core:$PWD/Core/tests"`（Windows 使用 `;` 分隔），然后执行 `python -m pytest -q --import-mode=importlib Core/tests`。公开包不含私有 Gaia 实现或用户提供的 Crew 源码 ZIP；相关用例需要私有环境补充材料。当前仍存在已知全量回归失败，请查看审计记录，不将失败视为通过。

`Core/scripts/package_clean_source.py` 是原有四目录私有源码归档工具。公开 GitHub 源码使用 `Core/scripts/package_public_source.py`，不会打包 Gaia 私有代码。

## 发布权利

原 `Core/app.json` 已声明 MIT，但提供的源包没有独立 LICENSE 文本或可核验的版权归属材料。请仓库所有者确认 BYO 与宿主适配资源的公开分发权并补充正确的 LICENSE 后再公开发布。本包不重新分配版权、不附带 Crew 原包或私有插件。

## 0.11.1 配套说明与离线图鉴

以下文档已按当前源码重新核对，均位于 `Core/docs/release-0.11.1/`：

- [七形态选择全总结](Core/docs/release-0.11.1/BYO七形态选择全总结.md)
- [Cardinal System 当前架构图](Core/docs/release-0.11.1/Cardinal_System_目标架构.svg)
- [44 种账户界面离线图鉴](Core/docs/release-0.11.1/Kiro_BYO_Account_Gallery_Aligned.html)（GitHub 预览可能只显示源码，请下载后用浏览器打开）
- [账户界面对齐记录](Core/docs/release-0.11.1/账户界面对齐记录.txt)
- [中文安装及版本简述](Core/docs/release-0.11.1/README.txt)

上述文档和图鉴不属于 App 安装资源，不改变运行指纹。历史候选文档保留为研发记录，当前说明以本节和 0.11.1 审计为准。
