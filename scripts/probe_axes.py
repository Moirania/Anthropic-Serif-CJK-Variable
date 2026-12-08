#!/usr/bin/env python3
"""Report the real master grid of a variable font from its gvar/GPOS regions."""
import sys
from collections import Counter
from fontTools.ttLib import TTFont


def to_user(axes, regions):
    out = {}
    for a in axes:
        r = regions.get(a.axisTag, (0.0, 0.0, 0.0))
        n = r[1] if isinstance(r, (tuple, list)) else r
        if n >= 0:
            u = a.defaultValue + n * (a.maxValue - a.defaultValue)
        else:
            u = a.defaultValue + n * (a.defaultValue - a.minValue)
        out[a.axisTag] = round(u, 3)
    return tuple(sorted(out.items()))


def collect(font):
    axes = font["fvar"].axes
    peaks = Counter()
    gvar = font["gvar"]
    for glyph, tvs in gvar.variations.items():
        for tv in tvs:
            peaks[to_user(axes, tv.axes)] += 1
    return axes, peaks


for path in sys.argv[1:]:
    f = TTFont(path, lazy=True)
    axes, peaks = collect(f)
    print("==", path)
    print("  axes:", [(a.axisTag, a.minValue, a.maxValue, a.defaultValue) for a in axes])
    print("  distinct gvar regions:", len(peaks))
    for k, n in peaks.most_common(20):
        print("   ", dict(k), "glyphs:", n)
    f.close()