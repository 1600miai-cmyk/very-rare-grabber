"""Glass TTY VT220 with its built-in scan gaps filled: every glyph row (a 50-unit bar on a
100-unit pitch) is stretched vertically about its centre so the rows touch. Every dot is also
made one half-dot wider to the right: the VT220's own "dot stretching", baked in, because
Qt does not draw a synthetic bold for this face (the text looked thin)."""
import sys
from fontTools.ttLib import TTFont
src, dst, k = sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 2.1
STRETCH = int(sys.argv[4]) if len(sys.argv) > 4 else 50     # dot stretching, font units
f = TTFont(src)
glyf = f["glyf"]
for name in f.getGlyphOrder():
    g = glyf[name]
    if g.isComposite() or g.numberOfContours <= 0:
        continue
    co = g.coordinates
    s = 0
    for e in g.endPtsOfContours:
        ys = [co[i][1] for i in range(s, e + 1)]
        lo, hi = min(ys), max(ys)
        if hi - lo <= 60:                       # a scan row: stretch it to fill the gap
            c = (lo + hi) / 2
            xs = [co[i][0] for i in range(s, e + 1)]
            mid = (min(xs) + max(xs)) / 2
            for i in range(s, e + 1):
                x, y = co[i]
                co[i] = (x + (STRETCH if x > mid else 0), round(c + (y - c) * k))
        s = e + 1
    g.recalcBounds(glyf)
for rec in f["name"].names:
    if rec.nameID in (1, 3, 4, 6, 16, 21):
        t = rec.toUnicode()
        t = t.replace("Glass TTY VT220", "Glass TTY Solid").replace("Glass_TTY_VT220", "GlassTTYSolid").replace("GlassTTYVT220", "GlassTTYSolid")
        rec.string = t
f["head"].yMin = min(f["head"].yMin, -200)
f.save(dst)
