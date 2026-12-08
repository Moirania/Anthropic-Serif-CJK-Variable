# OpenType 特性：哪些进来了，哪些还没有

母版流水线（`build_masters.py`）只搬轮廓和 hmtx，GSUB/GPOS/GDEF 随子集一起丢掉；
`build_vf.py` 用 `varLib.build` 合成后，字体的 GSUB/GPOS 只有西文那一套；
中文、假名、韩文的特性由 `scripts/add_open_type.py` 后处理注入（两个口径都走这一步，
cjk-only 额外加 `--no-locl`，见「已知缺口」）。

## 注入方式

三条约束决定了实现，不是随便写的：

1. **GID 不是常数偏移**。中文按码位排序追加在西文之后，所以每个源 GID 都要
   通过码位重新翻译成目标 GID（`source glyph → cp → dst glyph`）。源里没有码位的
   字形（半角标点、竖排变体这些 `glyphNNNNN`）无法翻译，一律剪掉。
2. **lookup 索引要重映射**。韩文 jamo 是 contextual lookup，内部用
   `LookupListIndex` 引用别的 lookup。整套复制到目标表的末尾后，索引全变，
   必须建立 `source index → new index` 字典逐条改写。用常数偏移会静默替换到错误的字形。
3. **同一份 lookup 只复制一次**。上游把一条 lookup 复用到几十个
   script/langsys 记录上（GSUB 有 400+ 条 FeatureRecord 却只有 52 个 lookup），
   我们按 lookup 去重后再让多个 script 共享，避免三份重复的 kern。
4. **`palt` 的宽度增量是 VariationIndex，必须烘成常数**。源里 281 条 `palt`
   定位值带 `DeltaFormat 0x8000` 的设备表，指向**源 GDEF 的 ItemVariationStore**。
   这些索引在我们字体里没有意义：HarfBuzz 解析不到就当 0，而 fontTools 的
   `instancer` 会直接抛 `KeyError: 56`。做法是用 `VarStoreInstancer` 在源坐标系里
   取 `wght 400` 处的增量（+2…+13 单位，源 `900` 处才 +45），加到
   `XAdvance` 上再把设备表删掉，并重算 `ValueFormat`。
   注意 `VarStoreInstancer.setLocation()` 收的是**归一化**坐标，喂用户单位会静默全零。

注入后 `Coverage` 必须按目标 GID 升序，否则写出去的二进制是**坏的**：源的 Coverage
按源 GID 有序，重映射码位后目标顺序全乱；fontTools 编译时不报错，只在**读回来时**
悄悄修好并 `log.warning("GSUB/GPOS Coverage is not sorted by glyph ids.")`。
后果是替换/定位的 coverage index 与 `Value` 数组错位——静默的排版错误，不是显示问题。
所以 `sort_coverages()` 在每个 subtable 重映射后重排，并且保存后**重新读一遍、
截获这条 warning**；内存里的对象是已修好的，只有重读才能发现写坏了。

## 已注入

| 特性 | 表 | lookup | 覆盖 | 作用 |
|---|---|---|---|---|
| `palt` | GPOS | 1（285 个单定位子表） | 339 → 裁剪 | 中文标点的比例宽度，`『』「」（）` 去掉侧边空白 |
| `halt` | GPOS | 1（3 个子表） | 55 | 半角标点定位 |
| `vpal` / `vhal` | GPOS | 各 1 | 竖排标点 | 竖排下的比例 / 半角宽度 |
| `fwid` | GSUB | 1 | 253 → 96 | 半角转全角（`ABC` → `ＡＢＣ`） |
| `hwid` | GSUB | 1 | 222 → 全部可解析 | 全角转半角（`（）` → 半角括号） |
| `pwid` | GSUB | 1 | 220 → 95 | 转比例宽度 |
| `ljmo` / `vjmo` | GSUB | 12 + 4 | jamo | 分解韩文的初声/中声形态 |
| `tjmo` | GSUB | 8 | jamo | 终声并入已合成的音节，见下 |
| `vert` / `vrt2` | GSUB | 2 | 竖排标点与假名 | 横排字形换成竖排字形（`、` → 上方靠右的 `︑`） |
| `hist` / `ruby` | GSUB | 各 1 | 少量 | 历史假名、注音形态 |
| `locl` | GSUB | 每条语言系统 1–2 | 17,990 个地区造型字形 | 日 / 韩 / 繁中 / 港字造型，见下 |
| `kern` | GPOS | 3（拆成 3 个单子表 lookup） | 881 条显式对 + 2 个 class 矩阵 | 汉字对、以及中文行里夹的拉丁字，见下 |

