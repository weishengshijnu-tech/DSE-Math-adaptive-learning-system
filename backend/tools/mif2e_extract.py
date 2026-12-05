"""Split MIF2e (中學數學新思維 第二版) 360° Consolidation Exercise Word files into exercises.

Each source file covers one textbook section (e.g. MIF2e_360_2B09_01c.doc = 2B ch. 9, section 9.1).
Only the graded exercise blocks are kept (階段一 / 階段二 / 延伸應用 題目, and their English
counterparts); the worked examples (示範 / 試做 / 準備好了) are teaching material, not exercises.
Text comes from the Word XML via consolidation_latex.WordSource, which also turns MathType
objects into LaTeX; the PDF export is used only to crop figures.
"""

from dataclasses import dataclass, field
import re

from xml.etree import ElementTree

from .consolidation_latex import ASSET, FORMULA_ERROR, RANGE, W, WordSource

# Exercise block headings → difficulty. The workbook grades blocks, not individual questions.
STAGES = [
    (re.compile(r"^階段\s*一\s*題目"), "easy"),
    (re.compile(r"^階段\s*二\s*題目"), "moderate"),
    (re.compile(r"^延伸應用\s*題目"), "demanding"),
    (re.compile(r"^Level\s*1\s*Questions?", re.I), "easy"),
    (re.compile(r"^Level\s*2\s*Questions?", re.I), "moderate"),
    (re.compile(r"^Stage\s*1\s*Questions?", re.I), "easy"),
    (re.compile(r"^Stage\s*2\s*Questions?", re.I), "moderate"),
    (re.compile(r"^Try\s*More\s*Questions?", re.I), "demanding"),
    (re.compile(r"^多項選擇題"), "mcq"),
    (re.compile(r"^Multiple\s+Choice\s+Questions?", re.I), "mcq"),
]
CHOICE_LABEL = re.compile(r"(?:^|(?<=[\t\n ]))[ \u00a0]*([A-D])[.．](?![A-Za-z])[ \t\u00a0]*")
MCQ_ANSWER = re.compile(r"答案是\s*([A-D])|answer is\s*([A-D])", re.I)
# Anything that ends the exercises of a file (answer keys, next worked section, etc.).
STOP = re.compile(r"^(?:答案|Answers?\s*$|第\s*\d+\.\d+\s*節|Section\s+\d+\.\d+|準備好了|Ready\?|試做|Try\b|"
                  r"技巧檢測站|Skills?\s*Check)", re.I)
NUMBER = re.compile(r"^[\s ￰]*(\d{1,2})[.．](?!\d)[ \t ]*")


@dataclass
class Item:
    number: int
    stage: str
    difficulty: str
    lines: list = field(default_factory=list)
    directive: str = ""

    @property
    def text(self):
        return clean("\n".join(self.lines))

    @property
    def mcq(self):
        return self.difficulty == "mcq"

    def choices(self):
        """Split an MC stem from its options A-D, or (text, None) if they cannot be found."""
        body = "\n".join(self.lines)
        matches = list(CHOICE_LABEL.finditer(body))
        labels = [m[1] for m in matches]
        if labels[-4:] != list("ABCD"):
            return self.text, None
        matches = matches[-4:]
        stem = clean(body[:matches[0].start()])
        options = {m[1]: clean(body[m.end():matches[i + 1].start() if i + 1 < 4 else len(body)])
                   for i, m in enumerate(matches)}
        return stem, options

    def answer_letter(self):
        found = MCQ_ANSWER.findall("\n".join(self.lines))
        letters = {a or b for a, b in found}
        return letters.pop() if len(letters) == 1 else None

    @property
    def has_figure(self):
        return ASSET in "\n".join(self.lines)

    @property
    def has_formula_error(self):
        return FORMULA_ERROR in "\n".join(self.lines)


