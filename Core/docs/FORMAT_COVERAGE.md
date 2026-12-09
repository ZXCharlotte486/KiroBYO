# Format Module · 覆盖目录与验收边界

当前目录 32 个文件家族 / 332 个不同后缀（含复合后缀和歧义），不是可解码格式数量。

文本显式编码：utf-8, utf-8-sig, utf-16-le, utf-16-be, cp932, shift_jis, ascii, gb18030, cp949, cp1252, big5, euc_jp, utf-32-le, utf-32-be, ansi。ANSI 取 Windows 系统代码页；自动识别 BOM，否则严格 UTF-8，不猜测旧编码。

## 当前入口

- `read(mode=format)`：最多 4096 字节头部；扩展名、BOM、签名及 PNG/GIF、WAV、FLAC、ISO base media、GLB、GGUF、NumPy 的有限固定头部字段均为提示，不能证明文件有效。返回条件读取路径，不自动执行或上传。
- `read(mode=media)`：现有 PNG/JPEG/WebP 单轮原始字节路径；需宿主审批、支持的主模型/协议及预算。Phase 12 另有 Gemini 3/4 Interactions 工具结果原生 PDF/WAV/FLAC/MP4 请求编码链路；不宣称其他媒体或真实 API 已验收。
- `read(mode=document)`：复用 Crew PDF/DOCX/PPTX/XLSX 及 0.10.2 新增的 11 个 XML Office 变体有界文本/缓存值预览；不复制解析器，不宣称原始文档/布局传输。
- `read(mode=package)`：复用 Crew `zip_vet`，读取 ZIP 容器的受限目录，或指定 `member` 的原始文本（XML、RELS、HTML、JSON 等）。最多 64 MiB 容器、4096 个成员、1 MiB 文本成员；拒绝危险路径、重复名称、敏感路径、加密、非文本及不支持的压缩方式，不落盘、不执行、不解析外部引用。适用于 OOXML、ODF、EPUB 等 ZIP 封装的源部件；不代表完整 Office 语义、渲染、编辑或二进制格式支持。0.10.2 对长 XML 行分成最多 512 字符的连续片段，offset 按片段计数；这是文本展示，不保留原始换行字节。
- `read(mode=snapshot/stream)`：文本格式按实际编码读取源码；二进制变体不保证读取。不解析或执行宏、脚本或权重。

## 文件目录（识别提示，非解码支持）

下表是 Phase 9 的基础目录；Phase 10 的 ZIP 封装源部件路径与 Phase 11 的工具侧条件路径投影以 `coverage.ZIP_SOURCE_PACKAGES` 与 `read(mode=format)` 返回为准。Format 本身不决定工具调用或模型传输。

