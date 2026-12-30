#!/usr/bin/env python3
"""Audit all 18 real styles and calibrate only actual pair clearance failures."""
import argparse
import io
import json
import math
import os
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import ots
import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from generate_satoma import ROOT, OUT, VERSION, WEB_LICENSE, web_subsets
from outline_profile import profile


def assert_web_matches(path):
    """Each browser file must shape and draw its characters exactly like the TTF."""
    desktop = TTFont(path); identities = {}
    def shaper(font):
        data = io.BytesIO(); font.flavor = None; font.save(data)
        hb_font = hb.Font(hb.Face(data.getvalue())); glyphs = font.getGlyphSet(); order = font.getGlyphOrder(); outlines = {}
        def outline(gid):
            if gid not in outlines:
                pen = DecomposingRecordingPen(glyphs); glyphs[order[gid]].draw(pen)
                # One number per distinct drawing, so equal numbers mean equal outlines.
                outlines[gid] = identities.setdefault(tuple(pen.value), len(identities))
            return outlines[gid]
        def run(text, features):
            buffer = hb.Buffer(); buffer.add_str(text); buffer.guess_segment_properties(); hb.shape(hb_font, buffer, features)
            return [(outline(i.codepoint), i.cluster, p.x_advance, p.y_advance, p.x_offset, p.y_offset)
                for i, p in zip(buffer.glyph_infos, buffer.glyph_positions)]
        return run
    reference = shaper(desktop)
    def glyph_data(font):
        glyphs = font.getGlyphSet(); data = []
        for name in font.getGlyphOrder():
            pen = DecomposingRecordingPen(glyphs); glyphs[name].draw(pen); glyph = font["glyf"][name]
            program = glyph.program.getBytecode() if hasattr(glyph, "program") else b""
            data.append((tuple(pen.value), font["hmtx"][name], program))
        return data
    desktop_glyphs = glyph_data(desktop)
    for suffix, codepoints in web_subsets(sorted(desktop.getBestCmap())).items():
        web = TTFont(path.with_name(path.stem + suffix + ".woff2"))
        assert sorted(web.getBestCmap()) == codepoints, (path.stem + suffix, "cmap")
        assert web["name"].getDebugName(13) == WEB_LICENSE
        for table, fields in (("hhea", ("ascent", "descent", "lineGap")), ("head", ("unitsPerEm",)), ("OS/2", ("sTypoAscender",
                "sTypoDescender", "sTypoLineGap", "usWinAscent", "usWinDescent", "fsSelection", "usWeightClass"))):
            for field in fields:
                assert getattr(web[table], field) == getattr(desktop[table], field), (path.stem + suffix, table, field)
        for table in ("gasp", "prep"):
            assert web[table].compile(web) == desktop[table].compile(desktop), (path.stem + suffix, table)
        # Subsetting keeps glyph order, so every web glyph (including .notdef)
        # must equal the next matching desktop glyph in outline, metrics, and hinting.
        web_glyphs = glyph_data(web); index = 0
        assert web_glyphs[0] == desktop_glyphs[0], (path.stem + suffix, ".notdef")
        for gid, glyph in enumerate(web_glyphs):
            while index < len(desktop_glyphs) and desktop_glyphs[index] != glyph: index += 1
            assert index < len(desktop_glyphs), (path.stem + suffix, "glyph", gid)
            index += 1
        if not suffix: assert len(web_glyphs) == len(desktop_glyphs), (path.stem, "glyph count")
        candidate = shaper(web)
        characters = [chr(c) for c in codepoints if unicodedata.category(chr(c))[0] != "C"]
        pairs = "".join(a + b for a in characters for b in characters)
        sample = "".join(characters) + "".join(c for c in " 1/2 3/4 10/100 1st 2nd 3rd No. 0123456789" if ord(c) in codepoints)
        checks = [(pairs, {})] + [(sample, {tag: True}) for tag in
            ("frac", "tnum", "sups", "ordn", "liga", "ss01", "ss02", "ss03", "ss04", "ss05")]
        for text, features in checks:
            assert candidate(text, features) == reference(text, features), (path.stem + suffix, features)


