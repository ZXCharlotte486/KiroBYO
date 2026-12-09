# Kiro BYO 0.10.3 · Crew RC5 Compatibility

构建：0.10.3+d4c0a749b098f945

2026-12-07：用户提供的 Crew 源码声明 0.15.0-rc.5，SHA256 ab7234249db51f22ea6fd55329b136712e6d7f7e91713a1aa78aaca09fc726f2。现有语义适配器已通过 28 个有效接缝及 5 个生成 JS 的语法检查，不需要修改运行代码。仅更新兼容性证据、构建说明及专项测试适用范围；不新增版本白名单。安装包 336 个文件与源码一致，实际与上一版不同的安装文件仅为 BUILD_INFO.json 及 compatibility.json，45 个独立模块/插件交付文件保持一致。

回归：181 项 Python 通过、7 项子测试通过、1 项旧 RC4 专属测试跳过；扩展该测试接受 RC5 后，相关 15 项复验全部通过（有重叠，不相加）。160 项 Node 测试及五种语言检查通过。使用实际 RC5 记忆渲染器、工具目录和原生引导分类/消费匹配函数。未连接真实记忆库，未验证 Windows/Crew UI、登录流程、商业 API 或完整权限投影。源审计 needs_review（动态工具投影与非空 TOOLS_SETTINGS 仍受限制）。release_approved=false。

安装：导入 安装版/Kiro_BYO_0.10.3-release.zip，按原流程检查并应用宿主集成，完全重启 Crew。无需重装插件或清空数据。