def clean(text):
    text = text.replace("–", "-").replace("−", "-")
    lines = []
    for line in text.split("\n"):
        line = line.replace(ASSET, "").replace("\t", " ")
        line = re.sub(r"[  ]{2,}", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def stage_of(text):
    head = text.replace(ASSET, "").strip()
    for pattern, level in STAGES:
        if pattern.match(head):
            return head.split("\t")[0].strip(), level
    return None


def is_table(text):
    return text.lstrip().startswith("\\begin{tabular}")


class LayoutAwareSource(WordSource):
    """Layout tables put questions side by side (one per cell); read those cell by cell.

    WordSource turns every table into a LaTeX tabular, which is right for data tables
    (x/y value tables) but hides question numbers placed in a layout grid.
    """

    def _cell_paragraphs(self, cell):
        for node in cell:
            if node.tag == W + "p":
                yield self.paragraph(node).text
            elif node.tag == W + "tbl":
                yield from self._table(node)

    def _table(self, table):
        cells = [cell for row in table.findall(W + "tr") for cell in row.findall(W + "tc")]
        texts = [list(self._cell_paragraphs(cell)) for cell in cells]
        if any(NUMBER.match(next((t for t in cell if t.strip()), "")) for cell in texts):
            for cell in texts:
                yield from cell
        else:
            yield self._as_tabular(table)

    def _as_tabular(self, table):
        """Same rendering as WordSource.paragraphs() gives a data table."""
        rows = []
        for row in table.findall(W + "tr"):
            cells = [" ".join(self.paragraph(n).text.strip() for n in c.findall(W + "p")) for c in row.findall(W + "tc")]
            if cells:
                rows.append(cells)
        if not rows:
            return ""
        columns = "c" * max(map(len, rows))
        return "\\begin{tabular}{" + columns + "}\n" + " \\\\\n".join(" & ".join(r) for r in rows) + "\n\\end{tabular}"

    def texts(self):
        root = ElementTree.fromstring(self.archive.read("word/document.xml"))
        for el in root.find(W + "body"):
            if el.tag == W + "p":
                yield self.paragraph(el).text
            elif el.tag == W + "tbl":
                yield from self._table(el)


INLINE_NUMBER = re.compile(r"\t+(?=[\ufff0\u00a0 ]*\d{1,2}[.．]\t)")


def expand_inline(text):
    """'2.\tA\t\t3.\tB' → ['2.\tA', '3.\tB'] when the inline numbers run on consecutively."""
    first = NUMBER.match(text)
    if not first:
        return [text]
    pieces = INLINE_NUMBER.split(text)
    numbers = [NUMBER.match(piece) for piece in pieces]
    if len(pieces) > 1 and all(numbers) and [int(m[1]) for m in numbers] == list(
            range(int(first[1]), int(first[1]) + len(pieces))):
        return pieces
    return [text]


def split(path, *, solution=False):
    """Return the exercises of one file in order: [Item]."""
    with LayoutAwareSource(path) as source:
        paragraphs = [piece for text in source.texts() for piece in expand_inline(text)]
    items, current, stage, level, expected = [], None, None, None, 1
    directive, collecting, carry, restart = None, False, [], False
    for text in paragraphs:
        found = stage_of(text)
        if found:
            stage, level = found
            current, carry, restart, collecting = None, [], True, False
            continue
        if stage is None:
            continue
        bare = text.replace(ASSET, "").strip()
        match = NUMBER.match(text)
        if not match and STOP.match(bare):
            stage, current, collecting = None, None, False
            continue
        if match and restart and int(match[1]) == 1 and expected != 1:
            expected = 1
        if match and int(match[1]) == expected:
            restart, collecting = False, False
            rest = text[match.end():]
            current = Item(expected, stage, level)
            # Solution tables float above their number: tables right before it are its own.
            if solution and carry:
                current.lines.extend(carry)
                if items:
                    del items[-1].lines[-len(carry):]
            if rest.strip():
                current.lines.append(rest)
            if directive and directive[0] <= expected <= directive[1]:
                current.directive = clean("\n".join(directive[2]))
            items.append(current)
            expected += 1
            carry = []
            continue
        range_match = RANGE.search(bare) if not match else None
        if range_match and int(range_match[1]) == expected:
            directive = (int(range_match[1]), int(range_match[2]), [bare])
            current, carry, collecting = None, [], True
            continue
        if collecting:
            if bare:
                directive[2].append(text)
            continue
        if current is not None:
            current.lines.append(text)
            if is_table(text):
                carry.append(text)
            elif bare or ASSET in text:
                # A table followed by its own graph closes the solution it belongs to.
                carry = []
        elif is_table(text):
            carry.append(text)
    return items
