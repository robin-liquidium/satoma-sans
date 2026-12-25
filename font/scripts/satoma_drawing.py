"""Satoma's own figures, punctuation, and letters. Licensed under SIL OFL 1.1.

Every shape here is constructed from strokes: a centre line, plus an elliptical
nib whose width is the style's vertical stem (V) and whose height is its
horizontal bar (H), both measured from Satoma's letters. No outline, control
point, or kerning value is read from another typeface.
"""
import math

import pathops
from fontTools.misc.transform import Identity
from fontTools.pens.transformPen import TransformPen

CAP, OVER, XH = 700, 10, 511  # cap height, round overshoot, x-height
ROUND = .565  # quarter-curve tension: a touch fuller than a true ellipse


# Geometry ----------------------------------------------------------------------

def quarter(start, end, corner, k=ROUND):
    pull = lambda p: (p[0] + (corner[0]-p[0])*k, p[1] + (corner[1]-p[1])*k)
    return (start, pull(start), pull(end), end)


def line(a, b):
    return (a, tuple(a[i] + (b[i]-a[i])/3 for i in (0, 1)), tuple(a[i] + (b[i]-a[i])*2/3 for i in (0, 1)), b)


def curve(a, direction_a, reach_a, b, direction_b, reach_b):
    """Cubic leaving a along direction_a and arriving at b along direction_b."""
    unit = lambda d: (d[0]/math.hypot(*d), d[1]/math.hypot(*d))
    da, db = unit(direction_a), unit(direction_b)
    return (a, (a[0]+da[0]*reach_a, a[1]+da[1]*reach_a), (b[0]-db[0]*reach_b, b[1]-db[1]*reach_b), b)


def at(c, t):
    u = 1-t
    return tuple(u**3*c[0][i] + 3*u*u*t*c[1][i] + 3*u*t*t*c[2][i] + t**3*c[3][i] for i in (0, 1))


def tangent(c, t):
    u = 1-t
    return tuple(3*u*u*(c[1][i]-c[0][i]) + 6*u*t*(c[2][i]-c[1][i]) + 3*t*t*(c[3][i]-c[2][i]) for i in (0, 1))


def head_of(c, t):
    """The first part of a cubic, up to t."""
    mix = lambda p, q: tuple(p[i] + (q[i]-p[i])*t for i in (0, 1))
    a, b, d = mix(c[0], c[1]), mix(c[1], c[2]), mix(c[2], c[3])
    return (c[0], a, mix(a, b), mix(mix(a, b), mix(b, d)))


def edge(segments, v, h, side):
    """Exact nib-edge points, joined by Hermite cubics that share its tangents."""
    def offset(c, t):
        (x, y), (dx, dy) = at(c, t), tangent(c, t)
        nx, ny = -dy*side, dx*side
        scale = math.sqrt((v/2*nx)**2 + (h/2*ny)**2)
        return x + (v/2)**2*nx/scale, y + (h/2)**2*ny/scale
    out = []
    for c in segments:
        parts = 3; step = 1/parts; e = 1e-4
        for i in range(parts):
            t0, t1 = i*step, (i+1)*step
            p0, p1 = offset(c, t0), offset(c, t1)
            d0 = [(b-a)/e for a, b in zip(p0, offset(c, t0+e))]
            d1 = [(b-a)/e for a, b in zip(offset(c, t1-e), p1)]
            out.append((p0, tuple(p0[k]+d0[k]*step/3 for k in (0, 1)), tuple(p1[k]-d1[k]*step/3 for k in (0, 1)), p1))
    return out


def nib(v, h, dx, dy):
    """Thickness of a stroke travelling along (dx, dy)."""
    return math.sqrt((v*dy)**2 + (h*dx)**2)/math.hypot(dx, dy)


def contour(segments):
    path = pathops.Path(); pen = path.getPen()
    pen.moveTo(segments[0][0])
    for c in segments: pen.curveTo(*c[1:])
    pen.closePath()
    return path


