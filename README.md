# Claude Serif · 一纸之上，字们排排坐

![中文说明](https://img.shields.io/badge/%E4%B8%AD%E6%96%87%E8%AF%B4%E6%98%8E-%E5%B7%B2%E5%A4%87%E5%A5%BD-6E8B74?style=flat-square)  ![版本](https://img.shields.io/badge/%E7%89%88%E6%9C%AC-v1.0-B24A3E?style=flat-square)  ![许可](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF-OFL%201.1%20%E5%88%86%E5%B1%82-8A7B5C?style=flat-square)  ![来源](https://img.shields.io/badge/%E6%9D%A5%E6%BA%90-fork%20%E8%87%AA%20kelsuita-6E6A61?style=flat-square)  ![字重轴](https://img.shields.io/badge/wght-300--900-B24A3E?style=flat-square)

![光学尺寸](https://img.shields.io/badge/opsz-16--48%20%E4%BB%85%E8%A5%BF%E6%96%87-8A7B5C?style=flat-square)  ![单位](https://img.shields.io/badge/UPM-2000-6E6A61?style=flat-square)  ![字形](https://img.shields.io/badge/%E5%AD%97%E5%BD%A2-63%2C334%20full-6E8B74?style=flat-square)  ![字族](https://img.shields.io/badge/%E5%AD%97%E6%97%8F-%E4%B8%A4%E4%BD%8D-8A7B5C?style=flat-square)  ![附件](https://img.shields.io/badge/Release%20%E9%99%84%E4%BB%B6-6%20%E4%BB%B6-B24A3E?style=flat-square)

![校验](https://img.shields.io/badge/%E6%A0%A1%E9%AA%8C-SHA256%20%E9%80%90%E9%A1%B9%E4%B8%80%E8%87%B4-6E8B74?style=flat-square)  ![星星](https://img.shields.io/github/stars/Moirania/Anthropic-Serif-CJK-Variable?style=flat-square&label=%E6%98%9F%E6%98%9F)  ![分叉](https://img.shields.io/github/forks/Moirania/Anthropic-Serif-CJK-Variable?style=flat-square&label=%E5%88%86%E5%8F%89)  ![落笔](https://img.shields.io/github/last-commit/Moirania/Anthropic-Serif-CJK-Variable?style=flat-square&label=%E8%90%BD%E7%AC%94)  ![同步](https://img.shields.io/github/actions/workflow/status/Moirania/Anthropic-Serif-CJK-Variable/sync-release-assets.yml?style=flat-square&label=%E5%90%8C%E6%AD%A5&branch=main)

话题标签：cjkfont · opentype · typography · variable-font · webfont · chinese-fonts · cjk · serif · fonttools · font-build · sil-ofl · font-specimen · unicode · release-sync · github-actions · sha256

## 卷首

纸摊开的时候，字是要排队的。

西文那一队来自 Anthropic Serif Web Text，身量清瘦，衣角收得干净；中文那一队来自 Noto Serif CJK SC，也就是思源宋体，方方正正，站得稳当。从前它们各住各的纸，碰面时总有一边要退成小方框，怪委屈的。后来有人替它们铺了同一张纸、同一条基线、同一套管规矩的册子，于是两队字就安安静静坐到了一起，谁也不挤谁。

这一卷写的就是这张纸。它叫 **Claude Serif**，一份文件里住着两位小朋友，还会顺着两根小小的滑梯慢慢长大。

---

## 卷一 · 它是什么呀

它是一个**单文件可变字体**。拉丁字形取自 Anthropic Serif Web Text，汉字取自 Noto Serif CJK SC，中日韩混排在同一套 `GSUB` / `GPOS` 下过日子。这不是把两个字体硬塞进一个盒子那么简单：笔画要对齐，度量要商量，连标点站在哪里、竖排时往哪一角转身，都得先说好。

与 [Moirania/Anthropic-Serif-CJK-Extension](https://github.com/Moirania/Anthropic-Serif-CJK-Extension) 那份静态版不同，这里留着两根轴，一份文件便覆盖了全字重，西文还多了一段光学尺寸的余地。静态版是四张各不相同的照片，这一卷是一段可以慢慢走的路。

单位是 **2000 UPM**，中文全宽一 em，大家踩在同一条线上。默认实例定在 **400**：不是西文源本的 300，也不是中文源本的 200，而是让不写 `font-weight` 的页面也能落到正文字重，安安稳稳，不惊动谁。

## 卷二 · 两根小小的滑梯

| 轴 | 范围与默认 | 管着谁 |
|---|---|---|
| `wght` | 300 至 900，默认 400 | 中西文一齐走，谁也不掉队 |
| `opsz` | 16 至 48，默认 16 | 只给西文玩，中文源里没有光学尺寸母版 |

字重这一根是长长的，从清清瘦瘦一直走到厚厚实实；光学尺寸那一根短些，字号大了，西文的笔画便自己收一收、松一松。中文不跟着它变，不是不肯，是手里没有那份母版，便老实站着，也算一种乖。

汉字只在 **300 / 400 / 900** 三档留着真实轮廓，是稀疏母版，所以中文字形只有 2 个变体元组；西文随 `wght` 与 `opsz` 交叠，有 13 个。变体增量按 IUP 容差 2.0 收过一遍，约留下一半点位，最差轮廓偏差 0.2% em——省下来的地方，够纸多留一点白。

`gvar` 占了将近一半体积，full 版约 35.1 MB，轮廓本身约 33 MB。沉是沉了些，可它把一路上的样子都记着呢。

## 卷三 · 两位小朋友

同一套流水线，做出两个字符集版本，家族名特意分开，好让它们能同时住进一台机器而不打架。

| 项目 | `cjk-only` 妹妹 | `full` 姐姐 |
|---|---|---|
| 家族名 | Claude Serif CJK | Claude Serif |
| 书包里 | 汉字、中文标点、西文 | 再加假名、韩文、日韩汉字造型 |
| 字形 / 码位 | 33,669 / 31,669 | 63,334 / 43,497 |
| TTF | 约 33.6 MB | 约 69.9 MB |
| WOFF2 | 约 17.0 MB | 约 30.5 MB |
| GSUB / GPOS lookup | 50 / 22 | 68 / 22 |

妹妹轻，出门方便；姐姐认得的字多，走得远些。选谁都好，不必为难。

## 卷四 · 去哪里领它们回家

字体二进制不进仓库。一则单个就有 30 至 70 MB，二则它们含着专有西文轮廓，不宜摊在代码树里。请到本仓库的 [Releases](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/releases) 领：

- `ClaudeSerif-VF.ttf` 与 `ClaudeSerif-VF.woff2`，是 full 姐姐
- `ClaudeSerifCJK-VF.ttf` 与 `ClaudeSerifCJK-VF.woff2`，是 cjk-only 妹妹
- `claude-serif-web.zip`，四块 `unicode-range` 分片与 `fonts.css`，给网页用
- `SHA256SUMS.txt`，本 fork 额外附的一张小纸条，方便核对

**这里要轻轻说一句本仓库的来历。** 它是 [kelsuita/claude-serif](https://github.com/kelsuita/claude-serif) 的分叉，main 与上游同在 `844b3ae`。GitHub 的分叉会带走代码，却不会带走上游 Release 的附件，所以初来时这里是空空的一页。后来添了 [sync-release-assets.yml](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/blob/main/.github/workflows/sync-release-assets.yml)，由 GitHub 自家的 runner 去把 v1.0 的五个公开附件取回来，逐个核对大小，再挂到本仓库的 `v1.0` 上。五个文件与上游的 `sha256` digest 逐项一致，体积也分毫不差；多出来的只有那张校验小纸条与这一卷说明书。想重发一次，手动点一下工作流就好，不必惊动本地。

直链：[v1.0 发布页](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/releases/tag/v1.0) · [校验纸条](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/releases/download/v1.0/SHA256SUMS.txt)

## 卷四 · 附：先看一眼这张纸

领它们回家之前，可以隔着屏幕先看一眼。校样照着 Extension 那卷 REV.3 的规矩排：米白纸、墨黑字、朱红只画基线与刻度，1px 硬线，四角方形裁切标记，左对齐，留白大得能喘气。没有圆角玻璃，没有渐变大按钮，没有三栏功能介绍，连一个花哨符号都不肯放。

![Anthropic Serif CJK Variable 字体校样 REV.1](assets/specimens/variable-specimen-REV1-mobile.jpg)

A 与「文」仍压在同一条朱红基线上。往下依次是两根轴与七刻度轴尺、wght 300 至 900 七行字重阶梯、opsz 16 与 48 的西文对照、两枚不为光学尺寸所动的「永」、300 / 400 / 900 三档稀疏母版、千字文开篇四十字、400px 字腔与收笔引线、反白区，末了是本仓 v1.0 的六件附件。06 那块字表一根网格线都没有，是逐像素数出来的，不是看出来的。

要看原尺寸，还有 [完整 PNG](assets/specimens/variable-specimen-REV1.png)、[上半分图](assets/specimens/variable-specimen-REV1-part1.png)、[下半分图](assets/specimens/variable-specimen-REV1-part2.png) 与 [深底 10 / 12px 放大单图](assets/specimens/variable-specimen-REV1-dark-small.png)。规矩、色值与字形来源写在 [SPECIMEN-NOTES.md](assets/specimens/SPECIMEN-NOTES.md)，生成脚本 `make_specimen.py` 也一并摊开；复现时要自备可变西文源与 Noto Serif CJK TTC，脚本里的路径是出图那日的本机路径，改一改便能跑。

两处照旧说在前头：成品 900 由稀疏母版外推，西文源轴上限本是 800；中文中间档由 gvar 插值，校样里以同源静态字重排印。它们是源字重，不是 VF 实例化，图里也注着。

## 卷五 · 请它们坐到纸上

把 WOFF2 放进静态目录，这样写便好：

```css
@font-face {
  font-family: "Claude Serif";
  src: url("ClaudeSerif-VF.woff2") format("woff2-variations");
  font-weight: 300 900;
  font-display: swap;
}

body {
  font-family: "Claude Serif", serif;
  font-weight: 400;
  font-optical-sizing: auto;
}

h1 { font-variation-settings: "opsz" 48; }
```

`font-optical-sizing: auto` 是让浏览器替西文看着字号悄悄调 `opsz`；只想动光学尺寸、不想动字重时，便单独写 `font-variation-settings`。桌面安装则双击 TTF，两位小朋友家族名不同，可以同时装，不会在字体册里抢椅子。

## 卷六 · 它们会的小本事

西文那一套原样留着，28 个 `GSUB` lookup 与 10 个 `GPOS` lookup：`aalt calt case ccmp dlig dnom frac liga locl numr onum ordn sinf ss01 subs sups tnum zero`，另有 `kern` 与 `mark`。

又替中文、假名、韩文注入了这些规矩：

| 特性 | 管什么 |
|---|---|
| `palt` / `halt` | 中文标点的比例宽度，「中」从 6000 收到 5000 |
| `fwid` / `pwid` / `hwid` | 半角转全角、比例宽度、全角标点转半角 |
| `vpal` / `vhal` | 竖排时标点的比例宽度 |
| `vert` / `vrt2` | 竖排形态，顿号与句号转到右上角 |
| `ljmo` / `vjmo` / `tjmo` | 韩文初声、中声、终声的分解与重组 |
| `locl` | 日文与韩文语言下取当地汉字造型，9,273 个共享字形 |
| `hist` / `ruby` | 源特性闭包带进来的少量替代，随 `vert` 一并注入 |

脚本注册为 `DFLT latn hani(ZHS/JAN/KOR) kana(JAN/KOR) hang(JAN/KOR)`。竖排可用，`vhea` / `vmtx` 也在。IVS 以 `cmap` format 14 重建过：葛加 `U+FE00` 指向 `uniF92C`，顿号加 `U+FE01` 取竖排形态。细处、验法与还缺着的口子，都写在 [docs/OPEN-TYPE.md](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/blob/main/docs/OPEN-TYPE.md) 里。

## 卷七 · 书包里装了什么

以 full 姐姐为例，塞得满满当当：

- 汉字：URO 20,992、扩展 A 6,592、扩展 B 至 I
- 假名：平假名、片假名、片假名音标扩展
- 韩文：11,172 个预合成音节，连同 Jamo
- CJK 符号与标点、注音、笔画、部首、兼容表意、全角形式
- 西文：Latin-1、Latin Extended-A/B、标点、货币、数字形式、数学符号等 633 个码位
- 补字：`U+2A00B` 𪀋，来自花園明朝 B
- 拼音第三声：`ǎ ǐ ǒ ǔ` 用上游字体的部件重新组合过，不再错站成大写的样子

一字一格，都有座位。

## 卷八 · 有几处还不太乖

不藏著，一件件说：

1. `U+2A00B` 𪀋 不随字重变化。它是单轮廓补字，各母版一模一样，到 700 时会显得偏细。
2. 中文不随 `opsz` 变化。思源没有光学尺寸母版，标题字号下汉字仍是正文字形。
3. `cjk-only` 妹妹没有日韩造型，那 9,273 个 `locl` 字形只在 full 里；她也不注册 `locl`，日文页面不会拿到半套替代。
4. `cjk-only` 没有 VS2（`U+FE01`）竖排 IVS 序列，竖排标点仍可由 `vert` 得到。
5. 中日韩之外的字符，例如希腊、西里尔、更多拉丁扩展，不在这一版里，会回退到系统字体。

再往后的打算，写在 [docs/NEXT-ROUND.md](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/blob/main/docs/NEXT-ROUND.md)。

## 卷九 · 想自己再做一份

仓库里只放流水线与文档，源文件要自己备齐：

| 文件 | 来源 | 许可 |
|---|---|---|
| `sources/AnthSerifRoman.woff2` | anthropic.com 站内 `AnthropicSerif_Roman_Web` | 专有，需自行取得 |
| `sources/NotoSerifCJKsc-VF.ttf` | notofonts/noto-cjk 的 Serif/Variable/TTF 完整版 | OFL 1.1 |
| `sources/rare-cjk-glyphs.json` | 上游仓库 assets | OFL 1.1 |

```bash
pip install fonttools brotli uharfbuzz

python scripts/build_all.py --charset full
python scripts/build_all.py --charset full --skip-masters
python scripts/build_web_subsets.py --font fonts/full/ClaudeSerif-VF.ttf --outdir fonts/web
```

十四枚母版合成一份字体，两路并行时峰值内存约 9 GB，慢慢来就好：

| 阶段 | cjk-only | full |
|---|---|---|
| 母版各十四枚 | 10 分钟 | 21 分钟 |
| `varLib.build` | 9 分钟 | 20 分钟 |
| 元数据与 OpenType 注入 | 3 分钟 | 4 分钟 |
| 校验与分片 | 2 分钟 | 2 分钟 |

中间产物落在 `build/`：`vf-<charset>-base.ttf`、`vf-<charset>-meta.ttf`，再到 `fonts/<charset>/`。任何一步都能单独重跑；只是 `add_open_type.py` 只能跑一次，重复注入会让 `palt` 收窄两回，标点就要委屈了。

## 卷十 · 有一件要轻轻说的事

字体是复合作品，授权得按字形来源分开看，不能一锅端。

汉字、CJK 标点、注音、扩展区、假名、韩文与 `U+2A00B`，依 **SIL Open Font License 1.1**，见 [OFL.txt](https://github.com/Moirania/Anthropic-Serif-CJK-Variable/blob/main/OFL.txt)：© 2017–2022 Adobe（Noto Serif CJK），© 2011 GlyphWiki Project（花園明朝 B）。

拉丁字形是 **Anthropic Serif Web Text**，专有字体，© Anthropic, PBC。本仓库不再授权这些轮廓，它们仍受 Anthropic 的条款约束；含专有西文轮廓的发布包，公开再分发与商用前请自行核实权利来源。保留字名 "Noto" 与 "Source Han" 没有用在输出字体的家族名、子族名或 PostScript 名里。

分叉同步过来的五个附件与上游同源，风险也同源。这一节不是吓唬谁，只是把话说在前头，纸才铺得平。

## 卷尾

谢谢 [kelsuita/claude-serif](https://github.com/kelsuita/claude-serif) 把母版、流水线与文档摊开给人看；也谢谢 Adobe、Google、GlyphWiki 与 fontTools，让一张纸能容下这么多字。本仓库与 Anthropic、Adobe、Google 均无关联，仓库名只是描述被延续的对象，不代表哪一方的赞助或参与。

字们已经坐好了。纸还留着一点白，等下一笔。