| 家族 | 扩展名 | 条件文本路径 / Crew 预览后缀 |
|---|---|---|
| word | doc, docx, docm, dot, dotx, dotm | Crew: docx, docm, dotx, dotm |
| excel | xls, xlsx, xlsm, xlsb, xlt, xltx, xltm, xla, xlam | Crew: xlsx, xlsm, xltx, xltm |
| powerpoint | ppt, pptx, pptm, pps, ppsx, ppsm, pot, potx, potm | Crew: pptx, pptm, ppsx, ppsm, potx, potm |
| office-other | one, pub, vsd, vsdx, mpp, mdb, accdb | 仅目录/可能的头部提示 |
| office-alternative | odt, ods, odp, wps, et, dps, pages, numbers, key | 仅目录/可能的头部提示 |
| document | pdf, xps, oxps, rtf, epub, mobi, azw3, djvu | 文本: rtf；Crew: pdf |
| image | png, jpg, jpeg, webp, gif, bmp, tif, tiff, avif, heic, heif, ico, jxl | 媒体: PNG/JPEG/WebP（签名判断） |
| camera-raw | dng, cr2, cr3, nef, arw, raf, orf, rw2 | 仅目录/可能的头部提示 |
| design | psd, psb, ai, svg, eps, kra, ora, clip, xcf | 文本: svg, eps |
| audio | wav, mp3, flac, aac, m4a, alac, ogg, oga, opus, wma, aiff, aif, ape, dsf, dff | 仅目录/可能的头部提示 |
| music | midi, mid, musicxml, mxl, mscz, abc | 文本: musicxml, abc |
| video | mp4, mkv, mov, avi, wmv, webm, flv, mpg, mpeg, mts, m2ts, mxf, ts, m4v, 3gp, ogv | 文本: ts |
| subtitle-text | srt, ass, ssa, vtt, ttml, dfxp, smi, sami, lrc, scc, sbv | 文本: srt, ass, ssa, vtt, ttml, dfxp, smi, sami, lrc, scc, sbv |
| subtitle-container-or-ambiguous | sub, idx, sup, stl, pgs | 文本: sub, idx, stl |
| 3d | obj, fbx, stl, ply, gltf, glb, usd, usda, usdc, usdz, 3ds, blend | 文本: obj, stl, ply, gltf, usda |
| cad | dwg, dxf, step, stp, iges, igs, ifc, sat, 3mf | 文本: dxf, step, stp, iges, igs, ifc, sat |
| electronics | kicad_pcb, kicad_sch, kicad_sym, kicad_mod, kicad_pro, ger, gbr, gtl, gbl, gts, gbs, gto, gbo, drl, cir, spice, sp, net, brd, sch, ibis, ibs | 文本: kicad_pcb, kicad_sch, kicad_sym, kicad_mod, kicad_pro, ger, gbr, gtl, gbl, gts, gbs, gto, gbo, drl, cir, spice, sp, net, brd, sch, ibis, ibs |
| geospatial | kml, kmz, geojson, shp, shx, dbf, gpx, gpkg, tif, tiff, geotiff | 文本: kml, geojson, gpx |
| scientific | mat, npy, npz, h5, hdf5, nc, netcdf, fits, fit, fts | 仅目录/可能的头部提示 |
| medical | dcm, dicom, nii, nii.gz, nrrd, nhdr | 文本: nrrd, nhdr |
| data-exchange | csv, tsv, json, jsonl, ndjson, xml, yaml, yml, toml, ini, protobuf, proto, pb, msgpack | 文本: csv, tsv, json, jsonl, ndjson, xml, yaml, yml, toml, ini, proto |
| big-data | parquet, arrow, feather, avro, orc | 仅目录/可能的头部提示 |
| database | sqlite, sqlite3, db, sql, duckdb | 文本: sql |
| mail-calendar | eml, msg, mbox, pst, ost, ics, vcf | 文本: eml, mbox, ics, vcf |
| web | html, htm, mhtml, mht, css, warc, warc.gz | 文本: html, htm, mhtml, mht, css |
| source-text | txt, md, rst, log, py, pyw, js, jsx, ts, tsx, mjs, cjs, c, h, cpp, hpp, cc, cs, java, kt, kts, rs, go, rb, php, swift, sh, bash, zsh, fish, ps1, psm1, psd1, cmd, bat, asm, s, lua, r, m, tex, bib, cmake, make, dockerfile, conf, cfg, properties, gradle, ipynb, vue, svelte | 文本: txt, md, rst, log, py, pyw, js, jsx, ts, tsx, mjs, cjs, c, h, cpp, hpp, cc, cs, java, kt, kts, rs, go, rb, php, swift, sh, bash, zsh, fish, ps1, psm1, psd1, cmd, bat, asm, s, lua, r, m, tex, bib, cmake, make, dockerfile, conf, cfg, properties, gradle, ipynb, vue, svelte |
| archive | zip, 7z, rar, tar, gz, bz2, xz, zst, cab, tar.gz, tar.bz2, tar.xz, tar.zst | 仅目录/可能的头部提示 |
| system-install | exe, dll, msi, msix, msixbundle, elf, apk, deb, rpm | 仅目录/可能的头部提示 |
| disk-virtual | iso, img, vhd, vhdx, vmdk, qcow2 | 仅目录/可能的头部提示 |
| font | ttf, otf, ttc, woff, woff2 | 仅目录/可能的头部提示 |
| game-resource | nbt, mca, mcr, mcworld, mcpack, mcaddon | 仅目录/可能的头部提示 |
| ai-model | onnx, gguf, safetensors, tflite, pt, pth | 仅目录/可能的头部提示 |

## 后续准入

优先模型原生输入（已获授权且真实协议支持）；其次 Crew 已有合法适配；其次已安装且授权的本地程序；仅确实缺失时开发薄适配。未验证格式保留待适配状态，禁止因为目录登记、第三方软件已安装、文件可上传或签名匹配而标记完成。禁止自动下载依赖、自动执行文件、重复 Crew 解析/预览/权限功能。对于医用、专有工程、加密、权重和系统格式，只在安全读取及实际协议支持下推进。所有转换须说明信息损失。真实 Windows、Crew、商业模型仍待验收。
