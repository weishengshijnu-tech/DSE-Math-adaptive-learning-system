"""Read the editable text, formulas, and exercise numbers in Math Smart Word sources."""

from dataclasses import dataclass, field
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .consolidation_extract import ANSWERS, CHOICE, RANGE
from .mtef_to_latex import _SYMBOL_FONT, _UNICODE_TO_LATEX, ole_to_latex

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
OLE = '{urn:schemas-microsoft-com:office:office}OLEObject'
MC = '{http://schemas.openxmlformats.org/markup-compatibility/2006}'
ASSET = '\uFFF0'
FORMULA_ERROR = '\uFFF1'
EMPTY_MTEF_ARRAY = re.compile(r'\\begin\{array\}\{[^{}]*\}\s*\\end\{array\}')
SECTION = re.compile(r'^(?:Section\s*|第\s*)?(\d+)\.(\d+)(?!\d)', re.I)
QUESTION_SECTION = re.compile(r'^(\d+)\.(\d+)(?:[ \t\u00a0]{2,}\S|[ \t\u00a0]*(?:[A-Z][a-z]{2}|[\u3400-\u9fff]))')
QUESTION_NUMBER = re.compile(r'(?:^|(?<=[\t\n]))[ \u00a0\uFFF0]*(\d{1,3})[.．](?!\d)[ \t\u00a0]*')
CHOICE_LABEL = re.compile(r'(?:^|(?<=\t))[ \u00a0]*([A-D])[.．](?![A-Za-z])[ \t\u00a0]*', re.M)
DECORATION = re.compile(r'^(?:Textbook Example Videos|[課课]本例題影片|(?:Example|例)\s*\d+\.\d+)', re.I)
LEVEL = re.compile(r'^(?:Level|程度)\s*[123]?$', re.I)
SYMBOLS = {'Wingdings 3': {0x72: '△', 0x81: '△'}, 'Wingdings': {0x6C: '●', 0x6E: '■', 0x75: '◆', 0xAB: '☆'}}
# Escapes outside math must also render as ordinary text in the question bank's LaTeX preview.
TEXT_ESCAPES = str.maketrans({'\\': r'\textbackslash{}', '%': r'\%', '$': r'\$', '&': r'\&',
                              '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}'})


@dataclass
class Block:
    lines: list[str] = field(default_factory=list)
    directions: list[str] = field(default_factory=list)
    shared_figure: bool = False

    @property
    def body(self):
        return '\n'.join(self.lines)

    @property
    def text(self):
        return '\n'.join(self.directions + self.lines).strip()


@dataclass(frozen=True)
class Paragraph:
    text: str
    boxes: tuple[str, ...] = ()


def symbol_text(text):
    def symbol(match):
        code = ord(match[0]) - 0xF000
        return _SYMBOL_FONT.get(code, chr(code) if 0x20 <= code <= 0x7E else FORMULA_ERROR)

    return re.sub(r'[\uf020-\uf0ff]', symbol, text)


def omml_latex(element):
    """Read structured Office math, rejecting unimplemented constructs instead of flattening them."""
    kind = element.tag.removeprefix(M)
    if kind == 'r':
        source = symbol_text(''.join(node.text or '' for node in element.findall(M + 't')))
        if FORMULA_ERROR in source:
            raise ValueError('unknown math symbol')
        return ''.join(_UNICODE_TO_LATEX.get(c, c) for c in source)
    if kind in {'oMath', 'oMathPara', 'num', 'den', 'e', 'sub', 'sup', 'deg', 'lim'}:
        return ''.join(omml_latex(node) for node in element if not node.tag.endswith('Pr'))

    def child(name):
        node = element.find(M + name)
        return omml_latex(node) if node is not None else ''

    if kind == 'f':
        return r'\frac{%s}{%s}' % (child('num'), child('den'))
    if kind in {'sSup', 'sSub', 'sSubSup'}:
        return '{' + child('e') + '}' + (('_{' + child('sub') + '}') if kind != 'sSup' else '') + (('^{' + child('sup') + '}') if kind != 'sSub' else '')
    if kind == 'rad':
        degree = child('deg')
        return r'\sqrt' + (f'[{degree}]' if degree else '') + '{' + child('e') + '}'
    if kind == 'func':
        return child('fName') + r'\,' + child('e')
    if kind == 'fName':
        name = ''.join(omml_latex(node) for node in element if not node.tag.endswith('Pr'))
        return r'\operatorname{%s}' % name
    raise ValueError(f'unsupported Office math element {kind}')


