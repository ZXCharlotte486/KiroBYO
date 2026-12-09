# 五语言 UI 本地化契约

当前 Core UI 使用 `zh-CN`（简体中文）、`zh-TW`（繁體中文）、`en`（English）、`ja`（日本語）、`ko`（한국어）。`auto` 尽可能跟随 KiroCrew / 系统的语言设置，并且不属于第六种翻译语言。

- UI 字符串使用 `ui/index.mjs` 的 `tr(key, {v1: ...})`，词条存在于 `src/kiro_byo/locales/{locale}.json`；缺失词条回退英语。
- 后端保持结构化字段、稳定机器错误码，不依赖用户可读消息进行程序分支。`/harness/select` 的拒绝原因通过 `HARNESS_*` 错误码向界面传递，并从 `harness.error.*` 获取五语言说明；拒绝不等于已修改 Crew 配置。
- 统一使用翻译占位符 `{v1}`。具体后端名、ZIP 文件名、操作路径、API 名称保持原样，避免翻译程序识别符。
- 新增切换或插件 UI 时，必须同时更新五份词条，并运行 `tests/test_055_five_language_switch.py`。
- 该本地化变更不自动重启 KiroCrew、迁移已有 Session、授予工具权限或修改宿主代码。没有 Windows 实机证据时必须标注“未验证”。