def audit_style(style, calibrate=False):
    key = str(style["weight"]) + ("-italic" if style["italic"] else "")
    path = OUT / (style["fileStem"] + ".ttf")
    font = TTFont(path)
    if not calibrate: assert_web_matches(path)
    # Chrome and Firefox run this same check and silently drop fonts that fail.
    for file in [path] if calibrate else [path, *(path.with_name(path.stem + suffix + ".woff2") for suffix in ("", "-latin", "-latin-ext"))]:
        result = ots.sanitize(str(file), capture_output=True)
        assert result.returncode == 0, (file.name, result.stderr.decode())
    cmap = font.getBestCmap(); os2 = font["OS/2"]
    assert font["name"].getDebugName(16) == "Satoma Sans"
    name = font["name"].getDebugName(6)
    postscript_name = name
    assert os2.usWeightClass == style["weight"]
    assert bool(os2.fsSelection & 1) == style["italic"]
    assert bool(font["head"].macStyle & 2) == style["italic"]
    assert font["post"].italicAngle == (-11.25 if style["italic"] else 0)
    assert font["hhea"].caretSlopeRun == (199 if style["italic"] else 0)
    assert os2.fsType == 0 and VERSION in font["name"].getDebugName(5)
    assert font["post"].underlinePosition < 0
    assert 0 < os2.yStrikeoutPosition < os2.sxHeight
    assert font["post"].underlineThickness > 0 and os2.yStrikeoutSize > 0
    # Check the stem rather than the full accented glyph bounding box:
    # tcaron's floating mark can hide a stem that is still too short.
    for char in "bdhklłþtţťț":
        glyph = font["glyf"][cmap[ord(char)]]; start = 0; body_tops = []
        for end in glyph.endPtsOfContours:
            ys = [y for x, y in glyph.coordinates[start:end+1]]; start = end+1
            if min(ys) <= os2.sxHeight and max(ys) > os2.sxHeight:
                body_tops.append(max(ys))
        assert body_tops and max(body_tops) == os2.sCapHeight, (key, char, "ascender height", body_tops)
    if style["weight"] <= 300:
        period = font["glyf"][cmap[ord(".")]]
        for char in "ijįﬁ":
            glyph = font["glyf"][cmap[ord(char)]]; start = 0; dots = []
            for end in glyph.endPtsOfContours:
                points = glyph.coordinates[start:end+1]; start = end+1
                xs, ys = zip(*points)
                if min(ys) > 550:
                    dots.append((max(xs)-min(xs), max(ys)-min(ys)))
            assert len(dots) == 1, (key, char, "missing dot")
            assert abs(dots[0][0] - (period.xMax-period.xMin)) <= 2, (key, char, "dot width")
            assert abs(dots[0][1] - (period.yMax-period.yMin)) <= 1, (key, char, "dot height")
    for name in font.getGlyphOrder():
        glyph = font["glyf"][name]
        if glyph.numberOfContours:
            assert glyph.yMax <= os2.usWinAscent and glyph.yMin >= -os2.usWinDescent, (key, name, "clipping")
            assert font["hmtx"][name][1] == glyph.xMin, (key, name, "stale side bearing")
    shaping = hb.Font(hb.Face(path.read_bytes()))
    def shape(text, features):
        b = hb.Buffer(); b.add_str(text); b.guess_segment_properties(); hb.shape(shaping, b, features)
        return b
    for sequence in ("0123456789", "11110000", "9876543210"):
        tabular = shape(sequence, {"tnum": True})
        assert len({p.x_advance for p in tabular.glyph_positions}) == 1, (key, "tnum")
    assert len({p.x_advance for p in shape("0123456789", {}).glyph_positions}) > 1
    # Figures share cap height, and a tabular slot stays as tight as the zero.
    zero_advance = shape("0", {}).glyph_positions[0].x_advance; slot = shape("0", {"tnum": True}).glyph_positions[0].x_advance
    assert .94 * zero_advance <= slot <= zero_advance, (key, "loose tabular figures", slot, zero_advance)
    for char in "0123456789":
        glyph = font["glyf"][cmap[ord(char)]]
        assert abs(glyph.yMin) <= 12 and abs(glyph.yMax - os2.sCapHeight) <= 12, (key, char, "figure height")
    for char in ",;‘’“”‚„":
        plain, slash = (shape(char, {"ss01": on}).glyph_infos[0].codepoint for on in (False, True))
        assert plain != slash, (key, char, "ss01 keeps the round form")
    for char in "₿←↑→↓↗↔ΞΣ◎◉▣⌘": assert ord(char) in cmap, (key, char, "missing")
    characters = "".join(chr(cp) for cp in sorted(cmap)
        if unicodedata.category(chr(cp))[0] in "LNPS" and not unicodedata.combining(chr(cp)))
    profiles = profile(path, characters)
    # Shape every pair through HarfBuzz, rather than approximating GPOS. Each
    # first character is shaped against all others in one run: a+b a+c a+d ...
    failures = []; changes = {}; focused = {}; off = {"liga": False, "clig": False}
    # Characters that decompose into several glyphs are not single-glyph pairs.
    characters = "".join(c for c in characters if len(shape(c, off).glyph_infos) == 1)
    lefts, rights, inked = (np.stack([profiles[c][i] for c in characters]) for i in range(3))
    used = inked.any(axis=0); inked = inked[:, used]
    # Blank rows hold +/-10000, so they never win the minimum and still fit 16 bits.
    lefts = lefts[:, used].astype(np.int16); rights = rights[:, used].astype(np.int16)
    for row, a in enumerate(characters):
        positions = shape("".join(a+b for b in characters), off).glyph_positions
        assert len(positions) == 2*len(characters), (key, a, "unexpected substitution")
        advances = np.array([positions[2*i].x_advance + positions[2*i+1].x_offset - positions[2*i].x_offset - 30 for i in range(len(characters))])
        gaps = advances + (lefts - rights[row]).min(axis=1).astype(int) - 1
        # Calibration also lifts pairs just above the limit: rasterizer versions
        # can disagree by a unit, and that must not decide whether an audit passes.
        for column in np.flatnonzero(gaps < 10):
            pair, gap = a + characters[column], int(gaps[column])
            changes[pair] = 12-gap
            if gap < 8: failures.append((pair, gap))
        for pair in ("ty", "ab", "qr", "qu", "k.", "mu", "nm", "um", "fi"):
            if pair[0] == a: focused[pair] = int(gaps[characters.index(pair[1])])
    if not calibrate: assert not failures, (key, sorted(failures, key=lambda x:x[1])[:15])
    report = {"pairs": len(characters)**2, "failures": len(failures), "gapsAtMinus30": focused}
    print(key, report, flush=True)
    return key, postscript_name, report, changes