class WordSource:
    def __init__(self, path):
        self.archive = ZipFile(path)
        self.rels = {item.get('Id'): item.get('Target') for item in ET.fromstring(
            self.archive.read('word/_rels/document.xml.rels'))}
        self.formula_cache = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.archive.close()

    def formula(self, element):
        ole = element.find('.//' + OLE)
        target = self.rels.get(ole.get(R + 'id')) if ole is not None else None
        if not target:
            return FORMULA_ERROR
        if target not in self.formula_cache:
            path = (PurePosixPath('word') / target).as_posix() if not target.startswith('/') else target[1:]
            try:
                result = ole_to_latex(self.archive.read(path))
                # A warning can indicate a missing term, not just formatting.
                latex = result.latex.strip()
                value = r'\(' + latex + r'\)' if latex and not result.warnings and not EMPTY_MTEF_ARRAY.search(latex) else FORMULA_ERROR
            except (KeyError, ValueError, OSError):
                value = FORMULA_ERROR
            self.formula_cache[target] = value
        return self.formula_cache[target]

    def run(self, node):
        parts = []
        for el in node:
            if el.tag == W + 't':
                parts.append(symbol_text(el.text or '').translate(TEXT_ESCAPES))
            elif el.tag == W + 'tab':
                parts.append('\t')
            elif el.tag == W + 'br' or el.tag == W + 'cr':
                if el.get(W + 'type') not in {'page', 'column'}:
                    parts.append('\n')
            elif el.tag == W + 'sym':
                code = int(el.get(W + 'char'), 16) & 0xFF
                font = el.get(W + 'font')
                symbols = _SYMBOL_FONT if font == 'Symbol' else SYMBOLS.get(font, {})
                parts.append(symbols.get(code, chr(code) if font == 'Symbol' and 0x20 <= code <= 0x7E else FORMULA_ERROR))
            elif el.tag == W + 'object':
                parts.append(self.formula(el))
            elif el.tag in {W + 'drawing', W + 'pict', MC + 'AlternateContent'}:
                parts.append(ASSET)
            elif el.tag == W + 'noBreakHyphen':
                parts.append('-')
        text = ''.join(parts)
        props = node.find(W + 'rPr/' + W + 'vertAlign')
        vertical = props.get(W + 'val') if props is not None else None
        if vertical in {'superscript', 'subscript'} and text.strip():
            # Word sometimes gives the tab preceding the next numbered answer the
            # same vertical alignment as the previous exponent.
            return re.sub(r'[^\t\n]+', lambda m: '\\text' + vertical + '{' + m[0] + '}'
                          if m[0].strip() else m[0], text)
        return text

    def paragraph(self, node):
        parts, boxes = [], []

        def visit(parent):
            for el in parent:
                if el.tag == W + 'r':
                    parts.append(self.run(el))
                elif el.tag == W + 'hyperlink' or el.tag == W + 'sdtContent':
                    visit(el)
                elif el.tag in {M + 'oMath', M + 'oMathPara'}:
                    try:
                        parts.append(r'\(' + omml_latex(el) + r'\)')
                    except ValueError:
                        parts.append(FORMULA_ERROR)
                elif el.tag in {MC + 'AlternateContent', W + 'drawing', W + 'pict'}:
                    parts.append(ASSET)

        visit(node)
        for box in node.iter(W + 'txbxContent'):
            text = ''.join(item.text or '' for item in box.iter(W + 't')).strip()
            if text and text not in boxes:
                boxes.append(text)
        text = ''.join(parts).strip(' \r\n')
        # A change of font can split one superscript across Word runs.
        # A nested equation exponent is decoded separately inside math mode.
        text = re.sub(r'\\textsuperscript\{[^{}]*\}(?:[ \u00a0]*\\textsuperscript\{[^{}]*\})+',
                      lambda m: r'\textsuperscript{' + ''.join(re.findall(r'\{([^{}]*)\}', m[0])) + '}', text)
        return Paragraph(text, tuple(boxes))

    def paragraphs(self):
        root = ET.fromstring(self.archive.read('word/document.xml'))
        for el in root.find(W + 'body'):
            if el.tag == W + 'p':
                yield self.paragraph(el)
            elif el.tag == W + 'tbl':
                rows = []
                for row in el.findall(W + 'tr'):
                    cells = []
                    for cell in row.findall(W + 'tc'):
                        text = ' '.join(self.paragraph(node).text.strip() for node in cell.findall(W + 'p'))
                        cells.append(text)
                    if cells:
                        rows.append(cells)
                if rows:
                    columns = 'c' * max(map(len, rows))
                    content = ' \\\\\n'.join(' & '.join(row) for row in rows)
                    yield Paragraph(r'\begin{tabular}{' + columns + '}\n' + content + '\n' + r'\end{tabular}')


