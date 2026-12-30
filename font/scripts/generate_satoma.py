#!/usr/bin/env python3
"""Satoma Sans: an explicitly approved, SIL-OFL-licensed Albert Sans derivative.

Only Albert is read; satoma_drawing.py constructs the redrawn glyphs from scratch.
No TT Commons/Liquidium font or SVG data is imported.
"""
from __future__ import annotations

import hashlib
import copy
import json
import math
import os
import unicodedata
import zipfile
from array import array
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pathops
from fontTools import subset
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, replayRecording
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.woff2 import WOFF2FlavorData
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib.instancer import instantiateVariableFont

import satoma_drawing as drawing

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
OUT = ROOT / "dist"
SOURCE = ROOT / "sources/albert-sans/AlbertSans.ttf"
SOURCE_SHA = "8fe5d4cf5822d7096d4d17ad781c90f97c745ac13a22be619db74966fba45fda"
ITALIC_SOURCE = SOURCE.with_name("AlbertSans-Italic.ttf")
ITALIC_SOURCE_SHA = "16eb3291f7389045e90a00abb66a3d2bca1d03387b7ebbbc2b0cd9a094f86226"
UPSTREAM_COMMIT = "fffdadf0f0c9cc1ec8b407063424a8bfbee05611"
VERSION = "0.403"
DEFAULT_TRACKING_EM = -0.025
WEIGHTS = {100: ("Thin", 100), 200: ("ExtraLight", 180), 300: ("Light", 260),
           400: ("Regular", 350), 500: ("Medium", 475), 600: ("DemiBold", 590),
           700: ("Bold", 720), 800: ("ExtraBold", 820), 900: ("Black", 900)}
