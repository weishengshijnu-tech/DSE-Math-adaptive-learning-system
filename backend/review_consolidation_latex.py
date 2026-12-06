"""Stage and apply verified editable replacements for existing Math Smart questions.

The local review requires Pillow, PyMuPDF, olefile and SymPy. Pass the cached original
Word/PDF directory from import_consolidation.py as --sources. No remote service is used.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

import pymupdf
from sympy import Poly, cancel, linsolve
from sympy.polys.polyerrors import PolynomialError

from consolidation_catalog import MODULE
from tools.consolidation_chart_review import chart_review
from tools.consolidation_coordinate_areas import (
    DECORATIONS as COORDINATE_AREA_DECORATIONS, coordinate_area_figures, coordinate_area_review, coordinate_area_source,
)
from tools.consolidation_coordinate_distances import (
    DECORATIONS as DISTANCE_DECORATIONS, coordinate_distance_figure, coordinate_distance_review, coordinate_distance_source,
)
from tools.consolidation_coordinate_points import (
    DECORATIONS as POINT_DECORATIONS, points_figures, points_review, points_source,
)
from tools.consolidation_directed_check import (
    directed_figures, directed_review, directed_source, needs_directed_review,
)
from tools.consolidation_extract import question_clips
from tools.consolidation_figures import (
    crop_contour_map, draw_foundation_figure, draw_inequality, draw_measurement_figure, draw_ratio_figure, redraw_simple_figure,
)
from tools.consolidation_latex import ASSET, FORMULA_ERROR, WordSource, clean_line, split_choices, split_source
from tools.consolidation_math_check import (algebraic_choice, answer_variants, assignments, check_divisibility, check_symbolic,
                                             check_triangle, contour_inclination, expression, identity_proof,
                                             linear_inequality, subparts)
from tools.consolidation_ratio_check import check_ratios
from tools.consolidation_percentage_cases import DECORATIONS, MODELS
from tools.consolidation_percentage_check import percentage_review
from tools.consolidation_measurement_check import DECORATIONS as MEASUREMENT_DECORATIONS, error_review, measurement_source
from tools.consolidation_numeracy_check import (
    needs_numeracy_review, numeracy_review, numeracy_source,
)
from tools.consolidation_rounding_check import (
    DECORATIONS as ROUNDING_DECORATIONS, rounding_notes, rounding_review, rounding_source,
)
from tools.consolidation_foundation_check import (
    DECORATIONS as FOUNDATION_DECORATIONS, foundation_note, foundation_review, foundation_source,
)
from tools.consolidation_indices_review import (
    indices_review, indices_source, needs_indices_review,
)
from tools.consolidation_inequalities_chapter import (
    clean_options as clean_inequality_options,
    clean_text as clean_inequality_text,
    inequality_figures,
    inequality_review,
    inequality_source,
    is_inequality_chapter,
)
from tools.consolidation_formulae_chapter import (
    clean_options as clean_formula_options,
    clean_text as clean_formula_text,
    formula_source,
    formulae_review,
    needs_formulae_review,
)
from tools.consolidation_rates_check import DECORATIONS as RATES_DECORATIONS, rates_note, rates_review, rates_source
from tools.consolidation_transformations import (
    DECORATIONS as TRANSFORMATION_DECORATIONS, transformation_figures, transformations_review,
)
from tools.consolidation_solids_check import DECORATIONS as SOLID_DECORATIONS, solids_note, solids_review, solids_source
from tools.consolidation_probability_check import (
    insert_probability_figure, probability_figure, probability_review, probability_source,
)
from tools.consolidation_central_check import (
    central_figures, central_options, central_reference, central_review, central_source,
)
from tools.consolidation_polynomial_review import (
    factors_review, identities_review, is_polynomial_review, polynomial_reference, polynomial_source,
)
from tools.consolidation_polynomials_chapter import (
    needs_polynomial_workbook_review,
    polynomial_workbook_figures,
    polynomial_workbook_review,
    polynomial_workbook_source,
)
from tools.consolidation_shaded_areas import diagram_for_area, shaded_area_review, shaded_source
from tools.consolidation_solid_diagrams import (
    DRAWING_EXERCISES, draw_solid_diagram, has_solid_diagram, prism_drawing_answers, solid_diagram_review, solid_diagram_source,
)
from tools.consolidation_source_preservation import (
    SOURCE_METHOD,
    asset_names,
    clean_preserved_assets,
    needs_source_preservation,
    source_preservation_review,
)
from tools.consolidation_trig_check import check_trigonometry, trig_proof
from tools.consolidation_retypeset import METHOD as RETYPESET_METHOD
from tools.mtef_to_latex import _UNICODE_TO_LATEX

KEY = re.compile(r'-S(\d+)-Q(\d+)$')
SAFE_SOURCE = re.compile(r'MS[1-3][AB]_conex\d{2}_[ce]\.doc$')
TRIANGLE_SET = 'MS1B_conex08'
CONTOUR_SET = 'MS3B_conex08'
TRIANGLE_RIGHT_ANGLES = {3, 4, 10}
# Angle arcs and side extensions checked against the original diagrams for 8.1.
# The final two values encode the left and right sides of the angle relation.
EXTERIOR_RULES = {
    11: (('40', 'm', '60'), 'm', '40+60'),
    12: (('36', 'n', '72'), 'n', '36+72'),
    13: (('65', 'x', '105'), '105', '65+x'),
    14: (('45', 'y'), '180', '45+90+y'),
    15: (('4a', '84', '3a'), '84', '4a+3a'),
    16: (('2b', '7b'), '7b', '2b+90'),
    17: (('m+50', 'm+18', 'm-33'), 'm+50', '(m+18)+(m-33)'),
    18: (('n+5', '2n-8', '4n-26'), '4n-26', '(n+5)+(2n-8)'),
    19: (('a+21', '3a-9', '5a-13'), '5a-13', '(a+21)+(3a-9)'),
    20: (('63-b', '5b-17', '4b-24'), '5b-17', '(63-b)+(4b-24)'),
}
COMPOUND_ANGLE_RULES = {
    27: (('72', '34', '38', 'x'), ('72+34+38+x=180',)),
    28: (('25', '57', '63', 'y'), ('25+63+57+y=180',)),
    29: (('32', '38', '50', 'a'), ('a=32+38+50',)),
    30: (('30', '42', '146', 'b'), ('42+30+b=146',)),
    31: (('m', 'm+10', '20', '3m+20'), ('m+(m+10)+20+(3m+20)=180',)),
    32: (('3n-18', 'n+12', '5n+20', '2n+2'), ('5n+20=(3n-18)+(n+12)+(2n+2)',)),
    33: (('y', '26', '2x', 'x-13', '17'), ('2x+(x-13)+17+26=180', 'y+17+26=180')),
    34: (('3m', 'm+10', 'm+20', '3n-15', '2n+5'), ('3m=(m+10)+(m+20)', '3m+(3n-15)+(2n+5)=180')),
    35: (('2b', '3a-2', '108', '3a+6', '2a+2'),
         ('(180-108)+(3a+6)+(2a+2)=180', '(180-108)+(3a-2)+2b=180')),
    36: (('2p', '3r-8', '94', 'p+22', '2r-6', '3q+2', '2q+2'),
         ('2p+(p+22)+(180-94)=180', '(3q+2)+(2q+2)+(180-94)=180', '(3r-8)+(2r-6)+94=180')),
}
ANGLE_CAPTIONS = {
    33: ('CBA and EDA are straight lines.', 'CBA 和 EDA 都是直線。'),
    34: ('ADC is a straight line.', 'ADC 是一條直線。'),
    35: ('ACE and BCD are straight lines.', 'ACE 和 BCD 都是直線。'),
    36: ('ACD and BCE are straight lines.', 'ACD 和 BCE 都是直線。'),
}
POINT_ANGLE_RULES = {
    1: (('75', 'x', '63'), ('75+x+63=180',)),
    2: (('126', 'y', '28'), ('126+28+y=180',)),
    3: (('m', 'm', '34'), ('m+90+m+34=180',)),
    4: (('n', '2n', '3n', '3n'), ('3n+3n+n+2n=180',)),
    5: (('110', 'a', '128'), ('110+a+128=360',)),
    6: (('b', '105', '112'), ('90+b+105+112=360',)),
    8: (('y', '4y', '2y', '2y'), ('90+y+4y+2y+2y=360',)),
    9: (('27', 'm', '41'), ('m=27+41',)),
    10: (('18', 'n', '2n', '34'), ('2n+18=34+n',)),
    11: (('2a', '26', '34'), ('2a+26+(90-34)=180',)),
    12: (('2b', '96', '48', 'b', '36'), ('b+2b+36=96+48',)),
}
# Compared with the original printed question in both editions. Q18 misplaced
# a superscript during formula decoding. The printed answers to Q47 and Q59
# are algebraically different from the printed questions.
CONFIRMED_FORMULAS = {(2, 18): r'\(\frac{a+4}{2(a+1)}\div \frac{3(a+4)^2}{a+1}\)'}
CONFIRMED_ANSWERS = {
    (2, 47): r'\(\frac{20k(h^2+6k)}{h+6k}\)',
    (2, 59): r'\(-\frac{m+6n}{2m(m-2n)}\)',
}


def normalise(text):
    return '\n'.join(clean_line(line) for line in text.split('\n') if line.strip()).strip()


def content_digest(data):
    editable = {key: data.get(key) for key in ('question', 'options', 'correct_answer', 'solution')}
    return sha256(json.dumps(editable, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def display_expression(value):
    """Keep the original arithmetic structure, including factored and uncancelled forms."""
    source = value.strip().replace(r'\(', '').replace(r'\)', '')
    source = re.sub(r'\\textsuperscript\{([+−–-])\}\\textsuperscript\{(\d+)\}',
                    r'\\textsuperscript{\1\2}', source)
    source = re.sub(r'\\textsuperscript\{([^{}]+)\}', r'^{\1}', source)
    source = re.sub(r'\\textsubscript\{([^{}]+)\}', r'_{\1}', source)
    source = ''.join(_UNICODE_TO_LATEX.get(c, c) if ord(c) > 127 else c for c in source)
    return r'\(' + source + r'\)'


def display_trig_expression(value):
    value = value.strip()
    body = value.rstrip('。.').strip()
    formula = re.sub(r'(?<![A-Za-z\\])(sin|cos|tan)(?![A-Za-z])', r'\\\1 ', body)
    return display_expression(formula) + value[len(value.rstrip('。.')):]


def display_math_parts(text, language, render=display_expression):
    separator = ' 或 ' if language == 'zh-HK' else ' or '
    output = []
    for part, value in subparts(text).items():
        values = separator.join(map(render, answer_variants(value)))
        output.append(f'({part}) {values}' if part else values)
    return '\n'.join(output)


def matching_working_tail(working, answer):
    if not working or any(marker in working for marker in (ASSET, FORMULA_ERROR)):
        return None
    tail = working.strip().split('\n')[-1].replace(r'\(', '').replace(r'\)', '')
    try:
        if '=' not in tail:
            return None
        if '=' in answer:
            first, last = tail.rsplit('=', 1)
            expected_left, expected_right = answer.split('=', 1)
            if expression(first) != expression(expected_left):
                return None
        else:
            last, expected_right = tail.rsplit('=', 1)[1], answer
        if cancel(expression(last) - expression(expected_right)) == 0:
            return normalise(working)
    except (ValueError, TypeError, SyntaxError, PolynomialError):
        pass
    return None


def load_word(path, labels, expected, kind):
    if not path.is_file():
        return {}
    with WordSource(path) as source:
        paragraphs = source.paragraphs()
        if kind == 'question' and path.name == 'MS2A_conex03_c.docx':
            # The PDF prints Q1, but the Word export omits the first number on this row.
            first_row = '(x + 9)(x – 9)\t2.\t(7 + x)(7 – x)'
            paragraphs = (replace(row, text='1.\t' + row.text) if row.text == first_row else row
                          for row in paragraphs)
        return split_source(paragraphs, labels, expected, kind=kind)[0]


def figure_for(chapter_pdf, exercise, number):
    if not exercise or not exercise.clips:
        return None
    index, clip = exercise.clips[-1]
    if number in {9, 10}:
        # In the source's bottom row, the next illustration and footer cross the
        # exercise's PDF clipping boundary. These two triangles end 83 pt below it.
        clip = pymupdf.Rect(clip.x0, clip.y0, clip.x1, min(clip.y1, clip.y0 + (74 if number == 10 else 83)))
    if number in {19, 20} and clip.height > 195:
        clip = pymupdf.Rect(clip.x0, clip.y0, clip.x1, clip.y1 - 5)
    if number in ANGLE_CAPTIONS:
        # These four redraws use the Chinese page. Keep the captions in editable text.
        bottom = {33: 191, 34: 195, 35: 346, 36: 347}[number]
        clip = pymupdf.Rect(clip.x0, clip.y0, clip.x1, bottom)
    return redraw_simple_figure(chapter_pdf[index], clip, number)


def workbook_pdf(stack, sources, stem, chapter):
    path = sources / 'localpdf' / (stem + '.pdf')
    if not path.is_file():
        return None, {}
    pdf = stack.enter_context(pymupdf.open(path))
    return pdf, {q.key: q for q in question_clips(pdf, chapter)[0]}


def point_angle_figure(pdf, exercise, number, captioned):
    if not exercise or not exercise.clips:
        return None
    page_number, clip = exercise.clips[-1]
    page = pdf[page_number]
    if captioned:
        # Keep the separate straight-line caption as editable text.
        captions = [line['bbox'][1] for block in page.get_text('dict', clip=clip)['blocks']
                    for line in block.get('lines', [])
                    if ''.join(span['text'] for span in line['spans']).startswith('AOB')]
        if not captions:
            return None
        clip = pymupdf.Rect(clip.x0, clip.y0, clip.x1, min(captions) - 1)
    return redraw_simple_figure(page, clip, number)


def angle_labels(labels):
    angles = []
    for label in labels:
        if re.fullmatch(r'[A-EO]', label):
            continue
        label = re.sub(r'[\s°]', '', label).replace('−', '-').replace('–', '-')
        if angles and angles[-1].endswith(('-', '+')):
            angles[-1] += label
        else:
            angles.append(label)
    return Counter(angles)


def check_exterior_angles(number, labels, reference):
    expected, lhs, rhs = EXTERIOR_RULES[number]
    if angle_labels(labels) != Counter(expected):
        return None
    relation = expression(lhs) - expression(rhs)
    if len(relation.free_symbols) != 1:
        return None
    variable, = relation.free_symbols
    a, b = Poly(relation, variable).all_coeffs()
    value = -b / a
    return 'triangle exterior or right angle', f'{variable} = {value}°', expression(reference) == value


def check_compound_angles(rule, labels, reference):
    expected, equations = rule
    if angle_labels(labels) != Counter(expected):
        return None
    sides = [tuple(map(expression, equation.split('='))) for equation in equations]
    relations = [left - right for left, right in sides]
    variables = sorted(set().union(*(relation.free_symbols for relation in relations)), key=str)
    solutions = list(linsolve(relations, variables))
    if len(solutions) != 1 or not all(value.is_number and 0 < value < 180 for value in solutions[0]):
        return None
    result, = solutions
    calculated = dict(zip(variables, result))
    if len(variables) == 1:
        consistent = expression(reference) == result[0]
    else:
        consistent = assignments(reference) == calculated
    summary = ', '.join(f'{name} = {value}°' for name, value in calculated.items())
    working = [display_expression(equation) for equation in equations] + [display_expression(summary)]
    return ('sum, exterior and vertically opposite angles', summary, consistent), working


def save_figure(assets, record_key, data):
    content, width, _ = data
    digest = sha256(record_key.encode() + content).hexdigest()[:24]
    extension = '.png' if content.startswith(b'\x89PNG\r\n\x1a\n') else '.svg'
    filename = 'ms-editable-' + digest + extension
    (assets / filename).write_bytes(content)
    return filename, r'\includegraphics[width=' + f'{width}px' + ']{' + filename + '}'


def review_source(job):
    stem, records, sources, assets = job
    labels_by_section, expected = {}, {}
    for row in records:
        loc = tuple(map(int, KEY.search(row['pair_key']).groups()))
        expected[loc] = row
        labels_by_section[loc[0]] = row['question_number'].split()[0]
    labels = [labels_by_section[i] for i in sorted(labels_by_section)]
    question_path = sources / 'docx' / (stem + '.docx')
    questions = load_word(question_path, labels, expected, 'question')
    answer_key = load_word(question_path, labels, expected, 'summary')
    details = load_word(sources / 'docx' / (stem + '_sol.docx'), labels, expected, 'solution')
    is_triangle_source = stem.startswith(TRIANGLE_SET + '_')
    is_contour_source = stem.startswith(CONTOUR_SET + '_')
    is_trig_source = stem.startswith('MS2B_conex11_')
    chapter = stem.rsplit('_', 1)[0]
    percentage_sections = MODELS.get(chapter)
    is_measurement_source = chapter == 'MS2A_conex06'
    is_rounding_source = chapter == 'MS1A_conex05'
    is_foundation_source = stem == 'MS1A_conex03_e'
    is_rates_source = chapter == 'MS2A_conex01'
    is_solid_source = chapter == 'MS1B_conex09'
    is_probability_source = chapter == 'MS3B_conex11'
    is_central_source = chapter == 'MS3B_conex10'
    is_inequality_source = is_inequality_chapter(chapter)
    results = []
    with ExitStack() as stack:
        pdf, pdf_items = workbook_pdf(stack, sources, stem, 8) if is_triangle_source or is_contour_source else (None, {})
        solids_pdf, solids_items = workbook_pdf(stack, sources, 'MS1B_conex09_e', 9) if is_solid_source else (None, {})
        solutions_path = sources / 'localpdf' / 'MS1B_conex09_e_sol.pdf'
        solids_solutions = stack.enter_context(pymupdf.open(solutions_path)) if is_solid_source and solutions_path.is_file() else None
        clean_pdf, clean_items = None, {}
        if stem == TRIANGLE_SET + '_e':
            # The English Q11–12 drawings straddle the printable footer and the
            # directions. Both originals have the same geometry and angle labels.
            clean_pdf, clean_items = workbook_pdf(stack, sources, TRIANGLE_SET + '_c', 8)
        elif stem == TRIANGLE_SET + '_c':
            clean_pdf, clean_items = workbook_pdf(stack, sources, TRIANGLE_SET + '_e', 8)
        for key, row in expected.items():
            review_polynomial = is_polynomial_review(chapter, key, row['language'])
            review_polynomial_workbook = needs_polynomial_workbook_review(stem, key)
            review_indices = needs_indices_review(stem, key)
            review_numeracy = needs_numeracy_review(stem, key)
            review_directed = needs_directed_review(stem, key)
            review_formulae = needs_formulae_review(stem, key)
            is_prism_diagram = is_solid_source and has_solid_diagram(key)
            is_prism_drawing = is_prism_diagram and key[0] == 3 and key[1] in DRAWING_EXERCISES
            is_solid_word_problem = is_solid_source and key[0] in (3, 4) and key != (4, 53) and not is_prism_diagram
            is_solid_diagram = is_solid_source and not is_solid_word_problem
            is_coordinate_distance = chapter == 'MS1B_conex10' and key[0] == 2 and key[1] not in {7, 8, 9}
            is_coordinate_point = chapter == 'MS1B_conex10' and key[0] == 1
            is_coordinate_area = chapter == 'MS1B_conex10' and key[0] == 3
            is_transformation = chapter == 'MS1B_conex10' and key[0] == 4
            wb, official = questions.get(key), answer_key.get(key)
            old = json.loads(row['raw_ai_json'])
            item = {'id': row['id'], 'pair_key': row['pair_key'], 'language': row['language'],
                    'source': stem, 'section': labels_by_section[key[0]], 'number': key[1]}
            results.append(item)
            previous_review = old.get('consolidation_review')
            if previous_review and content_digest(old) != previous_review['fields_sha256']:
                item['status'] = 'teacher_edit_pending'
                continue
            if previous_review and (
                (needs_source_preservation(stem, old) and previous_review.get('method') != SOURCE_METHOD)
                # Questions retypeset from their source render (tools/consolidation_retypeset.py).
                or previous_review.get('method') == RETYPESET_METHOD
            ):
                preserved_files = list(dict.fromkeys(
                    asset_names(old.get('question', ''))
                    + asset_names(old.get('solution', ''))
                ))
                item.update(
                    status='verified',
                    method=previous_review.get('method'),
                    calculated='previously verified editable rendering',
                    has_figure=bool(preserved_files),
                    additional_source_working=False,
                    old_sha256=sha256(row['raw_ai_json'].encode()).hexdigest(),
                    data=old,
                    files=preserved_files,
                )
                continue
            if not wb:
                item['status'] = 'question_anchor_pending'
                continue
            if needs_source_preservation(stem, old):
                try:
                    preserved_audit, preserved_files = source_preservation_review(
                        stem,
                        row['pair_key'],
                        row['language'],
                        old,
                        wb,
                        official,
                        sources / 'media',
                    )
                except ValueError as error:
                    item.update(status='source_preservation_pending', error=str(error))
                    continue
                method, calculated, _ = preserved_audit
                question, solution, preserved_files, trimmed = clean_preserved_assets(
                    row['pair_key'],
                    row['language'],
                    old,
                    sources / 'media',
                    assets,
                )
                data = {
                    **old,
                    'format': 'latex',
                    'question': question,
                    'solution': solution,
                }
                data['consolidation_review'] = {
                    'fields_sha256': content_digest(data),
                    'method': method,
                }
                item.update(
                    status='verified',
                    method=method,
                    calculated=(
                        calculated + f'; removed {trimmed} trailing source fragment(s)'
                        if trimmed else calculated
                    ),
                    has_figure=True,
                    additional_source_working=False,
                    old_sha256=sha256(row['raw_ai_json'].encode()).hexdigest(),
                    data=data,
                    files=preserved_files,
                )
                continue
            percentage_model = percentage_sections[key[0] - 1].get(key[1]) if percentage_sections else None
            decoration = percentage_model is not None and key[1] in DECORATIONS[chapter][key[0] - 1]
            if is_measurement_source:
                decoration = key[1] in MEASUREMENT_DECORATIONS[key[0] - 1]
            elif is_rounding_source:
                decoration = key[1] in ROUNDING_DECORATIONS[key[0] - 1]
            elif is_foundation_source:
                decoration = key[1] in FOUNDATION_DECORATIONS[key[0] - 1]
            elif is_rates_source:
                decoration = key[1] in RATES_DECORATIONS[row['language']][key[0] - 1]
            elif is_coordinate_area:
                decoration = key[1] in COORDINATE_AREA_DECORATIONS
            elif is_coordinate_distance:
                decoration = key[1] in DISTANCE_DECORATIONS
            elif is_coordinate_point:
                decoration = key[1] in POINT_DECORATIONS
            elif is_solid_word_problem:
                decoration = key[1] in SOLID_DECORATIONS[key[0] - 1]
            elif is_transformation:
                decoration = key[1] in TRANSFORMATION_DECORATIONS
            elif (is_probability_source or is_central_source or review_polynomial
                  or review_polynomial_workbook or review_indices or review_numeracy or review_directed
                  or is_inequality_source or review_formulae):
                # Source badges are omitted, with tables, cards and diagrams reconstructed below.
                decoration = True
            if FORMULA_ERROR in wb.text and not (
                review_polynomial_workbook or is_inequality_source or review_formulae
            ):
                item['status'] = 'formula_pending'
                continue
            body = wb.body
            source_question = wb.text.replace(ASSET, '').strip()
            if is_trig_source and key in {(4, 53), (4, 58)}:
                # Both originals show a closing parenthesis followed by tan.
                body = body.replace(r'\mathrm{)tan}', r')\tan ')
                source_question = source_question.replace(r'\mathrm{)tan}', r')\tan ')
            answer = official.text.strip() if official else ''
            if decoration:
                answer = answer.replace(ASSET, '').strip()
            if review_polynomial:
                answer = polynomial_reference(chapter, key, answer, row['language'], item)
            if review_numeracy:
                source_question, answer = numeracy_source(key, source_question, answer, item)
            if review_directed:
                source_question, answer = directed_source(key, source_question, answer, item)
            if review_polynomial_workbook:
                source_question, answer = polynomial_workbook_source(
                    key, source_question, answer, row['language'], item,
                )
            if is_inequality_source:
                source_question, answer = inequality_source(
                    key, source_question, answer, row['language'], item,
                )
            if review_formulae:
                source_question, answer = formula_source(key, source_question, answer, item)
            if stem == 'MS1B_conex07_c' and key == (2, 36) and r'下降20\%' in body and '3 910 000' in answer:
                # The Chinese workbook gives a 20% fall, while its key uses the English 15%.
                item.update(original_answer=answer, corrected_source_answer=True)
                answer = answer.replace('3 910 000', '3 680 000')
                model = percentage_model
                percentage_model = (*model[:-1], '600000/(1-1/1.15)*.80')
            if stem == 'MS1B_conex07_c' and key == (3, 4) and r'\$54的成本' in body and r'\$78' in answer:
                # The Chinese question prints $54 but the key carries over the $120 calculation.
                item.update(original_answer=answer, corrected_source_answer=True)
                answer = r'(a) \$35.1 (b) \$89.1'
                percentage_model = ('54*.65', '54*1.65')
            proof = None
            proof_method = 'exact polynomial identity proof'
            if ASSET not in wb.text and old['question_kind'] == 'open':
                try:
                    if is_trig_source:
                        proof = trig_proof(source_question, body, row['language'])
                        proof_method = 'trigonometric identity proof'
                    else:
                        proof = identity_proof(source_question, body)
                except (ValueError, TypeError, PolynomialError):
                    pass
            if (not answer or FORMULA_ERROR in answer) and proof is None and not is_prism_drawing:
                item['status'] = 'official_answer_pending'
                continue
            if is_central_source:
                try:
                    answer = central_reference(key, answer, row['language'], item)
                except ValueError as error:
                    item.update(status='answer_discrepancy', original_answer=answer, calculated=str(error))
                    continue
            if stem.startswith('MS2A_conex05_'):
                body = CONFIRMED_FORMULAS.get(key, body)
                if key in CONFIRMED_ANSWERS:
                    item['original_answer'] = answer
                    answer = CONFIRMED_ANSWERS[key]
                    item['corrected_source_answer'] = True
            if stem == 'MS2B_conex09_e' and key == (1, 5) and answer == '11':
                # The original exercise shows sqrt(169), and the worked booklet gives 13.
                item.update(original_answer=answer, corrected_source_answer=True)
                answer = '13'
            if stem.startswith('MS2A_conex03_') and key == (2, 31) and '\n22.' in answer:
                # An out-of-order question number was concatenated in the extracted key.
                # The first line is independently confirmed in the worked booklet.
                answer = answer.split('\n22.', 1)[0]
            if stem.startswith('MS2A_conex03_') and key == (2, 59) and answer == 'D':
                # The printed worked solution and difference of squares both give B.
                item.update(original_answer=answer, corrected_source_answer=True)
                answer = 'B'
            if stem == 'MS2A_conex01_c' and key == (2, 15) and '4x + 5，求x : y' in body:
                # The English edition and original Chinese working both include the y.
                item.update(original_question=source_question, corrected_source_question=True)
                body = body.replace('4x + 5，求x : y', '4x + 5y，求x : y')
                source_question = source_question.replace('4x + 5，求x : y', '4x + 5y，求x : y')
            if stem == 'MS2A_conex01_c' and key == (2, 21) and answer == '5 : 1':
                # The Chinese prompt asks gold to silver. Its key follows the opposite order.
                item.update(original_answer=answer, corrected_source_answer=True)
                answer = '1 : 5'
            if is_coordinate_area:
                source_question, answer = coordinate_area_source(key[1], source_question, answer, row['language'], item)
            if is_solid_diagram:
                source_question, answer = shaded_source(key, source_question, answer)
            if is_prism_diagram:
                source_question, answer = solid_diagram_source(key, source_question, answer, row['language'], item)
            options = {}
            if old['question_kind'] == 'mcq':
                if is_central_source:
                    source_question, options = central_options(key, wb, row['language'], item)
                else:
                    source_question, options = split_choices(wb)
                if not options or (answer != old['correct_answer'] and not item.get('corrected_source_answer')):
                    item['status'] = 'choice_alignment_pending'
                    continue
                if stem == 'MS1B_conex07_c' and key == (3, 75):
                    source_question = source_question.replace(r'\frac{鬚刨的折扣}{鬚刨的售價}',
                                                              r'\frac{\text{鬚刨的折扣}}{\text{鬚刨的售價}}')
                if is_coordinate_area:
                    source_question, answer = coordinate_area_source(key[1], source_question.replace(ASSET, '').strip(),
                                                                     answer, row['language'], item)
                if is_prism_diagram:
                    options = {letter: value.replace(ASSET, '').strip() for letter, value in options.items()}
                if is_inequality_source:
                    source_question = clean_inequality_text(source_question)
                    options = clean_inequality_options(key, options)
                if review_formulae:
                    source_question = clean_formula_text(source_question)
                    options = clean_formula_options(options)
                if review_directed:
                    source_question = source_question.replace(ASSET, '').strip()
                    options = {letter: value.replace(ASSET, '').strip() for letter, value in options.items()}
                if review_polynomial_workbook:
                    source_question = source_question.replace(ASSET, '').replace(FORMULA_ERROR, '×').strip()
                    options = {
                        letter: value.replace(ASSET, '').replace(FORMULA_ERROR, '×').strip()
                        for letter, value in options.items()
                    }
            if is_measurement_source:
                source_question, answer = measurement_source(key, source_question, body, answer, options,
                                                             row['language'], item)
            elif is_rounding_source:
                source_question, answer = rounding_source(key, source_question, answer, item)
            elif is_foundation_source:
                source_question, answer = foundation_source(key, source_question.replace(ASSET, '').strip(), answer, item)
            elif is_rates_source:
                source_question, answer = rates_source(key, source_question.replace(ASSET, '').strip(),
                                                       answer, options, row['language'], item)
            if chapter == 'MS3A_conex03' and key in {(1, 27), (1, 47)}:
                in_chinese = row['language'] == 'zh-HK'
                if key[1] == 27:
                    assumption = '假設每件蛋糕的成本相同。' if in_chinese else 'Assume each cake has the same cost price.'
                else:
                    assumption = '假設每本書的成本相同。' if in_chinese else 'Assume each book has the same cost price.'
                item.update(original_question=source_question, added_source_condition=assumption)
                source_question = assumption + '\n' + source_question
            working = details[key].text if key in details else ''
            if is_transformation:
                source_question = source_question.replace(ASSET, '').strip()
            elif is_coordinate_distance:
                source_question, answer = coordinate_distance_source(key[1], source_question.replace(ASSET, '').strip(),
                                                                     answer, row['language'], item)
            elif is_coordinate_point:
                source_question, answer = points_source(key[1], source_question.replace(ASSET, '').strip(),
                                                        answer, row['language'], item)
            elif is_solid_word_problem:
                source_question, answer = solids_source(key, source_question.replace(ASSET, '').strip(),
                                                         answer, row['language'], item)
            elif is_solid_diagram:
                source_question = source_question.replace(ASSET, '').strip()
            elif review_indices:
                source_question, answer = indices_source(
                    key, source_question.replace(ASSET, '').strip(), answer, item,
                )
            figure = None
            solution_figure = None
            chart = None
            derived_working = []
            if review_directed:
                figure, solution_figure = directed_figures(key)
            elif review_polynomial_workbook:
                figure, solution_figure = polynomial_workbook_figures(key, row['language'])
            elif is_inequality_source:
                figure, solution_figure = inequality_figures(key, row['language'])
            try:
                if (ASSET in wb.text and not options
                        and not (is_probability_source or is_central_source
                                 or review_indices or review_numeracy or review_directed
                                 or review_polynomial_workbook or is_inequality_source)):
                    chart = chart_review(stem, key, row['language'], source_question, answer)
                if is_probability_source:
                    source_question = probability_source(key, source_question.replace(ASSET, '').strip(),
                                                         options, row['language'], item)
                    audit, derived_working = probability_review(key, answer, options, row['language'])
                    figure = probability_figure(key, row['language'])
                elif is_central_source:
                    source_question = central_source(key, source_question.replace(ASSET, '').strip(),
                                                     options, row['language'], item)
                    audit, derived_working = central_review(key, answer, options, row['language'])
                    figure, solution_figure = central_figures(key, row['language'])
                elif review_polynomial:
                    clean_body = body.replace(ASSET, '').strip()
                    source_question = polynomial_source(chapter, key, source_question.replace(ASSET, '').strip(),
                                                        clean_body, row['language'], item)
                    review = identities_review if chapter == 'MS2A_conex03' else factors_review
                    result = review(key, source_question, clean_body, answer, options)
                    audit, derived_working = result if result else (None, [])
                elif review_polynomial_workbook:
                    audit, derived_working = polynomial_workbook_review(
                        key, answer, row['language'],
                    )
                elif proof is not None:
                    audit = proof_method, proof[1], proof[0]
                elif chart is not None:
                    audit, figure, _, _, _ = chart
                elif is_contour_source and key in {(2, 16), (2, 17), (2, 18)} and key in pdf_items:
                    audit = None
                    for page, clip in pdf_items[key].clips:
                        figure = crop_contour_map(pdf[page], clip)
                        if figure:
                            checked = contour_inclination(key[1], source_question, answer, figure[2])
                            if checked:
                                audit, derived_working = checked
                            break
                elif is_triangle_source and key[0] == 1 and key[1] <= 20 and pdf:
                    if wb.body.replace(ASSET, '').strip():
                        item['status'] = 'diagram_text_pending'
                        continue
                    if clean_pdf and row['language'] == 'en' and key[1] in {11, 12}:
                        figure = figure_for(clean_pdf, clean_items.get(key), key[1])
                    else:
                        figure = figure_for(pdf, pdf_items.get(key), key[1])
                    audit = None
                    if figure and key[1] <= 10:
                        audit = check_triangle(figure[2], key[1] in TRIANGLE_RIGHT_ANGLES, answer)
                    elif figure:
                        audit = check_exterior_angles(key[1], figure[2], answer)
                elif is_triangle_source and key[0] == 1 and key[1] in COMPOUND_ANGLE_RULES and pdf:
                    number = key[1]
                    # The two editions print the same labelled diagram. Use the
                    # instance unaffected by the footer or column break.
                    source_language = 'zh-HK' if number in ANGLE_CAPTIONS else 'en'
                    use_other = row['language'] != source_language and number >= 31
                    diagram_pdf, diagram_items = (clean_pdf, clean_items) if use_other else (pdf, pdf_items)
                    figure = figure_for(diagram_pdf, diagram_items.get(key), number) if diagram_pdf else None
                    verified = check_compound_angles(COMPOUND_ANGLE_RULES[number], figure[2], answer) if figure else None
                    audit, derived_working = verified if verified else (None, [])
                    if verified and number in ANGLE_CAPTIONS:
                        source_question += '\n' + ANGLE_CAPTIONS[number][row['language'] == 'zh-HK']
                elif is_triangle_source and key[0] == 2 and key[1] in POINT_ANGLE_RULES and pdf:
                    number = key[1]
                    captioned = number <= 4 or number >= 9
                    # The English Q9–10 are split at a page break. The Chinese
                    # Q8 shares a footer with neighbouring artwork.
                    source_language = 'en' if number == 8 else 'zh-HK'
                    use_other = row['language'] != source_language
                    diagram_pdf, diagram_items = (clean_pdf, clean_items) if use_other else (pdf, pdf_items)
                    figure = point_angle_figure(diagram_pdf, diagram_items.get(key), number, captioned) if diagram_pdf else None
                    verified = check_compound_angles(POINT_ANGLE_RULES[number], figure[2], answer) if figure else None
                    audit, derived_working = verified if verified else (None, [])
                    if verified and captioned:
                        captions = (('AOB is a straight line.', 'AOB 是一條直線。') if number <= 4 else
                                    ('AOB and COD are straight lines.', 'AOB 和 COD 都是直線。'))
                        source_question += '\n' + captions[row['language'] == 'zh-HK']
                elif stem == 'MS1A_conex01_c' and key[0] == 1 and not review_numeracy:
                    audit = check_divisibility(source_question, answer, options)
                elif is_trig_source and ASSET not in wb.text and not wb.shared_figure:
                    audit = check_trigonometry(source_question, body, answer, options)
                elif percentage_model is not None and (decoration or ASSET not in wb.text and not wb.shared_figure):
                    review = percentage_review(percentage_model, answer, options)
                    audit, derived_working = review if review else (None, [])
                elif is_measurement_source:
                    review = error_review(key, answer, options)
                    audit, derived_working = review if review else (None, [])
                    if review and key in {(1, 32), (1, 33)}:
                        figure = draw_measurement_figure(key[1])
                elif is_rounding_source:
                    review = rounding_review(key, body.replace(ASSET, '').strip(), answer, options)
                    audit, derived_working = review if review else (None, [])
                    if review and (note := rounding_notes(key)):
                        derived_working.append(note)
                elif is_foundation_source:
                    check_text = source_question if key[0] == 2 and options else body
                    review = foundation_review(key, check_text.replace(ASSET, '').strip(), answer, options)
                    if review:
                        audit, derived_working = review
                        figure = draw_foundation_figure(key)
                    elif options and ASSET not in wb.text and not wb.shared_figure:
                        audit = algebraic_choice(source_question, answer, options)
                    else:
                        audit = check_symbolic(source_question, body, answer) if ASSET not in wb.text else None
                    if review and (note := foundation_note(key)):
                        derived_working.append(note)
                elif review_indices:
                    audit, derived_working = indices_review(
                        key,
                        source_question.replace(ASSET, '').strip(),
                        body.replace(ASSET, '').strip(),
                        answer,
                        options,
                    )
                elif review_numeracy:
                    audit, derived_working = numeracy_review(
                        key,
                        source_question.replace(ASSET, '').strip(),
                        body.replace(ASSET, '').strip(),
                        answer,
                        options,
                    )
                elif review_directed:
                    audit, derived_working = directed_review(
                        key,
                        source_question.replace(ASSET, '').strip(),
                        body.replace(ASSET, '').strip(),
                        answer,
                        options,
                    )
                elif is_inequality_source:
                    review = inequality_review(
                        key,
                        body.replace(ASSET, '').strip(),
                        answer,
                        options,
                        row['language'],
                    )
                    if review:
                        audit, derived_working = review
                    elif options and ASSET not in wb.text and not wb.shared_figure:
                        audit = algebraic_choice(source_question, answer, options)
                    else:
                        audit = check_symbolic(
                            source_question,
                            body.replace(ASSET, '').strip(),
                            answer,
                        )
                elif review_formulae:
                    review = formulae_review(
                        key,
                        body.replace(ASSET, '').replace(FORMULA_ERROR, '').strip(),
                        answer,
                        options,
                        row['language'],
                    )
                    if review:
                        audit, derived_working = review
                elif is_rates_source and key[0] == 2 and key[1] in {*range(1, 20), 21} and ASSET not in wb.text:
                    audit = check_ratios(source_question, body, answer)
                elif is_rates_source:
                    review = rates_review(key, body.replace(ASSET, '').strip(), answer, options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review and key[0] == 2:
                        figure = draw_ratio_figure(key[1])
                    if review and (note := rates_note(key, row['language'])):
                        derived_working.append(note)
                elif is_coordinate_area:
                    check_text = source_question if options else body
                    review = coordinate_area_review(key[1], check_text.replace(ASSET, '').strip(), answer, options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review:
                        figure, solution_figure = coordinate_area_figures(key[1], body)
                elif is_transformation:
                    check_text = source_question if options else body
                    review = transformations_review(key[1], check_text.replace(ASSET, '').strip(), answer,
                                                    options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review:
                        figure, solution_figure = transformation_figures(key[1], body.replace(ASSET, ''), row['language'])
                elif is_coordinate_distance:
                    check_text = source_question if options else body
                    review = coordinate_distance_review(key[1], check_text.replace(ASSET, '').strip(), answer,
                                                        options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review:
                        figure = coordinate_distance_figure(key[1])
                elif is_coordinate_point:
                    check_text = source_question if options else body
                    review = points_review(key[1], check_text.replace(ASSET, '').strip(), answer, options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review:
                        figure, solution_figure = points_figures(key[1], body, row['language'])
                elif is_solid_word_problem:
                    review = solids_review(key, body, answer, options, row['language'])
                    audit, derived_working = review if review else (None, [])
                    if review and (note := solids_note(key, row['language'])):
                        derived_working.append(note)
                elif is_prism_diagram and key in solids_items:
                    if is_prism_drawing:
                        figure = draw_solid_diagram(solids_pdf, solids_items, key)
                        solution_figure = prism_drawing_answers(solids_solutions, key[1]) if solids_solutions else None
                        audit = ('checked isometric and oblique drawings', 'two projections', True) if figure and solution_figure else None
                        answer = '依次為等角圖及斜投影圖。' if row['language'] == 'zh-HK' else 'Isometric and oblique views, in that order.'
                    else:
                        review = solid_diagram_review(key, answer, options, row['language'])
                        if review:
                            figure = draw_solid_diagram(solids_pdf, solids_items, key)
                        audit, derived_working = review if review and figure else (None, [])
                elif is_solid_diagram and key in solids_items:
                    review = shaded_area_review(key, answer, options, row['language'])
                    if review:
                        figure = diagram_for_area(solids_pdf, solids_items, key)
                    audit, derived_working = review if review and figure else (None, [])
                elif options and ASSET not in wb.text and not wb.shared_figure:
                    audit = algebraic_choice(source_question, answer, options)
                else:
                    audit = check_symbolic(source_question, body, answer) if not options and ASSET not in wb.text else None
            except (ValueError, TypeError, SyntaxError, PolynomialError, ZeroDivisionError):
                audit = None
            if audit is None:
                item['status'] = 'diagram_pending' if ASSET in wb.text or wb.shared_figure else 'mathematical_review_pending'
                continue
            method, calculated, consistent = audit
            item['method'], item['calculated'] = method, calculated
            if not consistent:
                item['status'], item['original_answer'] = 'answer_discrepancy', answer
                continue
            filenames = []
            question = normalise(source_question)
            trig = is_trig_source and method in {
                'degree inverse trigonometry', 'degree calculation', 'trigonometric identity with half-angle substitution',
                'trigonometric identity proof', 'choice by degree trigonometry',
            }
            if figure:
                name, latex = save_figure(assets, row['pair_key'] + '/' + row['language'], figure)
                filenames.append(name)
                if chart:
                    _, _, lead, following, _ = chart
                    question = '\n\n'.join((normalise('\n'.join(lead)), latex, normalise('\n'.join(following))))
                elif is_probability_source:
                    question = insert_probability_figure(key, question, latex)
                elif is_foundation_source and key in {(3, 47), (3, 48)}:
                    marker = '\n(b)' if key[1] == 47 else '\n(a)'
                    lead, _, following = question.partition(marker)
                    question = '\n\n'.join((lead, latex, marker.lstrip() + following))
                elif is_rates_source and key[1] in {39, 64}:
                    lead, _, following = question.partition('\n(a)')
                    question = '\n\n'.join((lead, latex, '(a)' + following))
                else:
                    question += '\n\n' + latex
            elif not decoration and (ASSET in wb.text or wb.shared_figure):
                # Some marks in this section are Word's explanatory-question badge. Keep
                # those ambiguous records pending until their source diagrams are checked.
                item['status'] = 'diagram_pending'
                continue
            elif trig and not options and wb.directions:
                heading = normalise('\n'.join(wb.directions))
                notation = display_math_parts(body, row['language'], display_trig_expression)
                if method == 'degree inverse trigonometry':
                    notation = r'\(0^\circ<\theta<90^\circ\)' + '\n' + notation
                if re.search(r'calculator|計算機', heading, re.I):
                    accuracy = ('如有需要，取答案準確至三位有效數字。' if row['language'] == 'zh-HK'
                                else 'Give answers to 3 significant figures if necessary.')
                    heading = '\n'.join((heading, accuracy))
                question = '\n'.join((heading, notation)).strip()
            elif trig and source_question.endswith('='):
                question = display_trig_expression(source_question)
            elif ((proof is None or wb.directions)
                  and not (
                      review_indices or review_numeracy
                      or review_polynomial_workbook or review_formulae
                  )
                  and (method.startswith('exact ') or method == 'identity by polynomial expansion')):
                question = normalise('\n'.join(wb.directions)) + '\n' + display_math_parts(body, row['language'])
            if method == 'workbook percentage calculation' and chapter == 'MS3A_conex03' and key[0] == 4:
                scale = (r'本題採用原書的累進稅率。應課稅入息實額的首四個 \$50\,000 級距依次按 2\%、6\%、10\% 和 14\% 計算，其後按 17\% 計算。'
                         if row['language'] == 'zh-HK' else
                         r'Use the workbook’s progressive rates on net chargeable income. The first four \$50\,000 bands are taxed at 2\%, 6\%, 10\%, and 14\%. The remainder is taxed at 17\%.')
                question = scale + '\n\n' + question
            solution = normalise(answer)
            if proof:
                solution = proof[1]
            elif chart:
                parts = '\n'.join(f'({part}) {value}' for part, value in subparts(answer).items())
                solution = '\n\n'.join([normalise(parts), *chart[4]])
            elif trig and not options:
                solution = display_math_parts(answer, row['language'], display_trig_expression)
            elif method.startswith('exact ') or method.startswith('triangle '):
                solution = display_math_parts(answer, row['language'])
            verified_working = (matching_working_tail(working, answer)
                                if answer and proof is None and chart is None
                                and not (is_probability_source or is_central_source or review_polynomial)
                                else None)
            if verified_working:
                solution += '\n\n' + verified_working
            if derived_working:
                solution = '\n\n'.join([solution, *derived_working])
            if solution_figure:
                figures = solution_figure if isinstance(solution_figure, list) else [solution_figure]
                for index, artwork in enumerate(figures):
                    suffix = f'/solution/{index}' if len(figures) > 1 else '/solution'
                    name, latex = save_figure(assets, row['pair_key'] + '/' + row['language'] + suffix, artwork)
                    filenames.append(name)
                    solution += '\n\n' + latex
            if method == 'workbook percentage calculation' and chapter == 'MS1B_conex07' and key == (3, 63):
                pooled = '合併兩人的預算，按每三瓶一組購買。' if row['language'] == 'zh-HK' else 'Pool the two budgets and buy sets of three bottles.'
                solution += '\n\n' + pooled
            if is_inequality_source:
                question = clean_inequality_text(question)
                solution = clean_inequality_text(solution)
            if review_formulae:
                question = clean_formula_text(question)
                solution = clean_formula_text(solution)
            graph = method == 'exact linear inequality' and re.search(r'graphically|數線', '\n'.join(wb.directions), re.I)
            if graph:
                variable, relation, endpoint = linear_inequality(body)
                rendered = draw_inequality(variable, relation, endpoint, calculated)
                name, latex = save_figure(assets, row['pair_key'] + '/' + row['language'] + '/solution', rendered)
                filenames.append(name)
                solution += '\n\n' + latex
            if not question.strip() or any(c in question + solution for c in (ASSET, FORMULA_ERROR)):
                item['status'] = 'source_content_pending'
                continue
            render_option = display_trig_expression if trig else normalise
            data = {**old, 'format': 'latex', 'question': question, 'solution': solution,
                    'options': {letter: render_option(content) for letter, content in options.items()}}
            if options:
                data['correct_answer'] = answer
            data['consolidation_review'] = {'fields_sha256': content_digest(data), 'method': method}
            item.update(status='verified', has_figure=bool(figure or solution_figure or graph), additional_source_working=bool(verified_working),
                        old_sha256=sha256(row['raw_ai_json'].encode()).hexdigest(), data=data, files=filenames)
    return results


def generate(database, sources, assets, workers):
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as connection:
        connection.row_factory = sqlite3.Row
        groups = defaultdict(list)
        for row in connection.execute('SELECT id, pair_key, language, question_number, raw_ai_json FROM user_questions WHERE source_label = ?', (MODULE,)):
            data = json.loads(row['raw_ai_json'])
            source_file = data.get('source_file', '')
            if not SAFE_SOURCE.fullmatch(source_file) or not KEY.search(row['pair_key'] or ''):
                raise ValueError(f'Missing source coordinates for {row["id"]}')
            groups[source_file.removesuffix('.doc')].append(dict(row))
    jobs = [(stem, records, sources, assets) for stem, records in sorted(groups.items())]
    results = []
    with ProcessPoolExecutor(workers) as pool:
        for group in pool.map(review_source, jobs):
            results.extend(group)
            print(group[0]['source'], dict(Counter(row['status'] for row in group)), flush=True)
    return results


def apply_review(database, rows, assets, uploads):
    reviewed = [row for row in rows if row['status'] == 'verified']
    with sqlite3.connect(database, timeout=15) as connection:
        connection.execute('BEGIN IMMEDIATE')
        updated, already_current, changed_since_review = 0, 0, []
        for row in reviewed:
            current = connection.execute('SELECT raw_ai_json FROM user_questions WHERE id=? AND source_label=?',
                                         (row['id'], MODULE)).fetchone()
            revised = json.dumps(row['data'], ensure_ascii=False)
            if current is None or sha256(current[0].encode()).hexdigest() != row['old_sha256']:
                if current and json.loads(current[0]) == row['data']:
                    already_current += 1
                else:
                    changed_since_review.append(row['id'])
                continue
            if json.loads(current[0]) == row['data']:
                already_current += 1
                continue
            for filename in row['files']:
                path = uploads / filename
                if not path.exists():
                    with tempfile.NamedTemporaryFile(dir=uploads, delete=False) as temp:
                        temp.write((assets / filename).read_bytes())
                    os.replace(temp.name, path)
            connection.execute('UPDATE user_questions SET raw_ai_json=?, image_filenames=?, updated_at=CURRENT_TIMESTAMP WHERE id=?',
                               (revised, json.dumps(row['files']), row['id']))
            updated += 1
    return {'updated': updated, 'already_current': already_current, 'changed_since_review': changed_since_review}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path(__file__).with_name('dse_math.db'))
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--work-dir', type=Path, required=True)
    parser.add_argument('--uploads', type=Path, default=Path(__file__).with_name('uploads'))
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    database = args.database.resolve(strict=True)
    assets = args.work_dir / 'media'
    assets.mkdir(parents=True, exist_ok=True)
    results = generate(database, args.sources, assets, args.workers)
    counts = dict(Counter(row['status'] for row in results))
    report = {'counts': counts, 'questions': results}
    if args.apply:
        report['applied'] = apply_review(database, results, assets, args.uploads.resolve(strict=True))
    args.work_dir.joinpath('review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print({k: v for k, v in report.items() if k != 'questions'})


if __name__ == '__main__':
    main()
