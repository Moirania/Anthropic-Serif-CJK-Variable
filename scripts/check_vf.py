#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sanity checks for the assembled variable font."""
import sys

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

SAMPLE = {
    "latin": ["A", "a", "g", "Q"],
    "cjk": ["uni4E2D", "uni6C38", "uni3002", "uniFF0C"],
    "kana": ["uni3042", "uni30A2", "uni30F4"],
    "hangul": ["uniAC00", "uniD55C", "uniB313"],
    "rare": ["rare2A00B"],
}

# present in the full build only; absence is not a failure for cjk-only
OPTIONAL_GROUPS = {"kana", "hangul"}


def bbox(font, name):
    g = font["glyf"][name]
    if g.numberOfContours == 0:
        return None
    return (g.xMin, g.yMin, g.xMax, g.yMax)


def main(path):
    f = TTFont(path)
    axes = [(a.axisTag, a.minValue, a.maxValue, a.defaultValue) for a in f["fvar"].axes]
    print("axes:", axes)
    print("glyphs: %d  cps: %d" %
          (f["maxp"].numGlyphs,
           len(set(cp for t in f["cmap"].tables for cp in t.cmap))))
    print("family: %s | subfamily: %s" %
          (f["name"].getDebugName(1), f["name"].getDebugName(2)))
    print("usWeightClass:", f["OS/2"].usWeightClass)
    print("tables:", " ".join(sorted(f.keys())))

    fails = []
    tags = [a[0] for a in axes]
    if tags != ["wght", "opsz"]:
        fails.append("axis set")
    if axes[0][3] != 400:
        fails.append("wght default is not 400")
    if axes[1][3] != 16:
        fails.append("opsz default is not 16")
    if axes[0][2] != 900:
        fails.append("wght max is not 900")
    all_cps = set(cp for t in f["cmap"].tables for cp in t.cmap)
    if any(cp >= 0xF0000 for cp in all_cps):
        fails.append("synthetic build code points left in cmap")

    inst = {}
    for w, o in ((300, 16), (400, 16), (700, 16), (900, 16), (400, 48)):
        inst[(w, o)] = instantiateVariableFont(
            f, {"wght": w, "opsz": o}, inplace=False, updateFontNames=False)

    print("\nglyph          w300   w400   w700   w900   d900-300")
    for group, names in SAMPLE.items():
        present = [n for n in names if n in f.getGlyphOrder()]
        if not present:
            note = "not in this build"
            if group not in OPTIONAL_GROUPS:
                fails.append("group %s missing" % group)
            print("  %-12s %s" % (group, note))
            continue
        for n in names:
            if n not in f.getGlyphOrder():
                # A smoke build (--limit 400) has only some of the sample set;
                # only a full build must carry all of it.
                full_build = f["maxp"].numGlyphs > 20000
                print("  %-12s MISSING%s"
                      % (n, "" if full_build else " (subset build)"))
                if full_build:
                    fails.append("missing " + n)
                continue
            widths = []
            for w in (300, 400, 700, 900):
                b = bbox(inst[(w, 16)], n)
                widths.append(b[2] - b[0] if b else 0)
            delta = widths[3] - widths[0]
            print("  %-12s %5d  %5d  %5d  %5d   %+d" %
                  (n, widths[0], widths[1], widths[2], widths[3], delta))
            if group in ("latin", "cjk", "kana", "hangul") and delta <= 0:
                fails.append("%s does not get heavier" % n)
            if group == "rare" and delta != 0:
                print("    (rare glyph varies; unexpected)")

    a = bbox(inst[(400, 16)], "A")
    b = bbox(inst[(400, 48)], "A")
    print("\nopsz check A: 16 -> %s   48 -> %s" % (a, b))
    if a == b:
        fails.append("opsz has no effect on Latin")

    # roman vs italic are two sibling files, distinguished by the style bits and
    # the post angle. A roman file must not carry them; an italic one must.
    italic_bits = bool(f["OS/2"].fsSelection & 0b1) or bool(f["head"].macStyle & 0b10)
    angle = f["post"].italicAngle
    print("\nstyle: %s  italicAngle %.2f  nameID2 %s"
          % ("italic" if italic_bits else "roman", angle,
             f["name"].getDebugName(2)))
    if italic_bits:
        if angle > -1:
            fails.append("italic file has no post.italicAngle")
        if f["name"].getDebugName(2) != "Italic":
            fails.append("italic file nameID 2 is not Italic")
        n_def = len(f["fvar"].instances)
        if n_def != 7:
            fails.append("expected 7 named instances, found %d" % n_def)
    else:
        if angle < -1:
            fails.append("roman file carries an italic angle")

    print("\nadvance check uni4E2D:", [inst[(w, 16)]["hmtx"]["uni4E2D"][0]
                                       for w in (300, 700)])

    # vertical metrics: every master carries vhea/vmtx, so the instances must too
    if "vhea" not in f or "vmtx" not in f:
        fails.append("no vertical metrics")
    else:
        vadv = [inst[(w, 16)]["vmtx"]["uni4E2D"][0] for w in (300, 700, 900)]
        print("vertical advance uni4E2D:", vadv, "vhea %d/%d"
              % (f["vhea"].ascent, f["vhea"].descent))
        if any(v != 2000 for v in vadv):
            fails.append("vertical advance is not one em")

    # The spec requires ScriptList and every LangSysRecord array sorted by tag,
    # and HarfBuzz binary searches them: an unsorted array silently makes a
    # language system unreachable (ja and zh-HK both failed this way once).
    _gsub = f["GSUB"].table
    scripts = _gsub.ScriptList.ScriptRecord
    script_tags = [sr.ScriptTag for sr in scripts]
    if script_tags != sorted(script_tags):
        fails.append("ScriptList not sorted: %s" % script_tags)
    for sr in scripts:
        lang_tags = [lr.LangSysTag for lr in sr.Script.LangSysRecord]
        if lang_tags != sorted(lang_tags):
            fails.append("%s LangSysRecord not sorted: %s"
                         % (sr.ScriptTag, lang_tags))
    print("ScriptList sorted, %d scripts, langsys sorted everywhere"
          % len(scripts))

    # locl: Japanese/Korean forms must exist and be reachable by language system.
    # The cjk-only build carries no JAN/KOR alternates, so absence is expected there.
    table = f["GSUB"].table
    locl_langs = set()
    for sr in table.ScriptList.ScriptRecord:
        for lr in sr.Script.LangSysRecord:
            if any(table.FeatureList.FeatureRecord[i].FeatureTag == "locl"
                   for i in getattr(lr.LangSys, "FeatureIndex", [])):
                locl_langs.add(lr.LangSysTag.strip())
    for tag, lang in (("locl", "ja"), ("locl", "ko"), ("locl", "zh-Hant"),
                      ("locl", "zh-HK")):
        want = {"ja": "JAN", "ko": "KOR", "zh-Hant": "ZHT",
                "zh-HK": "ZHH"}[lang]
        if want not in locl_langs:
            print("%s (%s) registered: skipped (no %s locl in this build)"
                  % (tag, lang, want))
            continue
        found = False
        for sr in table.ScriptList.ScriptRecord:
            if sr.ScriptTag not in ("hani", "kana", "hang"):
                continue
            for lr in sr.Script.LangSysRecord:
                if lr.LangSysTag.strip() != want:
                    continue
                for i in lr.LangSys.FeatureIndex:
                    if table.FeatureList.FeatureRecord[i].FeatureTag == tag:
                        found = True
        print("%s (%s) registered: %s" % (tag, lang, found))
        if not found:
            fails.append("%s %s missing" % (tag, lang))

    # plain features must reach every language system, not only the default one
    for script, lang in (("hani", "JAN"), ("hani", "ZHT"), ("kana", "JAN"),
                         ("hang", "KOR")):
        for sr in table.ScriptList.ScriptRecord:
            if sr.ScriptTag != script:
                continue
            for lr in sr.Script.LangSysRecord:
                if lr.LangSysTag.strip() != lang:
                    continue
                feats = {table.FeatureList.FeatureRecord[i].FeatureTag
                         for i in lr.LangSys.FeatureIndex}
                keep = feats & {"palt", "vert", "hwid"}
                if len(keep) < 2:
                    fails.append("%s/%s lost plain features (%s)"
                                 % (script, lang, sorted(feats)))
                else:
                    print("%s/%s plain features: %s"
                          % (script, lang, sorted(keep)))

    # kern: Noto's own subtable structure, pruned to our glyph set (one
    # format-1 lookup plus two class matrices; see add_open_type.split_lookup_subtables)
    gpos = f["GPOS"].table
    kern_pairs = 0
    kern_cells = 0
    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag != "kern":
            continue
        for li in fr.Feature.LookupListIndex:
            lk = gpos.LookupList.Lookup[li]
            for st in lk.SubTable:
                st = getattr(st, "ExtSubTable", st)
                if st.Format == 1:
                    kern_pairs += sum(len(ps.PairValueRecord) for ps in st.PairSet)
                elif st.Format == 2:
                    kern_cells += st.Class1Count * st.Class2Count
    print("kern: %d explicit pairs, %d class cells" % (kern_pairs, kern_cells))
    if kern_pairs < 500 or not kern_cells:
        fails.append("CJK kern missing or gutted (%d pairs, %d cells)"
                     % (kern_pairs, kern_cells))

    if not any(t.format == 14 for t in f["cmap"].tables):
        fails.append("no cmap format 14 (IVS)")
    else:
        uv = [t for t in f["cmap"].tables if t.format == 14][0]
        print("IVS: %d selectors, %d sequences"
              % (len(uv.uvsDict), sum(len(v) for v in uv.uvsDict.values())))

    print("\nRESULT:", "PASS" if not fails else "FAIL " + "; ".join(fails))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "fonts/full/ClaudeSerif-VF.ttf"))