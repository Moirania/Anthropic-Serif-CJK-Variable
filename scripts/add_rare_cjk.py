#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inject rare CJK Extension B code points that the Noto Serif CJK SC source
does not cover.

U+2A00B (𪀋, nià) is a Lisu surname character from Lijiang, Yunnan. It is
encoded in Unicode and GB 18030-2022, but Source Han Serif / Noto Serif CJK
SC covers only a fraction of Extension B, so a source-only rebuild would
otherwise omit it. The scaled outline is stored in
assets/rare-cjk-glyphs.json and is derived from Hanazono Mincho B
(version 20170904), Copyright (c) 2011 GlyphWiki Project, under the
SIL Open Font License 1.1 (dual licence: Hanazono Font License or OFL).

The source font's Reserved Font Names ("Hanazono Font", "HanaMinA",
"HanaMinB", "花園フォント", "花園明朝A", "花園明朝B") are never used in the
output family, subfamily or PostScript names.

CLI: patch an already-built font with
    python3 scripts/add_rare_cjk.py build/SerifCJKExtension-CJK.ttf
"""
import array
import json
import os
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.ttLib.tables import O_S_2f_2 as os2_ranges

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "assets", "rare-cjk-glyphs.json")


def _glyph_from_record(rec):
    g = Glyph()
    g.numberOfContours = rec["numberOfContours"]
    g.endPtsOfContours = list(rec["endPts"])
    g.flags = array.array("B", rec["flags"])
    g.coordinates = GlyphCoordinates([tuple(c) for c in rec["coordinates"]])
    g.program = Program()
    g.program.fromBytecode(b"")
    g.recalcBounds(None)
    return g


def add_rare_cjk_glyphs(base, used, glyf, hmtx, data_path=DATA):
    """Append every glyph in the JSON manifest. Returns (names, cmap)."""
    with open(data_path, encoding="utf-8") as f:
        payload = json.load(f)
    assert payload["upem"] == base["head"].unitsPerEm, "UPM mismatch"
    names, mapping = [], {}
    for rec in payload["glyphs"]:
        cp = int(rec["cp"], 16)
        name = rec["name"]
        if cp in base.getBestCmap() or name in used:
            continue
        g = _glyph_from_record(rec)
        glyf.glyphs[name] = g
        hmtx.metrics[name] = (rec["advance"], g.xMin)
        used.add(name)
        names.append(name)
        mapping[cp] = name
    return names, mapping


def unicode_words(codepoints):
    bits = os2_ranges.intersectUnicodeRanges(sorted(set(codepoints)))
    out = []
    for base_bit in (0, 32, 64, 96):
        w = 0
        for b in bits:
            if base_bit <= b < base_bit + 32:
                w |= 1 << (b - base_bit)
        out.append(w)
    return out


def patch_existing(path, data_path=DATA):
    f = TTFont(path)
    glyf, hmtx = f["glyf"], f["hmtx"]
    order = list(f.getGlyphOrder())
    used = set(order)
    names, mapping = add_rare_cjk_glyphs(f, used, glyf, hmtx, data_path)
    if not names:
        print("nothing to add (all code points already present)")
        return
    f.setGlyphOrder(order + names)
    f["maxp"].numGlyphs = len(order) + len(names)
    f["hhea"].numberOfHMetrics = len(order) + len(names)
    for sub in f["cmap"].tables:
        if sub.format == 12 and sub.platformID in (0, 3):
            for cp, gn in mapping.items():
                sub.cmap[cp] = gn
    full = set()
    for sub in f["cmap"].tables:
        if sub.platformID in (0, 3):
            full.update(sub.cmap)
    for i, w in enumerate(unicode_words(full), 1):
        setattr(f["OS/2"], "ulUnicodeRange%d" % i, w)
    for rec in f["name"].names:
        if rec.nameID == 0 and "GlyphWiki" not in rec.toUnicode():
            rec.string = (rec.toUnicode() +
                          " Rare CJK Ext.B glyphs: Copyright (c) 2011 "
                          "GlyphWiki Project (SIL OFL 1.1).").encode(rec.getEncoding())
    f["maxp"].recalc(f)
    f.save(path)
    print("added %d glyph(s) to %s" % (len(names), path))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("font")
    ap.add_argument("--data", default=DATA)
    a = ap.parse_args()
    patch_existing(a.font, a.data)
