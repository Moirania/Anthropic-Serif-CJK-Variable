# v1.0 — Claude Serif 可变字体

两个文件，家族名分开，可以同时安装：

| 文件 | 家族名 | 字形 / 码位 | TTF | WOFF2 |
|---|---|---|---|---|
| `ClaudeSerif-VF` | Claude Serif | 63,334 / 43,497 | 69.9 MB | 30.5 MB |
| `ClaudeSerifCJK-VF` | Claude Serif CJK | 33,669 / 31,669 | 33.6 MB | 17.0 MB |

`claude-serif-web.zip` 是 full 版的 Web 分片：latin / cjk-common / hangul / cjk-ext
四块 `unicode-range` 字体加 `fonts.css`，中文首屏只拉 latin + cjk-common。

## 变量轴

- `wght` 300 – 900，默认 400
- `opsz` 16 – 48，默认 16（仅西文）

## 包含

- 汉字（URO + 扩展 A–I）、假名、韩文 11,172 音节 + Jamo、注音、部首、兼容表意
- 竖排：`vhea`/`vmtx` + `vert`/`vrt2` + `vpal`/`vhal`
- 标点挤压：`palt`/`halt`，全/半角：`fwid`/`hwid`/`pwid`
- 地区造型：`locl` 日（JAN）韩（KOR）繁中（ZHT）港（ZHH），17,990 个替身字形
- IVS：VS1 + VS2（`cmap` format 14）
- CJK `kern`：881 条显式对（含 188 对汉字对汉字）+ 两个 class 矩阵

## 校验

`check_vf`：真跑 `instancer` 实例化 300/400/900 × opsz、查 `fvar`/`STAT`/`hmtx`/`vmtx`、
`locl` 四个语言系统的注册、`ScriptList` 与 `LangSysRecord` 排序。
`check_shaping`：HarfBuzz 逐条断言 `palt`/`halt`/`fwid`/`hwid`/竖排/IVS/`locl`/`kern`。

两版均 PASS。

## 已知限制

- 没有 hinting（两个源都不带指令；VF 中间字重上加指令也不成立）
- 没有斜体，没有希腊/西里尔/拉丁扩展 C/D/E/阿拉伯等，回退系统字体
- `ClaudeSerifCJK-VF` 不含日韩繁港造型，日文/韩文页面请用 full 版
- 补字 U+2A00B 为单轮廓，不随字重变化
- 只在 HarfBuzz + fontTools 层验证过，未做 InDesign/Word/Figma/Safari 实测

## 授权

西文轮廓来自 Anthropic Serif Web Text（专有），中文、假名、韩文来自
Noto Serif CJK SC（OFL 1.1）。仅供个人与内部使用，请勿再分发字体文件。