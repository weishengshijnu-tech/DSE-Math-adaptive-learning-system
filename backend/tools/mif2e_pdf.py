"""Locate MIF2e 360° exercises in the Word PDF export, for rendering them as images.

Question numbers are bold 11 pt at the left margin (x≈49) or in a right cell/column
(x≈290–320). A page is either laid out in rows (two questions side by side) or, on the
multiple-choice pages, in two newspaper columns. Exercise blocks start at a heading such as
「階段一 題目」 / "Stage 1 Questions"; any other heading (worked examples, Check Yourself)
ends the block, so example pages between blocks are never captured.
"""

from dataclasses import dataclass, field
import re

import pymupdf

from .consolidation_extract import RANGE, by_row, page_lines

EXERCISE = re.compile(
    r"^(?:階段\s*[一二]\s*題目|延伸應用\s*題目|多項選擇題|Stage\s*[12]\s*Questions?|Try\s*More\s*Questions?|"
    r"Multiple\s+Choice\s+Questions?)", re.I)
LEVELS = [("一", "easy"), ("二", "moderate"), ("延伸", "demanding"), ("選擇", "mcq"),
          ("Stage 1", "easy"), ("Stage 2", "moderate"), ("Try More", "demanding"), ("Multiple", "mcq")]
NUMBER = re.compile(r"^(\d{1,2})[.．]$")
# Word's export can merge the number with what follows on the line: "15. (a)".
ANCHOR = re.compile(r"^(\d{1,2})[.．](?=\s|$)")
TOP, BOTTOM_MARGIN, LEFT, RIGHT_MARGIN = 40, 45, 26, 36  # LEFT clears the 「解釋題」 margin tags


@dataclass
class Located:
    level: str
    number: int
    clips: list = field(default_factory=list)
    shared: list = None  # clips of a stem shared by a range of questions
    masks: list = field(default_factory=list)  # [(page, rect)] to blank: a neighbour's text or figure


