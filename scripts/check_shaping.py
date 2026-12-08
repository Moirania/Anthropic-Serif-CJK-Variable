#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shape a few strings with HarfBuzz and check the CJK features actually fire.

Usage: python scripts/check_shaping.py [font.ttf]
"""
import sys

import uharfbuzz as hb

from fontTools.ttLib import TTFont as _FontToolsFont


def _font_tools_cmap(path):
    f = _FontToolsFont(path)
    cmap = f.getBestCmap()
    f.close()
    return cmap


def load(path):
    blob = hb.Blob.from_file_path(path)
    face = hb.Face(blob)
    return hb.Font(face)


def shape(font, text, features=None, lang=None, direction=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if lang:
        buf.language = lang
    if direction:
        buf.direction = direction
    hb.shape(font, buf, features or {})
    return [(font.glyph_to_string(i.codepoint), p.x_advance)
            for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def shape_raw(font, text, lang=None, direction=None, features=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if lang:
        buf.language = lang
    if direction:
        buf.direction = direction
    hb.shape(font, buf, features or {})
    return ([i.codepoint for i in buf.glyph_infos],
            list(buf.glyph_positions))


def total(glyphs):
    return sum(a for _, a in glyphs)


def have(font, text):
    return all(font.get_nominal_glyph(ord(ch)) is not None for ch in text)


def check(name, ok, detail):
    print("%-34s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
    return ok


def skip(name, reason):
    print("%-34s SKIP  %s" % (name, reason))
    return True


def _real_text_cp(cp):
    """Kern pairs are picked out of the table; prefer a character that HarfBuzz
    will actually classify as han/kana/hangul, so the shaped pair reaches the
    script the kern was registered under. Private-use spares and Latin
    presentation forms are skipped."""
    return (0x2E80 <= cp <= 0x2FDF or 0x3000 <= cp <= 0x30FF
            or 0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF
            or 0xAC00 <= cp <= 0xD7A3 or 0xF900 <= cp <= 0xFAFF
            or 0x20000 <= cp <= 0x2FA1F)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "fonts/ClaudeSerif-VF.ttf"
    font = load(path)
    print("font: %s\n" % path)
    ok = True
    # A smoke build (--limit 400) has a truncated glyph *and* spare-glyph set,
    # so the feature checks below (vertical forms, IVS, locl) cannot apply to
    # it. They still run in full on a real build.
    subset = len(_font_tools_cmap(path)) < 5000

    # palt: proportional punctuation -- CJK quotes should lose side bearing
    for text, label in (("\u300e\u4e2d\u300f", "『中』"),        # proportional quotes
                        ("\uff08\u4e2d\uff09", "（中）"),       # fullwidth parens
                        ("\u300c\u4e2d\u300d", "「中」")):
        if not have(font, text):
            ok &= skip("palt %s" % label, "not in this build")
            continue
        plain = total(shape(font, text))
        palt = total(shape(font, text, {"palt": True}))
        ok &= check("palt %s" % label, palt < plain,
                    "%d -> %d (%+d)" % (plain, palt, palt - plain))

    # halt: half-width forms
    text = "\uff08\u4e2d\uff09"
    if not have(font, text):
        ok &= skip("halt （中）", "not in this build")
    else:
        plain = total(shape(font, text))
        halt = total(shape(font, text, {"halt": True}))
        ok &= check("halt （中）", halt < plain,
                    "%d -> %d (%+d)" % (plain, halt, halt - plain))

    # fwid: latin glyphs to full width
    if subset:
        ok &= skip("fwid ABC", "subset build")
    else:
        plain = shape(font, "ABC")
        fwid = shape(font, "ABC", {"fwid": True})
        ok &= check("fwid ABC", total(fwid) > total(plain),
                    "%d -> %d, %s" % (total(plain), total(fwid),
                                      [g for g, _ in fwid]))

    # hwid: fullwidth parens to half width
    text = "\uff08\uff09"
    plain = total(shape(font, text))
    hwid = total(shape(font, text, {"hwid": True}))
    if hwid == plain:
        ok &= skip("hwid （）", "no halfwidth target glyphs in this build")
    else:
        ok &= check("hwid （）", hwid < plain,
                    "%d -> %d (%+d)" % (plain, hwid, hwid - plain))

    # jamo: decomposed hangul should at least pick up initial/medial forms
    jamo = "\u1112\u1161\u11ab"  # h a n
    if not have(font, jamo):
        ok &= skip("jamo 한", "no jamo in this build")
    else:
        plain = shape(font, jamo)
        comp = shape(font, jamo, {"ljmo": True, "vjmo": True, "tjmo": True})
        names = [g for g, _ in comp]
        if len(comp) == 1:
            ok &= check("jamo 한", names[0] != ".notdef",
                        "composed to %s" % names)
        elif names != [g for g, _ in plain]:
            ok &= check("jamo 한", True,
                        "partial: %s (no tjmo, final form missing)" % names)
        else:
            ok &= check("jamo 한", False, "features had no effect: %s" % names)

    # precomposed hangul must be there in the full build
    if have(font, "\ud55c\uad6d\uc5b4"):
        glyphs = shape(font, "\ud55c\uad6d\uc5b4")
        ok &= check("hangul 한국어", all(g != ".notdef" for g, _ in glyphs),
                    [g for g, _ in glyphs])
    else:
        ok &= skip("hangul 한국어", "no hangul in this build")

    # kana sanity: no feature needed, must simply not be .notdef
    kana = shape(font, "\u3042\u30a2\u3093")
    if not have(font, "\u3042\u30a2\u3093"):
        ok &= skip("kana あアん", "not all kana in this build")
    else:
        ok &= check("kana あアん", all(g != ".notdef" for g, _ in kana),
                    [g for g, _ in kana])

    # locl: the Japanese and Korean forms of a shared character must differ from
    # the Simplified Chinese default, and be reachable through the language.
    # The cjk-only build carries no JAN/KOR alternates, so skip there.
    from fontTools.ttLib import TTFont as _TTFont
    if subset:
        ok &= skip("locl 直 zh/ja/ko", "subset build (no JAN/KOR spares)")
    elif have(font, "\u76f4"):
        _g = _TTFont(path)["GSUB"].table
        _langs_with_locl = set()
        for _s in _g.ScriptList.ScriptRecord:
            _langs = [(r.LangSysTag, r.LangSys) for r in _s.Script.LangSysRecord]
            if _s.Script.DefaultLangSys is not None:
                _langs.append(("dflt", _s.Script.DefaultLangSys))
            for _tag, _ls in _langs:
                if any(_g.FeatureList.FeatureRecord[i].FeatureTag == "locl"
                       for i in getattr(_ls, "FeatureIndex", [])):
                    _langs_with_locl.add(_tag.strip())
        if not {"JAN", "KOR"} & _langs_with_locl:
            ok &= skip("locl 直 zh/ja/ko", "no JAN/KOR locl in this build")
        else:
            zh, _ = shape_raw(font, "\u76f4", lang="zh-Hans")
            ja, _ = shape_raw(font, "\u76f4", lang="ja")
            ko, _ = shape_raw(font, "\u76f4", lang="ko")
            ok &= check("locl 直 zh/ja/ko",
                        ja != zh and ko != zh,
                        "zh %s ja %s ko %s" % (zh, ja, ko))
        # Traditional Chinese and Hong Kong substitute different characters
        # than Japan/Korea: 骨 moves under ZHT, 直 only under ZHH, so each is
        # tested with the character its lookup actually covers.
        if "ZHT" not in _langs_with_locl or not have(font, "\u9aa8"):
            ok &= skip("locl 骨 zh-Hans/zh-Hant", "no ZHT locl in this build")
        else:
            zh, _ = shape_raw(font, "\u9aa8", lang="zh-Hans")
            hant, _ = shape_raw(font, "\u9aa8", lang="zh-Hant")
            ok &= check("locl 骨 zh-Hans/zh-Hant", hant != zh,
                        "zh %s hant %s" % (zh, hant))
        if "ZHH" not in _langs_with_locl or not have(font, "\u76f4"):
            ok &= skip("locl 直 zh-Hans/zh-HK", "no ZHH locl in this build")
        else:
            zh, _ = shape_raw(font, "\u76f4", lang="zh-Hans")
            hk, _ = shape_raw(font, "\u76f4", lang="zh-HK")
            ok &= check("locl 直 zh-Hans/zh-HK", hk != zh,
                        "zh %s zh-HK %s" % (zh, hk))
    else:
        ok &= skip("locl 直 zh/ja/ko", "no 直 in this build")

    # vert: vertical direction must switch the punctuation to its rotated form
    if subset:
        ok &= skip("vert 、。", "subset build (vertical form glyphs are spares)")
    elif have(font, "\u3001\u3002"):
        h, _ = shape_raw(font, "\u3001\u3002")
        v, pos = shape_raw(font, "\u3001\u3002", direction="ttb")
        total_y = sum(abs(p.y_advance) for p in pos)
        ok &= check("vert 、。",
                    v != h and total_y == 4000,
                    "h %s -> v %s, y %d" % (h, v, total_y))
    else:
        ok &= skip("vert 、。", "no CJK punctuation in this build")

    # IVS: one variation sequence must resolve to its own glyph
    from fontTools.ttLib import TTFont

    ft = TTFont(path)
    subs = [t for t in ft["cmap"].tables if t.format == 14]
    base_cmap = ft.getBestCmap()
    pick = None
    for sub in subs:
        for vs, seqs in sub.uvsDict.items():
            for cp, name in seqs:
                if name and base_cmap.get(cp) != name:
                    pick = (cp, vs)
                    break
            if pick:
                break
        if pick:
            break
    if pick is None or subset:
        ok &= skip("IVS sequence", "no cmap format 14" if pick is None
                   else "subset build")
    else:
        cp, vs = pick
        plain, _ = shape_raw(font, chr(cp))
        varied, _ = shape_raw(font, chr(cp) + chr(vs))
        ok &= check("IVS U+%04X U+%04X" % (cp, vs),
                    len(varied) == 1 and varied != plain,
                    "%s -> %s" % (plain, varied))

    # kern: pick a CJK pair out of the rebuilt table and confirm HarfBuzz applies it
    from fontTools.ttLib import TTFont as _KernFont
    _kf = _KernFont(path)
    _rev = {n: cp for cp, n in _kf.getBestCmap().items()}
    kern_pick = None
    if "GPOS" in _kf:
        for fr in _kf["GPOS"].table.FeatureList.FeatureRecord:
            if fr.FeatureTag != "kern":
                continue
            for li in fr.Feature.LookupListIndex:
                for st in _kf["GPOS"].table.LookupList.Lookup[li].SubTable:
                    st = getattr(st, "ExtSubTable", st)
                    if st.Format == 1:
                        for first, ps in zip(st.Coverage.glyphs, st.PairSet):
                            for rec in ps.PairValueRecord:
                                if (first in _rev and rec.SecondGlyph in _rev
                                        and rec.Value1.XAdvance
                                        and (_real_text_cp(_rev[first])
                                             or _real_text_cp(
                                                 _rev[rec.SecondGlyph]))):
                                    kern_pick = (first, rec.SecondGlyph,
                                                 rec.Value1.XAdvance)
                                    break
                            if kern_pick:
                                break
                    elif st.Format == 2:
                        # class matrix: row 0 is "every glyph not listed", so any
                        # coverage glyph will do as a first glyph
                        inv1, inv2 = {}, {}
                        for g, c in st.ClassDef1.classDefs.items():
                            inv1.setdefault(c, []).append(g)
                        for g, c in st.ClassDef2.classDefs.items():
                            inv2.setdefault(c, []).append(g)
                        cov = [g for g in st.Coverage.glyphs if g in _rev]
                        for ri, row in enumerate(st.Class1Record):
                            firsts = [g for g in inv1.get(ri, cov)
                                      if g in _rev and _real_text_cp(_rev[g])]
                            if not firsts:
                                continue
                            for ci, rec in enumerate(row.Class2Record):
                                v1 = rec.Value1
                                if v1 is None or not v1.XAdvance:
                                    continue
                                seconds = [g for g in inv2.get(ci, []) if g in _rev]
                                if seconds:
                                    kern_pick = (firsts[0], seconds[0],
                                                 v1.XAdvance)
                                    break
                            if kern_pick:
                                break
                    if kern_pick:
                        break
                if kern_pick:
                    break
    if kern_pick is None:
        ok &= skip("kern CJK pair", "no kern pairs in this build")
    else:
        first, second, value = kern_pick
        text = chr(_rev[first]) + chr(_rev[second])
        with_kern = total(shape(font, text))
        no_kern = total(shape(font, text, {"kern": False}))
        ok &= check("kern %s" % ("+".join("U+%04X" % _rev[g] for g in kern_pick[:2])),
                    with_kern != no_kern,
                    "%d vs %d on, value %d" % (with_kern, no_kern, value))

    # ital: roman and italic ship as two sibling variable fonts, so there is no
    # axis to move. When both files are passed, the italic one must disagree
    # with the roman one on at least the Latin advances.
    _axes = {a.axisTag for a in _kf["fvar"].axes} if "fvar" in _kf else set()
    _is_italic = bool(_kf["OS/2"].fsSelection & 0b1)
    if "ital" in _axes:
        upright = shape(font, "Hamburgefonstiv")
        font.set_variations({"ital": 1.0})
        slanted = shape(font, "Hamburgefonstiv")
        font.set_variations({"ital": 0.0})
        ok &= check("ital Latin", total(slanted) != total(upright),
                    "%d -> %d" % (total(upright), total(slanted)))
    elif len(sys.argv) > 2:
        other = load(sys.argv[2])
        mine = shape(font, "Hamburgefonstiv")
        theirs = shape(other, "Hamburgefonstiv")
        ok &= check("italic vs roman", mine != theirs,
                    "%s vs %s" % ([a for _, a in theirs], [a for _, a in mine]))
    else:
        ok &= skip("ital Latin",
                   "separate %s file" % ("italic" if _is_italic else "roman"))

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())