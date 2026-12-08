#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 3: inject CJK/kana/hangul OpenType features into the built VF.

The masters only carry outlines; build_masters.py drops the CJK GSUB/GPOS with
the subset.  This script appends a selected set of Noto Serif CJK lookups to the
Latin-only layout tables that varLib kept from the default master.

Two remaps are required:
  * glyph ids: the source is remapped through the code point, because our glyph
    names are derived from code points (uniXXXX / uXXXXX);
  * lookup ids: copied lookups reference each other by index, so the whole set
    is appended at a fixed offset and every internal reference is rebased.

Run after build_vf.py and add_meta.py: it must be the last writer, because it
appends lookups and merges feature records.
"""
import argparse
import copy
import logging
import os
import sys

from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables.otTables import (LangSys, LangSysRecord, Script,
                                             ScriptRecord)
from fontTools.varLib.varStore import VarStoreInstancer

# Weight the source's VariationIndex values are evaluated at: the number the
# finished font's default instance will report.
DEFAULT_WEIGHT = 400

# feature tag -> scripts it should be registered under
PLAN = {
    "GSUB": {
        "hani": ["fwid", "hwid", "pwid", "vert", "vrt2", "hist", "ruby"],
        "kana": ["fwid", "hwid", "pwid", "vert", "vrt2", "hist", "ruby"],
        "hang": ["ljmo", "vjmo", "tjmo", "fwid", "hwid", "pwid",
                 "vert", "vrt2", "hist", "ruby"],
        # Width features are also reachable from plain Latin runs ("ABC" ->
        # fullwidth); the source registers them under latn too, so leaving latn
        # out makes fwid silently a no-op once the ScriptList is correctly
        # sorted.
        "latn": ["fwid", "hwid", "pwid"],
    },
    "GPOS": {
        # palt/halt/vpal/vhal give the visible punctuation spacing. kern comes
        # in as Noto's own subtable structure (one format-1 lookup of 881 pairs
        # plus class matrices of 110x141 and 46x141): inject() prunes it to our
        # glyphs and sorts the coverage, which is all it needs. Flattening it
        # into explicit pairs would be millions of pairs against 54k CJK
        # glyphs -- the "every glyph not listed" class is all of CJK.
        # Latin-vs-Latin cells only reach Latin text through the hani/kana/hang
        # scripts; plain Latin runs use latn, i.e. Anthropic's own kern, so the
        # two never add up on the same pair.
        "hani": ["palt", "halt", "vpal", "vhal", "vert", "kern"],
        "kana": ["palt", "halt", "vpal", "vhal", "vert", "kern"],
        "hang": ["palt", "halt", "vpal", "vhal", "vert", "kern"],
    },
}

# locl is language-specific: the Japanese, Korean, Simplified/Traditional
# Chinese and Hong Kong lookups are different substitution sets that share one
# feature tag, so they have to be pulled by (script, language system) instead of
# by tag, and must not land in the script's default language system (that would
# apply one region's forms to everything).
LOCL = {
    "hani": ("ZHS", "JAN", "KOR", "ZHT", "ZHH"),
    "kana": ("JAN", "KOR", "ZHT", "ZHH"),
    "hang": ("KOR", "JAN", "ZHT", "ZHH"),
}

# Every language system that must carry the plain features. Noto registers the
# same fwid/hwid/palt/vert set under all of them; a language system that only
# lists locl would lose punctuation spacing and vertical forms as soon as the
# text is tagged ja/ko/zh-Hant.
LANGS = LOCL

# script -> language system that gets the plain features
LANGSYS = {"hani": "ZHS", "kana": "JAN", "hang": "KOR"}

SUBSTITUTE_FEATURES = ("hwid", "pwid", "tjmo", "ljmo", "vjmo")

# Everything whose glyphs must survive the masters: substitution outputs, the
# inputs of their contextual lookups, and the glyphs an IVS sequence points at.
SPARE_FEATURES = {
    "GSUB": ("hwid", "pwid", "tjmo", "ljmo", "vjmo",
             "vert", "vrt2", "hist", "ruby"),
    "GPOS": ("vpal", "vhal"),
}

# Noto keeps the halfwidth punctuation and the hangul jongseong finals as
# code-less spare glyphs (`glyph63079` and friends). A subset built from the
# cmap alone drops them, which used to gut `hwid` (222 mappings -> 4) and skip
# `tjmo` entirely. They get synthetic plane-15 private use code points for the
# duration of the build so the ordinary cmap path carries them through the
# masters; the entries are removed from the finished font again below.
FAKE_CMAP_BASE = 0xF0000


def spare_glyph_names(src, cmap=None, with_locl=True, only_cps=None):
    """Glyph names only reachable through layout or IVS, not through the cmap.

    ``only_cps`` restricts the locl alternates to base characters the build
    actually carries, so a cjk-only subset does not drag in alternates for
    code points it cannot render.
    """
    if "GSUB" not in src and "GPOS" not in src:
        return set()
    cmap = cmap or src.getBestCmap()
    wanted = set()
    for tag, features in SPARE_FEATURES.items():
        if tag not in src:
            continue
        table = src[tag].table
        lookups = list(table.LookupList.Lookup)
        for ftag in features:
            roots = feature_lookup_indices(table.FeatureList, ftag)
            if not roots:
                continue
            for i in closure(lookups, roots):
                wanted |= collect_names(lookups[i])
    for sub in src["cmap"].tables:
        if sub.format != 14:
            continue
        for seqs in sub.uvsDict.values():
            for cp, name in seqs:
                wanted.add(name or cmap.get(cp))
    wanted.discard(None)
    mapped = set(cmap.values())
    order = set(src.getGlyphOrder())
    # locl alternates for every language system we inject. The Japanese and
    # Korean lookups share almost every alternate (8.9k targets each, 9.3k
    # distinct); the Traditional Chinese and Hong Kong sets add 8.7k more on
    # top of that, for 19.8k spares in total.
    if with_locl and "GSUB" in src:
        table = src["GSUB"].table
        lookups = list(table.LookupList.Lookup)
        name_cps = {}
        for cp, name in cmap.items():
            name_cps.setdefault(name, cp)
        for script_tag, lang_tags in LOCL.items():
            for lang_tag in lang_tags:
                roots = langsys_feature(table, script_tag, lang_tag, "locl")
                if not roots:
                    continue
                for i in closure(lookups, roots):
                    for st in subtable_list(lookups[i]):
                        for k, v in (getattr(st, "mapping", None) or {}).items():
                            if only_cps is not None and name_cps.get(k) not in only_cps:
                                continue
                            wanted.add(v)
    return {n for n in wanted if n in order and n not in mapped}


def fake_codepoints(src, cmap=None, with_locl=True, only_cps=None):
    """spare glyph name -> synthetic code point (stable: sorted by name)."""
    return {n: FAKE_CMAP_BASE + i
            for i, n in enumerate(sorted(
                spare_glyph_names(src, cmap, with_locl, only_cps)))}


def walk(obj, fn, seen=None):
    """Depth-first visit of a fontTools otTables object graph.

    fn() is called on every container/object; the parent is responsible for its
    own string children (glyph names live in lists such as Coverage.glyphs, in
    dicts such as ClassDef.classDefs, and as plain attributes).
    """
    if seen is None:
        seen = set()
    if isinstance(obj, (str, int, float, bytes, type(None))):
        return
    if id(obj) in seen:
        return
    seen.add(id(obj))
    fn(obj)
    if isinstance(obj, list):
        for item in obj:
            walk(item, fn, seen)
        return
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            walk(k, fn, seen)
            walk(v, fn, seen)
        return
    for key, value in list(getattr(obj, "__dict__", {}).items()):
        if key in ("converter", "reader"):
            continue
        walk(value, fn, seen)


def collect_names(obj):
    names = set()

    def visit(o):
        if isinstance(o, list):
            names.update(v for v in o if isinstance(v, str))
        elif isinstance(o, dict):
            for k, v in o.items():
                if isinstance(k, str):
                    names.add(k)
                if isinstance(v, str):
                    names.add(v)
        else:
            for key, value in getattr(o, "__dict__", {}).items():
                if key in ("converter", "reader"):
                    continue
                if isinstance(value, str):
                    names.add(value)

    walk(obj, visit)
    return names


def remap_names(obj, mapping):
    """Rename glyph references in place, including list and dict containers."""

    def visit(o):
        if isinstance(o, list):
            for i, v in enumerate(o):
                if isinstance(v, str) and v in mapping:
                    o[i] = mapping[v]
        elif isinstance(o, dict):
            new = {}
            for k, v in o.items():
                if isinstance(k, str) and k in mapping:
                    k = mapping[k]
                if isinstance(v, str) and v in mapping:
                    v = mapping[v]
                new[k] = v
            o.clear()
            o.update(new)
        else:
            for key, value in list(getattr(o, "__dict__", {}).items()):
                if key in ("converter", "reader"):
                    continue
                if isinstance(value, str) and value in mapping:
                    setattr(o, key, mapping[value])

    walk(obj, visit)


def translate_lookups(obj, index_of):
    """Rewrite lookup references from source indices to new indices."""

    def visit(o):
        if isinstance(o, (list, dict)):
            return
        value = getattr(o, "LookupListIndex", None)
        if isinstance(value, int) and value in index_of:
            o.LookupListIndex = index_of[value]

    walk(obj, visit)


def unresolved(lk, src_names, dst_names):
    return {n for n in collect_names(lk) if n in src_names and n not in dst_names}


def _prune_singlepos(st, dst_names, gids):
    cov = st.Coverage.glyphs
    if st.Format == 2:
        rows = [(gids[g], g, v) for g, v in zip(cov, st.Value) if g in dst_names]
        rows.sort()
        st.Coverage.glyphs = [g for _, g, _ in rows]
        st.Value = [v for _, _, v in rows]
        return len(rows)
    keep = sorted((g for g in cov if g in dst_names), key=gids.get)
    st.Coverage.glyphs = keep
    return len(keep)


def _prune_pairs(st, dst_names, gids):
    if hasattr(st, "ClassDef1"):
        for cd in (st.ClassDef1, st.ClassDef2):
            cd.classDefs = {g: c for g, c in cd.classDefs.items() if g in dst_names}
        if hasattr(st, "Coverage"):
            st.Coverage.glyphs = sorted(
                (g for g in st.Coverage.glyphs if g in dst_names), key=gids.get)
        return -1
    rows = []
    for g, pairs in zip(st.Coverage.glyphs, st.PairSet):
        if g not in dst_names:
            continue
        pairs.PairValueRecord[:] = [p for p in pairs.PairValueRecord
                                    if p.SecondGlyph in dst_names]
        # Second glyphs must ascend by gid too: fontTools' instancer flattens a
        # PairPos with `_merge_GlyphOrders`, which refuses an unsorted PairSet.
        pairs.PairValueRecord.sort(key=lambda p: gids[p.SecondGlyph])
        if not pairs.PairValueRecord:
            continue
        rows.append((gids[g], g, pairs))
    rows.sort()
    st.Coverage.glyphs = [g for _, g, _ in rows]
    st.PairSet = [p for _, _, p in rows]
    st.PairSetCount = len(st.PairSet)
    return len(rows)


def sort_coverages(obj, gids):
    """After name remapping the glyph order no longer matches destination gids.
    Coverage lists must be ascending by gid or the compiled table is corrupt."""
    def visit(o):
        g = getattr(o, "glyphs", None)
        if isinstance(g, list) and g and all(isinstance(x, str) for x in g):
            o.glyphs = sorted(g, key=lambda n: gids.get(n, 1 << 20))
        elif isinstance(g, dict) and g:
            if all(isinstance(v, int) for v in g.values()):
                o.glyphs = dict(sorted(g.items(), key=lambda kv: gids.get(kv[0], 1 << 20)))

    walk(obj, visit)


def bake_devices(lk, instancer):
    """Freeze VariationIndex device tables into plain advance/placement values.

    palt carries its width delta as a VariationIndex device (DeltaFormat 0x8000)
    pointing into the *source* GDEF ItemVariationStore. Those indices mean
    nothing in our font, so both HarfBuzz and fontTools' instancer resolve them
    as zero (or, when instancing, raise KeyError on the unknown index). We
    evaluate them at our default weight instead and drop the device.
    """
    changed = False
    for st in subtable_list(lk):
        vals = _value_records(st)
        for v in vals:
            for val_attr, dev_attr in (("XAdvance", "XAdvDevice"),
                                       ("YAdvance", "YAdvDevice"),
                                       ("XPlacement", "XPlaDevice"),
                                       ("YPlacement", "YPlaDevice")):
                dev = getattr(v, dev_attr, None)
                if dev is None or getattr(dev, "DeltaFormat", 0) != 0x8000:
                    continue
                varidx = (dev.StartSize << 16) + dev.EndSize
                delta = otRound(instancer[varidx])
                if delta:
                    setattr(v, val_attr, getattr(v, val_attr, 0) + delta)
                setattr(v, dev_attr, None)
                changed = True
        if changed and hasattr(st, "ValueFormat"):
            fmt = 0
            for v in vals:
                fmt |= v.getFormat()
            st.ValueFormat = fmt
    return changed


def subtable_list(lk):
    for st in getattr(lk, "SubTable", []) or []:
        if hasattr(st, "ExtSubTable"):
            yield st.ExtSubTable
        else:
            yield st


def _value_records(st):
    val = getattr(st, "Value", None)
    if val is not None:
        return val if isinstance(val, list) else [val]
    # PairPos keeps its values inside PairValueRecord / Class2Record instead of
    # a `Value` array; missing them leaves VariationIndex devices (kern's
    # weight-dependent pairs) unbaked, which later blows up the instancer.
    recs = []
    if getattr(st, "Format", 0) == 1 and hasattr(st, "PairSet"):
        for ps in st.PairSet:
            for rec in ps.PairValueRecord:
                for v in (rec.Value1, getattr(rec, "Value2", None)):
                    if v is not None:
                        recs.append(v)
    elif hasattr(st, "Class1Record"):
        for row in st.Class1Record:
            for rec in row.Class2Record:
                for v in (rec.Value1, getattr(rec, "Value2", None)):
                    if v is not None:
                        recs.append(v)
    return recs


def prune_lookup(lk, src_names, dst_names, gids):
    """Drop glyphs we do not have; returns False if nothing usable is left."""
    for st in list(getattr(lk, "SubTable", [])):
        if hasattr(st, "ExtSubTable"):
            _prune_subtable(st.ExtSubTable, dst_names, gids)
            continue
        _prune_subtable(st, dst_names, gids)
    return bool(getattr(lk, "SubTable", []))


def _prune_subtable(st, dst_names, gids):
    if hasattr(st, "mapping"):
        st.mapping = dict(sorted(
            ((k, v) for k, v in st.mapping.items()
             if k in dst_names and v in dst_names), key=lambda kv: gids[kv[0]]))
    elif hasattr(st, "ligatures"):
        ligs = {}
        for first, items in st.ligatures.items():
            if first not in dst_names:
                continue
            keep = [it for it in items
                    if it.LigGlyph in dst_names
                    and all(c in dst_names for c in it.Component)]
            if keep:
                ligs[first] = keep
        st.ligatures = dict(sorted(ligs.items(), key=lambda kv: gids[kv[0]]))
    elif hasattr(st, "Value") and hasattr(st, "Coverage"):
        _prune_singlepos(st, dst_names, gids)
    elif hasattr(st, "Coverage") and hasattr(st, "PairSet"):
        _prune_pairs(st, dst_names, gids)
    elif hasattr(st, "ClassDef1"):
        _prune_pairs(st, dst_names, gids)
    return st


def feature_lookup_indices(feature_list, tag):
    idx = set()
    for rec in feature_list.FeatureRecord:
        if rec.FeatureTag == tag:
            idx.update(rec.Feature.LookupListIndex)
    return idx


def langsys_feature(src_table, script_tag, langsys_tag, tag):
    """Lookup indices of one feature of one (script, language system)."""
    for rec in src_table.ScriptList.ScriptRecord:
        if rec.ScriptTag != script_tag:
            continue
        lang = None
        if langsys_tag:
            for lang_rec in rec.Script.LangSysRecord:
                if lang_rec.LangSysTag.strip() == langsys_tag:
                    lang = lang_rec.LangSys
                    break
        else:
            lang = rec.Script.DefaultLangSys
        if lang is None:
            return None
        for i in lang.FeatureIndex:
            feature = src_table.FeatureList.FeatureRecord[i]
            if feature.FeatureTag == tag:
                return list(feature.Feature.LookupListIndex)
    return None


def closure(lookup_list, roots):
    """Transitive closure of lookup references starting from roots."""
    out, todo = set(), list(roots)
    while todo:
        i = todo.pop()
        if i in out:
            continue
        out.add(i)
        lk = lookup_list[i]
        for attr in ("LookupListIndex",):
            value = getattr(lk, attr, None)
            if isinstance(value, int):
                todo.append(value)

        def visit(o):
            for rec_attr in ("SubstLookupRecord", "PosLookupRecord"):
                for rec in getattr(o, rec_attr, []) or []:
                    todo.append(rec.LookupListIndex)
            idx = getattr(o, "LookupListIndex", None)
            if isinstance(idx, int):
                todo.append(idx)

        walk(lk, visit)
    return out


def _merge_feature_indices(langsys, indices):
    current = set(langsys.FeatureIndex or [])
    langsys.FeatureIndex = sorted(current | set(indices))
    langsys.FeatureCount = len(langsys.FeatureIndex)


def _new_langsys(indices):
    ls = LangSys()
    ls.LookupOrder = None
    ls.ReqFeatureIndex = 0xFFFF
    ls.FeatureIndex = sorted(indices)
    ls.FeatureCount = len(ls.FeatureIndex)
    return ls


def ensure_script(table, script_tag, langsys_tag, feature_indices,
                  default_too=True):
    """Register features under a script, merging into it if it already exists."""
    script_record = None
    for rec in table.ScriptList.ScriptRecord:
        if rec.ScriptTag == script_tag:
            script_record = rec
            break

    if script_record is None:
        script_record = ScriptRecord()
        script_record.ScriptTag = script_tag
        script_record.Script = Script()
        script_record.Script.DefaultLangSys = (
            _new_langsys(feature_indices) if default_too else None)
        script_record.Script.LangSysRecord = []
        script_record.Script.LangSysCount = 0
        table.ScriptList.ScriptRecord.append(script_record)
        table.ScriptList.ScriptCount = len(table.ScriptList.ScriptRecord)
    elif default_too:
        script = script_record.Script
        if script.DefaultLangSys is None:
            script.DefaultLangSys = _new_langsys(feature_indices)
        else:
            _merge_feature_indices(script.DefaultLangSys, feature_indices)

    if not langsys_tag:
        return script_record.Script

    script = script_record.Script
    for lang_rec in script.LangSysRecord:
        if lang_rec.LangSysTag.strip() == langsys_tag:
            _merge_feature_indices(lang_rec.LangSys, feature_indices)
            return script
    lang_rec = LangSysRecord()
    lang_rec.LangSysTag = langsys_tag.ljust(4)
    lang_rec.LangSys = _new_langsys(feature_indices)
    script.LangSysRecord.append(lang_rec)
    # OpenType requires LangSysRecords sorted by tag and HarfBuzz binary
    # searches them: an unsorted array makes JAN/ZHH silently unroutable.
    script.LangSysRecord.sort(key=lambda r: r.LangSysTag)
    script.LangSysCount = len(script.LangSysRecord)
    return script


def add_features(dst_table, entries):
    """entries: [(tag, [lookup indices])] -> new FeatureRecords."""
    from fontTools.ttLib.tables.otTables import Feature, FeatureRecord

    created = []
    for tag, indices in entries:
        rec = FeatureRecord()
        rec.FeatureTag = tag
        rec.Feature = Feature()
        rec.Feature.FeatureParams = None
        rec.Feature.LookupListIndex = sorted(indices)
        rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)
        dst_table.FeatureList.FeatureRecord.append(rec)
        created.append(len(dst_table.FeatureList.FeatureRecord) - 1)
    dst_table.FeatureList.FeatureCount = len(dst_table.FeatureList.FeatureRecord)
    return created


def inject(dst, src, tag, scripts, verbose=True, skip_locl=False):
    if tag not in dst or tag not in src:
        print("  %s: missing table, skipped" % tag)
        return
    src_table = src[tag].table
    dst_table = dst[tag].table
    # Materialise once: on a lazy-loaded source, re-reading .LookupList can hand
    # back a half-populated list.
    src_lookups = list(src_table.LookupList.Lookup)
    src_features = src_table.FeatureList

    src_cmap = src.getBestCmap()
    dst_cmap = dst.getBestCmap()
    mapping = glyph_mapping(dst, src)
    print("  %s: %d glyph mappings" % (tag, len(mapping)))

    dst_names = set(dst.getGlyphOrder())
    src_names = set(src.getGlyphOrder())
    gids = dst.getReverseGlyphMap()

    instancer = None
    if "GDEF" in src and getattr(src["GDEF"].table, "VarStore", None):
        axis = src["fvar"].axes[0]
        wght = DEFAULT_WEIGHT
        if wght >= axis.defaultValue:
            norm = (wght - axis.defaultValue) / (axis.maxValue - axis.defaultValue)
        else:
            norm = (wght - axis.defaultValue) / (axis.defaultValue - axis.minValue)
        instancer = VarStoreInstancer(
            src["GDEF"].table.VarStore, src["fvar"].axes,
            {axis.axisTag: norm})

    prepared = {}  # source lookup index -> (copied lookup, unresolved names)

    def prepare(i):
        if i not in prepared:
            lk = copy.deepcopy(src_lookups[i])
            remap_names(lk, mapping)
            # Prune before sorting: pruning rebuilds Coverage and its parallel
            # arrays (Value / PairSet) together in one zipped pass, so it must
            # see the pairing in its original order. Sorting first would leave
            # a sorted Coverage attached to an unsorted PairSet, which silently
            # moves every advance to the wrong glyph.
            prune_lookup(lk, src_names, dst_names, gids)
            sort_coverages(lk, gids)
            if instancer is not None:
                bake_devices(lk, instancer)
            prepared[i] = (lk, unresolved(lk, src_names, dst_names))
        return prepared[i]

    def refs_of(lk):
        found = set()

        def visit(o):
            v = getattr(o, "LookupListIndex", None)
            if isinstance(v, int):
                found.add(v)

        walk(lk, visit)
        return found

    plans = []  # (script, langsys, default_too, [(tag, lookup indices)])
    for script_tag, tags in scripts.items():
        entries = []
        for ftag in tags:
            roots = feature_lookup_indices(src_features, ftag)
            if not roots:
                print("    %s/%s: not in source" % (script_tag, ftag))
                continue
            usable = []
            dropped = set()
            for i in sorted(closure(src_lookups, roots)):
                if prepare(i)[1]:
                    dropped.add(i)
                else:
                    usable.append(i)
            # A surviving lookup must not point at a dropped one: the index
            # rewriting below only knows lookups that were actually appended.
            changed = True
            while changed:
                changed = False
                for i in list(usable):
                    if refs_of(prepared[i][0]) & dropped:
                        dropped.add(i)
                        usable.remove(i)
                        changed = True
            if dropped:
                print("    %s/%s: dropped %d unresolvable lookups"
                      % (script_tag, ftag, len(dropped)))
            if not usable:
                print("    %s/%s: skipped, nothing resolvable" % (script_tag, ftag))
                continue
            entries.append((ftag, usable))
            if verbose:
                print("    %s/%s: %d lookups" % (script_tag, ftag, len(usable)))
        if entries:
            for lang in LANGS.get(script_tag, (LANGSYS.get(script_tag),)):
                plans.append((script_tag, lang,
                              lang == LANGSYS.get(script_tag), entries))

    for script_tag, lang_tags in LOCL.items():
        for lang_tag in lang_tags:
            if skip_locl:
                print("    %s/%s locl: skipped (--no-locl)" % (script_tag, lang_tag))
                continue
            roots = langsys_feature(src_table, script_tag, lang_tag, "locl")
            if not roots:
                print("    %s/%s locl: not in source" % (script_tag, lang_tag))
                continue
            usable = []
            dropped = set()
            for i in sorted(closure(src_lookups, roots)):
                if prepare(i)[1]:
                    dropped.add(i)
                else:
                    usable.append(i)
            changed = True
            while changed:
                changed = False
                for i in list(usable):
                    if refs_of(prepared[i][0]) & dropped:
                        dropped.add(i)
                        usable.remove(i)
                        changed = True
            if dropped:
                print("    %s/%s locl: dropped %d unresolvable lookups"
                      % (script_tag, lang_tag, len(dropped)))
            if not usable:
                print("    %s/%s locl: skipped, nothing resolvable"
                      % (script_tag, lang_tag))
                continue
            plans.append((script_tag, lang_tag, False, [("locl", usable)]))
            print("    %s/%s locl: %d lookups" % (script_tag, lang_tag, len(usable)))

    if not plans:
        print("  %s: nothing injected" % tag)
        return

    # Append each source lookup once: scripts share the same copied objects.
    needed = sorted({i for _, _, _, entries in plans for _, us in entries
                     for i in us})
    base = len(dst_table.LookupList.Lookup)
    index_of = {}
    for pos, i in enumerate(needed):
        index_of[i] = base + pos
        dst_table.LookupList.Lookup.append(prepared[i][0])
    for i in needed:
        translate_lookups(prepared[i][0], index_of)

    all_features = []
    for script_tag, langsys_tag, default_too, entries in plans:
        mapped = [(t, [index_of[i] for i in us]) for t, us in entries]
        idx = add_features(dst_table, mapped)
        if default_too:
            all_features.extend(idx)
        ensure_script(dst_table, script_tag, langsys_tag, idx,
                      default_too=default_too)
        print("  %s: %s/%s registered with %d features"
              % (tag, script_tag, langsys_tag or "-", len(idx)))

    if all_features:
        # Opt-in width/kerning features must also resolve for runs that HarfBuzz
        # itemises as Common (pure punctuation) or Latin.
        ensure_script(dst_table, "DFLT", None, sorted(set(all_features)))

    # Same rule as the language systems above: ScriptList must be sorted.
    dst_table.ScriptList.ScriptRecord.sort(key=lambda r: r.ScriptTag)
    dst_table.ScriptList.ScriptCount = len(dst_table.ScriptList.ScriptRecord)
    dst_table.LookupList.LookupCount = len(dst_table.LookupList.Lookup)


def split_lookup_subtables(table, tags):
    """Give every subtable of the named features its own lookup.

    fontTools' instancer canonicalises a PairPos lookup by flattening its
    subtables with `_merge_GlyphOrders` -- that merges class matrices that share
    a Class2 and mangles anything else. Noto's `kern` arrives as a single
    lookup of [format 1, format 2, format 2], which trips that code path with
    InconsistentGlyphOrder the moment anyone pins a weight. One subtable per
    lookup is semantically identical (a lookup applies its subtables in order)
    and cannot be merged by mistake.
    """
    lookups = table.LookupList.Lookup
    want = {i for rec in table.FeatureList.FeatureRecord
            if rec.FeatureTag in tags for i in rec.Feature.LookupListIndex}
    split = {}
    for idx in sorted(want):
        lk = lookups[idx]
        if len(lk.SubTable) <= 1:
            continue
        made = []
        for st in lk.SubTable:
            single = copy.deepcopy(lk)
            single.SubTable = [st]
            single.SubTableCount = 1
            made.append(len(lookups))
            lookups.append(single)
        split[idx] = made
    if not split:
        return 0
    for rec in table.FeatureList.FeatureRecord:
        if rec.FeatureTag not in tags:
            continue
        indices = []
        for i in rec.Feature.LookupListIndex:
            indices.extend(split.get(i, [i]))
        rec.Feature.LookupListIndex = indices
        rec.Feature.LookupCount = len(indices)
    table.LookupList.LookupCount = len(lookups)
    return sum(len(v) for v in split.values()) - len(split)


def validate(font, injected_from=None):
    """Every Coverage must be sorted by glyph id, else the compiled table is
    silently corrupt (fontTools fixes it on read, with a warning)."""
    gids = font.getReverseGlyphMap()
    bad = []
    for tag in ("GSUB", "GPOS"):
        if tag not in font:
            continue
        table = font[tag].table
        count = len(table.LookupList.Lookup)
        first = (injected_from or {}).get(tag, count)
        for rec in table.FeatureList.FeatureRecord:
            for idx in rec.Feature.LookupListIndex:
                if not 0 <= idx < count:
                    bad.append((tag, "feature", rec.FeatureTag, idx))
        for i, lk in enumerate(table.LookupList.Lookup):
            for st in getattr(lk, "SubTable", []):
                target = getattr(st, "ExtSubTable", None) or st
                cov = getattr(target, "Coverage", None)
                if cov and cov.glyphs:
                    seq = [gids.get(g, -1) for g in cov.glyphs]
                    if seq != sorted(seq):
                        bad.append((tag, i, lk.LookupType, "unsorted coverage"))
                    elif -1 in seq:
                        bad.append((tag, i, lk.LookupType, "unknown glyph"))
                    if target.Format == 2 and hasattr(target, "Value"):
                        if len(target.Value) != len(seq):
                            bad.append((tag, i, "Value len mismatch", len(seq)))
            # injected lookups must not keep source variation indices: they point
            # into the source GDEF store and break fontTools' instancer.
            if i >= first:
                for st in subtable_list(lk):
                    for v in _value_records(st):
                        for dev_attr in ("XAdvDevice", "YAdvDevice",
                                         "XPlaDevice", "YPlaDevice"):
                            dev = getattr(v, dev_attr, None)
                            if dev is not None and getattr(dev, "DeltaFormat", 0) == 0x8000:
                                bad.append((tag, i, "unbaked VariationIndex"))
            # nested lookup references must stay inside the table
            def visit(o):
                idx = getattr(o, "LookupListIndex", None)
                if isinstance(idx, int) and not 0 <= idx < count:
                    bad.append((tag, i, "bad lookup ref", idx))

            walk(lk, visit)
    return bad


def glyph_mapping(dst, src):
    """Source glyph name -> our glyph name.

    Code points give the bulk of it; spare glyphs (halfwidth punctuation, hangul
    finals, the Japanese/Korean locl forms, vertical forms, IVS alternates) came
    through synthetic private use code points, so they are mapped that way.
    """
    src_cmap = src.getBestCmap()
    dst_cmap = dst.getBestCmap()
    mapping = {}
    for cp, src_name in src_cmap.items():
        dst_name = dst_cmap.get(cp)
        if dst_name and dst_name != src_name:
            mapping[src_name] = dst_name
    for src_name, cp in fake_codepoints(src, src_cmap).items():
        dst_name = dst_cmap.get(cp)
        if dst_name:
            mapping[src_name] = dst_name
    return mapping


def drop_fake_codepoints(font):
    """Remove the synthetic plane-15 entries the masters were built with."""
    removed = 0
    for table in font["cmap"].tables:
        if table.format not in (4, 12):
            continue
        before = len(table.cmap)
        table.cmap = {cp: name for cp, name in table.cmap.items()
                      if cp < FAKE_CMAP_BASE}
        removed += before - len(table.cmap)
    return removed


def uses_variation_index(font):
    """Count Device tables that still point into a GDEF ItemVariationStore."""
    hits = []

    def visit(o):
        if getattr(o, "DeltaFormat", None) == 0x8000:
            hits.append(o)

    for tag in ("GSUB", "GPOS"):
        if tag in font:
            walk(font[tag].table, visit)
    return len(hits)


def drop_unused_varstore(font):
    """Remove the source's ItemVariationStore once nothing references it.

    palt/halt deltas are baked to constants and the rebuilt kern carries plain
    XAdvance values, so no injected device should still point into the store.
    The check is deliberately conservative: if any device still carries a
    VariationIndex the store stays.
    """
    if "GDEF" not in font:
        return "no GDEF"
    if getattr(font["GDEF"].table, "VarStore", None) is None:
        return "no VarStore"
    left = uses_variation_index(font)
    if left:
        return "%d variation indices still in use, kept" % left
    font["GDEF"].table.VarStore = None
    if font["GDEF"].table.Version >= 0x00010003:
        font["GDEF"].table.Version = 0x00010002
    return "removed"


def add_ivs(dst, src, mapping):
    """Re-create the source's variation sequence table (cmap format 14)."""
    subs = [t for t in src["cmap"].tables if t.format == 14]
    if not subs:
        print("cmap14: source has none")
        return 0
    dst_cmap = dst.getBestCmap()
    uvs = {}
    dropped = 0
    for vs, seqs in subs[0].uvsDict.items():
        items = []
        for cp, name in seqs:
            if cp not in dst_cmap:
                dropped += 1
                continue
            if name is None:
                items.append((cp, None))
            elif name in mapping:
                items.append((cp, mapping[name]))
            else:
                dropped += 1
        if items:
            uvs[vs] = items
    sub = CmapSubtable.newSubtable(14)
    sub.platformID = 0
    sub.platEncID = 5
    sub.language = 0
    sub.cmap = {}
    sub.uvsDict = uvs
    dst["cmap"].tables.append(sub)
    total = sum(len(v) for v in uvs.values())
    print("cmap14: %d selectors, %d sequences (-%d) %s"
          % (len(uvs), total, dropped, sorted(hex(v) for v in uvs)))
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default="fonts/full/AnthropicSerifCJK-VF.ttf")
    ap.add_argument("--source", default="sources/NotoSerifCJKsc-VF.ttf")
    ap.add_argument("--out", default=None,
                    help="default: overwrite --font in place")
    ap.add_argument("--woff2", default=None,
                    help="default: --out with a .woff2 extension")
    ap.add_argument("--no-woff2", action="store_true")
    ap.add_argument("--no-locl", action="store_true",
                    help="do not inject JAN/KOR locl (build without the spares)")
    args = ap.parse_args()

    out = args.out or args.font
    dst = TTFont(args.font)
    src = TTFont(args.source, lazy=False)

    injected_from = {tag: len(dst[tag].table.LookupList.Lookup)
                     for tag in PLAN if tag in dst}
    # before the synthetic code points are dropped, while they still resolve
    mapping = glyph_mapping(dst, src)
    for tag, scripts in PLAN.items():
        print("%s:" % tag)
        inject(dst, src, tag, scripts, skip_locl=args.no_locl)

    bad = validate(dst, injected_from)
    if bad:
        print("INVALID: %s" % bad[:10])
        raise SystemExit(1)

    if "GPOS" in dst:
        n = split_lookup_subtables(dst["GPOS"].table, {"kern"})
        if n:
            print("split kern into %d single-subtable lookups" % n)

    print("removed %d synthetic code points" % drop_fake_codepoints(dst))
    print("GDEF ItemVariationStore: %s" % drop_unused_varstore(dst))
    add_ivs(dst, src, mapping)

    dst.flavor = None
    dst.save(out)
    print("saved %s  %.1f MB" % (out, os.path.getsize(out) / 1048576))

    # fontTools silently repairs unsorted Coverage while reading, so the only way
    # to see that we wrote a broken table is to watch its warnings on a re-read.
    class Watch(logging.Handler):
        def __init__(self):
            logging.Handler.__init__(self)
            self.hits = []

        def emit(self, record):
            if "not sorted" in record.getMessage():
                self.hits.append(record.getMessage())

    watch = Watch()
    logging.getLogger("fontTools").addHandler(watch)
    logging.getLogger("fontTools").setLevel(logging.WARNING)
    chk = TTFont(out)
    # force the decompile while the watcher is still attached (lazy tables
    # would otherwise be read later, after removeHandler)
    for tag in ("GSUB", "GPOS"):
        chk[tag].table
    logging.getLogger("fontTools").removeHandler(watch)
    if watch.hits:
        print("CORRUPT COVERAGE ON RE-READ: %d" % len(watch.hits))
        raise SystemExit(1)

    for tag in ("GSUB", "GPOS"):
        t = chk[tag].table
        print("%s scripts: %s" % (tag, [s.ScriptTag for s in t.ScriptList.ScriptRecord]))
        print("%s lookups: %d" % (tag, len(t.LookupList.Lookup)))

    if not args.no_woff2:
        woff2 = args.woff2 or os.path.splitext(out)[0] + ".woff2"
        chk.flavor = "woff2"
        chk.save(woff2)
        print("saved %s  %.1f MB" % (woff2, os.path.getsize(woff2) / 1048576))


if __name__ == "__main__":
    main()