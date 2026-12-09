# Dyna 模式插件源码

此源码直接对应 `'Dyna.zip'` 安装包，插件管理仅接受这个文件名。核心策略是数据而不是可执行代码。

安装包必须严格只含 manifest.json 与 policy.json；两者的内部版本及哈希字段是校验用的，不在 BYO UI 展示。

本插件不能授权工具、修改宿主或自行确认模型质量；所有 Provider 能力与执行审批归 Core/宿主治理。

`python build.py` 在本目录生成可安装的 `Dyna.zip`。
