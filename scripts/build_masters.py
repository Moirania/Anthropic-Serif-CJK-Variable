#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 1: build the interpolation masters for the variable CJK font.

Grid (read from the sources' real gvar regions, see probe_axes.py):
    wght in {300, 400, 500, 600, 700, 800, 900}
    opsz in {16, 48}            (Latin only; CJK has no optical-size source)
    ital in {0, 1}              (roman + italic Latin; CJK outlines are shared)
    default master = (wght=400, opsz=16, ital=0)

Roman and italic are *separate* families of masters, not two ends of an axis:
two independently drawn outlines have different point counts, so varLib cannot
interpolate between them (every Latin glyph comes back "incompatible masters").
The italic set therefore becomes its own variable font, with the same CJK
glyphs in it, and the two are paired by family name + style bits.

Each master is: instanced Anthropic Serif (base, glyphs 0..N-1, all OpenType
layout kept) + instanced Noto Serif CJK SC outlines appended in a fixed,
sorted code-point order, scaled 1000 -> 2000 UPM and decomposed so every
master has identical point structure. Then the pinyin caron composites and
the rare U+2A00B glyph from the bundled manifest are appended last.

Deterministic order is the whole point: glyph i must be the same character
with the same number of points in all masters, otherwise varLib.build refuses
to interpolate. Masters outside SPARSE_KEEP drop the CJK outlines on purpose
(sparse masters, see docs/NEXT-ROUND.md).
"""
import argparse
import json
import os
import sys
import time

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables import O_S_2f_2 as os2_ranges
from fontTools.ttLib.tables import ttProgram
from fontTools.varLib.instancer import instantiateVariableFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_rare_cjk import add_rare_cjk_glyphs  # noqa: E402
from add_open_type import fake_codepoints  # noqa: E402

WGHT = [300, 400, 500, 600, 700, 800, 900]
OPSZ = [16, 48]
ITAL = [0, 1]
DEFAULT = (400, 16)

# cjk-only coverage, identical to scripts/build_cjk.py PRESETS["cjk"]
CJK_RANGES = (
    (0x2E80, 0x2FDF), (0x2FF0, 0x2FFF), (0x3000, 0x303F), (0x3100, 0x312F),
    (0x31A0, 0x31BF), (0x31C0, 0x31EF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF), (0xFE10, 0xFE1F), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF),
    (0x20000, 0x2EBEF), (0x2F800, 0x2FA1F), (0x30000, 0x323AF),
)

# full = cjk-only + Japanese kana + Korean hangul, all from the same SC face
FULL_EXTRA = (
    (0x1100, 0x11FF),   # hangul jamo
    (0x3040, 0x30FF),   # hiragana + katakana
    (0x3130, 0x318F),   # hangul compatibility jamo
    (0x31F0, 0x31FF),   # katakana phonetic extensions
    (0xA960, 0xA97F),   # hangul jamo extended-A
    (0xAC00, 0xD7A3),   # hangul syllables
    (0xD7B0, 0xD7FF),   # hangul jamo extended-B
)

PRESETS = {
    "cjk": CJK_RANGES,
    "full": CJK_RANGES + FULL_EXTRA,
}

# our wght -> wght to ask the Latin source for. The Latin source stops at 800 and
# starts at 300, so the 300-900 remap pins 300, shifts 400..800 up by one step,
# and fills the new 400 with the A300/A400 midpoint (A350, a legal VF location).
# CJK takes our wght unchanged: Source Han Serif spans 200-900.
WGHT_MAP = {300: 300, 400: 350, 500: 400, 600: 500, 700: 600, 800: 700, 900: 800}

# Masters that keep the CJK outlines. varLib treats an empty glyph in a
# non-default master as "this glyph does not participate", so CJK drops from 5
# gvar tuples to 2 while the Latin keeps every real design master. CJK is linear
# on wght, so the two endpoints reproduce the intermediate weights within
# 5/2000 em (measured, see docs/NEXT-ROUND.md).
SPARSE_KEEP = {(300, 16), DEFAULT, (900, 16)}

PINYIN_CARON_FIX = (
    (0x01CE, "a", "acaron", 562),
    (0x01D0, "dotlessi", "icaron", 310),
    (0x01D2, "o", "ocaron", 573),
    (0x01D4, "u", "ucaron", 624),
)


def in_ranges(cp, ranges):
    return any(lo <= cp <= hi for lo, hi in ranges)


SUBSTITUTE_FEATURES = ("hwid", "pwid", "tjmo", "ljmo", "vjmo")


def inject_fake_codepoints(font, fake):
    """Teach the subset source about the code-less spare glyphs.

    Format 4 subtables cannot hold code points above the BMP, and Noto's spare
    glyphs do not fit anywhere useful anyway, so they ride in on a format 12
    subtable and are stripped again by add_open_type.py.
    """
    touched = 0
    for table in font["cmap"].tables:
        if table.format != 12:
            continue
        table.cmap.update({cp: name for name, cp in fake.items()})
        touched += 1
    if not touched:
        raise SystemExit("source has no format 12 cmap subtable")
    return touched


def set_name(font, name_id, value):
    table = font["name"]
    for rec in list(table.names):
        if rec.nameID == name_id:
            table.names.remove(rec)
    table.setName(value, name_id, 3, 1, 0x409)
    table.setName(value, name_id, 1, 0, 0)


def make_subset(src, cps, out, fake=None):
    """Subset the CJK VF to the target code points, keeping the wght axis."""
    from fontTools import subset as subsetmod

    font = TTFont(src)
    if fake:
        inject_fake_codepoints(font, fake)
    opts = subsetmod.Options()
    opts.drop_tables.extend(
        ["GSUB", "GPOS", "GDEF", "BASE", "VORG", "MATH"])
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.recalc_bounds = True
    opts.glyph_names = False
    subsetter = subsetmod.Subsetter(opts)
    subsetter.populate(unicodes=sorted(cps))
    subsetter.subset(font)
    font.save(out)
    font.close()


def add_cjk_glyphs(glyf, hmtx, cjk, cps, scale, used):
    """Append CJK outlines in sorted code-point order as simple glyphs.

    The outlines are scaled by copying coordinates rather than by replaying a
    pen: TTGlyphPen drops a point when a contour closes on a duplicate of its
    start point, and at some weights rounding makes exactly that happen, which
    leaves the same glyph with one point less than its siblings. varLib then
    reports "incompatible masters; skipping" and the glyph stops responding to
    wght. Copying coordinates keeps contour topology identical everywhere.
    """
    from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates

    cjk_glyf = cjk["glyf"]
    cmap = cjk.getBestCmap()
    names, mapping = [], {}
    for i, cp in enumerate(cps):
        src = cmap[cp]
        name = ("uni%04X" % cp) if cp <= 0xFFFF else ("u%X" % cp)
        if name in used:
            name = "x%X" % cp
        coords, endPts, flags = cjk_glyf[src].getCoordinates(cjk_glyf)
        g = Glyph()
        g.numberOfContours = len(endPts)
        g.coordinates = GlyphCoordinates(
            [(x * scale, y * scale) for x, y in coords])
        g.coordinates.toInt()
        g.endPtsOfContours = list(endPts)
        g.flags = bytearray(1 if f & 1 else 0 for f in flags)
        g.components = None
        g.program = ttProgram.Program()
        g.recalcBounds(glyf)
        glyf.glyphs[name] = g
        advance = int(round(cjk["hmtx"][src][0] * scale))
        hmtx.metrics[name] = (advance, g.xMin if g.numberOfContours > 0 else 0)
        used.add(name)
        names.append(name)
        mapping[cp] = name
        if (i + 1) % 5000 == 0:
            print("    cjk %d / %d" % (i + 1, len(cps)), flush=True)
    return names, mapping


def empty_glyphs(glyf, names):
    n = 0
    for name in names:
        if name not in glyf.glyphs:
            continue
        g = glyf[name]
        if g.numberOfContours == 0:
            continue
        g.numberOfContours = 0
        g.coordinates = None
        g.endPtsOfContours = []
        g.flags = None
        g.components = None
        g.program = None
        n += 1
    return n


def align_latin(font, fallback, ref_order):
    """Rewrite an italic instance so its glyph set matches the roman one.

    varLib needs every master to carry the same glyphs in the same order, and
    the italic Latin face is a subset of the roman one (651 vs 747 glyphs). The
    missing few borrow the roman outline, which is what a foundry does when an
    italic cut has no glyph: a straight-stemmed fallback beats a hole.
    """
    glyf, hmtx = font["glyf"], font["hmtx"]
    have = set(glyf.glyphs)
    borrowed = [n for n in ref_order if n not in have]
    out_glyf, out_hmtx = {}, {}
    for name in ref_order:
        if name in have:
            out_glyf[name] = glyf.glyphs[name]
            out_hmtx[name] = hmtx.metrics[name]
        else:
            out_glyf[name] = fallback["glyf"][name]
            out_hmtx[name] = fallback["hmtx"][name]
    glyf.glyphs = out_glyf
    hmtx.metrics = out_hmtx
    font.setGlyphOrder(list(ref_order))
    font["maxp"].numGlyphs = len(ref_order)
    font["hhea"].numberOfHMetrics = len(ref_order)

    missing = set()
    for name in ref_order:
        g = out_glyf[name]
        if getattr(g, "numberOfContours", 0) == -1:
            for comp in getattr(g, "components", []) or []:
                if comp.glyphName not in out_glyf:
                    missing.add(comp.glyphName)
    if missing:
        raise SystemExit("italic master references missing components: %s"
                         % sorted(missing)[:10])
    print("    italic Latin: %d glyphs, %d borrowed from roman"
          % (len(ref_order), len(borrowed)), flush=True)


def master_name(w, o, italic=0):
    return ("master-i-w%d-o%d.ttf" % (w, o) if italic
            else "master-w%d-o%d.ttf" % (w, o))


def add_pinyin_carons(glyf, hmtx, used):
    names, mapping = [], {}
    for cp, component, name, dx in PINYIN_CARON_FIX:
        if name in used:
            name = "pinyin%X" % cp
        pen = TTGlyphPen(glyf)
        pen.addComponent(component, (1, 0, 0, 1, 0, 0))
        pen.addComponent("uni030C", (1, 0, 0, 1, dx, 0))
        g = pen.glyph()
        g.recalcBounds(glyf)
        glyf.glyphs[name] = g
        hmtx.metrics[name] = (hmtx[component][0], hmtx[component][1])
        used.add(name)
        names.append(name)
        mapping[cp] = name
    return names, mapping


def strip_variation_tables(font):
    for tag in ("fvar", "gvar", "avar", "HVAR", "VVAR", "MVAR", "STAT", "cvar"):
        if tag in font:
            del font[tag]


# Source Han's vertical origin sits 0.88 em above the baseline (its vmtx tsb is
# always 880 - yMax in 1000 UPM), and the vertical advance of a full-width glyph
# is one em. Both scale by our 2000/1000 factor.
VORG_Y = 1760


def vertical_metrics(base, cjk, cp_of_name, scale):
    """vmtx for every glyph, computed once from the default master.

    Copying the source's advance and top side bearing keeps CJK punctuation
    exactly as Source Han places it; Latin glyphs (and the composites we add)
    get one em of vertical advance with their ink top-aligned to the em box,
    which is what the CJK convention does anyway.
    """
    glyf = base["glyf"]
    src_cmap = cjk.getBestCmap()
    src_vmtx = cjk["vmtx"]
    metrics = {}
    for name in base.getGlyphOrder():
        g = glyf[name]
        ymax = g.yMax if g.numberOfContours > 0 else 0
        adv, tsb = 2000, VORG_Y - ymax
        cp = cp_of_name.get(name)
        src = src_cmap.get(cp) if cp is not None else None
        if src is not None and src in src_vmtx.metrics:
            s_adv, s_tsb = src_vmtx.metrics[src]
            adv, tsb = int(round(s_adv * scale)), int(round(s_tsb * scale))
        metrics[name] = (adv, max(tsb, 0))
    return metrics


def apply_vertical(base, metrics):
    from fontTools.ttLib import newTable

    vmtx = newTable("vmtx")
    vmtx.metrics = dict(metrics)
    vmtx.tableVersion = 0x00010000
    vhea = newTable("vhea")
    vhea.tableVersion = 0x00011000
    vhea.ascent = 1000
    vhea.descent = -1000
    vhea.lineGap = 0
    vhea.advanceHeightMax = max(a for a, _ in metrics.values())
    vhea.minTopSideBearing = min(t for _, t in metrics.values())
    vhea.minBottomSideBearing = min(
        a - t - (base["glyf"][n].yMax - base["glyf"][n].yMin)
        for n, (a, t) in metrics.items()
        if base["glyf"][n].numberOfContours > 0) if any(
            base["glyf"][n].numberOfContours > 0 for n in metrics) else 0
    vhea.yMaxExtent = max(
        (t + (base["glyf"][n].yMax - base["glyf"][n].yMin)
         for n, (a, t) in metrics.items()
         if base["glyf"][n].numberOfContours > 0), default=0)
    vhea.caretSlopeRise = 0
    vhea.caretSlopeRun = 1
    vhea.caretOffset = 0
    vhea.reserved1 = vhea.reserved2 = vhea.reserved3 = vhea.reserved4 = 0
    vhea.metricDataFormat = 0
    vhea.numberOfVMetrics = len(metrics)
    base["vmtx"] = vmtx
    base["vhea"] = vhea


def merge(latin, cjk, cps, rare_json, out, wght, opsz, sparse=False,
          vmetrics=None):
    base = latin
    upem = base["head"].unitsPerEm
    order = list(base.getGlyphOrder())
    glyf, hmtx = base["glyf"], base["hmtx"]
    used = set(order)

    scale = upem / cjk["head"].unitsPerEm
    cjk_names, cps_map = add_cjk_glyphs(glyf, hmtx, cjk, cps, scale, used)

    pin_names, pin_map = add_pinyin_carons(glyf, hmtx, used)
    rare_names, rare_map = add_rare_cjk_glyphs(
        base, used, glyf, hmtx, data_path=rare_json)

    new_names = cjk_names + pin_names + rare_names
    all_cps = {}
    all_cps.update(cps_map)
    all_cps.update(pin_map)
    all_cps.update(rare_map)

    base.setGlyphOrder(order + new_names)
    total = len(order) + len(new_names)
    base["maxp"].numGlyphs = total
    base["hhea"].numberOfHMetrics = total

    for sub in base["cmap"].tables:
        if sub.format in (4, 6) and sub.platformID in (0, 3):
            for cp, gn in all_cps.items():
                if cp <= 0xFFFF:
                    sub.cmap[cp] = gn

    full = {}
    for sub in base["cmap"].tables:
        if sub.platformID in (0, 3) and not (sub.platformID == 3 and sub.platEncID == 10):
            full.update(sub.cmap)
    full.update(all_cps)
    sub12 = CmapSubtable.newSubtable(12)
    sub12.platformID, sub12.platEncID = 3, 10
    sub12.format, sub12.language = 12, 0
    sub12.cmap = dict(sorted(full.items()))
    base["cmap"].tables.append(sub12)

    os2 = base["OS/2"]
    os2.usFirstCharIndex = min(full)
    os2.usLastCharIndex = 0xFFFF
    bits = os2_ranges.intersectUnicodeRanges(sorted(full))
    for i, base_bit in enumerate((0, 32, 64, 96), 1):
        word = 0
        for b in bits:
            if base_bit <= b < base_bit + 32:
                word |= 1 << (b - base_bit)
        setattr(os2, "ulUnicodeRange%d" % i, word)
    os2.usWeightClass = int(round(wght))

    xmin = ymin = 10 ** 9
    xmax = ymax = -10 ** 9
    for name in base.getGlyphOrder():
        g = glyf[name]
        if g.numberOfContours > 0:
            xmin, ymin = min(xmin, g.xMin), min(ymin, g.yMin)
            xmax, ymax = max(xmax, g.xMax), max(ymax, g.yMax)
    head = base["head"]
    head.xMin, head.yMin, head.xMax, head.yMax = xmin, ymin, xmax, ymax
    base["maxp"].recalc(base)
    try:
        base["hhea"].recalc(base)
    except Exception as exc:
        print("    hhea recalc skipped:", exc)

    emptied = 0
    if sparse:
        emptied = empty_glyphs(glyf, cjk_names + rare_names)

    cp_of_name = {name: cp for cp, name in all_cps.items()}
    if vmetrics is None:
        vmetrics = vertical_metrics(base, cjk, cp_of_name, scale)
    apply_vertical(base, vmetrics)

    base.save(out)
    print("    saved %s  %.1f MB  glyphs %d  cps %d  emptied %d" %
          (out, os.path.getsize(out) / 1048576, total, len(full), emptied),
          flush=True)
    return vmetrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latin", default="sources/AnthSerifRoman.woff2")
    ap.add_argument("--italic", default="sources/AnthSerifItalic.woff2",
                    help="italic Latin source; used when the file exists")
    ap.add_argument("--no-italic", action="store_true",
                    help="build roman masters only")
    ap.add_argument("--cjk", default="sources/NotoSerifCJKsc-VF.ttf")
    ap.add_argument("--rare", default="sources/rare-cjk-glyphs.json")
    ap.add_argument("--charset", choices=sorted(PRESETS), default="cjk",
                    help="cjk = Chinese only, full = + kana + hangul")
    ap.add_argument("--outdir", default=None,
                    help="defaults to build/masters for cjk, build/masters-full for full")
    ap.add_argument("--limit", type=int, default=0,
                    help="only convert this many CJK code points (smoke test)")
    ap.add_argument("--extra-cps", default="",
                    help="comma separated code points to force into the smoke "
                         "subset even when --limit would cut them (hex or literal)")
    ap.add_argument("--no-sparse", action="store_true",
                    help="keep CJK outlines in every master (5 gvar tuples)")
    args = ap.parse_args()

    if args.outdir is None:
        args.outdir = "build/masters" if args.charset == "cjk" else \
            "build/masters-%s" % args.charset
    ranges = PRESETS[args.charset]

    os.makedirs(args.outdir, exist_ok=True)
    t0 = time.time()

    latin_vf = TTFont(args.latin)
    latin_cps = set(cp for t in latin_vf["cmap"].tables for cp in t.cmap)
    print("latin: %s | glyphs %d | cps %d" %
          (latin_vf["name"].getDebugName(1), latin_vf["maxp"].numGlyphs, len(latin_cps)))

    cjk_vf = TTFont(args.cjk, lazy=True)
    cjk_cmap = cjk_vf.getBestCmap()
    cps = sorted(cp for cp in cjk_cmap
                 if in_ranges(cp, ranges) and cp not in latin_cps)
    if args.limit:
        cps = cps[: args.limit]
    if args.extra_cps:
        forced = set()
        for item in args.extra_cps.split(","):
            item = item.strip()
            if not item:
                continue
            forced.add(int(item, 16) if all(c in "0123456789abcdefABCDEF" for c in item)
                       else ord(item))
        keep = set(cps) | forced
        cps = sorted(cp for cp in keep if in_ranges(cp, ranges)
                     and cp in cjk_cmap and cp not in latin_cps)
    print("charset %s | cjk targets: %d code points" % (args.charset, len(cps)))

    extras = fake_codepoints(cjk_vf, cjk_cmap,
                             with_locl=(args.charset == "full"),
                             only_cps=set(cps))
    if args.limit:
        # keep every spare: the locl/vert features are only fully injectable
        # when their whole target set is present
        pass
    if extras:
        cps = sorted(set(cps) | set(extras.values()))
    print("spare glyphs for hwid/pwid/tjmo: %d" % len(extras), flush=True)

    subset_path = os.path.join(args.outdir, "cjk-subset.ttf")
    if not os.path.exists(subset_path):
        print("subsetting cjk ...", flush=True)
        make_subset(args.cjk, set(cps), subset_path, extras)
        print("  subset %.1f MB  %.0fs" % (
            os.path.getsize(subset_path) / 1048576, time.time() - t0), flush=True)
    else:
        print("reusing %s" % subset_path)

    cjk_sub = TTFont(subset_path)

    italic_vf = None
    if not args.no_italic and os.path.exists(args.italic):
        italic_vf = TTFont(args.italic)
        print("italic: %s | glyphs %d" %
              (italic_vf["name"].getDebugName(2), italic_vf["maxp"].numGlyphs))
    # every master must carry the roman glyph order, so that is the reference
    ref_order = list(latin_vf.getGlyphOrder())

    vmetrics = None
    for w in sorted(WGHT, key=lambda w: w != DEFAULT[0]):
        latin_w = WGHT_MAP[w]
        print("== wght %d (latin %d)" % (w, latin_w), flush=True)
        # optimize=False keeps instancer from dropping a point here and there
        # (it prunes IUP-derivable points, and which ones differ per weight) —
        # a single dropped point makes varLib skip the glyph as incompatible.
        cjk_static = instantiateVariableFont(
            cjk_sub, {"wght": w}, inplace=False, optimize=False)
        strip_variation_tables(cjk_static)
        for o in OPSZ:
            latin_static = instantiateVariableFont(
                latin_vf, {"wght": latin_w, "opsz": o}, inplace=False,
                optimize=False)
            strip_variation_tables(latin_static)
            if list(latin_static.getGlyphOrder()) != ref_order:
                raise SystemExit("roman master glyph order drifted at w%d o%d" % (w, o))
            out = os.path.join(args.outdir, master_name(w, o))
            sparse = not args.no_sparse and (w, o) not in SPARSE_KEEP
            vmetrics = merge(latin_static, cjk_static, cps, args.rare, out,
                             w, o, sparse=sparse, vmetrics=vmetrics)

            if italic_vf is not None:
                italic_static = instantiateVariableFont(
                    italic_vf, {"wght": latin_w, "opsz": o}, inplace=False,
                    optimize=False)
                strip_variation_tables(italic_static)
                align_latin(italic_static, latin_static, ref_order)
                merge(italic_static, cjk_static, cps, args.rare,
                      os.path.join(args.outdir, master_name(w, o, 1)),
                      w, o, sparse=sparse, vmetrics=vmetrics)
                italic_static.close()
            latin_static.close()
        cjk_static.close()

    print("total %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()