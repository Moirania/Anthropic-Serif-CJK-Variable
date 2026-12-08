# 构建结构

## 为什么是 14 个母版

可变字体不能"直接合并两个 VF"。`varLib.build` 要的是一组**静态母版**，每个母版在同一位置上有完全相同的字形拓扑（同样的字形顺序、同样的点数、同样的轮廓起点），然后在母版之间做插值。

我们的两个源是不同来源、不同轴的双 VF：

| 源 | 轴 | 默认点 |
|---|---|---|
| Anthropic Serif Web Text | `wght 300–800`, `opsz 16–48` | 300 / 16 |
| Noto Serif CJK SC | `wght 200–900` | 200 |

所以先把两边各自离散化到同一张网格上：

```
wght ∈ {300, 400, 500, 600, 700, 800, 900}
opsz ∈ {16, 48}
→ 14 个母版，默认母版 (400, 16)
```

`wght` 是 7 档而不是源自己的 6 档：我们要的 900 是思源的 Black，而 400 是用
Anthropic 的 300/400 中点插值出来的（见 `docs/NEXT-ROUND.md` 的映射表）。

**稀疏化**：汉字/假名/韩文只在 `(300,16)`、`(400,16)`、`(900,16)` 三个母版里保留
轮廓，其余 11 个母版里这些字形被清成空轮廓（`numberOfContours = 0`，`cmap`/`hmtx`
保留）。`varLib` 把空轮廓当作「该字形不参与这个母版」，走 `masterModel.getSubModel()`
单独建模型，于是中文只有 2 个 `gvar` 元组，西文仍是 13 个。这一项把 `gvar`
从 78 MB 压到 32 MB，代价是中间档的插值误差 ≤ 0.25% em。

这 14 个点不是拍脑袋数的。`scripts/probe_axes.py` 从两个源 VF 的 `gvar` 里读出真实的区域坐标：Anthropic 的 `gvar` 恰好有 11 个显式区域（`wght` 五个非默认档 × 两个 `opsz` 档，加上 300/16 这个默认点），所以我们取的点与它自己的插值骨架重合，中间不会引入额外的近似。

中文源只有一个区域（`wght=900`，65,022 个字形），也就是从 200 到 900 的线性插值，所以稀疏到 2 个元组几乎无损。

**IUP 容差 2.0**：`varLib.build()` 内部把 gvar 的点位增量按容差优化（默认 0.5），
但 `build()` 没有暴露这个参数，`scripts/build_vf.py --iup-tolerance` 通过替换模块级
`_add_gvar` 注入，`build_all.py` 默认传 2.0。全字形扫描（45,123 字形的上一版）
最差偏差 4.05 单位 = 0.203% em，`gvar` −23%。当前 full 的 `gvar` 31.5 MB（占 53%）、
TTF 59.9 MB；cjk-only 的 `gvar` 17.9 MB、TTF 33.6 MB。

## 每个母版怎么造

对每个 `(w, o)`：

1. `instantiateVariableFont(latin_vf, {wght: w, opsz: o})` → 静态西文，747 个字形，**保留全部 GSUB/GPOS**（19 + 2 个 lookup）
2. `instantiateVariableFont(cjk_subset, {wght: w})` → 静态中文
3. 逐个码位把中文字形追加到西文基座后面：
   - 码位顺序**排序后固定**，所以 14 个母版的第 i 个新字形永远是同一个字
   - 复合字形由 `glyf.getCoordinates()` 展开，**直接搬坐标**再缩放取整——
     不用 pen 重绘：`TTGlyphPen` 在闭合轮廓时会丢掉与起点重合的收尾点，
     某些档取整后正好首尾重合，于是同一字形在各母版的点数差 1，
     `varLib` 判 `incompatible masters` 后该字形不再随字重变化
   - 1000 → 2000 UPM 缩放，字形名 `uniXXXX` / `uXXXXX`
   - 无码位替身字形用临时私用码位 `0xF0000+` 混进来（见 `docs/OPEN-TYPE.md`）
4. 追加 4 个拼音声调复合字（`ǎ ǐ ǒ ǔ`，用上游自身的 `a/dotlessi/o/u` + `uni030C` 组合）
5. 追加 U+2A00B 的单轮廓补字
6. 搬竖排度量：CJK 沿用思源 `vhea`/`vmtx`，西文按 1 em 从上对齐合成
7. 重算 `cmap`（含 format 12）、`OS/2` 的 Unicode range、`head` 包围盒、`maxp`/`hhea`
8. 非 `(300,16)` / `(400,16)` / `(900,16)` 的母版里，把 CJK 字形清成空轮廓（sparse master）

第 3 步的"追加而非插入"是刻意的：西文原有的 0–746 号字形 ID 不变，所以 GSUB/GPOS 里的 GID 引用继续有效，和上游仓库的做法一致。

## 默认点为什么必须是 400

`gvar` 的 delta 是相对**默认实例**算的。如果直接把 `fvar` 的默认值从 300 改成 400 而不重建母版，所有 delta 都会错位，字重会整体偏移。

所以做法是：把 `(400, 16)` 那个母版设为 designspace 的默认源（`copyInfo`/`copyLib`/`copyFeatures`），`varLib.build` 生成的 `fvar` 默认点自然就是 400/16。不写 `font-weight` 的页面拿到的是正文字重，而不是 Latin 源自己的 300（ExtraLight）。

## 已知的信息损失

| 损失 | 原因 | 影响 |
|---|---|---|
| U+2A00B 不随字重变化 | 单轮廓补字，各母版完全相同 → delta = 0 | 700 下偏细 |
| 中文不随 `opsz` 变化 | 思源没有光学尺寸母版，两个 `opsz` 母版里中文完全一致 | 标题字号下汉字仍是正文字形 |
| 中文的 500 / 600 / 700 | 稀疏化后由 300 / 400 / 900 三点插值 | 逐点误差 ≤ 0.25% em（400px 下 < 1 像素） |
| 繁中 / 港字造型 | 只取 SC face，`ZHT`/`ZHH` 的 8,700 个替代字形没收 | 繁中用户看到简体造型 |
| cjk-only 没有日/韩造型 | 那 9,273 个 `locl` 目标只进 full，加进 cjk-only 会让 33k 涨到 43k | cjk-only 里日文汉字是简体造型 |
| CJK `kern` | 源里是 Extension 包 PairPos，`instancer` 摊平会失败 | 标点靠 `palt`/`halt`，字距不微调 |

前两项是源的限制；第三项是刻意换体积的取舍；后两项是范围取舍。
中文的 OpenType 特性（`palt`/`halt`/`vpal`/`vhal`/`hwid`/`pwid`/`fwid`、
`vert`/`vrt2`、`locl`、韩文 jamo）不靠母版，而是在 `varLib.build` 之后由
`add_open_type.py` 从源字体后处理注入；竖排度量则在母版阶段就位。

## 复现

```bash
pip install fonttools brotli
python scripts/probe_axes.py sources/*.woff2 sources/NotoSerifCJKsc-VF.ttf   # 看真实网格
python scripts/build_all.py --charset full                 # 母版 → varLib → 元数据 → 特性 → 校验
python scripts/build_all.py --charset cjk                  # 同上，cjk-only 口径
python scripts/build_web_subsets.py --font fonts/full/ClaudeSerif-VF.ttf --outdir fonts/web
```