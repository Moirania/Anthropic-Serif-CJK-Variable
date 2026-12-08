#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 2: assemble the masters into one variable font with varLib.build.

Axes: wght 300..900 (default 400), opsz 16..48 (default 16).
The default master is (400, 16), so a page that never sets font-weight still
gets Body at 400 rather than the Latin source's own default of 300.

With --italic the same grid is built from the `master-i-*` masters that
build_masters.py writes next to the roman ones. That is a second, sibling
variable font rather than an `ital` axis: roman and italic are drawn
independently, so they share no outline topology and cannot interpolate.
"""
import argparse
import logging
import os
import sys

from fontTools.designspaceLib import (AxisDescriptor, DesignSpaceDocument,
                                      SourceDescriptor)
from fontTools.ttLib import TTFont
from fontTools.varLib import build as varlib_build

WGHT = [300, 400, 500, 600, 700, 800, 900]
OPSZ = [16, 48]
ITAL = [0, 1]

FAMILY = "Claude Serif"
VERSION = "Version 1.000"
NOTICE = (
    "Anthropic Serif CJK VF. Latin outlines: Anthropic Serif Web Text, "
    "copyright Anthropic, PBC; proprietary and not relicensed by this project. "
    "CJK outlines: Noto Serif CJK SC (Source Han Serif), copyright 2017-2022 "
    "Adobe, SIL Open Font License 1.1. Rare CJK Ext.B glyphs: copyright (c) "
    "2011 GlyphWiki Project, SIL Open Font License 1.1. This is a modified "
    "composite; the Reserved Font Names 'Noto' and 'Source Han' are not used."
)


def set_name(font, name_id, value):
    table = font["name"]
    for rec in list(table.names):
        if rec.nameID == name_id:
            table.names.remove(rec)
    table.setName(value, name_id, 3, 1, 0x409)
    table.setName(value, name_id, 1, 0, 0)


def master_path(masters, w, o, italic=0):
    if italic:
        return os.path.join(masters, "master-i-w%d-o%d.ttf" % (w, o))
    return os.path.join(masters, "master-w%d-o%d.ttf" % (w, o))


def has_italic_masters(masters):
    return all(os.path.exists(master_path(masters, w, o, 1))
               for w in WGHT for o in OPSZ)


def make_designspace(masters, italic=False):
    ds = DesignSpaceDocument()
    # NOTE: designspace locations are keyed by axis *name*, not tag, while the
    # XML writer needs an explicit tag. Standard names let fontTools attach the
    # right localized labels.
    for name, tag, lo, hi, default in (
            ("weight", "wght", 300, 900, 400),
            ("optical", "opsz", 16, 48, 16)):
        axis = AxisDescriptor()
        axis.name, axis.tag = name, tag
        axis.minimum, axis.maximum, axis.default = lo, hi, default
        ds.addAxis(axis)

    if italic and not has_italic_masters(masters):
        raise SystemExit("no master-i-*.ttf in %s (build with build_masters.py)"
                         % masters)

    default_source = None
    for w in WGHT:
        for o in OPSZ:
            src = SourceDescriptor()
            src.path = os.path.abspath(master_path(masters, w, o,
                                                   1 if italic else 0))
            src.name = "w%d-o%d" % (w, o)
            src.familyName = FAMILY
            src.styleName = "Italic" if italic else "Regular"
            src.location = {"weight": w, "optical": o}
            ds.addSource(src)
            if (w, o) == (400, 16):
                src.copyInfo = True
                src.copyLib = True
                src.copyFeatures = True
                default_source = src
    ds.default = default_source
    return ds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--masters", default="build/masters")
    ap.add_argument("--out", default="build/vf-base.ttf")
    ap.add_argument("--woff2", default=None)
    ap.add_argument("--designspace", default="build/vf.designspace")
    ap.add_argument("--no-woff2", action="store_true")
    ap.add_argument("--family", default=None,
                    help="change the family name baked into the name table")
    ap.add_argument("--italic", action="store_true",
                    help="build from the master-i-* set and mark styles italic")
    ap.add_argument("--iup-tolerance", type=float, default=0.5,
                    help="gvar IUP delta tolerance in font units (0.5 = varLib "
                         "default; 2.0 keeps ~50%% of the point deltas)")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="log varLib progress (needed to see anything during the build)")
    args = ap.parse_args()

    if args.family:
        globals()["FAMILY"] = args.family

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(message)s", stream=sys.stdout)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    if args.iup_tolerance != 0.5:
        # varLib.build() hardcodes _add_gvar(..., optimize=optimize), so the IUP
        # tolerance has to be injected through the module-level function.
        import fontTools.varLib as _varlib
        _orig_add_gvar = _varlib._add_gvar

        def _add_gvar_tol(font, masterModel, master_ttfs, tolerance=0.5,
                          optimize=True):
            return _orig_add_gvar(font, masterModel, master_ttfs,
                                  tolerance=args.iup_tolerance, optimize=optimize)

        _varlib._add_gvar = _add_gvar_tol
        print("gvar IUP tolerance: %.2f" % args.iup_tolerance, flush=True)
    ds = make_designspace(args.masters, italic=args.italic)
    ds.write(args.designspace)
    print("designspace: %s  masters: %d  axes: %s  %s"
          % (args.designspace, len(ds.sources),
             [a.tag for a in ds.axes], "italic" if args.italic else "roman"),
          flush=True)

    print("varLib.build starting ...", flush=True)
    vf, _, _ = varlib_build(ds, exclude=["STAT"])
    print("varLib.build ok: glyphs %d" % vf["maxp"].numGlyphs, flush=True)

    subfamily = "Italic" if args.italic else "Regular"
    ps = FAMILY.replace(" ", "") + ("-Italic" if args.italic else "-Regular")
    set_name(vf, 0, NOTICE)
    set_name(vf, 1, FAMILY)
    set_name(vf, 2, subfamily)
    set_name(vf, 4, FAMILY + (" Italic" if args.italic else ""))
    set_name(vf, 5, VERSION)
    set_name(vf, 6, ps)
    set_name(vf, 13, "SIL Open Font License, Version 1.1 (CJK part only)")
    set_name(vf, 14, "https://openfontlicense.org/")
    set_name(vf, 16, FAMILY)
    set_name(vf, 17, subfamily)

    os2 = vf["OS/2"]
    os2.usWeightClass = 400
    if args.italic:
        os2.fsSelection = (os2.fsSelection & ~0b100000) | 0b1     # ITALIC
        vf["head"].macStyle |= 0b10
    else:
        os2.fsSelection = (os2.fsSelection & ~0b100001) | 0b1000000  # REGULAR
        vf["head"].macStyle &= ~0b10
    os2.sTypoAscender, os2.sTypoDescender = 1985, -515
    os2.usWinAscent, os2.usWinDescent = 1985, 515
    hhea = vf["hhea"]
    hhea.ascent, hhea.descent, hhea.lineGap = 1985, -515, 0

    for tag in ("DSIG",):
        if tag in vf:
            del vf[tag]

    vf.flavor = None
    vf.save(args.out)
    with open(args.out, "rb") as fh:
        magic = fh.read(4)
    if magic not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        raise SystemExit("output is not an sfnt: magic %r (flavor=%r)"
                         % (magic, vf.flavor))
    print("saved %s  %.1f MB" % (args.out, os.path.getsize(args.out) / 1048576),
          flush=True)

    if not args.no_woff2 and args.woff2:
        vf.flavor = "woff2"
        vf.save(args.woff2)
        print("saved %s  %.1f MB" % (args.woff2, os.path.getsize(args.woff2) / 1048576),
              flush=True)


if __name__ == "__main__":
    main()