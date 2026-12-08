#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Split a built variable font into unicode-range shards for the web.

One 20 MB WOFF2 makes a page wait for every glyph in the font before it can
paint. The same font split by `unicode-range` lets the browser fetch only the
parts a page actually uses: Latin text pulls ~200-300 KB, a Chinese paragraph
another couple of MB, and the rare-plane CJK blocks only when a page really
shows them.

The shards are ordinary subsets of the same variable font, so every shard keeps
all seven weights and both axes; a page can mix weights freely.

Usage:
    python scripts/build_web_subsets.py --font fonts/full/ClaudeSerif-VF.ttf \
        --outdir fonts/full/web --prefix ClaudeSerif
"""
import argparse
import os
import sys

from fontTools import subset as subsetmod
from fontTools.ttLib import TTFont

# Latin, Greek, Cyrillic, punctuation, currency, arrows, math, box drawing:
# everything west of the CJK blocks.
LATIN = (
    (0x0000, 0x02FF), (0x0300, 0x036F), (0x0370, 0x03FF), (0x0400, 0x052F),
    (0x1AB0, 0x1AFF), (0x1DC0, 0x1DFF), (0x1E00, 0x1EFF), (0x2000, 0x206F),
    (0x2070, 0x209F), (0x20A0, 0x20CF), (0x20D0, 0x20FF), (0x2100, 0x214F),
    (0x2150, 0x218F), (0x2190, 0x21FF), (0x2200, 0x22FF), (0x2300, 0x23FF),
    (0x2460, 0x24FF), (0x2500, 0x257F), (0x25A0, 0x25FF), (0x2600, 0x26FF),
    (0x2776, 0x2793), (0x2E00, 0x2E7F),
)

# CJK punctuation, fullwidth forms, kana, and GB 2312 level 1 (the 3,755 hanzi
# that carry ordinary modern Chinese text).
CJK_COMMON = (
    (0x2E80, 0x2FDF), (0x3000, 0x303F), (0x3040, 0x30FF), (0x3100, 0x312F),
    (0x31A0, 0x31BF), (0x31C0, 0x31EF), (0x31F0, 0x31FF),
    (0xFE10, 0xFE1F), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF),
)


def gb2312_level1():
    """GB 2312 rows 16-55 as Unicode code points (3,755 hanzi).

    Numerically the GB bytes look like a Unicode interval (0xB0A1-0xD7F9), but
    that interval also swallows the whole Hangul syllable block, so the mapping
    has to go through the codec.
    """
    cps = set()
    for hi in range(0xB0, 0xD8):
        for lo in range(0xA1, 0xFF):
            try:
                cps.add(ord(bytes([hi, lo]).decode("gb2312")))
            except UnicodeDecodeError:
                continue
    return cps

HANGUL = (
    (0x1100, 0x11FF), (0x3130, 0x318F), (0xA960, 0xA97F),
    (0xAC00, 0xD7A3), (0xD7B0, 0xD7FF),
)


def in_ranges(cp, ranges):
    return any(lo <= cp <= hi for lo, hi in ranges)


def shard(path, cps, out):
    font = TTFont(path)
    opts = subsetmod.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.glyph_names = False
    opts.legacy_kern = False
    opts.recalc_bounds = False
    # keep the vertical origin and the IVS table reachable
    opts.drop_tables = ["BASE", "MATH", "VORG"]
    subsetter = subsetmod.Subsetter(opts)
    subsetter.populate(unicodes=sorted(cps))
    subsetter.subset(font)
    font.flavor = "woff2"
    font.save(out)
    font.close()
    return os.path.getsize(out)


def css_ranges(cps):
    """Compact `U+4E00-9FFF` description of the code points in a shard."""
    out, start, prev = [], None, None
    for cp in sorted(cps):
        if start is None:
            start = prev = cp
            continue
        if cp == prev + 1:
            prev = cp
            continue
        out.append((start, prev))
        start = prev = cp
    if start is not None:
        out.append((start, prev))
    return ", ".join("U+%X" % a if a == b else "U+%X-%X" % (a, b) for a, b in out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default="fonts/full/ClaudeSerif-VF.ttf")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--prefix", default=None)
    ap.add_argument("--family", default=None,
                    help="default: read name ID 1 from the font")
    ap.add_argument("--style", default=None, choices=["normal", "italic"],
                    help="font-style for the @font-face rules (default: read "
                         "the italic bit from the font)")
    ap.add_argument("--css", default="fonts.css",
                    help="name of the stylesheet written into --outdir; the "
                         "italic set uses fonts-italic.css so it does not "
                         "overwrite the roman rules")
    args = ap.parse_args()

    src = TTFont(args.font)
    family = args.family or src["name"].getDebugName(1)
    is_italic = bool(src["OS/2"].fsSelection & 0b1)
    style = args.style or ("italic" if is_italic else "normal")
    all_cps = set(src.getBestCmap())
    src.close()

    if args.outdir is None:
        args.outdir = os.path.join(os.path.dirname(args.font), "web")
    if args.prefix is None:
        args.prefix = os.path.splitext(os.path.basename(args.font))[0]
    os.makedirs(args.outdir, exist_ok=True)

    latin = {cp for cp in all_cps if in_ranges(cp, LATIN)}
    common = {cp for cp in all_cps
              if in_ranges(cp, CJK_COMMON) or cp in gb2312_level1()} - latin
    hangul = {cp for cp in all_cps if in_ranges(cp, HANGUL)} - latin - common
    rest = all_cps - latin - common - hangul
    parts = [("latin", latin), ("cjk-common", common),
             ("hangul", hangul), ("cjk-ext", rest)]

    rules = []
    for name, cps in parts:
        if not cps:
            print("%-12s empty, skipped" % name)
            continue
        out = os.path.join(args.outdir, "%s-%s.woff2" % (args.prefix, name))
        size = shard(args.font, cps, out)
        print("%-12s %6d cps  %6.2f MB  %s"
              % (name, len(cps), size / 1048576, os.path.basename(out)))
        rules.append((name, cps))

    css = ["/* %s %s — unicode-range shards of %s */"
           % (family, style, os.path.basename(args.font))]
    for name, cps in rules:
        css.append("@font-face {")
        css.append('  font-family: "%s";' % family)
        css.append('  src: url("%s-%s.woff2") format("woff2");'
                   % (args.prefix, name))
        css.append("  font-weight: 300 900;")
        css.append("  font-style: %s;" % style)
        css.append("  font-display: swap;")
        css.append("  unicode-range: %s;" % css_ranges(cps))
        css.append("}")
    path = os.path.join(args.outdir, args.css)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(css) + "\n")
    print("\nwrote %s  (%d @font-face blocks)" % (path, len(rules)))
    return 0


if __name__ == "__main__":
    sys.exit(main())