`locl` 不是按标签抓的：日、韩、中的 `locl` 是同一标签下的不同子集，
必须按 `(script, LangSys)` 取，而且**不能**放进该 script 的默认语言系统——
`hani` 的默认语言系统会把日文造型套到所有汉字上。现在的挂法：

```
GSUB  hani/ZHS  fwid hwid pwid vert vrt2 hist ruby + locl(简体)
      hani/JAN  locl(日文)   hani/KOR  locl(韩文)
      hani/ZHT  locl(繁中)   hani/ZHH  locl(港字)
      kana/JAN  locl(日文)   kana/KOR  locl(韩文)
      hang/KOR  locl(韩文)   hang/JAN  locl(日文)
```

日文与韩文的替代字形几乎完全重合（各约 8,750 个，去重后 9,273 个），
所以两国一起做只多 9,273 个字形，而不是两份 17,500。繁中（`ZHT`，8,111 个目标）
与港字（`ZHH`，7,530 个）跟日韩只重叠 720 个，全并起来是 17,990 个地区造型字形。

**不需要第二个源文件**：思源宋体的 SC face 里本来就带着繁中/港字的全部造型，
只是它们是没有码位的 `glyphNNNNN`（不会被 cmap 引用）。既然名字跟 SC 的基础字形
不同名，替身字形集合直接收进来就行，没有「`uni76F4` 同名不同形」的冲突问题——
那个问题只有把 TC face 也当源、再合并进同一字体时才会出现。逐个字符看，
造型是按字符分开给的：`骨`在 ZHT 下有替换、`直`只在 ZHH 下有（`骨`在港字里走的是
`uni2FBB`，`直`在繁中里就是简体那一笔）。

### 竖排：`vhea`/`vmtx` 与 `vert`

竖排需要两件东西，缺一不可：

1. **竖排度量**。母版阶段把思源的 `vhea`/`vmtx` 直接搬进每个母版；
   西文源没有竖排数据，按「1 em、从上对齐」合成（`tsb = em - yMax`），
   否则浏览器竖排西文会掉到基线以下。
2. **`vert`/`vrt2` 的 GID 映射**。注入时按「源字形 → 码位 → 成品字形」重译。
   源里 44 个竖排字形（`uni02EA`、`uni02EB`、`uni3113` 这类）本身没有码位，
   早先会被整条剪掉；现在它们和半角标点一样进替身字形集合，`vert` 完整可解析。

### IVS（`cmap` format 14）

异体字选择（`葛` + U+FE00 这类）需要 format 14 子表，源里的子表指向源 GID，
在成品里没有意义。`add_ivs()` 用「源字形名 → 临时码位 → 成品字形名」重走一遍
`uvsDict`，只保留两端都存在的序列，写出新的 format 14。

full 版两个选择器都在：U+FE00 有 `U+90CE` → `uniF92C` 与 14 个「用默认字形」的序列，
U+FE01 的 8 个竖排形态各自指向独立字形；cjk-only 只保留 U+FE00（那 8 个竖排形态
属于日/韩造型集，没进 cjk-only）。

### 无码位替身字形怎么进母版

`hwid`/`pwid` 的半角标点和 `tjmo` 的终声在源里**没有码位**（`glyph63079`、
`glyph64309` 这种），按 `cmap` 收字的子集化会把它们静默丢掉，特性就被剪成空壳。
现在的做法是给这批字形在子集阶段分配临时的第 15 平面私用码位
（`0xF0000+`，按字形名排序以免顺序漂移），它们就能走正常的 `cmap` 通路被带进
每个母版；注入完成后再把这些 `cmap` 条目删掉（`drop_fake_codepoints`），
成品里一个私用码位都不留。

**`tjmo`/`vjmo` 的目标在源里是 0 宽度的空轮廓占位字形**（`tjmo` 643 个、`vjmo` 189 个，
全部如此）。它们的作用正是「用空白字形吃掉已经并进音节的那部分」——GSUB 没有删除
语义，只能替换成空白。所以 `jamo 한` 合成成单个 `uniD55C` 之后，终声位不会留下
多余的字形或宽度。

### CJK `kern` 已经注入了：先说清源里到底有什么

早先这一节写的是「做不了」，理由是 `instancer` 会让它抛 `InconsistentGlyphOrder`。
表结构那部分没错，但「22,877 对」这个数字是我把 class 矩阵展开错了——两个
`PairPos` 格式 2 子表的 `Class1Count`×`Class2Count` 是 110×141 和 46×141，
其中 **class 0 的含义是「没有列进 ClassDef 的所有字形」**，而没列进去的正好是
全部汉字。按「行类成员数 × 列类成员数」去数，乘出来是几百万对，纯属虚构。