def stroke(segments, v, h):
    left = edge(segments, v, h, 1); right = edge(segments, v, h, -1)
    back = [tuple(reversed(c)) for c in reversed(right)]
    return union(contour(left + [line(left[-1][3], back[0][0])] + back))


def polygon(*points):
    path = pathops.Path(); pen = path.getPen()
    pen.moveTo(points[0])
    for p in points[1:]: pen.lineTo(p)
    pen.closePath()
    return path


def box(x0, y0, x1, y1):
    return polygon((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def oval_line(x0, y0, x1, y1, k=ROUND):
    cx, cy = (x0+x1)/2, (y0+y1)/2
    return [quarter((x0, cy), (cx, y1), (x0, y1), k), quarter((cx, y1), (x1, cy), (x1, y1), k),
            quarter((x1, cy), (cx, y0), (x1, y0), k), quarter((cx, y0), (x0, cy), (x0, y0), k)]


def disc(cx, cy, width, height=None):
    height = height or width
    return contour(oval_line(cx-width/2, cy-height/2, cx+width/2, cy+height/2, .5523))


def ring(x0, y0, x1, y1, v, h, k=ROUND):
    """Oval band whose outer extremes are the given box."""
    centre = oval_line(x0+v/2, y0+h/2, x1-v/2, y1-h/2, k)
    return cut(contour(edge(centre, v, h, 1)), contour(edge(centre, v, h, -1)))


def union(first, *others):
    # One at a time: the batch builder mis-winds overlaps between closed bands.
    out = pathops.op(first, pathops.Path(), pathops.PathOp.UNION, fix_winding=True)
    for other in others: out = pathops.op(out, other, pathops.PathOp.UNION, fix_winding=True)
    return out


def cut(path, *others):
    for other in others: path = pathops.op(path, other, pathops.PathOp.DIFFERENCE, fix_winding=True)
    return path


def clip(path, x0=-3000, y0=-3000, x1=3000, y1=3000):
    return pathops.op(path, box(x0, y0, x1, y1), pathops.PathOp.INTERSECTION, fix_winding=True)


def move(path, dx=0, dy=0, sx=1, sy=1):
    out = pathops.Path()
    path.draw(TransformPen(out.getPen(), (sx, 0, 0, sy, dx, dy)))
    return union(out) if sx*sy < 0 else out


# Shapes ------------------------------------------------------------------------

class Style:
    """Stem weights of one style and interpolation between optical targets."""
    def __init__(self, v, h, dot):
        self.v, self.h, self.dot = v, h, dot

    def __call__(self, thin, regular, black):
        v = self.v
        return regular + (thin-regular)*(70-v)/48 if v < 70 else regular + (black-regular)*(v-70)/104


def zero(s):
    return ring(0, -OVER, s(518, 512, 556), CAP+OVER, s.v, s.h, s(.572, .575, .592))


def one(s):
    run, angle = s(126, 122, 128), math.radians(s(38, 37, 34))
    left = run + s(4, 6, 10); right = left + s.v; t = s.h*s(1, 1.02, 1.06)
    top = (left + s(0, 4, 26), CAP)
    length = top[0]/math.cos(angle)
    tip = (0, CAP - length*math.sin(angle))
    inner = (t*math.sin(angle), tip[1] - t*math.cos(angle))
    joint = (left, inner[1] + (left-inner[0])*math.tan(angle))
    return polygon((right, 0), (right, CAP), top, tip, inner, joint, (left, 0))


def two(s):
    v, h = s.v, s.h; w = s(446, 452, 498)
    x0, x1 = v/2 + s(6, 6, 4), w - v/2 - s(10, 10, 8); cx = (x0+x1)/2; top = CAP+OVER-h/2
    shoulder = s(508, 506, 492); knee = (x1 - s(92, 92, 86), s(318, 322, 318))
    # Aim the diagonal so its upper edge lands just above the base's corner.
    foot = (v*.4, h)
    for _ in range(20):
        dx, dy = foot[0]-knee[0], foot[1]-knee[1]; length = math.hypot(dx, dy)
        t = nib(v, h, dx, dy)/2; nx, ny = dy/length, -dx/length
        edge_x, edge_y = knee[0]+nx*t, knee[1]+ny*t
        landing = edge_y + (0-edge_x)*dy/dx
        foot = (foot[0], foot[1] + (h + s(4, 8, 14) - landing)*.8)
    slope = (foot[0]-knee[0], foot[1]-knee[1])
    bowl = stroke([quarter((x0, s(502, 498, 476)), (cx, top), (x0, top)), quarter((cx, top), (x1, shoulder), (x1, top)),
                   curve((x1, shoulder), (0, -1), 82, knee, slope, 74), line(knee, (foot[0]+slope[0], foot[1]+slope[1]))], v, h)
    return union(clip(bowl, x0=0, y0=0), box(0, 0, w, h))


def three(s):
    v, h = s.v, s.h*s(1, 1, .93); w = s(452, 458, 512); mid = s(377, 375, 371)
    top, bottom = CAP+OVER-h/2, -OVER+h/2
    a0, a1 = v/2 + s(20, 20, 16), w - v/2 - s(26, 25, 20)
    b0, b1 = v/2, w - v/2; ca, cb = (a0+a1)/2, (b0+b1)/2; bar = s(168, 164, 158)
    upper = [quarter((a0, s(520, 518, 506)), (ca, top), (a0, top)), quarter((ca, top), (a1, (top+mid)/2), (a1, top)),
             quarter((a1, (top+mid)/2), (ca+6, mid), (a1, mid)), line((ca+6, mid), (bar, mid))]
    lower = [line((bar, mid), (cb-4, mid)), quarter((cb-4, mid), (b1, (mid+bottom)/2), (b1, mid)),
             quarter((b1, (mid+bottom)/2), (cb, bottom), (b1, bottom)), quarter((cb, bottom), (b0, s(182, 184, 200)), (b0, bottom))]
    return union(stroke(upper, v, h), stroke(lower, v, h))


def four(s):
    v, h = s.v, s.h; w = s(470, 478, 538); right = w - s(84, 78, 66); left = right - v
    bar = s(150, 148, 128); corner = bar + h + s(6, 10, 22)
    apex = (left - s(6, 14, 30), CAP); base = (0, corner)
    dx, dy = apex[0]-base[0], apex[1]-base[1]; length = math.hypot(dx, dy)
    t = math.sqrt((v*dy/length)**2 + (h*dx/length)**2)*s(1, .98, .9)
    ox, oy = base[0] + t*dy/length, base[1] - t*dx/length
    on = lambda x: oy + (x-ox)*dy/dx
    counter_x = ox + (bar+h-oy)*dx/dy
    outer = polygon((right, 0), (right, bar), (w, bar), (w, bar+h), (right, bar+h), (right, CAP), apex, base, (0, bar), (left, bar), (left, 0))
    return cut(outer, polygon((counter_x, bar+h), (left, on(left)), (left, bar+h)))


def five(s):
    v, h = s.v, s.h*s(1, 1, .95); w = s(456, 460, 510)
    x0, x1 = v/2, w-v/2; cx = (x0+x1)/2; bottom = -OVER+h/2; top = s(450, 452, 466) - h/2
    heel = s(318, 316, 296); lean = s(30, 32, 34); foot = 14; slab = foot + v*.98
    at_y = lambda y: foot + lean*(y-heel)/(CAP-heel)
    stem = polygon((foot, heel), (slab, heel), (at_y(CAP)+v*.98, CAP), (at_y(CAP), CAP))
    # The bowl's inner edge leaves the stem exactly at the heel's right corner.
    away = (s(.78, .78, .85), 1); nx, ny = -away[1], away[0]
    scale = math.sqrt((v/2*nx)**2 + (h/2*ny)**2)
    start = (slab + (v/2)**2*nx/scale, heel + (h/2)**2*ny/scale)
    bowl = stroke([curve(start, away, s(70, 66, 40), (cx+4, top), (1, 0), s(92, 90, 70)), quarter((cx+4, top), (x1, (top+bottom)/2), (x1, top)),
                   quarter((x1, (top+bottom)/2), (cx, bottom), (x1, bottom)), quarter((cx, bottom), (x0, s(180, 182, 184)), (x0, bottom))], v, h)
    left = polygon((-400, heel-1), (foot, heel-1), (foot, heel), (at_y(CAP), CAP), (-400, CAP))
    return union(stem, cut(bowl, left), box(at_y(CAP), CAP-h, w-s(40, 38, 34), CAP))


def six(s):
    v, h = s.v, s.h; w = s(472, 474, 532); top = s(452, 454, 474)
    centre = oval_line(v/2, -OVER+h/2, w-v/2, top-h/2)
    outer, inner = edge(centre, v, h, 1), edge(centre, v, h, -1)
    # A straight diagonal, exactly tangent to the bowl's upper-left curve.
    angle = math.radians(s(33.5, 33, 30)); dx, dy = math.sin(angle), math.cos(angle)
    touch = max((at(c, i/60) for c in outer[:3] for i in range(61)), key=lambda p: -p[0]*dy + p[1]*dx)
    reach = (CAP-touch[1])/dy; t = nib(v, h, dx, dy)
    head = (touch[0]+dx*reach, CAP); end = (head[0]+t/dy, CAP); inside = (end[0]-dx*(CAP-top*.8)/dy, top*.8)
    return cut(union(contour(outer), polygon(touch, head, end, inside)), contour(inner))


def seven(s):
    v, h = s.v, s.h; w = s(430, 436, 496); drop = CAP - h - s(4, 10, 24)
    foot = s(92, 90, 84); t = v*1.09
    dx, dy = w - foot - t, drop
    inner = foot + (CAP-h)*dx/dy
    return polygon((0, CAP), (w, CAP), (w, drop), (foot+t, 0), (foot, 0), (inner, CAP-h), (0, CAP-h))


def eight(s):
    v, h = s.v, s.h*s(1, 1, .92); w = s(466, 470, 534); inset = s(28, 27, 22); mid = s(382, 380, 376)
    return union(ring(inset, mid-h/2, w-inset, CAP+OVER, v*s(1, .99, .95), h), ring(0, -OVER, w, mid+h/2, v, h))


def nine(s):
    shape = six(s); x0, _, x1, _ = shape.bounds
    return move(shape, x0+x1, CAP, -1, -1)


DIGITS = dict(zip("0123456789", (zero, one, two, three, four, five, six, seven, eight, nine)))


# Punctuation and symbols -------------------------------------------------------

def period(s):
    return disc(s.dot/2, s.dot/2, s.dot)


def comma(s):
    """The period, with a tail that falls from its right side."""
    d = s.dot; r = d/2; k = .5523*r; depth = s(-104, -118, -150)
    tip = (d*s(.16, .15, .2), depth); cut_end = (tip[0]-d*s(.14, .12, .1), depth + s(12, 16, 30))
    path = pathops.Path(); pen = path.getPen()
    pen.moveTo((0, r)); pen.curveTo((0, r+k), (r-k, d), (r, d)); pen.curveTo((r+k, d), (d, r+k), (d, r))
    pen.curveTo((d, r-d*.62), (d*.72, depth*.48), tip); pen.lineTo(cut_end)
    pen.curveTo((d*.34, depth*.52), (d*.47, depth*.24), (d*.5, 0))
    pen.curveTo((r-k, 0), (0, r-k), (0, r)); pen.closePath()
    return path


def quote(s, turned=False):
    """Closing quote: the comma, raised to cap height. Turned for opening."""
    shape = comma(s); x0, y0, x1, y1 = shape.bounds
    shape = move(shape, 0, CAP-y1)
    return move(shape, x0+x1, 2*CAP-(y1-y0), -1, -1) if turned else shape


def pair(shape, gap):
    x0, _, x1, _ = shape.bounds
    return union(shape, move(shape, x1-x0+gap))


def semicolon(s):
    return union(comma(s), move(period(s), 0, s(440, 432, 356)))


def question(s, dot=True):
    v, h = s.v, s.h; w = s(392, 404, 472)
    x0, x1 = v/2, w-v/2; cx = (x0+x1)/2; top = CAP+OVER-h/2; neck = s(188, 200, 232)
    foot = cx - s(4, 4, 0)
    hook = stroke([quarter((x0, s(512, 508, 492)), (cx, top), (x0, top)), quarter((cx, top), (x1, s(528, 526, 512)), (x1, top)),
                   curve((x1, s(528, 526, 512)), (0, -1), s(96, 96, 80), (foot, neck+s(70, 64, 34)), (0, -1), s(116, 112, 76)),
                   line((foot, neck+s(70, 64, 34)), (foot, neck))], v, h)
    return union(hook, move(period(s), foot-s.dot/2)) if dot else hook


def ampersand(s):
    v, h = s.v*s(1, .98, .88), s.h*s(1, 1, .88); w = s(566, 574, 664)
    top, bottom = CAP+OVER-h/2, -OVER+h/2
    a0, a1 = s(98, 96, 78)+v/2, s(394, 398, 448)-v/2; ca = (a0+a1)/2; waist = s(552, 550, 542)
    x0 = v/2; low = s(180, 182, 194); cb = s(224, 226, 250); arm = (w - s(66, 66, 62) - v/2, s(330, 330, 330))
    leg = (w - v*.72, 0); fork = (a0 + s(40, 40, 44), s(428, 430, 432)); slope = (fork[0]-leg[0], fork[1]-leg[1])
    path = [line((leg[0]-slope[0]*.3, leg[1]-slope[1]*.3), fork), curve(fork, slope, 50, (a0, waist), (0, 1), 46),
            quarter((a0, waist), (ca, top), (a0, top)), quarter((ca, top), (a1, waist), (a1, top)),
            curve((a1, waist), (0, -1), 84, (s(214, 214, 226), s(362, 362, 360)), (-1, -.62), 74),
            curve((s(214, 214, 226), s(362, 362, 360)), (-1, -.62), 78, (x0, low), (0, -1), 76),
            quarter((x0, low), (cb, bottom), (x0, bottom)), curve((cb, bottom), (1, 0), s(150, 150, 150), arm, (.12, 1), s(150, 150, 130))]
    # Two overlapping strokes: a single one would cross itself at the waist.
    body = union(stroke(path[:4], v, h), stroke(path[3:], v, h))
    return clip(body, y0=-OVER)


def at_sign(s):
    v, h = s.v*s(1, .9, .62), s.h*s(1, .9, .66); w = s(760, 768, 850); low, high = -128, 632
    x0, x1 = v/2, w-v/2; cx = (x0+x1)/2; cy = (low+high)/2
    r = s(158, 158, 176); bowl_x0 = cx - r - s(12, 12, 6); bowl_x1 = cx + r - s(12, 12, 6)
    bowl = ring(bowl_x0, cy-s(196, 196, 206), bowl_x1, cy+s(196, 196, 206), v, h)
    stem_x = bowl_x1 - v/2; hook = s(112, 114, 142)
    outer = [line((stem_x, cy+s(186, 186, 196)), (stem_x, cy-s(70, 70, 66))),
             quarter((stem_x, cy-s(70, 70, 66)), ((stem_x+x1)/2+s(4,4,4), cy-s(196, 196, 206)+h/2), (stem_x, cy-s(196, 196, 206)+h/2)),
             quarter(((stem_x+x1)/2+s(4,4,4), cy-s(196, 196, 206)+h/2), (x1, cy), (x1, cy-s(196, 196, 206)+h/2)),
             quarter((x1, cy), (cx, high-h/2), (x1, high-h/2)), quarter((cx, high-h/2), (x0, cy), (x0, high-h/2)),
             quarter((x0, cy), (cx, low+h/2), (x0, low+h/2)),
             head_of(quarter((cx, low+h/2), (x1, cy), (x1, low+h/2)), s(.45, .45, .37))]
    return union(bowl, stroke(outer, v, h))


def percent(s, zeros=2):
    v, h = s.v*s(1, .86, .60), s.h*s(1, .88, .68); d = s(252, 262, 318); height = s(290, 300, 344)
    run = s(318, 318, 330); thick = s.v*s(1.05, .96, .68)
    w = 2*(d + s(84, 78, 42) - run*.3 + thick/2); a = (w-run-thick)/2
    shapes = [ring(0, CAP+OVER-height, d, CAP+OVER, v, h), polygon((a, 0), (a+thick, 0), (a+run+thick, CAP), (a+run, CAP))]
    shapes += [ring(x, -OVER, x+d, height-OVER, v, h) for x in (w-d+i*(d+s(38, 36, 24)) for i in range(zeros-1))]
    return union(*shapes)


# Letters -----------------------------------------------------------------------

def spine(s, w, height, v, h, inset, terminals):
    """S: two bowls and a diagonal spine, with level-cut terminals."""
    top, bottom = height+OVER-h/2, -OVER+h/2; a0, a1 = inset+v/2, w-inset*1.15-v/2; b0, b1 = v/2, w-v/2
    mid = (top+bottom)/2 + height*.012; ya, yb = (top+mid)/2 + height*.012, (mid+bottom)/2 - height*.004
    ca, cb = (a0+a1)/2, (b0+b1)/2; centre = (w/2, mid); lean = (1, -s(.36, .36, .36)); r = (top-mid)/2
    return stroke([quarter((a1, terminals[0]), (ca, top), (a1, top)), quarter((ca, top), (a0, ya), (a0, top)),
                   curve((a0, ya), (0, -1), r*.64, centre, lean, w*.265), curve(centre, lean, w*.265, (b1, yb), (0, -1), r*.64),
                   quarter((b1, yb), (cb, bottom), (b1, bottom)), quarter((cb, bottom), (b0, terminals[1]), (b0, bottom))], v, h)


def cap_s(s, w=None, height=CAP):
    return spine(s, w or s(456, 466, 528), height, s.v, s.h*s(1, 1, .93), s(20, 19, 14), (s(526, 520, 492), s(172, 178, 206)))


def small_s(s):
    return spine(s, s(352, 368, 430), XH, s.v*s(1, .98, .9), s.h*s(1, 1, .84), s(16, 14, 10), (s(384, 378, 356), s(126, 132, 154)))


def open_oval(w, y0, y1, v, h, low, high, reach):
    """C: an oval band opened on the right, with level-cut terminals."""
    return cut(ring(0, y0, w, y1, v, h, .572), box(w*reach, low, w+9, high))


def cap_c(s, w=None):
    w = w or s(662, 654, 690)
    return clip(open_oval(w, -OVER, CAP+OVER, s.v, s.h, s(214, 226, 254), s(486, 474, 446), .56), x1=w - s(16, 14, 10))


def small_c(s):
    w = s(452, 456, 500)
    return clip(open_oval(w, -OVER, XH+OVER, s.v*s(1, 1, .96), s.h, s(166, 172, 194), s(345, 339, 317), .56), x1=w - s(8, 7, 4))


def cap_g(s):
    w = s(668, 664, 706); bar = s(362, 366, 392); v, h = s.v, s.h
    body = cut(ring(0, -OVER, w, CAP+OVER, v, h, .572), box(w*.56, CAP/2, w+9, s(494, 484, 456)))
    return union(clip(body, x1=w), box(w*s(.52, .515, .5), bar-h, w-v*.5, bar), box(w-v, CAP/2-1, w, bar))


def cap_j(s):
    v, h = s.v, s.h; w = s(372, 384, 468); x0, x1 = v/2, w-v/2; cx = (x0+x1)/2; bottom = -OVER+h/2
    bend = s(196, 200, 214)
    return stroke([line((x1, CAP), (x1, bend)), quarter((x1, bend), (cx, bottom), (x1, bottom)), quarter((cx, bottom), (x0, bend-s(8, 8, 6)), (x0, bottom))], v, h)


def arms(s, stem, w, height, meet, split):
    """K/k: a straight upper arm that meets the stem, and a leg that leaves it."""
    t = s.v*s(1.12, 1.14, 1.05); right = w - s(16, 18, 14); base = stem - s.v*.2
    slope = (right-t-base)/(height-meet)
    arm_x = lambda y: base + (y-meet)*slope
    split_y = meet + (height-meet)*split; low = meet - t/slope - s.v
    arm = polygon((arm_x(low), low), (arm_x(height), height), (right, height), (arm_x(low)+t, low))
    leg = polygon((arm_x(split_y), split_y), (arm_x(split_y)+t, split_y), (w, 0), (w-t, 0))
    return clip(union(arm, leg), x0=stem-1, y0=0)


def dollar(s):
    body = cap_s(s); w = body.bounds[2]; t = s.v*s(1, .92, .8); cx = w/2 - s(1, 1, 1)
    return union(body, box(cx-t/2, CAP-s.h*.5, cx+t/2, CAP+s(92, 92, 84)), box(cx-t/2, -s(92, 92, 84), cx+t/2, s.h*.5))


def cent(s):
    body = small_c(s); w = body.bounds[2]; t = s.v*s(1, .92, .8); cx = w*.53
    return union(body, box(cx-t/2, XH-s.h*.5, cx+t/2, XH+s(92, 92, 84)), box(cx-t/2, -s(92, 92, 84), cx+t/2, s.h*.5))


def euro(s):
    w = s(574, 582, 628); left = s(56, 54, 48); h = s.h*s(1, .92, .74); y = CAP/2; gap = s(54, 50, 34)
    body = move(open_oval(w, -OVER, CAP+OVER, s.v, s.h, s(170, 176, 214), s(530, 524, 486), .56), left)
    body = clip(body, x1=left + w*.93)
    return union(body, *(box(0, a, w*s(.70, .70, .74)+left, a+h) for a in (y+gap/2, y-gap/2-h)))


def arrow(s, angle=0):
    v = (s.v+s.h)/2*s(1, 1, .86); w = s(660, 660, 690); head = s(206, 214, 262); cy = 350; a = v*.7071
    tip = (w, cy)
    shape = union(box(0, cy-v/2, w-v*.75, cy+v/2),
                  polygon(tip, (w-head, cy+head), (w-head-a, cy+head-a), (w-2*a, cy), (w-head-a, cy-head+a), (w-head, cy-head)))
    if not angle: return shape
    out = pathops.Path(); shape.draw(TransformPen(out.getPen(), Identity.translate(w/2, cy).rotate(math.radians(angle)).translate(-w/2, -cy)))
    return union(out)


# Placement ---------------------------------------------------------------------
# (left, right) side bearings of the finished Regular; other weights scale them
# by how open that weight's own capitals are.
SIDES = {
    "0": (32, 32), "1": (18, 60), "2": (28, 26), "3": (26, 30), "4": (20, 21), "5": (34, 30),
    "6": (32, 30), "7": (24, 16), "8": (30, 30), "9": (30, 32),
    ".": (42, 42), ",": (34, 42), ";": (34, 42), ":": (50, 50), "…": (46, 46), "·": (44, 44),
    "‘": (34, 26), "’": (26, 34), "“": (34, 26), "”": (26, 34), "‚": (34, 34), "„": (34, 34),
    "?": (30, 30), "¿": (30, 30), "&": (32, 8), "@": (36, 36), "%": (30, 30), "‰": (30, 30),
    "$": (34, 32), "¢": (32, 20), "€": (20, 22), "₿": (72, 28),
    "→": (40, 40), "←": (40, 40), "↑": (40, 40), "↓": (40, 40), "↗": (40, 40),
    "S": (34, 32), "s": (28, 26), "C": (29, 18), "c": (31, 16), "G": (29, 42), "J": (24, 70),
}
SMALL = {"¹": "1", "²": "2", "³": "3", "⁴": "4"}
FRACTIONS = {"½": "12", "¼": "14", "¾": "34"}


def small_digit(s, char, size=.5):
    """Superscript and fraction figures, drawn for their size, not shrunk."""
    k = s(1.0, .80, .60)/size
    return move(DIGITS[char](Style(s.v*k, s.h*k, s.dot)), sx=size, sy=size)


def fraction(s, top, bottom):
    a, b = small_digit(s, top), small_digit(s, bottom); t = s.v*s(1, .86, .56); run = 300; gap = s(26, 22, 6)
    aw, bw = a.bounds[2], b.bounds[2]; x = aw + gap - run*.5 + (6 if top == "1" else 0)
    x = max(x, 0); bx = x + run*.5 + t + gap - (s(40, 44, 40) if bottom == "4" else 0)
    return union(move(a, 0, CAP*.5), polygon((x, 0), (x+t, 0), (x+run+t, CAP), (x+run, CAP)), move(b, bx, 0))


def figures_and_symbols(s):
    """Every encoded non-letter redrawn by Satoma, as {character: path}."""
    shapes = {char: draw(s) for char, draw in DIGITS.items()}
    shapes.update({char: move(small_digit(s, digit), 0, CAP*.5) for char, digit in SMALL.items()})
    shapes.update({char: fraction(s, *digits) for char, digits in FRACTIONS.items()})
    opened, closed, gap = quote(s, True), quote(s), s(40, 40, 24)
    dot = period(s); hanging = question(s)
    upper = XH - s.dot + s(0, 4, 8)
    shapes.update({".": dot, ",": comma(s), ";": semicolon(s), ":": union(dot, move(dot, 0, upper)),
        "…": union(*(move(dot, i*(s.dot + s(110, 88, 40))) for i in range(3))), "·": move(dot, 0, CAP/2-s.dot/2),
        "‘": opened, "’": closed, "“": pair(opened, gap), "”": pair(closed, gap), "‚": comma(s), "„": pair(comma(s), gap),
        "?": hanging, "¿": move(hanging, hanging.bounds[2], XH, -1, -1), "&": ampersand(s), "@": at_sign(s),
        "%": percent(s), "‰": percent(s, 3), "$": dollar(s), "¢": cent(s), "€": euro(s),
        "→": arrow(s), "←": arrow(s, 180), "↑": arrow(s, 90), "↓": arrow(s, -90), "↗": arrow(s, 45)})
    return shapes


def bitcoin(s, b):
    """The style's own B with the two pairs of strokes."""
    x0, _, x1, _ = b.bounds; t = s.v*s(1, .86, .56); reach = s(92, 92, 84); first = x0 + s.v*s(3.2, 1.35, .62)
    second = first + t + s(66, 62, 40)
    return union(b, *(box(x, y0, x+t, y1) for x in (first, second) for y0, y1 in ((-reach, s.h*.5), (CAP-s.h*.5, CAP+reach))))


def letters(s):
    return {"S": cap_s(s), "s": small_s(s), "C": cap_c(s), "c": small_c(s), "G": cap_g(s), "J": cap_j(s)}
