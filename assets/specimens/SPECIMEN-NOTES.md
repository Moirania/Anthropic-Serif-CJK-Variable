# Anthropic Serif CJK Variable · 校样说明 REV.1

## 风格规矩（沿用 Extension REV.3）

- 纸 #F6F1E6 / 墨 #23211C / 朱红 #B24A3E / 灰 #746E61 / 线 #D6CDBB / 反白底 #1A1916
- 1px 硬直角线分区，四角方形裁切标记，左对齐，边距 80，大留白
- 编号 00–09 如技术图册；朱红只做基线、刻度、编号竖条、引线、落款
- 06 千字文区零竖网格、零横网格（像素级自检：浅竖线列 0、浅横线行 0）
- 行距按字号 ×1.45；信息性小字不小于 18px；400px 字腔与收笔引线；200px 对照带
- 反白区含 10 / 12 px 深底真渲染，另出 ×4 放大单图
- 禁止：圆角玻璃拟态、渐变大按钮、三栏功能介绍、emoji、装饰粒子

## 字形来源（全部真轮廓）

| 部分 | 来源 | 说明 |
|---|---|---|
| 西文字重阶梯 | `AnthropicSerif-Romans.woff2` 可变源 | fontTools `varLib.instancer` 实例化 wght 300–800 |
| 西文 opsz 对照 | 同上 | 实例化 opsz 16 / 48，wght 固定 400 |
| wght 900 西文 | `AnthropicSerif-Black.ttf` 静态实例 | 源轴上限 800，成品 900 由母版外推，样张以源字重示意 |
| 中文各字重 | Noto Serif CJK SC TTC（SC face, fontNumber=2） | Light / Regular / Medium / SemiBold / Bold / Black |
| 05 稀疏母版 | 同上 300 / 400 / 900 | 对应成品的三档真实汉字母版 |

成品 VF 的汉字只在 300 / 400 / 900 留真实轮廓，中间档由 `gvar` 插值；
本样张的中文中间档以同源静态字重排印，不是 VF 实例化，已在 03 区注明。

## 版面

00 页眉 / 01 A 与文同基线 / 02 两根轴与七刻度轴尺 / 03 wght 300–900 阶梯 /
04 opsz 16–48 对照与中文不变 / 05 稀疏母版 / 06 千字文 40 字零网格 /
07 400px 字腔收笔与 200px 对照 / 08 反白 / 08B 深底小字 ×4 /
09 两家族与 Release v1.0 六附件 / COLOPHON 页脚。

## 数据口径

取自 `kelsuita/claude-serif` v1.0 README：cjk-only 33,669 字形 / 31,669 码位、
full 63,334 / 43,497；GSUB/GPOS 50/22 与 68/22；2000 UPM；默认实例 400；
IUP 容差 2.0、最差轮廓偏差 0.2% em；full 版 gvar 35.1 MB。

授权按字形来源拆分：汉字与 CJK 部分 SIL OFL 1.1；拉丁字形为
Anthropic Serif Web Text，专有，© Anthropic, PBC。含专有轮廓，商用前自行核实。

## 复现

`make_specimen.py` 与校样同放于本目录，依赖 `fonttools brotli Pillow numpy`。
脚本里的 `LAT_DIR`、`STATIC_DIR` 与 `TTC` 是出图那日的本机路径：需自备
`AnthropicSerif-Romans.woff2`（可变西文源）、七档静态 TTF 与 Noto Serif CJK SC
各字重 TTC，按自己的目录改过路径再运行：

```bash
python3 make_specimen.py
```

产物落在 `out/`：完整 PNG、手机 JPG、深底小字放大单图、两段原尺寸分图。
自备的西文源属专有字体，不随本仓库分发；请先确认你有权使用。