源里真实的 kerning 只有三块：

| 结构 | 内容 |
|---|---|
| format 1 显式对 | 881 条，其中 **188 条是汉字对汉字**（标点与字距微调）、492 条拉丁对拉丁、117 条汉字后接拉丁 |
| format 2 class 矩阵 110×141 | 2,321 个非零单元，绝大多数是拉丁对拉丁；另有 30 个「任意字形 → 某个拉丁/标点」的单元 |
| format 2 class 矩阵 46×141 | 727 个非零单元，同样的性质 |

也就是说：汉字与汉字之间只有 881 条里的那 188 对，其它都是「中文行里夹的拉丁字」
用的（HarfBuzz 按 run 切脚本，中文段整段是 `hani` run，`latn` 的 kerning 不会进来，
所以这部分不是重复，而是补上了原本缺的那块）。纯拉丁文本走 `latn`，用的是 Anthropic
自己那套 kern，两边不会叠加。

做法：

1. `inject()` 把 `kern` 挂到 `hani`/`kana`/`hang` 三个脚本上，注入时按字形名重映射、
   剪掉目标里不存在的字形、按目标 GID 重排 Coverage；
2. `split_lookup_subtables()` 把源里「一条 lookup 里 3 个子表」拆成**三个各带一个子表
   的 lookup**——`instancer` 的 `_Lookup_PairPos_subtables_flatten` 只会去合并同一
   lookup 里的 PairPos，拆开之后这条路径就走不到了，`InconsistentGlyphOrder` 不再可能；
3. 值里的 `VariationIndex` 仍按 `wght 400` 烘成常数（同一个 `bake_devices`），
   否则 `instancer` 会在源 GDEF 的坐标里查我们字体的索引。

代价是 `GPOS` 多 6 条 lookup、约 0.1 MB。

脚本注册（这是前提条件，少了它特性写了也不生效）：

```
GSUB scripts: DFLT, latn, hani(ZHS/JAN/KOR/ZHT/ZHH), kana(JAN/KOR), hang(KOR/JAN)
GPOS scripts: DFLT, latn, hani(ZHS/JAN/KOR/ZHT/ZHH), kana(JAN/KOR), hang(KOR/JAN)
```

`fwid`/`hwid`/`pwid` 同时注册进 `DFLT` **和 `latn`**：HarfBuzz 把纯标点切成
Common run、纯西文切成 latn run，只挂在 `hani` 下的话这些 run 拿不到特性。
注意这两者是独立的——`DFLT` 只覆盖 Common run，`ABC` 这样的 latn run 必须靠
`latn` 自己那条；漏了 `latn` 时 `fwid ABC` 会静默不生效。

## 逐项实测（HarfBuzz `scripts/check_shaping.py`）

```
palt 『中』      6000 -> 5000  (-0.5 em)
palt （中）      6000 -> 5167
palt 「中」      6000 -> 5000
halt （中）      6000 -> 5000
fwid ABC        4447 -> 6000  (uniFF21/FF22/FF23)
hwid （）        4000 -> 2000  (uniFF08/uniFF09 -> 半角)
jamo 한        -> uniD55C  (单个预合成音节)
hangul 한국어    -> uniD55C uniAD6F uniC5B4
locl 直         zh 18890 | ja 51880 | ko 51880        (JAN/KOR)
locl 骨         zh 28030 | zh-Hant 60007              (ZHT)
locl 直         zh-Hans 18890 | zh-HK 51881           (ZHH)
kern あめ       4060 vs 4000 on, value 60
vert 、。        h [1345,1346] -> v [41038,41039], y 4000
IVS 葛+FE00     [25508] -> [40715]
```

`check_shaping.py` 对这些逐条断言，`vert` 还要求整串的垂直 advance 正好 4000
（两个全宽字），`locl` 要求 `ja`/`ko` 与 `zh-Hans` 解析到不同字形；cjk-only 在
`GSUB` 里没有 JAN/KOR 的 `locl`，这一条按 SKIP 处理而不是 FAIL。

## 已知缺口

