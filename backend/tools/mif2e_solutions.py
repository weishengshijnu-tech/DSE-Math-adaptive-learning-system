"""Crop worked solutions from Word's PDF export of a MIF2e 360° _sol.doc.

Solutions whose answer is a drawn graph cannot be taken from the text alone. The solutions file is set
in two newspaper columns (split by a vertical rule) below an optional full-width band, or in one
column on pages without the rule. Reading order is: band, left column, right column, next page.
A solution runs from its number to the next number or block heading in that order.
"""

from dataclasses import dataclass
import re

import pymupdf

ANCHOR = re.compile(r"^(\d{1,2})[.．](?=\s|$)")
# Headings that end the graded exercises: worked examples and skill checks are not exercises.
STOP = re.compile(r"^(?:準備好了|試做|技巧檢測站|第\s*\d+\.\d+\s*節|Ready\?|Try\b|Skills?\s*Check|Section\s+\d)", re.I)
TOP, BOTTOM = 50, 790          # inside the running header and the page-number footer
LEFT, RIGHT, GUTTER = 40, 560, 4
LEAD = 6


@dataclass
class Region:
    page: int
    rect: pymupdf.Rect


def regions(page_index, page):
    """The page's text regions in reading order."""
    rules = [d["rect"] for d in page.get_drawings()
             if d["rect"].width < 3 and d["rect"].height > 400 and 290 < d["rect"].x0 < 305]
    if not rules:
        return [Region(page_index, pymupdf.Rect(LEFT, TOP, RIGHT, BOTTOM))]
    rule = rules[0]
    out = []
    if rule.y0 - TOP > 10:
        out.append(Region(page_index, pymupdf.Rect(LEFT, TOP, RIGHT, rule.y0 - 2)))
    out.append(Region(page_index, pymupdf.Rect(LEFT, rule.y0 - 2, rule.x0 - GUTTER, BOTTOM)))
    out.append(Region(page_index, pymupdf.Rect(rule.x1 + GUTTER, rule.y0 - 2, RIGHT, BOTTOM)))
    return out


def level_of(text):
    from .mif2e_extract import STAGES  # needs olefile, which importing records does not

    for pattern, level in STAGES:
        if pattern.match(text):
            return level
    return None


def solution_clips(doc):
    """{(level, number): [(page, rect)]} for each graded exercise of the file."""
    flow = [region for index, page in enumerate(doc) for region in regions(index, page)]
    markers = []   # (flow position, y, kind, value)
    for position, region in enumerate(flow):
        page = doc[region.page]
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                box = pymupdf.Rect(line["bbox"])
                if not region.rect.contains(pymupdf.Point(box.x0 + 1, (box.y0 + box.y1) / 2)):
                    continue
                if box.x0 - region.rect.x0 > 30:   # numbers and headings sit at the column's left edge
                    continue
                text = "".join(span["text"] for span in line["spans"]).strip()
                level = level_of(text)
                if level:
                    markers.append((position, box.y0, "level", level))
                elif STOP.match(text):
                    markers.append((position, box.y0, "stop", None))
                elif match := ANCHOR.match(text):
                    markers.append((position, box.y0, "number", int(match[1])))
    markers.sort(key=lambda m: (m[0], m[1]))
    clips, level = {}, None
    for i, (position, y, kind, value) in enumerate(markers):
        if kind != "number":
            level = value if kind == "level" else None
            continue
        if level is None:
            continue
        end = markers[i + 1] if i + 1 < len(markers) else (len(flow) - 1, BOTTOM + 1, "end", None)
        pieces = []
        for p in range(position, end[0] + 1):
            rect = pymupdf.Rect(flow[p].rect)
            # Tables and frames start a little above the number's text line.
            if p == position:
                rect.y0 = max(rect.y0, y - LEAD)
            if p == end[0]:
                rect.y1 = end[1] - LEAD
            if rect.height > 4:
                pieces.append((flow[p].page, rect))
        clips[(level, value)] = pieces
    return clips


def rule_masks(doc):
    """Column rules, which reach into crops that run to a column's edge."""
    return [(index, pymupdf.Rect(d["rect"]) + (-1.5, -1, 1.5, 1))
            for index, page in enumerate(doc) for d in page.get_drawings()
            if d["rect"].width < 3 and d["rect"].height > 20 and 290 < d["rect"].x0 < 305
            and d.get("fill") == (0.0, 0.0, 0.0) and d.get("color") is None]   # not grey grid lines