def run(calibrate=False):
    manifest = json.loads((OUT / "satoma-sans-manifest.json").read_text())
    correction_path = ROOT / "scripts/satoma_spacing.json"
    corrections = json.loads(correction_path.read_text())
    assert len(manifest["styles"]) == 18
    # Styles are independent, so check them side by side.
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(audit_style, manifest["styles"], [calibrate]*18))
    assert len({name for _, name, _, _ in results}) == 18, "duplicate PostScript name"
    report = {key: data for key, _, data, _ in results}
    if calibrate:
        for key, _, _, changes in results:
            target = corrections.setdefault(key, {})
            for pair, amount in changes.items(): target[pair] = target.get(pair, 0) + amount
        correction_path.write_text(json.dumps(corrections, ensure_ascii=False, indent=2) + "\n")
    else:
        target = ROOT / "reports/family-audit.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2) + "\n")


def proof():
    target = ROOT / "proofs"
    target.mkdir(parents=True, exist_ok=True)
    label = ImageFont.truetype(str(OUT / "satoma-sans-400.ttf"), 20)
    for start, weights in enumerate(((100,200,300),(400,500,600),(700,800,900))):
        im = Image.new("RGB", (1800, 1320), "#101216"); draw = ImageDraw.Draw(im)
        for row, weight in enumerate(weights):
            for col, italic in enumerate((False, True)):
                stem = f"satoma-sans-{weight}" + ("-italic" if italic else "")
                font = ImageFont.truetype(str(OUT / (stem + ".ttf")), 82)
                small = ImageFont.truetype(str(OUT / (stem + ".ttf")), 37)
                x, y = 35 + col * 900, 25 + row * 440
                draw.text((x,y), f"{weight} / {'Italic' if italic else 'Upright'} / tracking 0",font=label,fill="#929292")
                for i, text in enumerate(("Satoma Sans", "abdgmnpqru", "ty work. fi 0123")):
                    draw.text((x,y+42+i*96),text,font=font,fill="#f2f0ec")
                draw.text((x,y+345),"ÀÁÄ ÇÈÉ ÑÖÜ ß æœ €$%",font=small,fill="#f2f0ec")
        im.save(target / f"family-{start+1}.png")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("--calibrate", action="store_true"); parser.add_argument("--proof", action="store_true")
    args=parser.parse_args()
    proof() if args.proof else run(args.calibrate)
