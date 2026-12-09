# 本地 / GitHub 统一开发工作流

适用于 Core 0.11.1（发布审计候选）、Tiga / Dyna 0.5.0。仓库就是本地开发源码，不再另设一份「上传 GitHub 版」。本地可使用 `Kiro BYO/GitHub/` 作为唯一 Git 工作区，同级 `GitHub Releases/` 放公开发布附件，Gaia 与 Crew 快捷方式留在仓库外。保留原路径，避免破坏宿主适配、测试和构建依赖。

## 源码、文档和产物各归其位

| 路径 | 用途 | 提交 Git |
|---|---|---|
| `Core/` | Core 前后端、运行时、测试与构建工具 | 是（仅公开源码） |
| `Tiga/`, `Dyna/` | 独立模式策略插件 | 是 |
| `Core/src/kiro_byo/cardinal_modules/byom/` | BYOM 维护模块 | 是 |
| `Core/src/kiro_byo/cardinal_modules/format_module/` | Format Module | 是 |
| `Core/src/kiro_byo/cardinal_modules/tool_layer/` | Tool Module | 是 |
| `Core/docs/release-0.11.1/` | 本版本七形态文档、架构图、账户图鉴等 | 是 |
| `Core/docs/` | 现行工程契约和历史研发记录 | 是 |
| `dist/` | 构建 ZIP、产物 SHA-256 | 否；选择需要的文件上传 Releases |
| `local/` | 本地私有辅助材料（建议尽量放仓库外） | 否 |
| `Gaia/` | 私有插件，不属于公开仓库 | 否 |

三个维护模块在 Core 内只有一份源码。不要解压维护 ZIP 到另一个并行源码目录。模块版本随 Core，独立 ZIP 仅用于开发维护，不是模式插件。原有私有归档工具仍需 Gaia，公开构建不使用它的四目录归档入口。

## 一个入口

在仓库根目录使用 Python 3.11+（CI 使用 3.13）：

```sh
python repo.py check
python repo.py build
```

`check` 在临时隔离目录运行模块构建、语言检查、架构检查、TS 指纹检查、Core/模式插件构建、图鉴再生成以及公开归档逐文件校验。它检查 Git 已追踪和未忽略路径是否属于公开范围，不安装 App、不调用 API、不修改用户目录，也不写入当前源码。`build` 运行同样检查后输出：

```text
dist/0.11.1/
  core/Kiro_BYO_0.11.1-release.zip
  plugins/Tiga.zip
  plugins/Dyna.zip
  modules/BYOM.zip
  modules/Format_Module.zip
  modules/Tool_Module.zip
  source/Kiro_BYO_0.11.1_GitHub_Source.zip
  SHA256SUMS.txt
  manifest.json
```

在上述本地布局中，也可以执行 `python repo.py build --releases`，直接生成同级 `GitHub Releases/`，其中六个公开 ZIP 平铺，校验清单仅列实际附件，不含源码 ZIP。普通 `build` 仍支持任意名称的 clone 并输出 dist。输出已存在时拒绝覆盖，手动移走旧目录再构建。无需把 ZIP 解回源码树。模块、策略和 Core 均来自同一份快照；Core-only source ZIP 不重复交付。`manifest.json` 记录 Core Build ID、策略版本及实际 ZIP 哈希。不同 Python/zlib 版本可能生成不同压缩字节；对比内容哈希与当前构建指纹，不将跨环境 ZIP 哈希差异自动认定为源码变化。

改动真实源码后，如构建提示生成文件过期：

```sh
python repo.py refresh
git diff
python repo.py check
```

`refresh` 明确更新模块清单、Core BUILD_INFO 和当前版本图鉴（仅内容变化才写入）。它不是发布授权，不修改版本号。若升级版本，仍需同步 Core/VERSION、app.json、pyproject.toml、安装说明，建立新版本文档目录和相应图鉴生成器；TS 源变更需先按既有脚本重新编译及更新 stamp。策略内容变更需维护相应 manifest 的 SHA-256 和版本。不要手改哈希以绕过校验。

## 与 GitHub 同步

首次创建仓库时，在**空目录**解压本源码包，确认分发权、添加真实 LICENSE 后再公开。若已有远程仓库，先 clone 到新目录，然后把需要更新的源码逐项合并，保留 `.git` 和现有历史，不要覆盖本机运行数据。

```sh
git status
python repo.py check
git add -- README.md DEVELOPMENT.md Core Tiga Dyna CHANGELOG.md SECURITY.md repo.py .gitignore .gitattributes .github
# 如已确认授权并添加 LICENSE，再 git add LICENSE
git diff --cached --stat
git diff --cached --check
git commit -m "Organize BYO 0.11.1 source and build workflow"
git push
```

首次导入历史源码时，`git diff --cached --check` 可能报告已有的行尾空白；本次不改动已审阅运行资源的字节，避免改变 Build ID。请区分历史空白与新增问题，不要自动清理所有源码。

已有仓库日常更新前先 `git pull --ff-only`（工作区应干净）；修改、检查、审阅、提交后再 push。禁止使用强制 push 或自动覆盖用户配置。本包不含 `.git`、远程地址、私有凭据。GitHub Actions 在 Windows/Linux 运行同一 `repo.py check`，权限只读，不上传、不发布、不调用模型 API；首次运行仍需 GitHub 实际验证。`.gitattributes` 禁止自动换行归一化，以保持已审阅的文件字节与指纹一致；若现有仓库以前已归一化，需要比对实际文件而不是盲目 renormalize。

## 测试和发布边界

源码一致性检查不等于完整功能测试。完整测试按根 README 执行；旧的全量失败和私有 Gaia/Crew 测试依赖参阅 [发布审计](Core/docs/RELEASE_AUDIT_0111.md)。历史文档和旧 EXE/私有构建脚本并非当前公开安装路径，不使用它们发布。`release_approved=false` 不变。确认真实 LICENSE、Windows 宿主、真实 API 和最终全量回归后再决定正式发布。未授权的 Gaia、Crew 原包、真实配置或数据不得提交；`.gitignore` 不会自动清除已经被 Git 追踪或存在于历史中的敏感内容。
