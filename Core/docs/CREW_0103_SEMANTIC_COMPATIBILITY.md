# 0.10.3 · Crew 宿主语义适配

基线：0.10.2 Messages Version & Shared Headers。用户提供的 Crew 源码归档为 0.15.0-rc.4。旧安装预检复现：editor model label layout missing or ambiguous；修复编辑器后还有成员配置接缝差异。

- `crew_model_ui_contract.py`：用唯一的结构捕获及稳定字段、国际化键、模型目录查询键匹配 editor/profile；捕获并交叉核对局部变量。保留 BYO effort resolver、原生 fallback、已有补丁标记及显示映射刷新。未知或歧义的结构继续拒绝，而不是跳过补丁。
- 离线源 ZIP 检查按实际安装预检的 UTF-8 BOM 和 LF 规则解码，原始归档及 SHA256 保留，避免 CRLF 锚点误判。
- 不新增精确版本白名单，不调整版本下限、宿主权限、所有权、回滚或工具投影安全规则。不改变 BYO 前端布局、协议执行模块或 Tiga/Dyna/Gaia。
- 真实提供的 RC4 源码：28 个有效集成文件预检通过；5 个生成 JS 文件通过 Node 语法检查；源码只读。老 RC3 实际资源此次未提供；结构测试和已有回归不等于旧版本实机 E2E。兼容其他未来版本仍须本机预检。
- 源码归档审计仍 needs_review：动态工具投影及 TOOLS_SETTINGS 无通道；真实 Windows、Crew 浏览器及 Bot/Worker、API、计费未验收。release_approved=false。
