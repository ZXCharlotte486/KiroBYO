# Phase 11 · Tool / Format 契约联动

0.10.1，独立研发，BYOM 默认完整保留。模块化不是为官方收编或主动删减功能。Crew、Tiga、Dyna、Gaia 原实现不改。现有 26 个原生工具定义不增加。

- Tool Layer 拥有操作、宿主审批对接、路径授权、执行预算、进程与终端生命周期，以及工具结果的投影。Format Module 拥有格式识别、受限原始数据访问、容器元信息、Crew 解析复用。BYOM/共享传输库拥有模型接口与媒体请求序列化。没有双向硬依赖、额外服务、消息总线或模型调用。
- `data_encoding.py` 为小型无状态公共编码原语，供工具层与格式模块复用；保留 `tooling/text_encoding.py` 兼容导入。基本文本读写不依赖可选格式扩展。Windows PowerShell 进程与输出处理仍属于工具层；本轮未宣称修复新的 Windows 实机问题。
- `formats.read_raster` 接收调用者的大小预算并返回 MIME 和原始字节；不决定模型支持、审批或 Base64 传输。`tooling/format_routes.py` 投影已有条件读取路径，`mcp_result_media` 继续执行现有媒体白名单与单轮预算。原有 PNG/JPEG/WebP 主模型输入路径不变，复用 Crew 签名嗅探；其它栅格签名不等于模型输入支持。
- `read(mode=format)` 增加受限的 PNG/GIF、RIFF/WAVE、FLAC STREAMINFO、ISO base media、GLB、GGUF、NumPy 固定头字段；头部字段为未经完整解码验证的提示，不代表实际音视频轨道解析或原生输入。`package` 继续通过 Crew ZIP guard 读取源部件，不执行或解压到磁盘。
- 原始文件、媒体、字幕、Office 结构应优先交给具有相应能力的主模型，不强制 OCR/ASR 或其他专业模型；宿主权限及模型协议真实能力仍是前提。32 家族、332 后缀是目录，不是完整支持数。原生音频、视频和 PDF/Office 原文件输入仍待逐协议实现。

验收：255 项选定 Python 通过、1 项 Windows 专属跳过；154 项 Node 测试通过。物理隔离测试在干净解释器中验证 Format 不依赖 BYOM 或可选专业工具模块，缺失 Format 时基本文本工具仍可读。PNG 原始字节经模拟宿主批准后使用现有模型请求编码；没有真实商业模型调用。Crew 源码中的 raster 与 zip_vet 在本地复用测试，不代表 Crew 实机运行。Windows、真实 Provider、计费、宿主工具投影及全量回归未验收，release_approved=false。