def connected(rects, slack=0.5):
    """Group rects that touch (lines have zero width, so touching counts) into lists."""
    parent = list(range(len(rects)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    active = []
    for i in sorted(range(len(rects)), key=lambda k: rects[k].y0):
        r = rects[i]
        active = [j for j in active if rects[j].y1 >= r.y0 - slack]
        for j in active:
            o = rects[j]
            if o.x0 <= r.x1 + slack and r.x0 <= o.x1 + slack:
                parent[root(j)] = root(i)
        active.append(i)
    groups = {}
    for i in range(len(rects)):
        groups.setdefault(root(i), []).append(rects[i])
    return list(groups.values())


def level_of(text):
    compact = re.sub(r"\s+", " ", text)
    return next(level for key, level in LEVELS if key.lower() in compact.lower())


def headings(page):
    lines, _ = page_lines(page)
    big = [line for line in lines if line.size >= 11.9 and line.x < 200
           and not re.match(r"^\d{1,2}[.．]", line.text)
           # Not a lone label like "2" or "A", nor symbol-font glyphs ("!\"", "#$ =").
           and len(re.findall(r"[A-Za-z\u4e00-\u9fff]", line.text)) >= 2]
    found = []
    for row in by_row(big, tolerance=4):
        text = " ".join(line.text for line in row)
        found.append((row[0].y, text, bool(EXERCISE.match(text)), max(line.bottom for line in row)))
    return found


def anchors(page):
    _, spans = page_lines(page)
    return sorted({(round(s.x), round(s.y), int(ANCHOR.match(s.text)[1])) for s in spans
                   if "Bold" in s.font and 10.5 <= s.size <= 12.5 and ANCHOR.match(s.text)
                   and (44 < s.x < 70 or 250 < s.x < 340)}, key=lambda a: (a[1], a[0]))


def directives(page, numbers):
    """Shared stems such as 「判斷以下各對三角形是否相似。(7 – 16)」: left-margin text, not a number.

    Returns [(top, bottom, start, end, text_bottom)]; the block runs down to the next question number so a
    trailing note (〔兩軸的建議標度…〕) stays with it.
    """
    lines, spans = page_lines(page)
    margin = sorted((l for l in lines if 44 < l.x < 57 and 9.5 <= l.size <= 12.5 and not NUMBER.match(l.text)
                     and not re.match(r"^\d{1,2}[.．]", l.text)), key=lambda l: l.y)
    runs = []
    for line in margin:
        if runs and line.y - runs[-1][-1].bottom < 8:
            runs[-1].append(line)
        else:
            runs.append([line])

    def band_text(line):
        # CJK fallback fonts split a printed line into fragments: read the whole band left to right.
        middle = (line.y + line.bottom) / 2
        row = sorted((s for s in spans if s.y < middle < s.bottom and s.size >= 9.5), key=lambda s: s.x)
        return "".join(s.text for s in row)

    found = []
    for run in runs:
        # The range ends a line of the stem, which a note (〔兩軸的建議標度…〕) may follow.
        match = RANGE.search(" ".join(band_text(l) for l in run).strip()) or next(
            (m for m in (RANGE.search(band_text(l).strip()) for l in run) if m), None)
        if not match:
            continue
        top = run[0].y
        below = [y for _, y, _ in numbers if y > top + 2]
        bottom = (min(below) - 5) if below else run[-1].bottom + 2
        found.append((top, bottom, int(match[1]), int(match[2]), run[-1].bottom))
    return found


def locate(doc):
    """Return [Located] in source order."""
    events = []  # (page, column, y, kind, payload)
    for index, page in enumerate(doc):
        numbers = anchors(page)
        right = [a for a in numbers if a[0] > 200]
        # Newspaper columns: some right-hand number has no left-hand number on its row.
        # In row layout the right-hand question is the left-hand one plus 1.
        newspaper = any(not any(abs(b[1] - a[1]) < 5 and b[0] < 200 and b[2] + 1 == a[2] for b in numbers)
                        for a in right)
        for y, text, exercise, heading_bottom in headings(page):
            events.append((index, 0, y, "heading", (text, exercise, heading_bottom)))
        for top, low, start, end, text_bottom in directives(page, numbers):
            events.append((index, 0, top, "directive", (start, end, low, text_bottom)))
        for x, y, number in numbers:
            # Snap to the row: a right-hand number can sit a point above its left partner.
            row_y = min(b[1] for b in numbers if abs(b[1] - y) < 5)
            events.append((index, 1 if newspaper and x > 200 else 0, row_y, "number", (x, number)))
    events.sort(key=lambda e: (e[0], e[1], e[2], {"heading": 0, "directive": 1}.get(e[3], 2),
                               e[4][0] if e[3] == "number" else 0))
    events = [(index, y, kind, payload) for index, _, y, kind, payload in events]

    content = {}

    def content_boxes(index):
        """Text, images and drawings on a page, without long rules (column separators)."""
        if index not in content:
            page = doc[index]
            _, spans = page_lines(page)
            boxes = [pymupdf.Rect(s.x, s.y, s.right, s.bottom) for s in spans]
            boxes += graphics(index)
            content[index] = boxes
        return content[index]

    def gap(index, x0, x1, start, reach=40):
        """The first line at or above `start` that no content crosses, so a cut between two
        questions never slices a line in half. A two-line equation system is centred on its
        number, so its top line rises above the number: cutting at the number would split it."""
        boxes = [b for b in content_boxes(index) if b.x1 > x0 and b.x0 < x1 and b.height < 200]
        for line in range(int(start), int(start) - reach, -1):
            if not any(b.y0 < line < b.y1 for b in boxes):
                return line
        return start - 3

    drawing_cache = {}

    def drawings(index, *, dark=False):
        """Drawn rects of a page; dark=True leaves out grey ones (graph-paper grid lines)."""
        if index not in drawing_cache:
            drawing_cache[index] = [(d["rect"], max(d.get("color") or (0,)) < 0.5) for d in doc[index].get_drawings()]
        return [r for r, is_dark in drawing_cache[index] if is_dark or not dark]

    def graphics(index):
        """Pictures and drawings on a page (graphs, diagrams), without long column rules."""
        return [pymupdf.Rect(info["bbox"]) for info in doc[index].get_image_info()] + \
            [r for r in drawings(index) if r.height < 400]

    def text_gap(index, x0, x1, start, reach=40):
        """Like gap(), but only text counts: a neighbour's figure may cross every line."""
        _, spans = page_lines(doc[index])
        boxes = [s for s in spans if s.right > x0 and s.x < x1]
        for line in range(int(start), int(start) - reach, -1):
            if not any(s.y < line < s.bottom for s in boxes):
                return line
        return start - 3

    top_override = {}  # id(Located) -> top of its region

    def rules(index):
        """The rule between newspaper columns and full-width rules (zero-width rects included)."""
        return [r for r in drawings(index, dark=True)
                if (r.width < 2 and r.height > 150 and 290 < r.x0 < 315) or (r.height < 2 and r.width > 400)]

    def subtract(area, keep):
        """area minus every rect in keep, as a list of rects."""
        pieces = [area]
        for k in keep:
            k = pymupdf.Rect(k.x0 - 0.5, k.y0 - 0.5, k.x1 + 0.5, k.y1 + 0.5)
            out = []
            for r in pieces:
                if not r.intersects(k):
                    out.append(r)
                    continue
                cx0, cx1 = max(r.x0, k.x0), min(r.x1, k.x1)
                out += [pymupdf.Rect(r.x0, r.y0, cx0, r.y1), pymupdf.Rect(cx1, r.y0, r.x1, r.y1),
                        pymupdf.Rect(cx0, r.y0, cx1, max(r.y0, k.y0)), pymupdf.Rect(cx0, min(r.y1, k.y1), cx1, r.y1)]
            pieces = [r for r in out if r.width > 0.3 and r.height > 0.3]
        return pieces

    found, level, expected, active, restart = [], None, 1, False, False
    accepted = []  # (page, x, y, Located)
    barriers = []  # (page, y) where a block ends
    floors = []  # (page, y): bottom of a shared stem, which the questions below must not reach above
    shared = None  # (start, end, clip) of the latest shared stem
    for index, y, kind, payload in events:
        if kind == "directive":
            if active:
                start, end, low, text_bottom = payload
                barriers.append((index, y))
                width = doc[index].rect.width
                # The stem ends above the first number's line (low = number - 5); stop at a free line.
                free = gap(index, LEFT, width - RIGHT_MARGIN, low + 4)
                low = free if free > text_bottom else low  # never above the stem's own text
                stem = pymupdf.Rect(LEFT, y - 3, width - RIGHT_MARGIN, low)
                # A figure of the question above can hang down beside the stem: blank it.
                # (A frame drawn round the stem starts above it too: the stem's text is kept.)
                _, spans = page_lines(doc[index])
                words = [pymupdf.Rect(t.x - 1, t.y - 2, t.right + 1, t.bottom + 1) for t in spans
                         if t.y >= stem.y0 - 2 and t.bottom <= stem.y1 + 2]
                stem_masks = [(index, piece) for g in graphics(index)
                              if g.y0 < stem.y0 - 1 and g.y1 > stem.y0 + 1 and g.x1 > stem.x0 and g.x0 < stem.x1
                              for piece in subtract(pymupdf.Rect(g.x0 - 1, stem.y0, g.x1 + 1, min(g.y1 + 1, stem.y1)), words)]
                stem_clips = [(index, stem)]
                if y - TOP < 30 and index > 0:  # the stem may begin at the foot of the previous page
                    before = doc[index - 1]
                    prev_lines, _ = page_lines(before)
                    last_number = max((a[1] for a in anchors(before)), default=0)
                    tail = sorted((l for l in prev_lines if 44 < l.x < 57 and 9.5 <= l.size <= 12.5
                                   and l.y > last_number and l.bottom < before.rect.height - BOTTOM_MARGIN
                                   and not re.match(r"^\d{1,2}[.．]", l.text)), key=lambda l: l.y)
                    run = []
                    for line in reversed(tail):
                        if run and run[0].y - line.bottom > 8:
                            break
                        run.insert(0, line)
                    if run and run[-1].bottom > before.rect.height - BOTTOM_MARGIN - 60:
                        _, prev_spans = page_lines(before)
                        right = max(t.right for t in prev_spans if t.y >= run[0].y - 1 and t.bottom <= run[-1].bottom + 1
                                    and t.x < 400)
                        stem_clips.insert(0, (index - 1, pymupdf.Rect(LEFT, run[0].y - 3, min(right + 4, width - RIGHT_MARGIN),
                                                                      run[-1].bottom + 3)))
                shared = (start, end, stem_clips, stem_masks)
                floors.append((index, low))
            continue
        if kind == "heading":
            text, exercise, heading_bottom = payload
            barriers.append((index, y))
            floors.append((index, heading_bottom + 1))
            active = exercise
            if exercise:
                level, restart = level_of(text), True
            continue
        if not active:
            continue
        x, number = payload
        if restart and number == 1:
            expected = 1
        if number == expected:
            restart = False
            item = Located(level, number)
            if shared and shared[0] <= number <= shared[1]:
                item.shared = shared[2]
                item.masks.extend(shared[3])
            found.append(item)
            accepted.append((index, x, y, item))
            expected += 1

    for position, (index, x, y, item) in enumerate(accepted):
        page = doc[index]
        width, height = page.rect.width, page.rect.height
        bottom = height - BOTTOM_MARGIN
        # Layout is decided per exercise block: a tall page can hold row blocks and an MC block.
        same_page = [a for a in accepted if a[0] == index and a[3].level == item.level]
        right_side = [a for a in same_page if a[1] > 200]
        paired = lambda a: any(abs(b[2] - a[2]) < 5 and b[1] < 200 and b[3].number + 1 == a[3].number
                               for b in same_page)
        newspaper = bool(right_side) and not all(paired(a) for a in right_side)
        split_x = min((a[1] for a in right_side), default=None)
        in_right = x > 200
        if newspaper:
            column = [a for a in same_page if (a[1] > 200) == in_right]
            below = [a[2] for a in column if a[2] > y + 4]
            x0, x1 = (split_x - 6, width - RIGHT_MARGIN) if in_right else (LEFT, split_x - 6)
        else:
            below = [a[2] for a in same_page if a[2] > y + 4]
            partner = [a for a in same_page if abs(a[2] - y) < 5 and a[1] > x]
            x0 = x - 6 if in_right else LEFT
            x1 = partner[0][1] - 6 if partner else width - RIGHT_MARGIN
        later_blocks = [a[2] for a in accepted if a[0] == index and a[2] > y + 4 and a[3].level != item.level]
        stops = below + later_blocks + [b[1] for b in barriers if b[0] == index and b[1] > y + 4]
        y1 = min(gap(index, x0, x1, min(stops) - 1), bottom) if stops else bottom
        above = [b[1] for b in barriers + floors if b[0] == index and b[1] <= y]
        y0 = max(top_override.get(id(item), gap(index, x0, x1, y - 1)), max(above, default=0) + 1)
        region = pymupdf.Rect(x0, y0, x1, y1)
        # Trim empty space below the content; a graph may overhang the cell, so overlap suffices.
        inside = [box.y1 for box in content_boxes(index) if box.y0 >= y0 - 1 and box.y0 < y1
                  and box.x1 > x0 + 2 and box.x0 < x1 - 2]
        if inside:
            region.y1 = min(y1, max(inside) + 6)
        # A figure floated to the right of this question can hang below the next question's
        # number, and may even touch that question's own figure. Split ownership at the number:
        # drawings centred above it are this question's, text below the text-only gap is the next.
        nxt_y = min(stops) if stops else None  # the next number, or a stem / heading
        if nxt_y is not None:
            parts = [g for g in graphics(index) if g.x1 > x0 and g.x0 < x1]
            # Connected drawings are one figure: a tall diagram can reach far below the next
            # number. Only when one connected piece spans both questions (their figures touch)
            # is it split by where each part is centred.
            pieces = connected(parts)
            mine, theirs_art = [], []
            for piece in pieces:
                starts_here = any(y0 - 1 <= g.y0 < nxt_y - 2 for g in piece)
                starts_there = any(g.y0 > nxt_y + 10 and g.height > 2 for g in piece)
                top, low = min(g.y0 for g in piece), max(g.y1 for g in piece)
                if starts_here and top > nxt_y - 6 and (top + low) / 2 > nxt_y:
                    # A label box a hair above the next number, mostly below it, is the next question's.
                    starts_here = False
                if starts_here and starts_there:
                    mine += [g for g in piece if (g.y0 + g.y1) / 2 < nxt_y - 2]
                    theirs_art += [g for g in piece if (g.y0 + g.y1) / 2 >= nxt_y - 2]
                elif starts_here and min(g.y0 for g in piece) >= y0 - 1:
                    mine += piece
                elif min(g.y0 for g in piece) >= nxt_y - 2 - 12:
                    theirs_art += piece
            hang = [g for g in mine if g.y1 > region.y1 + 2]
            if hang:
                after = [s for s in stops if s > nxt_y + 4]
                cut = region.y1
                end = min(max(g.y1 for g in hang) + 4, min(after + [bottom]) - 2)
                region.y1 = max(region.y1, end)
                figure = pymupdf.Rect(hang[0])
                for g in mine:
                    if g.x1 > min(h.x0 for h in hang) - 2:
                        figure |= g
                top = text_gap(index, x0, x1, nxt_y - 1)
                _, spans = page_lines(doc[index])
                theirs_text = [pymupdf.Rect(s.x, s.y, s.right, s.bottom) for s in spans
                               if s.y >= top - 1 and s.right > x0 and s.x < x1
                               and not figure.contains(pymupdf.Point((s.x + s.right) / 2, (s.y + s.bottom) / 2))]
                for box in theirs_text + theirs_art:
                    if box.y0 < region.y1 and box.y1 > cut:
                        item.masks.append((index, pymupdf.Rect(box.x0 - 1, max(box.y0, cut) - 1, box.x1 + 1, box.y1 + 1)))
                mine_text = [pymupdf.Rect(s.x, s.y, s.right, s.bottom) for s in spans
                             if s.bottom > top and figure.contains(pymupdf.Point((s.x + s.right) / 2, (s.y + s.bottom) / 2))]
                for other in accepted:
                    if other[0] == index and abs(other[2] - nxt_y) < 5 and other[3].level == item.level:
                        top_override[id(other[3])] = top
                        for box in [g for g in mine if g.y1 > top] + mine_text:
                            area = pymupdf.Rect(box.x0 - 1, max(box.y0, top) - 1, box.x1 + 1, box.y1 + 1)
                            # Where the two figures touch, keep the next question's own parts.
                            other[3].masks.extend((index, r) for r in subtract(area, theirs_art + [pymupdf.Rect(t.x0 - 1, t.y0 - 2, t.x1 + 1, t.y1 + 1) for t in theirs_text]))
        item.clips.append((index, region))
        # The last question on a page continues at the top of the next page only when the next
        # question in sequence is on that next page (no worked-example pages in between) and this
        # question is not one cell of a side-by-side row.
        nxt = accepted[position + 1] if position + 1 < len(accepted) else None
        in_row = any(abs(a[2] - y) < 5 and a is not accepted[position] for a in same_page) and not newspaper
        # In newspaper columns the last question of the left column runs on at the top of the
        # right column, above the first right-hand number.
        if newspaper and not in_right and not below:
            first_right = min(a[2] for a in right_side)
            block_top = max([b[1] for b in barriers + floors if b[0] == index and b[1] <= min(a[2] for a in same_page)]
                            + [TOP]) + 1
            if first_right - block_top > 25:
                run_on = pymupdf.Rect(split_x - 6, block_top, width - RIGHT_MARGIN, gap(index, split_x - 6, width - RIGHT_MARGIN, first_right - 1))
                if any(box.y0 >= run_on.y0 and box.y1 <= run_on.y1 + 1 and box.x0 >= run_on.x0 - 1
                       for box in content_boxes(index)):
                    item.clips.append((index, run_on))
                    # A figure of the block above can reach into the top of the right column.
                    item.masks.extend((index, pymupdf.Rect(g.x0 - 1, run_on.y0, g.x1 + 1, g.y1 + 1))
                                      for g in graphics(index) if g.y0 < run_on.y0 - 1 and g.y1 > run_on.y0
                                      and g.x1 > run_on.x0 and g.x0 < run_on.x1)
        if nxt and nxt[0] == index + 1 and not in_row:
            following = index + 1
            first_heading = min((b[1] for b in barriers if b[0] == following), default=nxt[2])
            limit = min(first_heading, nxt[2])
            right_edge = doc[following].rect.width - RIGHT_MARGIN
            column_rule = [r for r in rules(following) if r.width < 2 and r.y0 < limit]
            if column_rule:  # the next page is in columns: the run-on is the top of the left one
                right_edge = column_rule[0].x0 - 2
            if limit - TOP > 30:
                item.clips.append((following, pymupdf.Rect(LEFT, TOP, right_edge, gap(following, LEFT, right_edge, limit - 1))))
    for item in found:
        if item.shared:
            item.clips[:0] = item.shared
        # Column rules and full-width rules are page furniture, not part of a question.
        for index, region in item.clips:
            for rule in rules(index):
                if rule.x0 <= region.x1 and rule.x1 >= region.x0 and rule.y0 <= region.y1 and rule.y1 >= region.y0:
                    item.masks.append((index, pymupdf.Rect(rule.x0 - 1.5, rule.y0 - 1.5, rule.x1 + 1.5, rule.y1 + 1.5)))
    return found


def runs_off_page(doc, item, margin=BOTTOM_MARGIN):
    """True when a figure that starts in one of the item's clips runs into the footer or past the
    bottom of the page.

    Word lets a floating figure anchored near the foot of a page hang off it, and the PDF then
    loses the bottom of the figure.
    """
    for index, region in item.clips:
        page = doc[index]
        boxes = [pymupdf.Rect(info["bbox"]) for info in page.get_image_info()]
        boxes += [d["rect"] for d in page.get_drawings() if d["rect"].height < 400]
        if any(b.x0 < region.x1 and b.x1 > region.x0 and region.y0 <= b.y0 < region.y1
               and b.y1 > page.rect.height - margin for b in boxes):
            return True
    return False


def locate_best(tall, normal):
    """[(doc, Located)] in source order, preferring the 22-inch-page export.

    The tall export (page height set to Word's 22 in maximum) leaves far fewer figures hanging off
    a page; where one still does, the Letter-size export of the same question is used instead.
    """
    first, second = locate(tall), locate(normal)
    if [(i.level, i.number) for i in first] != [(i.level, i.number) for i in second]:
        raise ValueError("the two exports disagree on the questions")

    def drawn(doc, item):
        return sum(1 for index, region in item.clips for d in doc[index].get_drawings()
                   if region.contains(d["rect"].tl))

    def lost(a, b):
        # Word sometimes drops a page-anchored figure (graph paper) when the page is resized.
        if runs_off_page(normal, b):
            return False
        x, y = drawn(tall, a), drawn(normal, b)
        # A small figure can vanish whole (2B09_04c 9.4 Q13's trapezoid: 0 drawings against 8).
        return (y - x > 20 and x < y / 2) or (x == 0 and y >= 3)

    return [(normal, b) if (runs_off_page(tall, a) and not runs_off_page(normal, b)) or lost(a, b) else (tall, a)
            for a, b in zip(first, second)]
