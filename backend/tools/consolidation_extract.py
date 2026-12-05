"""Locate and render Math Smart exercises and their references from local Word exports."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from math import ceil, floor
import re
from xml.etree import ElementTree
from zipfile import ZipFile

import pymupdf
from PIL import Image, ImageChops

NUMBER = re.compile(r"^(\d{1,3})[.．](?!\d)")
ANSWERS = re.compile(r"^(?:Answers?|答案)\s*$", re.I)
CHOICE = re.compile(r"^(?:多[項项][選选][擇择]題|Multiple[ -]Choice Questions)", re.I)
SOLUTION_SECTION = re.compile(r"^(?:Section\s+|第\s*)(\d+)\.(\d+)(?!\d)", re.I)
SUMMARY_SECTION = re.compile(r"^(?:Section\s+)?(\d+)\.(\d+)\s*(?:[節节]|\()", re.I)
RANGE = re.compile(r"[（(]\s*(?:Q(?:uestions?)?\s*)?(\d{1,3})\s*[–−—\-\uf02d]\s*(\d{1,3})\s*[)）]\s*[.。]?$")
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class Line:
    x: float
    y: float
    right: float
    bottom: float
    text: str
    font: str
    size: float


@dataclass
class Exercise:
    section: int
    label: str
    number: int
    difficulty: str
    mcq: bool
    clips: list

    @property
    def key(self):
        return self.section, self.number


@dataclass(frozen=True)
class Point:
    page: int
    y: float


def page_lines(page):
    blocks = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
    lines, spans = [], []
    for block in blocks:
        for line in block.get("lines", []):
            parts = [part for part in line["spans"] if part["text"].strip()]
            if not parts:
                continue
            first = parts[0]
            lines.append(Line(*line["bbox"], "".join(part["text"] for part in line["spans"]).strip(),
                              first["font"], first["size"]))
            spans.extend(Line(*part["bbox"], part["text"].strip(), part["font"], part["size"]) for part in parts)
    return lines, spans


def by_row(lines, tolerance=5):
    rows = []
    for line in sorted(lines, key=lambda line: line.y):
        if not rows or line.y - rows[-1][0].y > tolerance:
            rows.append([])
        rows[-1].append(line)
    return [sorted(row, key=lambda line: line.x) for row in rows]


def page_body(page, solution=False):
    return (52, page.rect.height - 45) if solution else (40, page.rect.height - 39)


def horizontal_clips(doc, start, end, left=None, right=None, solution=False):
    result = []
    for index in range(start.page, end.page + 1):
        page = doc[index]
        top, bottom = page_body(page, solution)
        y0 = start.y if index == start.page else top
        y1 = end.y if index == end.page else bottom
        box = pymupdf.Rect(left if left is not None else 29, y0,
                           right if right is not None else page.rect.width - 38, y1)
        if box.width > 1 and box.height > (8 if index > start.page else 1):
            result.append((index, box))
    return result


def question_clips(doc, chapter):
    section_re = re.compile(rf"^{chapter}\.(\d{{1,2}})(?!\d)(?:\s*$|\s+(?=[\w])|(?=[A-Za-z\u3400-\u9fff]))")
    difficulties = {"1": "easy", "2": "moderate", "3": "very_demanding"}
    events, directives, gaps = [], defaultdict(list), []
    section, label, expected, difficulty, mcq = 0, "", 1, "moderate", False
    previous_left = None
    stopped = False
    for index, page in enumerate(doc):
        top, bottom = page_body(page)
        last_question_y = None
        lines, spans = page_lines(page)
        # The question numbers are bold. Include spans because PDF combines some of the adjacent numbers.
        candidates = [line for line in set(lines + spans) if line.size >= 10 and "Bold" in line.font
                      and NUMBER.match(line.text) and (48 < line.x < 72 or 200 < line.x < 450)]
        layout = [line for line in lines if top - 5 < line.y < bottom + 3]
        # Align side-by-side question numbers to each other before adding surrounding text.
        rows = by_row(candidates)
        y_positions = [row[0].y for row in rows]
        other = []
        for line in layout:
            if line in candidates:
                continue
            nearest = min(range(len(rows)), key=lambda i: abs(y_positions[i] - line.y), default=None)
            if nearest is not None and abs(y_positions[nearest] - line.y) <= 4:
                rows[nearest].append(line)
            else:
                other.append(line)
        rows.extend(by_row(other))
        rows.sort(key=lambda row: min(item.y for item in row))
        for row in rows:
            row.sort(key=lambda line: (line.x, line.y, line.text))
            first = row[0]
            if any(line.x < 120 and line.size >= 13 and ANSWERS.fullmatch(line.text) for line in row):
                events.append((Point(index, first.y - 3), []))
                stopped = True
                break
            title = next((line for line in row if 80 < line.x < 108 and line.size >= 11.7 and "Bold" in line.font
                          and section_re.match(line.text)), None)
            if title:
                section += 1
                label = f"{chapter}.{section_re.match(title.text)[1]}"
                expected, difficulty, mcq = 1, "moderate", False
                events.append((Point(index, max(top, title.y - 8)), []))
                previous_left = None
                continue
            if not section:
                continue
            heading = next((line for line in row if line.x < 125 and CHOICE.fullmatch(line.text)), None)
            if heading:
                mcq = True
                difficulty = "moderate"
                events.append((Point(index, heading.y - 5), []))
                continue
            level = next((line for line in row if line.x < 100
                          and re.fullmatch(r"(?:Level|程\s*度)\s*[123]?", line.text, re.I)), None)
            if level:
                value = re.search(r"[123]\s*$", level.text)
                digit = value[0].strip() if value else next((line.text for line in row if line.text in difficulties), None)
                difficulty = difficulties.get(digit, "moderate")
                previous_left = None
                if not any(item in candidates for item in row):
                    events.append((Point(index, max(top, level.y - 7)), []))
                    continue
            shared = next((line for line in row if not NUMBER.match(line.text) and RANGE.search(line.text)), None)
            if shared:
                start, end = map(int, RANGE.search(shared.text).groups())
                if start == expected and start < end and first.x < 110 and not any(item in candidates for item in row):
                    band = [line for line in row if line.x <= shared.x and line.size >= 8]
                    context_top = min(line.y for line in band)
                    if (previous_left and previous_left.y >= context_top - 28 and previous_left.bottom < context_top
                            and 48 < previous_left.x < 86 and not NUMBER.match(previous_left.text)):
                        context_top = previous_left.y
                    events.append((Point(index, max(top, context_top - 4)), []))
                    clip = (index, pymupdf.Rect(35, context_top - 3, page.rect.width - 37,
                                                max(line.bottom for line in band) + 2))
                    directives[section].append((start, end, clip))
                    previous_left = None
                    continue
            anchors, used_x = [], set()
            for item in row:
                if item not in candidates or round(item.x) in used_x:
                    continue
                number = int(NUMBER.match(item.text)[1])
                if number == expected or (item.x < 72 and expected < number <= expected + 3):
                    if number != expected:
                        gaps.append((section, expected, number))
                    anchors.append((item, Exercise(section, label, number, difficulty, mcq, [])))
                    used_x.add(round(item.x))
                    expected = number + 1
            if anchors:
                y = min(item.y for item, _ in anchors)
                boundary = max(top, y - 5)
                if last_question_y is None or y - last_question_y > 27:
                    boundary = question_boundary(doc, index, top, y)
                events.append((Point(index, boundary), anchors))
                last_question_y = y
                previous_left = None
            elif first.x < 110 and first.text:
                previous_left = first
        if stopped:
            break
        previous_left = None
    if not stopped:
        events.append((Point(len(doc) - 1, page_body(doc[-1])[1]), []))

    exercises = []
    for (start, anchors), (end, _) in zip(events, events[1:]):
        for column, (item, exercise) in enumerate(anchors):
            left = item.x - 4 if len(anchors) > 1 else None
            right = anchors[column + 1][0].x - 5 if column + 1 < len(anchors) else None
            exercise.clips.extend(clip for low, high, clip in directives[exercise.section]
                                  if low <= exercise.number <= high)
            exercise.clips.extend(horizontal_clips(doc, start, end, left, right))
            exercises.append(exercise)
    return exercises, gaps


def pdf_columns(doc, first_page=0, *, summary=False):
    """Original answer layout is two columns, read left then right, top to bottom."""
    for index in range(first_page, len(doc)):
        page = doc[index]
        lines, _ = page_lines(page)
        top, bottom = page_body(page, solution=not summary)
        mid = page.rect.width / 2 + 4
        columns = [(29, mid), (mid, page.rect.width - 43)]
        for left, right in columns:
            body = [line for line in lines if top - 1 <= line.y <= bottom + 4 and left <= line.x < right]
            yield index, top, bottom, left, right, sorted(body, key=lambda line: (line.y, line.x))


def solution_clips(doc, exercises, *, summary=False):
    expected = {exercise.key: exercise for exercise in exercises}
    expected_labels = dict.fromkeys(exercise.section for exercise in exercises)
    for exercise in exercises:
        expected_labels[exercise.section] = exercise.label
    first = 0
    if summary:
        first = next((page.number for page in doc if any(ANSWERS.fullmatch(line.text) and line.x < 120
                                     and line.y < 140 and line.size >= 13 for line in page_lines(page)[0])), len(doc))
    results = defaultdict(list)
    section, number, current, is_choice = 0, 0, None, False
    for index, top, bottom, left, right, lines in pdf_columns(doc, first, summary=summary):
        start = top
        # A very long reference can wrap across the column boundary.
        for line in lines:
            if line.x > left + (28 if left > 50 else 48):
                continue
            h = SOLUTION_SECTION.match(line.text) or (SUMMARY_SECTION.match(line.text) if summary else None)
            mcq = CHOICE.match(line.text)
            q = NUMBER.match(line.text)
            n = int(q[1]) if q else None
            if h:
                printed = f"{h[1]}.{h[2]}"
                next_section = next((s for s, label in expected_labels.items() if s > section and label == printed), None)
                if next_section is None:
                    continue
            elif n is None and not mcq:
                continue
            elif n is not None and (n <= number or (section, n) not in expected):
                continue
            end = max(top, line.y - 2)
            if current is not None and end - start > 2:
                results[current].append((index, pymupdf.Rect(left, start, right, end)))
            start = end
            if h:
                section, number, current, is_choice = next_section, 0, None, False
            elif mcq:
                current, is_choice = None, True
            else:
                number = n
                item = expected[section, n]
                current = item.key if item.mcq == is_choice else None
        if current is not None and bottom - start > 2:
            results[current].append((index, pymupdf.Rect(left, start, right, bottom)))
    if summary:
        split_answer_rows(doc, results, expected)
    return results


def split_answer_rows(doc, clips_by_question, expected):
    """Some short answers share a line within one of the two main columns."""
    labels_by_page = {}
    for key, clips in list(clips_by_question.items()):
        if len(clips) != 1 or expected[key].mcq:
            continue
        index, box = clips[0]
        if index not in labels_by_page:
            lines, spans = page_lines(doc[index])
            labels_by_page[index] = sorted((line for line in set(lines + spans)
                                           if "Bold" in line.font and NUMBER.match(line.text)), key=lambda line: line.x)
        section, number = key
        left, right = box.x0, box.x1
        active = key
        for label in labels_by_page[index]:
            next_key = section, number + 1
            if (label.x < left + 65 or label.x > right - 12 or abs(label.y - (box.y0 + 2)) > 3
                    or int(NUMBER.match(label.text)[1]) != number + 1 or next_key not in expected
                    or expected[next_key].mcq or next_key in clips_by_question):
                continue
            clips_by_question[active] = [(index, pymupdf.Rect(left, box.y0, label.x - 4, box.y1))]
            left, number, active = label.x - 3, number + 1, next_key
        if active != key:
            clips_by_question[active] = [(index, pymupdf.Rect(left, box.y0, right, box.y1))]


def choice_keys(path):
    with ZipFile(path) as workbook:
        root = ElementTree.fromstring(workbook.read("word/document.xml"))
    body = root.find(WORD_NS + "body")
    in_answers, active, groups = False, None, []
    for paragraph in body.iter(WORD_NS + "p"):
        runs = paragraph.findall(WORD_NS + "r")
        text = "".join((part.text or "") if part.tag == WORD_NS + "t" else "\t" if part.tag == WORD_NS + "tab" else ""
                       for run in runs for part in run).strip()
        if ANSWERS.fullmatch(text):
            in_answers = True
        elif in_answers:
            if CHOICE.match(text):
                active = {}
                groups.append(active)
            elif SUMMARY_SECTION.match(text) or SOLUTION_SECTION.match(text):
                active = None
            elif active is not None:
                for number, answer in re.findall(r"(?:^|\t)(\d{1,3})[.．]\s*([A-D])(?=\s|$)", text):
                    active[int(number)] = answer
    return groups


SCALE = 1.9


@lru_cache(maxsize=12)
def render_page(doc, index):
    pix = doc[index].get_pixmap(matrix=pymupdf.Matrix(SCALE, SCALE), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def question_boundary(doc, index, top, y):
    """Separate adjacent exercises in a blank strip, above tall equation objects when possible."""
    target = max(top, y - 5)
    image = render_page(doc, index)
    left, right = round(49 * SCALE), image.width - round(39 * SCALE)
    first, last = round(max(top, y - 19) * SCALE), round(target * SCALE)
    for line in range(last, first + 1, -1):
        low, _ = image.crop((left, line - 3, right, line + 1)).convert("L").getextrema()
        if low >= 225:
            return (line - 1) / SCALE
    return target


def render_clips(doc, clips, *, mask=None):
    """Render first, then remove white padding without moving or rewriting the source content."""
    images = []
    for index, box in clips:
        source = render_page(doc, index)
        left, top = max(0, floor(box.x0 * SCALE)), max(0, floor(box.y0 * SCALE))
        image = source.crop((left, top, min(source.width, ceil(box.x1 * SCALE)),
                             min(source.height, ceil(box.y1 * SCALE))))
        if image.width <= 1 or image.height <= 1:
            continue
        # mask: one (page, rect) to blank out, or a list of them.
        for page_index, area in (mask if isinstance(mask, list) else [mask] if mask else []):
            if page_index != index:
                continue
            blank = box & area
            if not blank.is_empty:
                image.paste("white", (floor(blank.x0 * SCALE) - left, floor(blank.y0 * SCALE) - top,
                                      ceil(blank.x1 * SCALE) - left, ceil(blank.y1 * SCALE) - top))
        diff = ImageChops.difference(image, Image.new("RGB", image.size, "white")).convert("L")
        bounds = diff.point(lambda pixel: 255 if pixel > 25 else 0).getbbox()
        if bounds:
            # Retain the left alignment of the original block, even across page breaks.
            # Clamp: PIL fills a crop outside the image with black.
            images.append(image.crop((0, max(0, bounds[1] - 3), min(image.width, bounds[2] + 4),
                                      min(image.height, bounds[3] + 3))))
    if not images:
        return None
    result = Image.new("RGB", (max(image.width for image in images) + 8,
                               sum(image.height + 7 for image in images) + 5), "white")
    y = 5
    for image in images:
        result.paste(image, (4, y))
        y += image.height + 7
    out = BytesIO()
    result.save(out, "WEBP", lossless=True, method=2)
    return out.getvalue(), result.width