def clean_line(text):
    chunks = re.split(r'\t+', text.strip())
    return ' '.join(filter(None, (chunk.strip() for chunk in chunks)))


def split_source(paragraphs, section_labels, available, *, kind):
    """Map source blocks by the printed section and question numbers, including repeated subsection labels."""
    blocks, unexpected = {}, []
    section = 0
    current = None
    expected = 1
    pending = None
    directives = []
    is_summary = False
    for paragraph in paragraphs:
        plain = paragraph.text.replace(ASSET, '').strip()
        if ANSWERS.fullmatch(plain):
            if kind == 'question':
                break
            if kind == 'summary':
                is_summary, section, current = True, 0, None
                continue
        if kind == 'summary' and not is_summary:
            continue
        titles = paragraph.boxes if kind == 'question' and not plain else ((plain,) if kind != 'question' else ())
        heading_pattern = QUESTION_SECTION if kind == 'question' else SECTION
        # A diagram label such as "11.3 cm" is also a text box, but has no section title.
        match = next((match for title in titles if (match := heading_pattern.match(title))), None)
        if match and section < len(section_labels) and f'{match[1]}.{match[2]}' == section_labels[section]:
            section += 1
            current, expected, pending, directives = None, 1, None, []
            continue
        if not section:
            continue
        if CHOICE.fullmatch(plain) or (kind != 'question' and CHOICE.match(plain)):
            current = None
            continue
        if not plain and any(LEVEL.fullmatch(box) for box in paragraph.boxes):
            current, pending = None, None
            continue
        if DECORATION.match(plain):
            continue
        if kind == 'question':
            match = RANGE.search(plain)
            if match and not QUESTION_NUMBER.match(plain):
                start, end = map(int, match.groups())
                if start == expected and end >= start:
                    pending = (start, end, [clean_line(paragraph.text)])
                    current = None
                    directives.append(pending)
                    continue
        numbers = []
        for number in QUESTION_NUMBER.finditer(paragraph.text):
            n = int(number[1])
            if (section, n) in available and n >= expected and (
                n == expected or not numbers and not paragraph.text[:number.start()].strip()
            ):
                if n != expected and kind != 'summary':
                    unexpected.append((section, expected, n))
                numbers.append(number)
                expected = n + 1
        if numbers:
            prefix = paragraph.text[:numbers[0].start()].strip()
            if prefix and current and prefix != ASSET:
                current.lines.append(prefix)
            for i, number in enumerate(numbers):
                n = int(number[1])
                direction_lines = [line for lo, hi, lines in directives if lo <= n <= hi for line in lines]
                current = Block(directions=direction_lines.copy())
                blocks[section, n] = current
                end = numbers[i + 1].start() if i + 1 < len(numbers) else len(paragraph.text)
                value = (ASSET if ASSET in number[0] else '') + paragraph.text[number.end():end].strip()
                if value:
                    current.lines.append(value)
                if ASSET in paragraph.text and len(numbers) > 1:
                    current.shared_figure = True
            pending = None
        elif paragraph.text.strip():
            if kind == 'question' and pending:
                pending[2].append(clean_line(paragraph.text))
            elif current:
                current.lines.append(paragraph.text.strip())
    return blocks, unexpected


def split_choices(block):
    matches = list(CHOICE_LABEL.finditer(block.body))
    if [m[1] for m in matches] != list('ABCD'):
        return None, None
    stem = '\n'.join(block.directions + [block.body[:matches[0].start()].strip()]).strip()
    options = {m[1]: block.body[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(block.body)].strip()
               for i, m in enumerate(matches)}
    return stem, options
