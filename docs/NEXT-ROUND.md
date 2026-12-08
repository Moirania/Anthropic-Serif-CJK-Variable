# 本轮记录：竖排 + `locl`(JAN/KOR) + IVS + Web 分片（已完成）

> 这一轮已经跑完并通过全部校验。下面是实际结果、几个踩过的坑，以及仍然开放的事项。

## 实际结果

| 指标 | 上一版 full | 现在 full | 现在 cjk-only |
|---|---|---|---|
| 字形 / 码位 | 45,123 / 43,497 | **54,665 / 43,497** | 33,669 / 31,669 |
| `gvar` | 24.7 MB | **31.5 MB（53%）** | 17.9 MB |
| 轮廓 `glyf` | 23.7 MB | 29.8 MB | 16.4 MB |
| TTF | 49.3 MB | **59.9 MB** | **33.6 MB** |
| WOFF2 | 20.0 MB | **25.3 MB** | **17.0 MB** |
| 汉字 gvar 元组 | 2 | 2 | 2 |
| 西文 gvar 元组 | 13 | 13 | 13 |
| GSUB / GPOS lookup | 55 / 12 | **66 / 16** | **50 / 16** |
| 竖排 | 无 | `vhea`/`vmtx` + `vert`/`vrt2` + `vpal`/`vhal` | 同 |
| 日韩汉字造型 | 无 | `locl` JAN/KOR | 无（刻意） |
| IVS | 无 | VS1 + VS2 | 仅 VS1 |

校验：`check_vf` PASS、`check_shaping` PASS（两版）。实测：`vert 、。` 横排
`[1345,1346]` → 竖排 `[41038,41039]`、垂直 advance 4000；`locl 直` 简体 `18890`
/ 日韩 `47891`；`IVS 葛+FE00` `[25508] → [40715]`；`hwid （）` 4000 → 2000；
`jamo 한` → 单个 `uniD55C`。

耗时（cjk / full 两路并行）：母版 10.4 / 20.8 分钟，`varLib.build` 8.7 / 19.9 分钟，
后处理 + 校验约 5 分钟。两路合计约 **36 分钟**。

## 一、竖排

缺一不可的两件事：

1. **度量**：母版阶段把思源的 `vhea`/`vmtx` 搬进每个母版；西文源没有竖排数据，
   按「1 em、从上对齐」合成（`tsb = em - yMax`）。成品 `vhea` ascent/descent =
   1000/−1000，`uni4E2D` 的 `vmtx` = (2000, 84)。
2. **`vert`/`vrt2` 的 GID 映射**：注入时按「源字形 → 码位 → 成品字形」重译。

第一版把 `vmtx` 建在「思源自己的字形集」上而不是「母版实际字形集」上，结果
`vmtx uni4E2D` 是 `None`——表在、数据对不上，等于白做。改成按母版实际字形集写入后
才通。源里 44 个竖排字形（`uni02EA`、`uni02EB`、`uni3113` 等）早先没有码位会被
整条剪掉，现在它们进替身字形集合，`vert` 完整可解析。

## 二、`locl` 的 JAN/KOR

按 `(script, LangSys)` 取，不能按标签抓：日、韩、中的 `locl` 是同一标签下的不同子集，
而且**不能**进 script 的默认语言系统，否则日文造型会套到所有汉字上。

日文与韩文的替代字形各约 8,750 个，**重叠 8,185 个**，并集 9,273 个。`ZHT`/`ZHH`
（繁中、港字）按约定不做，省掉另外约 8,700 个字形。cjk-only 口径不收集这 9,273 个
（`with_locl=False`），并且注入时加 `--no-locl`——否则会留下一个「只有几条映射、
其余被剪掉」的半残特性，比没有更糟。

## 三、IVS（`cmap` format 14）

`add_ivs()` 走「源字形名 → 临时码位 → 成品字形名」重译 `uvsDict`，只保留两端都存在的
序列。full 的 VS1 有 `U+90CE → uniF92C` 与 14 条「用默认字形」的序列，VS2 的 8 个
竖排形态各自指向独立字形；cjk-only 只剩 VS1，因为 VS2 的目标属于日韩造型集。
源里 `U+793C`/`U+8612` 的兼容汉字目标（`uniFA18`/`uniFA20`）不在我们的码位表里，
按规则丢弃。

