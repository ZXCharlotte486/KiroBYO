Kiro BYO 0.11.1 · Cardinal System · GitHub 公开源码候选
Build ID: 0.11.1+3291070039760bcd
最低宿主基线：KiroCrew 0.15.0-rc.6；ACP v1。
公开源码仅 Core / Tiga / Dyna；Tiga、Dyna 0.5.0。Gaia 私有实现不随包，保留现有可选接入。

安装：使用 Kiro_BYO_0.11.1-release.zip 更新 Core；在 BYO 设置中完成宿主源码与权限预检，停止活动会话和 Worker，由所有者确认重新应用集成，完全重启 Crew，再于官方代理运行框架选择 kiro-byo 并新建会话验证。不要清空数据或重新录入凭据。同版策略插件无需重装。具体见 ../../INSTALL.txt、../INSTALLATION.md。

源码构建：从仓库根运行 python Core/scripts/build_release.py --output-dir ./dist --skip-wheel；python Tiga/build.py；python Dyna/build.py。公开归档使用 Core/scripts/package_public_source.py。

配套资料：BYO七形态选择全总结.md、Cardinal_System_目标架构.svg、Kiro_BYO_Account_Gallery_Aligned.html、账户界面对齐记录.txt。本目录仅公开源码文档，不增加 App 运行资源。

审计依据：../RELEASE_AUDIT_0111.md。此前全量 Python 3197 通过、29 失败、22 跳过；最后修正的 4 项新增失败经 71 项定向回归通过；25 项原基线重合失败尚未清零；最终全量未重跑。Node 248 通过为此前版本审计记录，非本次文档更新重新执行结果。Windows、真实厂商 API、完整安全审计未完成。release_approved=false。
正式公开前确认版权与许可证；不包含 Crew 源包或 Gaia 私有实现。

本次文档增补验收：五语言、架构、TS 已提交产物指纹检查通过；从更新源码重新构建的 Core 安装包与原 0.11.1 安装包逐字节一致。
