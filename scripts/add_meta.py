#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Post-process the assembled VF: STAT table, named instances, line metrics.

None of this needs varLib.build again - it only edits fvar/STAT/OS/2/name,
so it runs in about a minute on the existing artifact.
"""
import argparse
import os
import sys

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._f_v_a_r import NamedInstance
from fontTools.otlLib.builder import buildStatTable

FAMILY = "Claude Serif"
PSFAMILY = "ClaudeSerif"

INSTANCES = [
    (300, "Light", "Light"),
    (400, "Regular", "Regular"),
    (500, "Medium", "Medium"),
    (600, "SemiBold", "SemiBold"),
    (700, "Bold", "Bold"),
    (800, "ExtraBold", "ExtraBold"),
    (900, "Black", "Black"),
]

# (wght) -> (subfamily label, PostScript suffix) for the italic file. 400 is
# plain "Italic", the way a four-style family names its italic cut.
ITALIC_LABEL = {400: ("Italic", "Italic")}


def instance_list(italic):
    """(wght, label, PostScript suffix) for the fvar named instances."""
    out = []
    for wght, label, ps in INSTANCES:
        if italic:
            label_it, ps_it = ITALIC_LABEL.get(wght, (label + " Italic",
                                                      ps + "Italic"))
            out.append((wght, label_it, ps_it))
        else:
            out.append((wght, label, ps))
    return out

WEIGHT_AXIS_VALUES = [
    dict(value=300, name="Light"),
    dict(value=400, name="Regular", flags=0x2),   # elidable
    dict(value=500, name="Medium"),
    dict(value=600, name="SemiBold"),
    dict(value=700, name="Bold"),
    dict(value=800, name="ExtraBold"),
    dict(value=900, name="Black"),
]

OPSZ_AXIS_VALUES = [
    dict(nominalValue=16, rangeMinValue=16, rangeMaxValue=31, name="Text"),
    dict(nominalValue=48, rangeMinValue=32, rangeMaxValue=48, name="Display"),
]

ITAL_AXIS_VALUES = [
    dict(nominalValue=0, name="Roman", flags=0x2),   # elidable
    dict(nominalValue=1, name="Italic"),
]


def set_name(font, name_id, value):
    table = font["name"]
    for rec in list(table.names):
        if rec.nameID == name_id:
            table.names.remove(rec)
    table.setName(value, name_id, 3, 1, 0x409)
    table.setName(value, name_id, 1, 0, 0)


def add_named_instances(font, italic):
    fvar = font["fvar"]
    fvar.instances = []
    next_id = 256
    for wght, label, ps in instance_list(italic):
        sub_id = next_id
        ps_id = next_id + 1
        next_id += 2
        set_name(font, sub_id, label)
        set_name(font, ps_id, "%s-%s" % (PSFAMILY, ps))
        inst = NamedInstance()
        inst.coordinates = {"wght": wght, "opsz": 16}
        inst.subfamilyNameID = sub_id
        inst.postscriptNameID = ps_id
        inst.flags = 0
        fvar.instances.append(inst)
    print("named instances: %d" % len(fvar.instances))


def add_stat(font, italic):
    axes = [
        dict(tag="wght", name="Weight", ordering=0, values=WEIGHT_AXIS_VALUES),
        dict(tag="opsz", name="Optical Size", ordering=1, values=OPSZ_AXIS_VALUES),
    ]
    if italic:
        # A separate italic file still declares the ital axis in STAT, with the
        # single value it represents -- that is how style linking finds the
        # matching roman/italic pair.
        axes.append(dict(tag="ital", name="Italic", ordering=2,
                         values=[dict(nominalValue=1, name="Italic")]))
    buildStatTable(font, axes, elidedFallbackName="Regular")
    print("STAT: %d axis records, %d axis values" %
          (len(font["STAT"].table.DesignAxisRecord.Axis),
           len(font["STAT"].table.AxisValueArray.AxisValue)))


def fix_metrics(font, italic=False):
    head, os2, hhea = font["head"], font["OS/2"], font["hhea"]
    if italic:
        os2.fsSelection |= 0b1
        head.macStyle |= 0b10
        os2.fsSelection &= ~0b1000000        # not REGULAR
    else:
        os2.fsSelection &= ~0b1
        head.macStyle &= ~0b10
    print("head bbox: x %d..%d  y %d..%d" %
          (head.xMin, head.xMax, head.yMin, head.yMax))
    # Do NOT derive the win metrics from the raw bbox: it is dragged out by
    # the Anthropic/Claude PUA logo glyphs (up to 6.7 em wide) and by the
    # vertical-form marks (U+3031 reaches y=2590), which would give every
    # legacy Windows app a 1.9 em line height. Real text stays well inside
    # +/-1.1 em, so publish CJK-typical win metrics instead.
    os2.usWinAscent = 2200
    os2.usWinDescent = 700
    os2.fsSelection |= 0b10000000          # USE_TYPO_METRICS
    os2.sTypoLineGap = 0
    hhea.lineGap = 0
    print("typo metrics: %d / %d (%.2f em)  win: %d / %d (%.2f em)" %
          (os2.sTypoAscender, os2.sTypoDescender,
           (os2.sTypoAscender - os2.sTypoDescender) / head.unitsPerEm,
           os2.usWinAscent, os2.usWinDescent,
           (os2.usWinAscent + os2.usWinDescent) / head.unitsPerEm))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ttf", default="fonts/AnthropicSerifCJK-VF.ttf")
    ap.add_argument("--out", default=None,
                    help="write TTF here instead of in place (keeps inputs pristine)")
    ap.add_argument("--woff2", default="fonts/AnthropicSerifCJK-VF.woff2")
    ap.add_argument("--family", default=None,
                    help="family name, for shipping a renamed variant")
    ap.add_argument("--psfamily", default=None,
                    help="PostScript family, defaults to family without spaces")
    ap.add_argument("--no-woff2", action="store_true")
    ap.add_argument("--italic", action="store_true",
                    help="mark the font italic (sibling file of the roman VF)")
    args = ap.parse_args()

    family = args.family or FAMILY
    psfamily = args.psfamily or family.replace(" ", "")
    globals()["FAMILY"] = family
    globals()["PSFAMILY"] = psfamily

    out = args.out or args.ttf
    font = TTFont(args.ttf)
    italic = args.italic
    subfamily = "Italic" if italic else "Regular"
    set_name(font, 1, family)
    set_name(font, 2, subfamily)
    set_name(font, 3, "%s; 1.000; %s" % (family, psfamily))
    set_name(font, 4, family + (" Italic" if italic else ""))
    set_name(font, 6, "%s-%s" % (psfamily, subfamily.replace(" ", "")))
    set_name(font, 16, family)
    set_name(font, 17, subfamily)
    add_named_instances(font, italic)
    add_stat(font, italic)
    fix_metrics(font, italic)

    font.flavor = None
    font.save(out)
    print("saved %s  %.1f MB" % (out, os.path.getsize(out) / 1048576))

    if not args.no_woff2:
        font.flavor = "woff2"
        font.save(args.woff2)
        print("saved %s  %.1f MB" % (args.woff2, os.path.getsize(args.woff2) / 1048576))


if __name__ == "__main__":
    main()