## 四、那 5 个「不随字重变化」的汉字：根因不是 sparse

上一轮记的是 `optimize=True` 让各档丢点不同。真正的原因更隐蔽：

`add_cjk_glyphs` 原来用 pen 重绘思源字形（`DecomposingRecordingPen → TransformPen →
TTGlyphPen`）。`TTGlyphPen` 在**闭合轮廓**上会丢掉与起点坐标完全相同的收尾点；某些档
1000 → 2000 取整后正好首尾重合，于是该档比别的档少 1 个点（220 vs 219），`varLib`
判 `incompatible masters` 把整个字形 skip 掉。

改成直接搬坐标（`glyf.getCoordinates()` 缩放 + `toInt()` 组装简单字形）后，9 个抽查
码位在 300/400/900 三档的点数、轮廓数完全一致。现在 `uni4BD7` / `uni7E51` / `uni81F5`
/ `uni8E9A` 都随字重变化（`varies=True`，点数 220/257/147/261 各档相同）。
`optimize=False` 仍然保留，作为挡住「另一条丢点路径」的稳定措施。

同一处还有个坑：新建字形把 `program` 设成 `None` 会在母版保存时炸在
`compileCoordinates`，必须是空的 `ttProgram.Program()`。

## 五、Web 分片（`unicode-range`）

`scripts/build_web_subsets.py --font fonts/full/ClaudeSerif-VF.ttf --outdir fonts/web`：

| 分片 | 码位 | WOFF2 |
|---|---|---|
| `latin` | 563 | 0.21 MB |
| `cjk-common`（GB2312 一级 3,755 字 + 假名 + 标点） | 4,727 | 3.15 MB |
| `hangul` | 11,623 | 3.45 MB |
| `cjk-ext`（其余全部） | 26,584 | 18.56 MB |

四块 `unicode-range` 的并集正好 43,497 个码位，与整包一致（`build/check_web.py` 验证）；
每块都保留 `wght`/`opsz` 双轴与 `gvar`/`HVAR`/`vhea`/`vmtx`。中文页面首屏拉 西文 +
常用两块 ≈ **3.4 MB**，纯西文页面 0.21 MB。

`fonts.css` 里四段 `@font-face` 直接可用。注意 GB2312 一级不能按字节区间
`U+B0A1–D7F9` 取，那会把整个韩文音节块（`U+AC00–D7A3`）吞进「常用」分片。

## 六、体积账：为什么涨了 10.6 MB

| 增量 | full |
|---|---|
| 日韩造型 9,273 个字形 + 竖排/IVS 替身字形（共 11,109） | +9.2 MB |
| 竖排度量 `vhea`/`vmtx` | +0.2 MB |
| 4 个汉字恢复随字重变化（原本 delta = 0） | 忽略 |
| `vert`/`vpal`/`locl`/IVS 的 GSUB/GPOS | +0.1 MB |

也就是说涨幅基本等于「多带 9,273 个日韩汉字轮廓」的价钱；`gvar` 的 +6.8 MB 主要来自
这些字形各自 2 个元组的增量（它们和汉字一样走 sparse，只有 300/400/900 三档）。

## 七、杂项订正

- `GDEF` 的 `ItemVariationStore` **不是**死重量：`add_open_type` 打印
  `1585 variation indices still in use, kept`，`palt`/`halt` 的增量在引用它。
  上一轮「顺手清掉」的判断是错的。
- `hwid`/`pwid`/`tjmo` 的替身字形集合从 1,508 涨到 11,109（多了 `locl` 并集与
  `vert` 目标），母版字形数 45,123 → 54,665（+21%）。

## 仍然开放

- **没有在 Word / InDesign / Pages 实测**，没出印刷样张，没测 macOS 家族名冲突。
- **繁中 / 港字造型**（`ZHT`/`ZHH`）不做。
- **CJK `kern`** 仍缺（`instancer` 摊平 PairPos 会抛 `InconsistentGlyphOrder`），
  标点靠 `palt`/`halt`。
- **没有 hinting**、**没有斜体**（两个源都没有）。