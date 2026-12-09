#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Anthropic Serif CJK Variable · 字体校样 REV.1

沿用 Serif CJK Extension REV.3 的印刷校样语言：米白纸底、墨黑字、朱红 1px 硬线、
四角方形裁切标记、左对齐、大留白、编号 00-09、colophon 页脚。
无圆角玻璃拟态、渐变大按钮、三栏功能介绍、emoji、浅竖网格。

字形来源（全部真轮廓，非图片拼贴）：
  西文  AnthropicSerif-Romans.woff2 可变源，用 fontTools varLib.instancer
        实例化 wght 300..800 与 opsz 16/32/48
  中文  Noto Serif CJK SC 各字重 TTC 的 SC face（fontNumber=2）
  900   成品轴由稀疏母版外推，本样张以 Black 源母版示意
"""
import math
import os
import re

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out")
os.makedirs(OUT, exist_ok=True)

W = 1600
M = 80                      # 左右边距，全线对齐
CW = W - 2 * M

PAPER = (246, 241, 230)
INK = (35, 33, 28)
RED = (178, 74, 62)
GREY = (116, 110, 97)
LINE = (214, 205, 187)
FAINT = (231, 224, 208)
DARK = (26, 25, 22)
WHITE = (248, 244, 236)

LAT_DIR = os.path.join(ROOT, "inst")
STATIC_DIR = os.path.join(ROOT, "fonts")
TTC = {
    300: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Light.ttc",
    400: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    500: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Medium.ttc",
    600: "/usr/share/fonts/opentype/noto/NotoSerifCJK-SemiBold.ttc",
    700: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    800: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    900: "/usr/share/fonts/opentype/noto/NotoSerifCJK-Black.ttc",
}
LAT_STATIC = {
    300: os.path.join(STATIC_DIR, "AnthropicSerif-Light.ttf"),
    400: os.path.join(LAT_DIR, "L-w400.ttf"),
    500: os.path.join(LAT_DIR, "L-w500.ttf"),
    600: os.path.join(LAT_DIR, "L-w600.ttf"),
    700: os.path.join(LAT_DIR, "L-w700.ttf"),
    800: os.path.join(LAT_DIR, "L-w800.ttf"),
    900: os.path.join(STATIC_DIR, "AnthropicSerif-Black.ttf"),
}
OPSZ = {16: os.path.join(LAT_DIR, "opsz16.ttf"),
        32: os.path.join(LAT_DIR, "opsz32.ttf"),
        48: os.path.join(LAT_DIR, "opsz48.ttf")}

# ---------------------------------------------------------------- 字体缓存
_fc = {}


def F(path, size, index=0):
    k = (path, size, index)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(path, size, index=index)
    return _fc[k]


def lat(w, size):
    return F(LAT_STATIC[w], size)


def han(w, size):
    return F(TTC[w], size, index=2)


def is_han(ch):
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF
            or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF
            or 0x20000 <= o)


def font_for(ch, w, size, opsz=None):
    if is_han(ch):
        return han(w, size)
    if opsz is not None:
        return F(OPSZ[opsz], size)
    return lat(w, size)


# ---------------------------------------------------------------- 基线校准
def ink_bottom(font, ch="A"):
    """用大字测墨迹底缘相对 anchor='ls' 基线的偏移，用来对齐两套 UPM。"""
    img = Image.new("L", (600, 600), 0)
    d = ImageDraw.Draw(img)
    d.text((100, 400), ch, font=font, fill=255, anchor="ls")
    bb = img.getbbox()
    return bb[3] - 400 if bb else 0


def baseline_offset(w, size):
    """中文相对西文的 y 补偿（像素），只算一次并缓存。"""
    key = ("off", w, size)
    if key in _fc:
        return _fc[key]
    a = ink_bottom(lat(w, size), "A")
    b = ink_bottom(han(w, size), "文")
    v = a - b
    _fc[key] = v
    return v


def mixed(d, x, y, text, w, size, color=INK, opsz=None, tracking=0.0, alpha=255):
    """逐字混排：西文走可变实例，中文走对应源字重；统一落在 y 这条基线上。"""
    off = baseline_offset(w, size)
    cur = x
    for ch in text:
        f = font_for(ch, w, size, opsz)
        dy = off if is_han(ch) else 0
        col = color if alpha == 255 else tuple(int(c * alpha / 255 + p * (1 - alpha / 255))
                                               for c, p in zip(color, PAPER))
        d.text((cur, y + dy), ch, font=f, fill=col, anchor="ls")
        cur += f.getlength(ch) + tracking * size
    return cur


def latin(d, x, y, text, w, size, color=INK, opsz=None, tracking=0.0):
    f = F(OPSZ[opsz], size) if opsz is not None else lat(w, size)
    cur = x
    for ch in text:
        d.text((cur, y), ch, font=f, fill=color, anchor="ls")
        cur += f.getlength(ch) + tracking * size
    return cur


def han_only(d, x, y, text, w, size, color=INK, tracking=0.0):
    f = han(w, size)
    cur = x
    for ch in text:
        d.text((cur, y), ch, font=f, fill=color, anchor="ls")
        cur += f.getlength(ch) + tracking * size
    return cur


# ---------------------------------------------------------------- 纸底与框
def paper(h):
    import numpy as np
    rng = np.random.default_rng(7)
    n = rng.normal(0, 1.8, (h, W)).astype(np.int16)
    for yy in range(0, h, 6):
        n[yy:yy + 1, :] -= 1
    a = np.empty((h, W, 3), dtype=np.uint8)
    for c, v in enumerate(PAPER):
        a[:, :, c] = np.clip(v + n, 0, 255).astype(np.uint8)
    return Image.fromarray(a, "RGB")


def crop_marks(d, y0, y1):
    """四角方形裁切标记，1px 硬线。"""
    for x in (M - 18, W - M + 18):
        sx = 1 if x < W / 2 else -1
        for y, sy in ((y0, 1), (y1, -1)):
            d.line([(x, y), (x + sx * 18, y)], fill=LINE, width=1)
            d.line([(x, y), (x, y + sy * 18)], fill=LINE, width=1)


def rule(d, y, x1=M, x2=W - M, color=LINE, width=1):
    d.line([(x1, y), (x2, y)], fill=color, width=width)


def label(d, num, title, sub, y):
    """01 UPPERCASE / A-Z 与右侧小字，朱红竖条做标记。"""
    d.rectangle([M, y - 15, M + 3, y + 3], fill=RED)
    mixed(d, M + 14, y, "%02d  %s" % (num, title), 400, 20, INK)
    fs = F(LAT_STATIC[400], 17)
    d.text((W - M, y), sub, font=fs, fill=GREY, anchor="rs")


def red_sq(d, x, y, s=8):
    d.rectangle([x, y, x + s, y + s], fill=RED)

def note(d, x, y, text, size=18, color=GREY, w=400):
    """校样小字：逐字分派中西文轮廓，绝不把中文交给西文字体。"""
    return mixed(d, x, y, text, w, size, color)


# ---------------------------------------------------------------- 版面
H = 4980
img = paper(H)
d = ImageDraw.Draw(img)

# ---------- 00 页眉 ----------
y = 62
d.text((M, y), "SERIF CJK VARIABLE", font=F(LAT_STATIC[700], 19), fill=INK, anchor="ls")
d.text((W - M, y), "TYPE SPECIMEN  /  VARIABLE BUILD  /  REV.1  /  2026-12-09",
       font=F(LAT_STATIC[400], 19), fill=RED, anchor="rs")
rule(d, y + 22)
d.rectangle([M - 1, y + 42, W - M + 1, y + 160], outline=LINE, width=1)
d.text((M + 18, y + 92), "Anthropic Serif CJK Variable",
       font=F(LAT_STATIC[400], 62), fill=INK, anchor="ls")
d.text((M + 20, y + 138),
       "Variable  ·  wght 300–900  ·  opsz 16–48  ·  Version 1.000  ·  2026-12-09",
       font=F(LAT_STATIC[400], 22), fill=GREY, anchor="ls")
rule(d, y + 176)

# ---------- 01 主视觉：A 与 文 同基线 ----------
top = y + 200
base = top + 400
mixed(d, M + 40, base, "A", 400, 430)
mixed(d, M + 530, base, "文", 400, 430)
rule(d, base, M, W - M, RED, 2)
d.text((M + 1050, top + 130), "U+0041   /   U+6587",
       font=F(LAT_STATIC[400], 20), fill=GREY, anchor="ls")
d.text((M + 1050, top + 170), "SHARED BASELINE",
       font=F(LAT_STATIC[400], 20), fill=GREY, anchor="ls")
d.text((M + 1050, top + 210), "2000 UPM  ·  FULL-WIDTH 1EM",
       font=F(LAT_STATIC[400], 20), fill=GREY, anchor="ls")
mixed(d, W - M - 150, base - 18, "A 与文", 400, 26, RED)

# ---------- 02 两根轴 ----------
y2 = base + 60
label(d, 2, "AXES  /  TWO VARIABLE AXES", "wght 300-900   opsz 16-48", y2)
rule(d, y2 + 24)
rows = [
    ("wght", "300 – 900", "400", "中西文同步", "汉字稀疏母版 300 / 400 / 900，中间由 gvar 插值"),
    ("opsz", "16 – 48", "16", "仅西文", "中文源没有光学尺寸母版，标题字号仍为正文字形"),
]
yy = y2 + 58
for tag, rng, default, scope, desc in rows:
    d.text((M + 10, yy), tag, font=F(LAT_STATIC[700], 30), fill=INK, anchor="ls")
    d.text((M + 190, yy), rng, font=F(LAT_STATIC[400], 28), fill=INK, anchor="ls")
    d.text((M + 430, yy), "default " + default, font=F(LAT_STATIC[400], 22), fill=GREY, anchor="ls")
    d.text((M + 700, yy), scope, font=han(400, 25), fill=RED, anchor="ls")
    note(d, M + 190, yy + 30, desc, 18)
    rule(d, yy + 48, color=FAINT)
    yy += 86
# 轴尺：七个刻度，每个刻点一枚真实实例化 A
axis_y = yy + 26
rule(d, axis_y, M + 20, W - M - 20, LINE, 2)
weights = [300, 400, 500, 600, 700, 800, 900]
for i, w in enumerate(weights):
    x = M + 60 + i * 214
    d.line([(x, axis_y - 9), (x, axis_y + 9)], fill=RED, width=2)
    latin(d, x - 24, axis_y - 22, "A", w, 76)
    d.text((x, axis_y + 34), str(w), font=F(LAT_STATIC[400], 20), fill=INK, anchor="ms")

# ---------- 03 字重阶梯 ----------
y3 = axis_y + 100
label(d, 3, "WEIGHT LADDER  /  wght 300 – 900", "leading = 1.45 x size", y3)
rule(d, y3 + 24)
yy = y3 + 66
SAMPLE = "Typography 字体校样 2026"
for w in weights:
    sz = 52
    red_sq(d, M + 4, yy - 14, 7)
    d.text((M + 26, yy), str(w), font=F(LAT_STATIC[700], 24), fill=RED, anchor="ls")
    mixed(d, M + 130, yy, SAMPLE, w, sz)
    d.text((W - M, yy), "opsz 16", font=F(LAT_STATIC[400], 18), fill=GREY, anchor="rs")
    rule(d, yy + 18, color=FAINT)
    yy += int(sz * 1.45)
note(d, M, yy + 14,
      "西文由可变源实例化；中文以同源静态字重母版排印，成品中间档由 gvar 插值。900 为稀疏母版外推。", 18)
y4 = yy + 58

# ---------- 04 光学尺寸 ----------
label(d, 4, "OPTICAL SIZE  /  opsz 16 – 48", "Latin only  ·  CJK unchanged", y4)
rule(d, y4 + 24)
colw = CW // 2
midx = M + colw
d.line([(midx, y4 + 40), (midx, y4 + 312)], fill=LINE, width=1)
for k, o in enumerate((16, 48)):
    x = M + 20 + k * colw
    d.text((x, y4 + 62), "opsz %d" % o, font=F(LAT_STATIC[700], 26), fill=RED, anchor="ls")
    d.text((x, y4 + 110), "Hamburgefonts & figures 2026",
           font=F(OPSZ[o], 46), fill=INK, anchor="ls")
    d.text((x, y4 + 148), "Hamburgefonts & figures 2026",
           font=F(OPSZ[o], 27), fill=INK, anchor="ls")
    d.text((x, y4 + 188), "wght 400  ·  same size  ·  different optical setting",
           font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
# 中文不随 opsz 变化：两枚同尺寸「永」
cx = midx - 150
note(d, M + 20, y4 + 242, "CJK 不随 opsz 变化", 20)
for k, o in enumerate((16, 48)):
    x = cx + k * 240
    han_only(d, x, y4 + 304, "永", 400, 74)
    d.text((x + 92, y4 + 280), "opsz %d" % o, font=F(LAT_STATIC[400], 18), fill=RED, anchor="ls")
rule(d, y4 + 334)
y5 = y4 + 362

# ---------- 05 稀疏母版 ----------
label(d, 5, "SPARSE MASTERS  /  THREE CJK MASTERS", "IUP tolerance 2.0  ·  worst 0.2% em", y5)
rule(d, y5 + 24)
for i, w in enumerate((300, 400, 900)):
    x = M + 40 + i * 470
    d.text((x, y5 + 40), "wght %d" % w, font=F(LAT_STATIC[700], 26), fill=RED, anchor="ls")
    note(d, x + 190, y5 + 40, "源母版 · 真实轮廓", 19)
    han_only(d, x, y5 + 286, "文", w, 250)
    d.line([(x, y5 + 316), (x + 300, y5 + 316)], fill=LINE, width=1)
note(d, M, y5 + 372,
      "汉字只在 300 / 400 / 900 三档保留真实轮廓，故中文字形仅 2 个变体元组；西文随 wght × opsz 有 13 个。", 19)
note(d, M, y5 + 402, "gvar 增量按 IUP 容差 2.0 压缩，约留一半点位；full 版 gvar 35.1 MB，轮廓本身约 33 MB。", 19)
y6 = y5 + 440

# ---------- 06 千字文 40 字，零网格 ----------
label(d, 6, "CJK COMMON GLYPHS  /  QIANZIWEN", "opening 40 characters  ·  NO GRID", y6)
rule(d, y6 + 24)
Q = "天地玄黄宇宙洪荒日月盈昃辰宿列张寒来暑往秋收冬藏闰余成岁律吕调阳云腾致雨露结为霜"
cellw, cellh = 178, 118
for i, ch in enumerate(Q):
    cx = M + 14 + (i % 8) * cellw
    cy = y6 + 84 + (i // 8) * cellh
    han_only(d, cx, cy, ch, 400, 76)
note(d, M, y6 + 84 + 5 * cellh + 8,
      "八字一列，共五列；区内无竖线、无横线、无网格，只留字。", 18)
y7 = y6 + 84 + 5 * cellh + 50

# ---------- 07 字腔与收笔 ----------
label(d, 7, "GLYPH DETAIL  /  400 PX", "counter & terminal", y7)
rule(d, y7 + 24)
han_only(d, M + 40, y7 + 400, "日", 400, 400)
# 引线：两个字腔
for (x0, yy0, x1, yy1, tx, ty, txt) in [
    (M + 120, y7 + 110, M + 20, y7 + 60, M - 20, y7 + 52, "COUNTER I / 字腔 I"),
    (M + 120, y7 + 290, M + 20, y7 + 350, M - 20, y7 + 342, "COUNTER II / 字腔 II"),
]:
    d.line([(x0, yy0), (x1, yy1)], fill=RED, width=1)
    note(d, max(M, tx + 300), ty, txt, 18, RED)
# 「一」起笔与收笔
han_only(d, M + 720, y7 + 400, "一", 400, 400)
d.line([(M + 760, y7 + 392), (M + 660, y7 + 330)], fill=RED, width=1)
note(d, M + 680, y7 + 320, "ENTRY / 起笔", 18, RED)
d.line([(M + 1080, y7 + 392), (M + 1190, y7 + 330)], fill=RED, width=1)
note(d, M + 1080, y7 + 320, "TERMINAL / 收笔", 18, RED)
rule(d, y7 + 430, color=FAINT)
d.text((M, y7 + 458), "200 PX  /  SCALE REFERENCE", font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
mixed(d, M + 20, y7 + 640, "A 文 日 一", 400, 200)
y8 = y7 + 690

# ---------- 08 反白 ----------
label(d, 8, "REVERSED  /  反白", "same outlines  ·  no optical substitute", y8)
rule(d, y8 + 24)
rx0, ry0, rx1, ry1 = M, y8 + 46, W - M, y8 + 350
d.rectangle([rx0, ry0, rx1, ry1], fill=DARK)
mixed(ImageDraw.Draw(img), rx0 + 40, ry0 + 190, "A  文", 400, 170, WHITE)
for i, (txt, sz) in enumerate([
    ("Typography 字体校样 2026", 46),
    ("The quick brown fox jumps over the lazy dog  0123456789", 27),
    ("Typography is what language looks like. 排版是语言看起来的样子。", 27),
]):
    mixed(ImageDraw.Draw(img), rx0 + 520, ry0 + 92 + i * 66, txt, 400, sz, WHITE)
# 深底小字 10 / 12
for i, sz in enumerate((10, 12)):
    mixed(ImageDraw.Draw(img), rx0 + 40, ry0 + 240 + i * 36,
          "Typography 字体校样 2026  ·  %d PX" % sz, 400, sz, WHITE)
y9 = ry1 + 40

# ---------- 09 两位小朋友与发布包 ----------
label(d, 9, "TWO FAMILIES  /  RELEASE v1.0", "six assets  ·  SHA256 verified", y9)
rule(d, y9 + 24)
fams = [
    ("Claude Serif CJK", "cjk-only", "33,669 glyphs  /  31,669 codepoints",
     "TTF 33.6 MB  ·  WOFF2 17.0 MB  ·  GSUB 50 / GPOS 22"),
    ("Claude Serif", "full", "63,334 glyphs  /  43,497 codepoints",
     "TTF 69.9 MB  ·  WOFF2 30.5 MB  ·  GSUB 68 / GPOS 22"),
]
yy = y9 + 62
for name, tag, cov, size in fams:
    d.text((M + 10, yy), name, font=F(LAT_STATIC[700], 32), fill=INK, anchor="ls")
    d.text((M + 420, yy), tag, font=F(LAT_STATIC[400], 22), fill=RED, anchor="ls")
    d.text((M + 620, yy), cov, font=F(LAT_STATIC[400], 21), fill=GREY, anchor="ls")
    d.text((M + 10, yy + 36), size, font=F(LAT_STATIC[400], 19), fill=GREY, anchor="ls")
    rule(d, yy + 56, color=FAINT)
    yy += 84
d.text((M + 10, yy + 6), "Release v1.0", font=F(LAT_STATIC[700], 24), fill=INK, anchor="ls")
d.text((M + 230, yy + 6),
       "ClaudeSerif-VF.ttf / .woff2  ·  ClaudeSerifCJK-VF.ttf / .woff2  ·  claude-serif-web.zip  ·  SHA256SUMS.txt",
       font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
note(d, M + 10, yy + 42,
      "汉字与 CJK 部分依 SIL OFL 1.1；拉丁字形为 Anthropic Serif Web Text，专有，© Anthropic, PBC。", 18)
note(d, M + 10, yy + 74,
      "含专有西文轮廓，公开再分发与商用前请自行核实权利来源。上游 kelsuita/claude-serif，本仓同步其 v1.0 附件。", 18)

# ---------- COLOPHON ----------
foot = H - 150
rule(d, foot - 26)
d.text((M, foot), "Anthropic Serif CJK Variable  ·  Version 1.000  ·  2026-12-09  ·  2000 UPM  ·  63,334 glyphs (full)",
       font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
d.text((M, foot + 28), "GSUB 68 / GPOS 22  ·  vhea / vmtx  ·  palt / halt / vert / vrt2 / locl  ·  SIL OFL 1.1 (CJK)",
       font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
d.text((M, foot + 56), "Source only rebuild  ·  github.com/Moirania/Anthropic-Serif-CJK-Variable",
       font=F(LAT_STATIC[400], 18), fill=GREY, anchor="ls")
d.text((W - M, foot + 56), "PRODUCTION BUILD", font=F(LAT_STATIC[400], 18), fill=RED, anchor="rs")
crop_marks(d, 46, H - 46)

# ---------------------------------------------------------------- 输出
full_png = os.path.join(OUT, "variable-specimen-REV1.png")
img.save(full_png, optimize=True)
print("full", img.size, os.path.getsize(full_png) // 1024, "KB")

# 手机缩略
mobile = img.resize((W // 2, H // 2), Image.LANCZOS)
mobile_jpg = os.path.join(OUT, "variable-specimen-REV1-mobile.jpg")
mobile.save(mobile_jpg, quality=88, subsampling=0)
print("mobile", mobile.size, os.path.getsize(mobile_jpg) // 1024, "KB")

# 深底小字 ×4 放大单图（真渲染后放大，不换字号）
band = img.crop((rx0 + 20, ry0 + 218, rx0 + 700, ry1 - 10))
strip = band.resize((band.width * 4, band.height * 4), Image.LANCZOS)
small = Image.new("RGB", (1600, 620), DARK)
small.paste(strip, (40, 180))
sd = ImageDraw.Draw(small)
sd.text((40, 52), "08B  SMALL TEXT ON DARK  /  10 PX · 12 PX  /  x4 ENLARGEMENT",
        font=F(LAT_STATIC[700], 28), fill=RED, anchor="ls")
note(sd, 40, 100, "同一套轮廓，真渲染后放大；不是换大字号重写。", 22, WHITE)
sd.line([(40, 142), (1560, 142)], fill=(88, 84, 76), width=1)
# 右侧给出原始 10 / 12 px 对照，不放大
note(sd, 900, 200, "ORIGINAL SIZE  /  原尺寸", 20, GREY)
for i, sz in enumerate((10, 12)):
    mixed(sd, 900, 260 + i * 90, "Typography 字体校样 2026  ·  %d PX" % sz,
          400, sz, WHITE)
small_png = os.path.join(OUT, "variable-specimen-REV1-dark-small.png")
small.save(small_png, optimize=True)
print("dark small", small.size, os.path.getsize(small_png) // 1024, "KB")

# 上半 / 下半两段原尺寸分图，便于手机看细节
half = H // 2
for i, (a, b) in enumerate(((0, half), (half, H))):
    seg = img.crop((0, a, W, b))
    p = os.path.join(OUT, "variable-specimen-REV1-part%d.png" % (i + 1))
    seg.save(p, optimize=True)
    print("part", i + 1, seg.size, os.path.getsize(p) // 1024, "KB")