# Optical proportions, measured against the brand reference at a 700-unit cap.
# These transform Albert's own outlines; no reference paths are imported.
WIDTH_SCALE = {"L": 1.027, "m": .933, "n": .9665, "h": .9665, "u": 1.039}
X_HEIGHT = 511
OVERLAP = 0x40
# Browser files replace the embedded license text with the standard OFL reference;
# the full text ships beside them as OFL.txt. Outlines, metrics, and OpenType
# layout are byte-for-byte the desktop design.
WEB_LICENSE = ("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    "This license is available with a FAQ at: https://openfontlicense.org")
# Characters almost every Latin page uses. The rest of the character set is a
# second file that browsers fetch only when a page contains one of its characters.
WEB_CORE = set(range(0x20, 0x100)) | set(range(0x2000, 0x2070)) | {
    0x131, 0x152, 0x153, 0x2C6, 0x2DA, 0x2DC, 0x20AC, 0x20BF, 0x2122, 0x2212,
    0x39E, 0x2318, 0x25A3, 0x25C9, 0x25CE} | set(range(0x2190, 0x2195)) | {0x2197}
# Weighted English letter frequencies, for matching the fallback's text width.
LETTER_FREQUENCY = {"a": 8.2, "b": 1.5, "c": 2.8, "d": 4.3, "e": 12.7, "f": 2.2, "g": 2.0,
    "h": 6.1, "i": 7.0, "j": .15, "k": .77, "l": 4.0, "m": 2.4, "n": 6.7, "o": 7.5, "p": 1.9,
    "q": .095, "r": 6.0, "s": 6.3, "t": 9.1, "u": 2.8, "v": .98, "w": 2.4, "x": .15, "y": 2.0,
    "z": .074, " ": 18.0}
# Arial's average em width with those frequencies (measured from the
# metric-identical Liberation Sans), and the weights each fallback face covers.
FALLBACKS = {400: ('local("Arial"), local("ArialMT")', .44704, "100 500"),
    700: ('local("Arial Bold"), local("Arial-BoldMT")', .4841, "600 900")}
# Figures and the punctuation that sits inside amounts. Tabular figures are
# separate glyphs and never kern, so columns stay aligned.
FIGURE_PAIRS = {"7.": -58, "7,": -62, "7…": -58, "74": -22, "7/": -18, "/4": -20, "4/": -8,
    # The 7 is open at the lower left, so it moves in under whatever precedes it.
    "07": -14, "17": -4, "71": 16, "77": 6, "11": 10, ".1": -10, ",1": -8, "27": -12, "37": -10, "47": -26, "57": -4, "67": -10, "87": -8, "97": -14, "$7": -8, "€7": -8,
    ".7": -24, ",7": -24, "70": -6, "$4": -6, "1%": -4, "7%": 6,
    "’s": -10, "’t": -6, "’r": -6, "’d": -14, "’v": -4, "’l": 0}
# Extra width Albert leaves around diagonals and T, out of step with Satoma's
# tighter straight and round letters. (left, right), in Regular units.
SIDE_TRIMS = {"X": (20, 14), "T": (9, 5), "Y": (5, 0), "Z": (8, 0), "v": (5, 3), "w": (5, 3), "x": (7, 1), "y": (5, 2), "z": (4, 0)}
# Even rhythm: (left, right) units taken from open sides, given to straight and
# round ones. Set from Satoma's own average gap between letters; running text
# keeps its width.
RHYTHM = {
    **{c: (-3, -4) for c in "bhlmnpdgqu"}, "i": (0, -3), "j": (0, -3), "o": (0, -3), "e": (0, 1),
    "r": (7, 2), "t": (3, 2), "f": (2, 2), "z": (7, 8), "k": (-2, 5), "c": (-1, 4), "s": (2, 2),
    "a": (4, -4), "v": (4, 4), "w": (1, 1), "x": (3, 3), "y": (3, 3),
    **{c: (-3, -4) for c in "HIMNU"}, **{c: (-3, -3) for c in "BDR"}, **{c: (-1, -3) for c in "OQ"},
    "A": (0, -3), "P": (-3, 0), "E": (-3, 8), "F": (-3, 9), "L": (-3, 11), "K": (-3, 3),
    "T": (4, 5), "Y": (3, 5), "Z": (3, 7), "S": (2, 3), "J": (4, -3), "X": (0, 4),
}
BRAND_PAIRS = {"Li": -8, "iq": -4, "qu": 3, "id": -4, "um": 7}
# Pairs that the even sides alone leave too close or too open.
RHYTHM_PAIRS = {"ar": -7, "er": -7, "or": -7, "rt": -5, "ry": -5, "rv": -5, "rw": -5, "rf": -5, "ff": -4, "tt": 3, "ta": 3, "ca": 4, "sa": 6, "ts": 4,
    "ot": 3, "et": 3, "ct": 4, "Fi": -10, "Fr": -10, "Ti": -4, "Th": -4, "Sw": -4,
    "TY": 12, "LA": 12, "ET": 8, "TW": 8, "WT": 8, "TV": 8, "DT": -6, "LT": -12, "PY": -8, "BY": -8,
    "r,": -38, "r.": -38, "r…": -32, "f,": -15, "f.": -15}
# Letters that follow an open right side. Set as pairs because browsers ignore
# kerning with a space, so changing the side itself would change word gaps.
# The arm of r reaches toward the next letter, so r sits left and gets room
# after it. Otherwise "arn" reads as "a rn".
OPEN_RIGHT = {"r": 8, "t": -6, "f": -5}
# Small optical width reductions, stronger in the lighter master. The already
# matched wordmark bowls, shoulders, stems, and descenders keep their shapes.
DENSITY_WIDTHS = {
    "A":(.965,.975), "B":(.98,.985), "C":(.96,.98), "D":(.95,.97),
    "E":(.99,1), "F":(.99,1), "G":(.975,.99), "K":(.97,.975),
    "M":(.985,1), "O":(.975,.99), "P":(.975,.985), "Q":(.975,.99),
    "R":(.99,1), "U":(.98,1), "V":(.975,.98), "W":(.975,.98),
    "X":(.975,.98), "Y":(.975,.98), "a":(.99,1), "c":(.97,.985),
    "e":(.97,.985), "k":(.975,.985), "o":(.98,1), "s":(.975,.99),
    "v":(.99,1), "w":(.98,1), "z":(.975,.99),
    "Æ":(.97,.985), "æ":(.975,.99), "Œ":(.975,.99), "œ":(.98,1), "Ꜳ":(.965,.975),
}

# Indices in the hash-pinned source. Fillets shorten only adjacent lines:
# existing curved shoulders and their stroke compensation are not redrawn.
CORNERS = {"L": [4], "b": [15, 18], "d": [2, 5], "p": [2, 5],
           "q": [15, 18], "k": [1], "t": [1], "m": [1], "n": [1],
           "r": [1], "u": [1], "a": [0], "g": [0], "l": [1], "h": [1]}


def round_corners(glyph, indices, radius):
    points, ends, flags = glyph.coordinates, glyph.endPtsOfContours, glyph.flags
    new_points, new_flags, new_ends = [], [], []
    first = 0
    for end in ends:
        for i in range(first, end + 1):
            if i not in indices:
                new_points.append(points[i]); new_flags.append(flags[i]); continue
            prev = end if i == first else i - 1
            nxt = first if i == end else i + 1
            assert all(flags[j] & 1 for j in (prev, i, nxt)), (i, "corner must adjoin lines")
            p, a, b = points[i], points[prev], points[nxt]
            def toward(q):
                dx, dy = q[0]-p[0], q[1]-p[1]
                length = math.hypot(dx, dy)
                amount = min(radius, length * .45) / length
                return (p[0]+dx*amount, p[1]+dy*amount)
            new_points.extend([toward(a), p, toward(b)])
            new_flags.extend([1, 0, 1])
        new_ends.append(len(new_points)-1)
        first = end+1
    glyph.coordinates = GlyphCoordinates(new_points)
    glyph.flags = type(flags)(new_flags)
    glyph.endPtsOfContours = new_ends
    glyph.removeHinting()


def customize(font, italic=False, weight=400):
    cmap, glyf = font.getBestCmap(), font["glyf"]
    corners = {**CORNERS, **({"q": [16, 19]} if italic else {})}
    stem = glyf[cmap[ord("i")]].coordinates[1][0] - glyf[cmap[ord("i")]].coordinates[0][0]
    period = glyf[cmap[ord(".")]]
    dot_width = period.xMax - period.xMin if weight <= 300 else max(80, stem * 1.095)
    dot_height = dot_width
    targets = {c: [tuple(glyf[cmap[ord(c)]].coordinates[i]) for i in indices]
               for c, indices in corners.items()}
    ascenders = {c: max(y for x,y in glyf[cmap[ord(c)]].coordinates) for c in "bdhklł"}
    widths = {c:(min(x for x,y in glyf[cmap[ord(c)]].coordinates),
                 max(x for x,y in glyf[cmap[ord(c)]].coordinates)-min(x for x,y in glyf[cmap[ord(c)]].coordinates)) for c in WIDTH_SCALE}
    original_y = list(glyf[cmap[ord("y")]].coordinates)
    changed, processed = set(), set()
    for cp, name in cmap.items():
        if name in processed: continue
        processed.add(name)
        char = chr(cp); base = {"ı":"i", "ł":"l", "đ":"d", "ħ":"h"}.get(char,unicodedata.normalize("NFD", char)[0])
        if base not in CORNERS and base not in "abcdefghijklmnopqrstuvwxyzþ" and char != "Q" and not (weight <= 300 and char == "ﬁ"): continue
        glyph = glyf[name]
        if glyph.isComposite(): continue  # references automatically inherit edits
        if base == "y":
            # Keep the original diagonals; replace only the straight descender
            # with a quiet returning tail. Accented y uses the same contour.
            points, flags, ends = [], [], []
            first = 0
            for end in glyph.endPtsOfContours:
                contour = list(glyph.coordinates[first:end+1])
                if len(contour)==8 and all(math.dist(a,b)<.01 for a,b in zip(contour,original_y)):
                    p=contour
                    outer_x=p[1][0]+(p[2][0]-p[1][0])*530/700
                    inner_x=p[3][0]+(p[4][0]-p[3][0])*170/(p[4][1]+200)
                    tail=[p[0],p[1],(outer_x,-30),(outer_x-65,-226),(76,-192),
                          (76,-192+stem*.94),(inner_x-45,-182+stem*.94),(inner_x,-30),*p[4:]]
                    points.extend(tail); flags.extend([1,1,1,0,1,1,0,1,1,1,1,1])
                else:
                    points.extend(contour); flags.extend(glyph.flags[first:end+1])
                ends.append(len(points)-1); first=end+1
            glyph.coordinates=GlyphCoordinates(points); glyph.flags=type(glyph.flags)(flags); glyph.endPtsOfContours=ends
        if char == "Q":
            # Anchor the diagonal inside the lower-right counter, not below
            # the bowl. Retain Albert's stroke width and the 45-degree angle.
            first_contour=list(glyph.coordinates[:4])
            cx=sum(x for x,y in first_contour)/4; cy=sum(y for x,y in first_contour)/4
            diagonal=[((x-cx-y+cy)/math.sqrt(2)+565,(x-cx+y-cy)/math.sqrt(2)) for x,y in first_contour]
            bottom=min(y for x,y in diagonal)
            for i,(x,y) in enumerate(diagonal):
                glyph.coordinates[i]=(x,y-bottom-18)
        # Albert ships many accents as flattened outlines; locate the same
        # corner there instead of leaving the unaccented glyph inconsistent.
        indices = []
        for point in targets.get(base, []):
            for i, value in enumerate(glyph.coordinates):
                if math.dist(point, value) < .01 and glyph.flags[i] & 1:
                    first = 0
                    for end in glyph.endPtsOfContours:
                        if i <= end: break
                        first = end+1
                    prev, nxt = (end if i == first else i-1), (first if i == end else i+1)
                    if glyph.flags[prev]&1 and glyph.flags[nxt]&1: indices.append(i)
        if char in corners: assert len(indices) == len(corners[char]), char
        if base in "tþ":
            # Align only the stem's top edge before rounding it. The crossbar,
            # terminal, and separate accents stay put, including tcaron's mark.
            # The cedilla form has a different upstream stem height/contour.
            first = 0
            for end in glyph.endPtsOfContours:
                ys = [y for x, y in glyph.coordinates[first:end+1]]
                top = max(ys)
                if min(ys) <= 500 and top > 550:
                    for i in range(first, end+1):
                        x, y = glyph.coordinates[i]
                        if y == top: glyph.coordinates[i] = (x, 700)
                first = end+1
        if indices: round_corners(glyph, indices, stem*.40)
        if base in "bdhkl":
            # Only contours reaching the body, not a floating diacritic.
            # Slashed l has its own source height, which varies with weight.
            ascender = ascenders.get(char, ascenders[base])
            first = 0
            for end in glyph.endPtsOfContours:
                ys = [glyph.coordinates[i][1] for i in range(first, end+1)]
                if min(ys) <= 500 and max(ys) <= ascender+.01:
                    for i in range(first, end+1):
                        x, y = glyph.coordinates[i]
                        if y > 500: glyph.coordinates[i] = (x, 500+(y-500)*200/(ascender-500))
                first = end+1
        if base in "abcdefghijklmnopqrsuvwxyz":
            # Shared body/descender proportions keep b/d/p/q and their accents
            # related. Floating accents and i/j dots are handled separately.
            first = 0
            for end in glyph.endPtsOfContours:
                if min(y for x,y in glyph.coordinates[first:end+1]) <= 500:
                    for i in range(first,end+1):
                        x,y=glyph.coordinates[i]
                        if y < 0: y *= .89
                        elif y <= 500: y *= X_HEIGHT/500
                        else: y = X_HEIGHT+(y-500)*(700-X_HEIGHT)/200
                        glyph.coordinates[i]=(x,y)
                first=end+1
        if char in "ijį" or (weight <= 300 and char == "ﬁ"):
            first = 0
            for end in glyph.endPtsOfContours:
                ys = [glyph.coordinates[i][1] for i in range(first, end+1)]
                if min(ys) > 550:
                    xs = [glyph.coordinates[i][0] for i in range(first,end+1)]
                    cx,cy=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
                    # Light dots follow the period instead of an 80-unit floor.
                    # Keep each dot's existing center and leave stems untouched.
                    center_y = cy if char == "ﬁ" else 644.5
                    for i in range(first, end+1):
                        x,y=glyph.coordinates[i]
                        glyph.coordinates[i]=(cx+(x-cx)*dot_width/(max(xs)-min(xs)),center_y+(y-cy)*dot_height/(max(ys)-min(ys)))
                first=end+1
        factor=WIDTH_SCALE.get(base,1)
        if factor != 1:
            # Maintain the existing sidebearings; only the requested letter's
            # ink width and corresponding advance change, not global tracking.
            left,width=widths[base]
            for i,(x,y) in enumerate(glyph.coordinates):
                glyph.coordinates[i]=(left+(x-left)*factor,y)
            advance,lsb=font["hmtx"][name]
            font["hmtx"][name]=(round(advance+width*(factor-1)),lsb)
        if base in "abdpqg":
            # Related bowls share the same counter expansion. Keep
            # outer contours and vertical stroke contrast unchanged.
            first=glyph.endPtsOfContours[-2]+1
            xs=[x for x,y in glyph.coordinates[first:]]
            center=(min(xs)+max(xs))/2
            factor=(max(xs)-min(xs)+stem*.205)/(max(xs)-min(xs))
            for i in range(first,len(glyph.coordinates)):
                x,y=glyph.coordinates[i];glyph.coordinates[i]=(center+(x-center)*factor,y)
        if base == "g":
            # A returning, flat-ended hook, constructed around Albert's own
            # stem. Keep its bowl and counter intact, including on accents.
            points, flags, ends = [], [], []; first=0
            for end in glyph.endPtsOfContours:
                p=list(glyph.coordinates[first:end+1]); f=list(glyph.flags[first:end+1])
                if len(p)==30 and p[3][1]==X_HEIGHT:
                    right,inner=p[4][0],p[12][0]
                    left=65; center=(left+right)/2; bottom=-194
                    inner_bottom=bottom+stem*.94
                    def quarter(a,b,corner):
                        k=math.sqrt(2)-1; h=1-math.sqrt(.5)
                        return [tuple(a[i]+k*(corner[i]-a[i]) for i in (0,1)),
                                tuple(h*(a[i]+b[i])+k*corner[i] for i in (0,1)),
                                tuple(b[i]+k*(corner[i]-b[i]) for i in (0,1)),b]
                    tail=[p[4],(right,-4),
                          *quarter((right,-4),(center,bottom),(right,bottom)),
                          *quarter((center,bottom),(left,-42),(left,bottom)),
                          (left+stem,-42),
                          *quarter((left+stem,-42),(center,inner_bottom),(left+stem,inner_bottom)),
                          *quarter((center,inner_bottom),(inner,-4),(inner,inner_bottom)),p[12]]
                    p=p[:4]+tail+p[13:]
                    f=f[:4]+[1,1]+[0,1,0,1]*2+[1]+[0,1,0,1]*2+[1]+f[13:]
                points.extend(p);flags.extend(f);ends.append(len(points)-1);first=end+1
            glyph.coordinates=GlyphCoordinates(points);glyph.flags=type(glyph.flags)(flags);glyph.endPtsOfContours=ends
        glyph.removeHinting(); glyph.recalcBounds(glyf)
        font["hmtx"][name]=(font["hmtx"][name][0],glyph.xMin)
        changed.add(name)
    # A period's optical overshoot should not read as a dropped dot next to k.
    glyph = glyf[cmap[ord(".")]]
    shift = -glyph.yMin
    for i,(x,y) in enumerate(glyph.coordinates): glyph.coordinates[i]=(x,y+shift)
    glyph.removeHinting(); glyph.recalcBounds(glyf); changed.add(cmap[ord(".")])
    return sorted(changed)


def add_pair_corrections(font, pairs):
    """Append additive pair adjustments without replacing Albert's GPOS."""
    if not pairs: return
    from fontTools.otlLib.builder import buildLookup, buildPairPosGlyphsSubtable
    from fontTools.ttLib.tables import otTables
    cmap = font.getBestCmap(); values = {}
    for pair, amount in pairs.items():
        if amount == 0: continue
        value = otTables.ValueRecord(); value.XAdvance = int(amount)
        values[(cmap[ord(pair[0])], cmap[ord(pair[1])])] = (value, None)
    if not values: return
    table = font["GPOS"].table
    lookup = buildLookup([buildPairPosGlyphsSubtable(values, font.getReverseGlyphMap())])
    index = len(table.LookupList.Lookup)
    table.LookupList.Lookup.append(lookup); table.LookupList.LookupCount += 1
    for record in table.FeatureList.FeatureRecord:
        if record.FeatureTag == "kern":
            record.Feature.LookupListIndex.append(index)
            record.Feature.LookupCount += 1


def densify(font, weight):
    """Refine outlines and sidebearings in the font, never via CSS squeezing."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen, replayRecording
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    cmap=font.getBestCmap(); glyf=font["glyf"]
    # Expand composites together before editing, so accents inherit exactly
    # the same width change instead of applying it twice through a reference.
    expanded={}; metrics=dict(font["hmtx"].metrics); glyph_set=font.getGlyphSet()
    for cp,name in cmap.items():
        base=unicodedata.normalize("NFD",chr(cp))[0]
        if not unicodedata.category(chr(cp)).startswith("L") or not glyf[name].isComposite(): continue
        pen=DecomposingRecordingPen(glyph_set); glyph_set[name].draw(pen)
        output=TTGlyphPen(None); replayRecording(pen.value,output); expanded[name]=output.glyph()
        if base!=chr(cp) and ord(base) in cmap:
            font["hmtx"][name]=(metrics[cmap[ord(base)]][0],metrics[name][1])
    for name,glyph in expanded.items(): glyf[name]=glyph
    processed=set()
    for cp,name in cmap.items():
        if name in processed or not unicodedata.category(chr(cp)).startswith("L"): continue
        processed.add(name); base=unicodedata.normalize("NFD",chr(cp))[0]
        glyph=glyf[name]; glyph.recalcBounds(glyf)
        low,high=DENSITY_WIDTHS.get(base,(1,1)); factor=low+(high-low)*max(0,min(1,(weight-400)/300))
        left=glyph.xMin; width=glyph.xMax-left
        trim=14 if base in "ij" else 6
        if factor!=1:
            for i,(x,y) in enumerate(glyph.coordinates): glyph.coordinates[i]=(left+(x-left)*factor,y)
            glyph.removeHinting();glyph.recalcBounds(glyf)
        advance,_=font["hmtx"][name]
        font["hmtx"][name]=(round(advance+width*(factor-1)-trim),glyph.xMin)
    return processed


def to_glyph(path):
    """Quadratic TrueType outline with clean integer-ready winding."""
    path = pathops.Path(path); path.simplify(fix_winding=True, keep_starting_points=False, clockwise=True)
    pen = TTGlyphPen(None); path.draw(Cu2QuPen(pen, .3, reverse_direction=False))
    glyph = pen.glyph(); points, flags, ends, first = [], [], [], 0
    for end in glyph.endPtsOfContours:
        contour = [(tuple(glyph.coordinates[i]), glyph.flags[i]) for i in range(first, end+1)]; first = end+1
        # Boolean operations can leave joints a fraction of a unit apart.
        kept = [p for i, p in enumerate(contour) if not (p[1] & 1 and contour[i-1][1] & 1 and math.dist(p[0], contour[i-1][0]) < .75)]
        if len(kept) < 3: continue
        points.extend(p for p, _ in kept); flags.extend(f for _, f in kept); ends.append(len(points)-1)
    glyph.coordinates = GlyphCoordinates(points); glyph.flags = array("B", flags)
    glyph.endPtsOfContours = ends; glyph.numberOfContours = len(ends)
    return glyph


def contours_of(glyph):
    """Each contour's points and on/off-curve flags, without other flag bits."""
    first = 0
    for end in glyph.endPtsOfContours:
        yield [tuple(p) for p in glyph.coordinates[first:end+1]], [f & 1 for f in glyph.flags[first:end+1]]
        first = end+1


def same_contour(a, b):
    """Horizontal distance from contour a to its copy b, or None."""
    if len(a) != len(b): return None
    dx = b[0][0]-a[0][0]
    return dx if all(abs(q[0]-p[0]-dx) < 1.5 and abs(q[1]-p[1]) < 1.5 for p, q in zip(a, b)) else None


def single_substitutions(font, tag):
    """The editable glyph mapping behind a one-to-one feature."""
    table = font["GSUB"].table
    lookups = {i for record in table.FeatureList.FeatureRecord if record.FeatureTag == tag for i in record.Feature.LookupListIndex}
    assert len(lookups) == 1, (tag, lookups)
    return table.LookupList.Lookup[lookups.pop()].SubTable[0].mapping


def redraw(font, weight):
    """Install Satoma's own figures, symbols, and letters over Albert's.

    Accented letters keep their accents: the base contour inside each one is
    found by comparison, swapped, and the accents recentred over it.
    """
    cmap, glyf = font.getBestCmap(), font["glyf"]
    def extent(char):
        xs, ys = zip(*glyf[cmap[ord(char)]].coordinates); return min(xs), min(ys), max(xs), max(ys)
    x0, _, x1, _ = extent("I"); stem = x1-x0
    tops = sorted({round(y, 3) for _, y in glyf[cmap[ord("T")]].coordinates}); bar = tops[-1]-tops[-2]
    dot = extent("."); style = drawing.Style(stem, bar, dot[2]-dot[0])
    # How open this weight sets its capitals, relative to Regular's 71.5 units.
    h = extent("H"); air = (font["hmtx"][cmap[ord("H")]][0] - (h[2]-h[0]) + font["head"].unitsPerEm*DEFAULT_TRACKING_EM)/2/71.5
    half = -font["head"].unitsPerEm*DEFAULT_TRACKING_EM/2
    # Long numbers are read digit by digit, so figures tighten less when heavy.
    looser = max(air, (air+1)/2)

    def store(name, glyph, left, right, air=air):
        """Place at final side bearings; bake_tracking later removes the slack."""
        xs = [x for x, y in glyph.coordinates]; dx = left*air + half - min(xs)
        for i, (x, y) in enumerate(glyph.coordinates): glyph.coordinates[i] = (x+dx, y)
        glyph.recalcBounds(glyf); glyph.removeHinting(); glyf[name] = glyph
        font["hmtx"][name] = (round(max(xs)-min(xs) + (left+right)*air + 2*half), glyph.xMin)
        return dx

    changed = set(); order = list(font.getGlyphOrder())
    # The previous slash punctuation and ampersand stay available as ss01/ss03.
    glyph_set = font.getGlyphSet(); mapping = single_substitutions(font, "ss01")
    for char, alternate in {",": "comma.ss01", ";": "semicolon.ss01", "‘": "quoteleft.ss01", "’": "quoteright.ss01",
                            "“": "quotedblleft.ss01", "”": "quotedblright.ss01", "‚": "quotesinglbase.ss01",
                            "„": "quotedblbase.ss01", "&": "ampersand.ss03"}.items():
        name = cmap[ord(char)]
        if alternate not in order:  # Albert has no alternate for these three
            order.append(alternate); mapping[name] = alternate; font["GDEF"].table.GlyphClassDef.classDefs[alternate] = 1
        # Decomposed, so the old semicolon keeps the old comma and period.
        recording = DecomposingRecordingPen(glyph_set); glyph_set[name].draw(recording)
        pen = TTGlyphPen(None); replayRecording(recording.value, pen); glyf[alternate] = pen.glyph()
        glyf[alternate].recalcBounds(glyf); font["hmtx"][alternate] = (font["hmtx"][name][0], glyf[alternate].xMin); changed.add(alternate)
    shapes = drawing.figures_and_symbols(style)
    b = pathops.Path(); font.getGlyphSet()[cmap[ord("B")]].draw(b.getPen(glyphSet=None))
    b.simplify(fix_winding=True, clockwise=False); shapes["₿"] = drawing.bitcoin(style, b)
    names = {0x20BF: "uni20BF", 0x2190: "arrowleft", 0x2191: "arrowup", 0x2192: "arrowright", 0x2193: "arrowdown", 0x2197: "uni2197",
             0x2194: "arrowboth", 0x39E: "Xi", 0x3A3: "Sigma", 0x25CE: "uni25CE", 0x25C9: "uni25C9", 0x25A3: "uni25A3",
             0x2318: "uni2318"}
    for char, path in shapes.items():
        name = cmap.get(ord(char)) or names[ord(char)]
        if name not in order:
            order.append(name); font["GDEF"].table.GlyphClassDef.classDefs[name] = 1
            for table in font["cmap"].tables:
                if table.isUnicode(): table.cmap[ord(char)] = name
        store(name, to_glyph(path), *drawing.SIDES.get(char, (28, 28)), air=looser if char in drawing.DIGITS else air); changed.add(name)
    for char in drawing.KEPT:
        name = cmap[ord(char)]; glyph = copy.deepcopy(glyf[name]); assert not glyph.isComposite(), name
        drawing.thicken(style, char, glyph.coordinates)
        store(name, glyph, *drawing.SIDES[char], air=looser if char in drawing.DIGITS else air); changed.add(name)
    # A shorter, closer hyphen: compounds such as loan-to-value hold together.
    for char in "-\u00ad":
        name = cmap[ord(char)]; glyph = copy.deepcopy(glyf[name]); assert not glyph.isComposite()
        for i, (x, y) in enumerate(glyph.coordinates): glyph.coordinates[i] = (x*.86, y)
        if name not in changed: store(name, glyph, 34, 34); changed.add(name)
    font.setGlyphOrder(order)

    drawn = {char: to_glyph(path) for char, path in drawing.letters(style).items()}
    for char, glyph in drawn.items():
        base = cmap[ord(char)]; old = list(contours_of(glyf[base])); old_box = extent(char); metrics = font["hmtx"][base]
        family = [(cp, name) for cp, name in cmap.items() if name != base and unicodedata.normalize("NFD", chr(cp))[0] == char]
        store(base, glyph, *drawing.SIDES[char]); changed.add(base)
        new = list(contours_of(glyf[base])); new_box = extent(char); shift = (new_box[0]+new_box[2]-old_box[0]-old_box[2])/2
        for cp, name in family:
            target = glyf[name]; assert not target.isComposite(), name
            rest, offsets = [], []
            for points, flags in contours_of(target):
                offset = next((d for d in (same_contour(o, points) for o, _ in old) if d is not None), None)
                if offset is None and char == "k" and abs(min(y for _, y in points)) < 1.5:
                    # The italic's flattened caron k has its own point structure.
                    offset = min(x for x, _ in points) - old_box[0]
                if offset is None: rest.append(([(x+shift, y) for x, y in points], flags))
                else: offsets.append(offset)
            assert len(offsets) == len(old), (name, "base outline not found")
            rest = [([(x-offsets[0], y) for x, y in p], f) for p, f in rest]
            combined = new + rest; points = [p for c, _ in combined for p in c]
            target.coordinates = GlyphCoordinates(points); target.flags = array("B", [f for _, c in combined for f in c])
            # A cedilla overlaps its letter. The format allows this bit only on
            # the first point; browsers reject the whole font otherwise.
            target.flags[0] |= OVERLAP
            ends, total = [], 0
            for c, _ in combined: total += len(c); ends.append(total-1)
            target.endPtsOfContours = ends; target.numberOfContours = len(ends)
            target.recalcBounds(glyf); target.removeHinting()
            font["hmtx"][name] = (font["hmtx"][base][0], target.xMin); changed.add(name)
    if weight <= 300:
        # Light i/j dots are the period itself, moved into place.
        full_stop = next(contours_of(glyf[cmap[ord(".")]])); px, py = ([p[i] for p in full_stop[0]] for i in (0, 1))
        for char in "ijį\ufb01":
            glyph = glyf[cmap[ord(char)]]; parts = list(contours_of(glyph))
            for i, (points, _) in enumerate(parts):
                xs, ys = zip(*points)
                if min(ys) <= 550: continue
                dx, dy = ((min(o)+max(o)-min(n)-max(n))/2 for o, n in ((xs, px), (ys, py)))
                parts[i] = ([(x+dx, y+dy) for x, y in full_stop[0]], full_stop[1])
            points = [p for c, _ in parts for p in c]; ends = [sum(len(c) for c, _ in parts[:i+1])-1 for i in range(len(parts))]
            glyph.coordinates = GlyphCoordinates(points); glyph.flags = array("B", [f for _, c in parts for f in c]); glyph.endPtsOfContours = ends
            glyph.recalcBounds(glyf); glyph.removeHinting()
    for cp, name in cmap.items():
        base = unicodedata.normalize("NFD", chr(cp))[0]; trim, even = (d.get(base, (0, 0)) for d in (SIDE_TRIMS, RHYTHM))
        if not any(trim + even) or glyf[name].isComposite(): continue
        left, right = (round((a+b)*min(1, air)) for a, b in zip(trim, even)); glyph = glyf[name]
        for i, (x, y) in enumerate(glyph.coordinates): glyph.coordinates[i] = (x-left, y)
        glyph.recalcBounds(glyf); font["hmtx"][name] = (font["hmtx"][name][0]-left-right, glyph.xMin); changed.add(name)
    font["OS/2"].recalcUnicodeRanges(font)
    return changed


def bake_tracking(font):
    """Make the approved -0.025em rhythm native, without changing outlines/kern.

    Standard ligatures represent multiple letters and receive the corresponding
    advance reduction. Fractions and composed/accented characters remain single
    glyphs. Zero-width marks/control glyphs are never given a negative advance.
    """
    counts = {}
    gsub = font["GSUB"].table
    for feature in gsub.FeatureList.FeatureRecord:
        if feature.FeatureTag != "liga": continue
        for index in feature.Feature.LookupListIndex:
            lookup = gsub.LookupList.Lookup[index]
            for sub in lookup.SubTable:
                if lookup.LookupType != 4: continue
                for ligatures in sub.ligatures.values():
                    for ligature in ligatures:
                        counts[ligature.LigGlyph] = len(ligature.Component) + 1
    delta = round(font["head"].unitsPerEm * DEFAULT_TRACKING_EM); glyf = font["glyf"]
    for name, (advance, lsb) in list(font["hmtx"].metrics.items()):
        if advance == 0: continue
        advance += delta * counts.get(name, 1)
        assert advance > 0, (name, "tracking erased advance")
        # Take half from each side. Letter fit is the same as taking it all from
        # the right, but centred labels and left-aligned text now sit true.
        # Composites inherit the move from their components.
        glyph = glyf[name]
        if glyph.numberOfContours > 0:
            for i, (x, y) in enumerate(glyph.coordinates): glyph.coordinates[i] = (x + delta//2, y)
            glyph.recalcBounds(glyf); lsb = glyph.xMin
        font["hmtx"][name] = (advance, lsb)
    for name, (advance, _) in list(font["hmtx"].metrics.items()):
        if glyf[name].isComposite():  # only now has every component moved
            glyf[name].recalcBounds(glyf); font["hmtx"][name] = (advance, glyf[name].xMin)


def shear_font(font, slope):
    """Temporarily deskew the actual italic for shared, upright-coordinate edits.

    Work about the middle of the original x-height, then restore the slant.
    All native italic contours/optical corrections remain the foundation.
    """
    from fontTools.pens.recordingPen import DecomposingRecordingPen, replayRecording
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    glyf = font["glyf"]; glyph_set = font.getGlyphSet(); expanded = {}
    for name in font.getGlyphOrder():
        if glyf[name].isComposite():
            recording = DecomposingRecordingPen(glyph_set); glyph_set[name].draw(recording)
            pen = TTGlyphPen(None); replayRecording(recording.value, pen)
            expanded[name] = pen.glyph()
    for name, glyph in expanded.items(): glyf[name] = glyph
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if not glyph.numberOfContours: continue
        for i, (x, y) in enumerate(glyph.coordinates):
            # Equivalent shear operations can land a few floating-point bits
            # either side of a half-unit on different libm implementations.
            # Normalize that noise before TrueType's integer rounding.
            glyph.coordinates[i] = (round(x + slope * (y - 250), 8), round(y, 8))
        glyph.removeHinting(); glyph.recalcBounds(glyf)
        font["hmtx"][name] = (font["hmtx"][name][0], glyph.xMin)


def add_tabular_numbers(font, slope=0):
    """Opt-in equal-width figures for balances, prices, counters, and tables."""
    from fontTools.otlLib.builder import buildLookup, buildSingleSubstSubtable
    from fontTools.ttLib.tables import otTables
    cmap = font.getBestCmap(); mapping = {}; glyf = font["glyf"]
    # One slot for every figure: the zero's own, a touch closer. Rounding up to a
    # coarse grid is what made columns of numbers look letterspaced before 0.400.
    width = round(font["hmtx"][cmap[ord("0")]][0] * .955 / 2) * 2
    order = list(font.getGlyphOrder())
    for c in "0123456789":
        name = cmap[ord(c)]; target = name + ".tnum"; mapping[name] = target
        glyph = copy.deepcopy(glyf[name]); advance, lsb = font["hmtx"][name]
        dx = round((width - advance) / 2)
        if c == "7": dx -= round((width - glyph.xMax + glyph.xMin) * .12)  # open lower left, as in running text
        for i, (x, y) in enumerate(glyph.coordinates): glyph.coordinates[i] = (x + dx, y)
        if c == "1":
            # A foot fills the slot, so the 1 stops floating away from its neighbours.
            assert len(glyph.coordinates) == 6
            (inner, under), (flag, _), _, (outer, _) = [(x - slope*(y-250), y) for x, y in glyph.coordinates[:4]]
            stem = outer-inner; bar = 700-under; reach = (width-stem)*.267; flag = (inner-flag)*1.08
            inner = (width-stem)/2 + 14; outer = inner+stem
            points = [(inner, under), (inner-flag, under), (inner-flag, 700), (outer, 700), (outer, bar),
                      (outer+reach, bar), (outer+reach, 0), (inner-reach, 0), (inner-reach, bar), (inner, bar)]
            glyph.coordinates = GlyphCoordinates([(round(x + slope*(y-250)), y) for x, y in points])
            glyph.flags = array("B", [1]*10); glyph.endPtsOfContours = [9]
        glyph.recalcBounds(glyf); glyph.removeHinting(); glyf[target] = glyph
        font["hmtx"][target] = (width, glyph.xMin); order.append(target)
        font["GDEF"].table.GlyphClassDef.classDefs[target] = 1
    font.setGlyphOrder(order)
    table = font["GSUB"].table; index = len(table.LookupList.Lookup)
    table.LookupList.Lookup.append(buildLookup([buildSingleSubstSubtable(mapping)]))
    table.LookupList.LookupCount += 1
    record = otTables.FeatureRecord(); record.FeatureTag = "tnum"
    record.Feature = otTables.Feature(); record.Feature.FeatureParams = None
    record.Feature.LookupListIndex = [index]; record.Feature.LookupCount = 1
    feature_index = len(table.FeatureList.FeatureRecord)
    table.FeatureList.FeatureRecord.append(record); table.FeatureList.FeatureCount += 1
    for script in table.ScriptList.ScriptRecord:
        languages = [script.Script.DefaultLangSys] + [r.LangSys for r in script.Script.LangSysRecord]
        for language in languages:
            if language is not None:
                language.FeatureIndex.append(feature_index); language.FeatureCount += 1


def build(weight, style, source_weight, italic=False):
    font = instantiateVariableFont(TTFont(ITALIC_SOURCE if italic else SOURCE), {"wght": source_weight}, inplace=True)
    slope = math.tan(math.radians(-font["post"].italicAngle)) if italic else 0
    if italic: shear_font(font, -slope)
    changed = customize(font, italic, weight)
    changed=sorted(set(changed)|densify(font,weight)|redraw(font, weight))
    if italic: shear_font(font, slope)
    spacing = ROOT / "scripts/satoma_spacing.json"
    key = f"{weight}-italic" if italic else str(weight)
    adjustments = json.loads(spacing.read_text()).get(key, {}) if spacing.exists() else {}
    for pair,amount in (BRAND_PAIRS | RHYTHM_PAIRS | FIGURE_PAIRS).items():
        adjustments[pair]=adjustments.get(pair,0)+amount
    for left, amount in OPEN_RIGHT.items():
        for cp in font.getBestCmap():
            if unicodedata.category(chr(cp)) == "Ll" and unicodedata.normalize("NFD", chr(cp))[0] in LETTER_FREQUENCY:
                adjustments[left+chr(cp)] = adjustments.get(left+chr(cp), 0) + amount
    add_pair_corrections(font, adjustments)
    bake_tracking(font)
    add_tabular_numbers(font, slope)
    names = font["name"]
    base_style = style
    style = ("Italic" if weight == 400 else style + " Italic") if italic else style
    # Legacy RIBBI style linking plus one modern typographic family.
    legacy_family = "Satoma Sans" if weight in (400,700) else "Satoma Sans " + base_style
    legacy_style = ("Bold Italic" if italic else "Bold") if weight == 700 else ("Italic" if italic else "Regular")
    copyright_text = names.getDebugName(0) + "\nCopyright 2026 Robin Obermaier. Satoma Sans modifications."
    replacements = {0: copyright_text, 1: legacy_family, 2: legacy_style,
        3: f"Satoma Sans {VERSION} {style}", 4: f"Satoma Sans {style}",
        5: f"Version {VERSION}", 6: f"SatomaSans-{style.replace(' ', '')}",
        10: "Satoma Sans, a modified version of Albert Sans. Asymmetric corners and adjusted ascender/dot alignment. SIL OFL 1.1.",
        8: "Satoma Sans Project", 9: "Albert Sans Project Authors; Satoma modifications by Robin Obermaier",
        11: "https://satoma.robin.build", 12: "https://robin.build",
        13: (REPO / "OFL.txt").read_text(), 14: "https://openfontlicense.org",
        16: "Satoma Sans", 17: style}
    names.names = [n for n in names.names if n.nameID not in replacements and n.nameID not in (18, 21, 22, 25)]
    for name_id, text in replacements.items(): names.setName(text, name_id, 3, 1, 0x409)
    font["OS/2"].usWeightClass = weight
    font["OS/2"].sxHeight = X_HEIGHT
    font["OS/2"].fsSelection &= ~((1 << 0) | (1 << 5) | (1 << 6))
    if not italic and weight != 700: font["OS/2"].fsSelection |= 1 << 6
    if italic: font["OS/2"].fsSelection |= 1 << 0
    if weight == 700: font["OS/2"].fsSelection |= 1 << 5
    font["head"].macStyle = (1 if weight == 700 else 0) | (2 if italic else 0)
    font["hhea"].caretSlopeRise = 1000
    font["hhea"].caretSlopeRun = round(slope * 1000)
    font["head"].fontRevision = float(VERSION)
    font["head"].created = font["head"].modified = 3871584000
    font.recalcTimestamp = False
    # STAT describes the original variable-axis positions, not these styles.
    if "STAT" in font: del font["STAT"]
    suffix = "-italic" if italic else ""
    font.save(OUT/f"satoma-sans-{weight}{suffix}.ttf")
    save_web(OUT/f"satoma-sans-{weight}{suffix}.ttf")
    return {"weight": weight, "style": style, "sourceWeight": source_weight,
        "italic": italic, "fileStem": f"satoma-sans-{weight}{suffix}",
        "characters": len(font.getBestCmap()), "glyphs": len(font.getGlyphOrder()),
        "codepoints": sorted(font.getBestCmap()), "modifiedGlyphs": changed}


def web_subsets(codepoints):
    core = [c for c in codepoints if c in WEB_CORE]
    return {"": codepoints, "-latin": core, "-latin-ext": [c for c in codepoints if c not in WEB_CORE]}


def unicode_range(codepoints):
    ranges = []
    for c in codepoints:
        if ranges and ranges[-1][1] == c - 1: ranges[-1][1] = c
        else: ranges.append([c, c])
    return ", ".join(f"U+{a:04X}" if a == b else f"U+{a:04X}-{b:04X}" for a, b in ranges)


def save_web(ttf):
    """Write the complete WOFF2 and its Latin core / extended split."""
    for suffix, codepoints in web_subsets(sorted(TTFont(ttf).getBestCmap())).items():
        font = TTFont(ttf, recalcTimestamp=False); options = subset.Options()
        options.layout_features = options.name_IDs = options.name_languages = ["*"]
        options.notdef_outline = True; options.hinting = True
        subsetter = subset.Subsetter(options); subsetter.populate(unicodes=codepoints); subsetter.subset(font)
        for record in font["name"].names:
            if record.nameID == 13: record.string = WEB_LICENSE
        font["post"].formatType = 3.0  # glyph names are for font editors only
        font.flavor = "woff2"; font.flavorData = WOFF2FlavorData(transformedTables=("glyf", "loca", "hmtx"))
        font.save(ttf.with_name(ttf.stem + suffix + ".woff2"))


def fallback_css():
    """Size Arial to Satoma's width and line box so swapping fonts doesn't move text."""
    rules = []
    for weight, (local, arial_width, weights) in FALLBACKS.items():
        font = TTFont(OUT/f"satoma-sans-{weight}.ttf"); cmap = font.getBestCmap(); em = font["head"].unitsPerEm
        width = sum(font["hmtx"][cmap[ord(c)]][0] * f for c, f in LETTER_FREQUENCY.items()) / sum(LETTER_FREQUENCY.values()) / em
        scale = width / arial_width; os2 = font["OS/2"]
        percent = lambda value: f"{value / em / scale * 100:.2f}%"
        rules.append('@font-face {\n  font-family: "Satoma Sans Fallback";\n'
            f'  src: {local};\n  font-weight: {weights};\n  size-adjust: {scale * 100:.2f}%;\n'
            f'  ascent-override: {percent(os2.sTypoAscender)};\n  descent-override: {percent(-os2.sTypoDescender)};\n'
            f'  line-gap-override: {percent(os2.sTypoLineGap)};\n}}\n')
    return rules


def main():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == SOURCE_SHA, "Unexpected Albert source"
    assert hashlib.sha256(ITALIC_SOURCE.read_bytes()).hexdigest() == ITALIC_SOURCE_SHA, "Unexpected Albert italic source"
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(weight, *parameters, italic) for italic in (False, True) for weight, parameters in WEIGHTS.items()]
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool: styles = list(pool.map(build, *zip(*jobs)))
    codepoints = styles[0]["codepoints"]
    assert all(style["codepoints"] == codepoints for style in styles)
    styles = [{k: v for k, v in style.items() if k not in ("codepoints", "modifiedGlyphs")} for style in styles]
    weights = [style for style in styles if not style["italic"]]
    manifest = {"family": "Satoma Sans", "version": VERSION, "foundation": "Albert Sans",
        "license": "SIL Open Font License 1.1", "upstreamCommit": UPSTREAM_COMMIT,
        "sourceSha256": SOURCE_SHA, "italicSourceSha256": ITALIC_SOURCE_SHA,
        "nativeTrackingAdjustmentEm": DEFAULT_TRACKING_EM, "codepoints": codepoints, "weights": weights, "styles": styles}
    (OUT/"satoma-sans-OFL.txt").write_bytes((REPO/"OFL.txt").read_bytes())
    subsets = {suffix: unicode_range(points) for suffix, points in web_subsets(codepoints).items() if suffix}
    manifest["webSubsets"] = {suffix[1:]: ranges for suffix, ranges in subsets.items()}
    (OUT/"satoma-sans-manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    face = lambda style, suffix, ranges: ('@font-face {\n  font-family: "Satoma Sans";\n'
        f'  src: url("./{style["fileStem"]}{suffix}.woff2?v={VERSION}") format("woff2");\n'
        f'  font-weight: {style["weight"]};\n  font-style: {"italic" if style["italic"] else "normal"};\n  font-display: swap;\n'
        + (f'  unicode-range: {ranges};\n' if ranges else "") + "}\n")
    # Complete files keep every kerning pair. The split halves the usual download,
    # but pairs that straddle the two files (e.g. "Tā") lose their kerning.
    (OUT/"satoma-sans.css").write_text("\n".join(fallback_css() + [face(style, "", None) for style in styles]))
    (OUT/"satoma-sans-split.css").write_text("\n".join(fallback_css() + [
        face(style, suffix, ranges) for style in styles for suffix, ranges in subsets.items()]))
    for name in ("WEBAPP-USAGE.md", "SATOMA-PROVENANCE.md"):
        (OUT/name).write_bytes((REPO/"docs"/name).read_bytes())
    (OUT/"AUTHORS.md").write_bytes((REPO/"AUTHORS.md").read_bytes())
    (OUT/"OFL.txt").write_bytes((REPO/"OFL.txt").read_bytes())
    with zipfile.ZipFile(OUT/"satoma-sans-family.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        # Fixed timestamps and ordering make release archives reproducible.
        files = [(path, path.name) for path in sorted(OUT.iterdir()) if path.suffix != ".zip" and path.name != "SHA256SUMS.txt"]
        for folder in (ROOT/"scripts", ROOT/"sources"):
            files.extend((path, path.relative_to(REPO).as_posix()) for path in sorted(folder.rglob("*")) if path.is_file() and "__pycache__" not in path.parts)
        files.extend((REPO/file, file) for file in ("README.md", "CHANGELOG.md", "font/requirements.txt", "docs/DEVELOPMENT.md", "docs/WEBAPP-USAGE.md", "docs/SATOMA-PROVENANCE.md"))
        for path, name in files:
            info = zipfile.ZipInfo(name, (2026, 9, 9, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    print(json.dumps({"version": VERSION, "weights": [{k:v for k,v in w.items() if k not in ("codepoints", "modifiedGlyphs")} for w in weights]}, indent=2))


if __name__ == "__main__": main()