| 缺口 | 原因 | 影响 |
|---|---|---|
| cjk-only 无任何 `locl` | 那 17,990 个日韩繁港造型只在 full 里，加进来会让 33.7k 涨到 51.7k | cjk-only 里各地区汉字都是简体造型 |
| cjk-only 无 U+FE01 竖排 IVS | VS2 的目标属于日韩造型集 | 竖排标点仍可由 `vert` 得到 |
| 汉字对汉字的 kern 只有 188 对 | 源里就这么多，思源的字距主要靠 `palt`/`halt` 与统一宽度 | 标点微调有限 |
| `ccmp` 未注入 | 源里是拉丁字母的合成（`E`–`u`），不是假名浊音 | 无影响：假名浊音是预组合码位 |
| 希腊/西里尔 kern 缺 | 那部分字形不在 cjk-only/full 里 | 无所谓 |
| 没有 hinting | 思源本身不带，2000 UPM 下影响很小 | 小字号屏幕上略软 |
| 没有斜体 | `AnthSerifItalic` 与罗马源轮廓点结构不同，插不进同一条轴；做成兄弟文件等于再跑一遍 14 档母版 + varLib | 只有正体 |

## 替身字形这一轮是怎么做的

`build_masters.py` 的 `make_subset()` 除了按 cmap 收码位，还按字形名把
布局特性与 IVS 引用到的无码位字形收进子集，并用临时私用码位（`0xF0000+`）
把它们带过母版与 `varLib`。收集范围是**特性闭包**（替换目标 + contextual
lookup 的输入）再加上 `locl` 的目标并集，每母版 19,719 个字形：
`hwid`/`pwid` 半角标点、`tjmo` 终声、jamo contextual 输入，以及 17,990 个
日/韩/繁/港汉字造型（JAN/KOR 9,273 + ZHT/ZHH 8,717，已去重）。`add_open_type` 注入时用同一份
「字形名 → 临时码位」映射把源字形翻译到成品字形，注入完成后删掉这些 `cmap` 条目。
踩过的坑：`fake_codepoints()` 返回的是 `{字形名: 码位}`，按 `(码位, 名字)` 解包
会让 `dst_cmap.get()` 永远拿到 `None`，于是 `hwid` 又被打回 4 条映射、`tjmo`
报 95 个未映射——脚本不报错，只是静默失效。

第二个坑更隐蔽：往 `hani` 里追加 `ZHT`/`ZHH` 记录时只做了 `append`，`LangSysRecord`
的顺序变成 `ZHS, JAN, KOR, ZHT, ZHH`。规范要求按 tag 升序，HarfBuzz 又是二分查找，
结果 `JAN` 与 `ZHH` 直接找不到——日文和港字造型静默退回简体，日志里全是 PASS。
修法是追加后按 tag 排序，并在 `check_vf` 里断言 `ScriptList` 与每个 script 的
`LangSysRecord` 都是升序。

cjk-only 口径不收集 `locl` 目标（`with_locl=False`），因为那 17,990 个字形是
日/韩/繁/港专用造型，会让 33.7k 的字体涨到 51.7k；代价是 cjk-only 里各地区汉字
都是简体造型。

## 复现

中间产物分三级，任何一步都可以单独重跑，不会叠加：

```powershell
# 1. 母版（full 约 21 分钟 / cjk 约 10 分钟）→ build/masters-full/
python -u scripts\build_masters.py --charset full

# 2. 合成干净基座（full 约 20 分钟）→ build/vf-full-base.ttf
python -u -v scripts\build_vf.py --masters build\masters-full `
    --out build\vf-full-base.ttf --designspace build\full.designspace --no-woff2

# 3. 元数据 + 特性注入 → build/vf-full-meta.ttf → fonts/full/
python -u scripts\add_meta.py --ttf build\vf-full-base.ttf --out build\vf-full-meta.ttf
python -u scripts\add_open_type.py --font build\vf-full-meta.ttf `
    --out fonts\full\ClaudeSerif-VF.ttf `
    --woff2 fonts\full\ClaudeSerif-VF.woff2

# cjk-only 用同一套，只是最后一步加 --no-locl
python -u scripts\add_open_type.py --font build\vf-cjk-meta.ttf `
    --out fonts\cjk-only\ClaudeSerifCJK-VF.ttf `
    --woff2 fonts\cjk-only\ClaudeSerifCJK-VF.woff2 --no-locl

# 4. 校验
python -u scripts\check_vf.py fonts\full\ClaudeSerif-VF.ttf
python -u scripts\check_shaping.py fonts\full\ClaudeSerif-VF.ttf
```

`add_open_type` 现在**只能跑一次**：它把 lookup 追加在表尾、把特性并进已有的
FeatureRecord，重复运行会得到两份 `palt`（宽度被收窄两次）。所以它必须读
`build/` 里的中间产物，不能就地改 `fonts/` 里的成品。