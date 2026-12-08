# 本轮记录：繁中/港造型 + CJK `kern`（已完成）

> 这一轮加的是地区造型（`locl` ZHT/ZHH）与中文 `kern`。全部校验通过，中途抓到一个
> 会让语言系统静默失效的排序 bug，写在第三节。

## 实际结果

| 指标 | 上一版 full | 现在 full | 现在 cjk-only |
|---|---|---|---|
| 字形 / 码位 | 54,665 / 43,497 | **63,334 / 43,497** | 33,669 / 31,669 |
| `gvar` | 31.5 MB | **35.1 MB（50%）** | 17.9 MB |
| 轮廓 `glyf` | 29.8 MB | 33.1 MB | 16.4 MB |
| TTF | 59.9 MB | **69.9 MB** | **33.6 MB** |
| WOFF2 | 25.3 MB | **30.5 MB** | **17.0 MB** |
| 替身字形 | 11,109 | **19,719** | 无（`--no-locl`） |
| GSUB / GPOS lookup | 66 / 16 | **68 / 22** | 50 / 22 |
| 汉字 gvar 元组 | 2 | 2 | 2 |
| 西文 gvar 元组 | 13 | 13 | 13 |
| 竖排 | `vhea`/`vmtx` + `vert`/`vrt2` + `vpal`/`vhal` | 同 | 同 |
| 地区造型 | `locl` JAN/KOR | 再加 **ZHT/ZHH** | 无（刻意） |
| IVS | VS1 + VS2 | VS1 + VS2 | 仅 VS1 |

校验：`check_vf` PASS、`check_shaping` PASS。实测：

- `locl 骨` 简体 `28030` → 繁中 `60007`（ZHT）
- `locl 直` 简体 `18890` → 港字 `51881`、日韩 `51880`（ZHH / JAN·KOR）
- `kern U+3047+U+30E1` 4060 vs 4000

耗时：母版 14 档约 45 分钟（单路，含稠密档 4 分钟/档），`varLib.build`（63,334 字形）
**23.7 分钟**，注入 5.3 分钟，`check_vf` 1.9 分钟。

## 一、繁中/港造型（`locl` ZHT/ZHH）

源文件里本来就有：思源宋体 SC 的 `GSUB` 已经带 `ZHT`（8,111）与 `ZHH`（7,530）两个
语言系统的 `locl`，目标是 `glyphNNNNN` 形式的无名替身，与 JAN/KOR 的目标只重叠 720 个。
所以不需要再下一份 TC face，也不需要给 `uni76F4` 改名——替身按字形名注入，
SC 基础字形不受影响。

代价就是体积：替身集合从 11,109 涨到 19,719（+8,610 个轮廓），full 从 59.9 MB 到 69.9 MB。
这是「每个地区造型都留一份轮廓」的必然账单。

## 二、CJK `kern`

之前按「未列类 = 全部汉字」展开出来的 22,877 对是假数。真实结构：

- 一个 format 1 的显式对 lookup：**881 条 PairPos**，其中 188 条是汉字对汉字
- 两个 class 矩阵：110×141 与 46×141，覆盖「拉丁字排在中文行里」的间距

三个子表如果直接摊平成一个 lookup，`instancer` 会抛 `InconsistentGlyphOrder`。
做法是拆成三个单子表 lookup、各自按目标 GID 重排 PairSet，注入后体积只涨约 0.1 MB。

## 三、LangSysRecord 排序：一个静默失效的坑

`ensure_script()` 往 `hani` 里追加 `ZHT`、`ZHH` 记录时只是 `append`，最终顺序是
`ZHS, JAN, KOR, ZHT, ZHH`。OpenType 规范要求 `LangSysRecord` 按 tag 升序排列，
HarfBuzz 是**二分查找**：

- 找到的：`KOR`、`ZHT`（恰好落在二分路径上）
- 找不到的：`JAN`、`ZHH`——日文和港字造型完全失效，而且**不报错**

表现是 `check_shaping` 里 `locl 直 zh/ja/ko` 的 `ja` 与简体同形、`zh-HK` 与简体同形，
而 `ko`、`zh-Hant` 正常。用「把 JAN 记录移到数组最前」的实验可以直接证实是位置问题。

修法：`ensure_script()` 追加后按 tag 排序 `LangSysRecord`，`inject()` 收尾时排序
`ScriptList`。`check_vf` 里加了一条断言，要求 `ScriptList` 与每个 script 的
`LangSysRecord` 都必须是升序——这类错误以后再出现会直接 FAIL，不会静默。

## 四、Web 分片

四块照旧：latin 563 码位、cjk-common 4,727、hangul 11,623、cjk-ext 26,584，
并集仍是 43,497 个码位（没有随字形数增长，新增的全是替身，不给码位）。
体积 0.22 / 3.87 / 3.46 / 23.0 MB（cjk-common 与 cjk-ext 比上一版大，
因为每块都带上了新的 `locl`/`kern` 查找表；这些表在建子集时不会被裁掉）。

## 五、体积账

+10 MB 全部来自地区造型轮廓：`glyf` +3.3 MB、`gvar` +3.6 MB，其余是 `hmtx`/`vmtx`/
`post` 等随字形数增长的索引表，以及另外 3,000 条 kern 相关记录。cjk-only 不受影响
（`--no-locl`，33.6 MB 不变）。

## 六、仍然开放

- **跨软件实测**：所有验证都在 HarfBuzz + fontTools 层。InDesign 的标点挤压默认关闭、
  Word/Figma/Safari 对 VF 的处理各有差异，这一项没做。
- **hinting**：两个源都没有指令，VF 上给中间字重加指令也不成立，决定不做。
- **斜体**：罗马/斜体的西文轮廓点结构不同，插不进同一条轴，做成兄弟文件等于再跑
  一遍 14 档母版 + varLib，放弃。
- 希腊/西里尔/拉丁扩展 C/D/E/阿拉伯等仍缺失，回退系统字体。