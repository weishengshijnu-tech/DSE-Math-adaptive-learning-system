"""Audit the linear-inequality workbook, including number-line solutions."""

from html import escape
import math
import re

import sympy as sp

from .consolidation_latex import ASSET, FORMULA_ERROR
from .consolidation_math_check import INEQUALITY, expression, linear_inequality, subparts


METHOD = 'linear inequalities, integer bounds and inequality properties'

TRUE_WORDS = {
    'true', 'yes', 'agree', 'correct',
    '正確', '成立', '是', '同意',
}
FALSE_WORDS = {
    'false', 'no', 'disagree', 'incorrect',
    '不正確', '不成立', '否', '不同意',
}

REVERSE = {'<': '>', '>': '<', '≤': '≥', '≥': '≤'}


def is_inequality_chapter(chapter):
    return chapter == 'MS3A_conex01'


def clean_text(text):
    text = text.replace(ASSET, '').replace(FORMULA_ERROR, '')
    text = text.replace('\ufff0', '').replace('\ufff1', '')
    return text.strip()


def inequality_source(key, question, reference, language, item):
    section, number = key
    original = reference
    if section == 1 and number == 8:
        reference = (
            '(a) x ≥ 3 (b) x > 3/7 (c) x < 0.4 (d) x ≤ –2.4'
            if language == 'zh-HK' else
            '(a) x ≥ 3 (b) x > 3/7 (c) x < 0.4 (d) x ≤ –2.4'
        )
    elif section == 1 and number == 9:
        reference = '(a) x < –6 (b) x ≥ 2.3 (c) x ≥ –1.4 (d) x ≤ 1/5'
    if reference != original:
        item.update(original_answer=original, corrected_source_answer=True)
    return clean_text(question), clean_text(reference)


def clean_options(key, options):
    cleaned = {letter: clean_text(value) for letter, value in options.items()}
    if key == (1, 31):
        return {'A': 'x < 0', 'B': 'x > 0', 'C': 'x ≤ 0', 'D': 'x ≥ 0'}
    return cleaned


def _math(latex):
    return r'\(' + latex + r'\)'


def _audit(method, calculated, matched, working=()):
    return (method, str(calculated), bool(matched)), [_math(line) for line in working]


def _normalise_relation(text):
    text = clean_text(text).strip().strip('。.')
    match = INEQUALITY.search(text)
    if not match:
        return None
    operator = {'\\le': '≤', '\\leq': '≤', '\\ge': '≥', '\\geq': '≥'}.get(
        match[0], match[0],
    )
    left, right = text[:match.start()], text[match.end():]
    try:
        return expression(left) - expression(right), operator
    except (ValueError, TypeError):
        return None


def relation_matches(answer, expected):
    proposed = _normalise_relation(answer)
    wanted = _normalise_relation(expected)
    if proposed is None or wanted is None:
        return False
    proposed_difference, proposed_operator = proposed
    wanted_difference, wanted_operator = wanted
    proposed_difference = sp.expand(proposed_difference)
    wanted_difference = sp.expand(wanted_difference)
    return (
        proposed_difference == wanted_difference
        and proposed_operator == wanted_operator
    ) or (
        proposed_difference == -wanted_difference
        and proposed_operator == REVERSE[wanted_operator]
    )


def _integer_values(text):
    text = clean_text(text)
    text = re.sub(r'\\text\{([^{}]+)\}', r'\1', text)
    text = text.replace(r'\(', '').replace(r'\)', '')
    return [
        sp.sympify(value)
        for value in re.findall(r'(?<![A-Za-z])[+−–-]?\d+', text.translate(
            str.maketrans({'−': '-', '–': '-'}),
        ))
    ]


def _simple_numbers(text):
    text = clean_text(text)
    text = re.sub(r'\\text\{([^{}]+)\}', r'\1', text)
    text = text.replace(r'\(', '').replace(r'\)', '')
    pattern = r'(?<![A-Za-z])[+−–-]?(?:\\frac\{\d+\}\{\d+\}|\d+(?:\.\d+)?)'
    values = []
    for value in re.findall(pattern, text):
        try:
            values.append(expression(value, mixed=True))
        except (ValueError, TypeError):
            pass
    return values


def _truth_sequence(text):
    text = clean_text(text).lower()
    markers = re.findall(
        r'\b(?:true|false|yes|no|agree|disagree|correct|incorrect)\b|'
        r'不正確|不成立|不同意|正確|成立|同意|是|否',
        text,
    )
    return [
        False if marker in FALSE_WORDS else True
        for marker in markers
        if marker in FALSE_WORDS or marker in TRUE_WORDS
    ]


def _part_relations(answer, expected):
    proposed = subparts(clean_text(answer))
    return (
        proposed.keys() == expected.keys()
        and all(relation_matches(proposed[name], relation) for name, relation in expected.items())
    )


def _relation_characters(answer):
    answer = clean_text(answer)
    return [
        {'\\le': '≤', '\\leq': '≤', '\\ge': '≥', '\\geq': '≥'}.get(
            value, value,
        )
        for value in re.findall(r'\\leq?|\\geq?|[<>≤≥]', answer)
    ]


def _choice(reference, calculated, working=()):
    return _audit('multiple-choice inequality reasoning', calculated, clean_text(reference) == calculated, working)


def _part_values(answer, part, expected):
    parts = subparts(clean_text(answer))
    values = _integer_values(parts.get(part, ''))
    return values == list(expected)


def _valid_integer_samples(answer, constraints, minimum=3):
    parts = subparts(clean_text(answer))
    if not parts:
        return False
    for part, count in constraints.items():
        values = [int(value) for value in _simple_numbers(parts.get(part, ''))]
        if len(set(values)) < minimum or not all(count(value) for value in values):
            return False
    return True


def _solve_relation(variable, operator, lhs, rhs):
    result = linear_inequality(f'{lhs} {operator} {rhs}')
    if result is None or result[0] != variable:
        raise ValueError('expected a single linear inequality')
    return result


def _choice_by_number(options, expected, expected_letter):
    candidates = [
        letter for letter, value in options.items()
        if expected in _simple_numbers(value)
    ]
    return candidates == [expected_letter]


def _verify_open_samples(reference, alternatives):
    parts = subparts(clean_text(reference))
    if set(parts) != set(alternatives):
        return False
    for name, part in parts.items():
        part = re.sub(r'（[^）]*）|\([^)]*\)', '', part)
        proposals = re.split(r'[,，]|\s+or\s+|\s*或\s*', part)
        if not any(
            relation_matches(proposal, candidate)
            for proposal in proposals
            for candidate in alternatives[name]
        ):
            return False
    return True


def inequality_review(key, body, reference, options, language):
    section, number = key
    if section == 1:
        return _section_one(number, body, reference, options, language)
    return _section_two(number, body, reference, options, language)


def _section_one(number, body, reference, options, language):
    if number == 1:
        expected = ['<', '>', '<', '<']
        return _audit(
            'ordering positive and negative numbers',
            expected,
            _relation_characters(reference) == expected,
            [rf'9<16,\ -5>-6,\ -1<1,\ -0.1<0.02'],
        )
    if number == 2:
        expected = ['≤', '≤', '≥', '≥']
        return _audit(
            'ordering fractions and mixed numbers',
            expected,
            _relation_characters(reference) == expected,
            [r'\frac12<\frac23,\ \frac2{13}<\frac38,\ 2\frac12>-3\frac16,\ -\frac56>-\frac65'],
        )
    expected_relations = {
        3: {'a': 'a>1', 'b': 'b≤4', 'c': 'x≤6', 'd': 'p≥q', 'e': 's≤2', 'f': 'h≥k'},
        4: {'a': 'N<30', 'b': 'P≤300', 'c': 'w≥400'},
        10: {'a': 'S≤40', 'b': 'H≤150', 'c': 'M≥60'},
        13: {'a': 'a-10≥-6', 'b': 'z/2≤12', 'c': '5(c+30)≤70'},
        14: {'a': '4P≥1800', 'b': 'x-200≤600', 'c': '100+2x≤1200'},
    }
    if number in expected_relations:
        expected = expected_relations[number]
        return _audit(
            'translation from words to inequalities',
            expected,
            _part_relations(reference, expected),
            [f'{sp.latex(expression(left))}{operator}{sp.latex(expression(right))}'
             for left, operator, right in _relations_for_working(expected.values())],
        )
    if number == 5:
        parts = subparts(clean_text(reference))
        matched = (
            relation_matches(parts.get('a', ''), 'y≥0')
            and _truth_sequence(parts.get('b', '')) == [False]
        )
        return _audit('checking a boundary counterexample', 'y ≥ 0; disagree', matched, ['y=0'])
    if number == 6:
        expected = {'a': 'x>8', 'b': 'x<-3/4', 'c': 'x≤0.27', 'd': 'x≥-3'}
        return _audit('reading solution sets from number lines', expected, _part_relations(reference, expected))
    if number == 7:
        expected = {'a': 'y<a', 'b': 'y≥-b', 'c': 'y>-c', 'd': 'y≤d'}
        return _audit('reading symbolic solution sets from number lines', expected, _part_relations(reference, expected))
    if number in {8, 9}:
        expected = (
            {'a': 'x≥3', 'b': 'x>3/7', 'c': 'x<0.4', 'd': 'x≤-2.4'}
            if number == 8 else
            {'a': 'x<-6', 'b': 'x≥2.3', 'c': 'x≥-1.4', 'd': 'x≤1/5'}
        )
        return _audit('writing inequalities from number-line conditions', expected, _part_relations(reference, expected))
    if number == 11:
        constraints = {
            'a': lambda value: value >= 2,
            'b': lambda value: value <= -4,
            'c': lambda value: value > -0.7,
            'd': lambda value: value < -1.3,
        }
        return _audit(
            'integer membership in four solution sets',
            'three valid integers in each part',
            _valid_integer_samples(reference, constraints),
        )
    if number == 12:
        expected = ['≤', '≤', '≤', '≥']
        return _audit(
            'ordering decimals, fractions and negatives',
            expected,
            _relation_characters(reference) == expected,
            [r'0.6<\frac23,\ -\frac58<0.58,\ -\frac45<-0.75,\ -0.01>-\frac1{99}'],
        )
    if number in {15, 16, 17}:
        expected = {
            15: [False, True, True],
            16: [True, False, True],
            17: [True, True, False],
        }[number]
        return _audit(
            'substitution into an inequality',
            expected,
            _truth_sequence(reference) == expected,
        )
    if number == 18:
        return _audit(
            'positive integers below 4.2',
            [1, 2, 3, 4],
            _part_values(reference, 'b', [1, 2, 3, 4]),
        )
    if number == 19:
        return _audit('negative integer count above -11/3', 3, _integer_values(subparts(clean_text(reference)).get('b', '')) == [3])
    if number == 20:
        return _audit('greatest negative integer below 2.7', -1, _part_values(reference, 'b', [-1]))
    if number == 21:
        matched = (
            _part_values(reference, 'a', [1, 2, 3, 4])
            and _part_values(reference, 'b', [0, 1, 2, 3, 4, 5])
        )
        return _audit('integer sets for strict and weak bounds', '1…4; 0…5', matched)
    if number == 22:
        matched = (
            _part_values(reference, 'a', [-1])
            and _part_values(reference, 'b', [-2])
        )
        return _audit('least integer and least non-positive integer', '-1; -2', matched)
    if number == 23:
        matched = (
            _part_values(reference, 'a', [-6])
            and _part_values(reference, 'b', [1])
        )
        return _audit('integer bounds around -49/9', '-6; 1', matched)
    if number == 24:
        expected = [True, False]
        return _audit(
            'sign of integers relative to an inequality boundary',
            expected,
            _truth_sequence(reference) == expected,
            ['x<-1\\Rightarrow x\\le -2<0', 'x=-1\\ge -1'],
        )
    if number == 25:
        expected = {'a': ('x≤3', 'x<3.5'), 'b': ('x≥0', 'x>-0.05')}
        return _audit(
            'constructing inequalities from included and excluded values',
            expected,
            _verify_open_samples(reference, expected),
        )
    if number == 26:
        relation_answers = [
            item.strip() for item in re.split(r'[,，]', clean_text(reference))
            if INEQUALITY.search(item)
        ]
        valid = sum(
            relation_matches(item, 'x≤-3')
            or relation_matches(item, 'x<-2')
            or relation_matches(item, 'x<-1.5')
            for item in relation_answers
        )
        return _audit('two inequalities with the requested membership', 'two valid inequalities', valid >= 2)
    if number == 27:
        return _audit(
            'intersection of x<1 and x≥-4',
            [-4, -3, -2, -1, 0],
            _part_values(reference, 'c', [-4, -3, -2, -1, 0]),
        )
    if number == 28:
        parts = subparts(clean_text(reference))
        first = re.split(r'[,，]', parts.get('a', ''))
        matched = (
            len(first) == 2
            and relation_matches(first[0], 'x≤-2')
            and relation_matches(first[1], 'x≥-2')
            and _truth_sequence(parts.get('b', '')) == [False]
        )
        return _audit('overlapping solution sets at a shared endpoint', 'x≤-2 and x≥-2', matched, ['x=-2'])
    if number == 29:
        return _choice(reference, 'D', [r'\text{not greater than }-4\iff x\le -4'])
    if number == 30:
        return _choice(reference, 'D', [r'x\ge -y\text{ is equivalent to all three statements}'])
    if number == 31:
        return _choice(reference, 'C', [r'x\le0:\ \text{solid endpoint at }0,\ \text{arrow to the left}'])
    if number == 32:
        return _choice(reference, 'A', [r'\text{open endpoint at }5,\ \text{arrow to the right}\Rightarrow x>5'])
    if number == 33:
        return _choice(reference, 'A', [r'0>-0.5,\quad -0.6<-0.5,\quad -0.4>-0.5'])
    if number == 34:
        count = 8
        matched = _choice_by_number(options, count, 'C') and clean_text(reference) == 'C'
        return _audit('count of non-positive integers at least -7', count, matched)
    if number == 35:
        value = math.floor(sp.Rational(12, 5))
        matched = _choice_by_number(options, value, 'C') and clean_text(reference) == 'C'
        return _audit('greatest integer not exceeding a fraction', value, matched)
    if number == 36:
        value = max(0, math.ceil(float(-sp.Rational(8, 3))))
        matched = _choice_by_number(options, value, 'B') and clean_text(reference) == 'B'
        return _audit('least non-negative integer above a negative fraction', value, matched)
    return None


def _relations_for_working(relations):
    result = []
    for relation in relations:
        match = INEQUALITY.search(relation)
        if match:
            operator = {'\\le': '≤', '\\leq': '≤', '\\ge': '≥', '\\geq': '≥'}.get(
                match[0], match[0],
            )
            result.append((relation[:match.start()], operator, relation[match.end():]))
    return result


def _section_two(number, body, reference, options, language):
    relation_tables = {
        1: '≥', 2: '>', 3: '≤', 4: '>',
        40: '>', 41: '≤', 42: '>', 43: '<',
    }
    if number in relation_tables:
        expected = relation_tables[number]
        return _audit(
            'inequality preservation and reversal',
            expected,
            _relation_characters(reference) == [expected],
        )
    truth_tables = {
        5: [True], 6: [True], 7: [False], 8: [True], 9: [False], 10: [False],
        44: [False], 45: [False], 46: [True], 47: [False], 48: [True], 49: [False],
    }
    if number in truth_tables:
        expected = truth_tables[number]
        return _audit(
            'truth of a derived inequality',
            expected,
            _truth_sequence(reference) == expected,
        )
    if number == 33:
        return _audit('translation and solution of a linear inequality', 'x < -15', relation_matches(reference, 'x<-15'), ['x+25<10'])
    if number == 34:
        value = math.ceil(sp.Rational(24, 4))
        return _audit('least integer satisfying 4a≥24', value, _simple_numbers(reference) == [value])
    if number == 35:
        value = 101
        return _audit('smallest larger integer of two consecutive integers', value, _simple_numbers(reference) == [value])
    if number == 36:
        value = 28
        return _audit('largest even integer below 29', value, _simple_numbers(reference) == [value])
    if number == 37:
        return _audit('solution of a comparison after a change', 'x > 125', relation_matches(reference, 'x>125'), ['3x-250>x'])
    if number == 38:
        value = 89
        return _audit('greatest integer below a test-score mean bound', value, _simple_numbers(reference) == [value], [r'\frac{x+60}{2}<75'])
    if number == 39:
        parts = subparts(clean_text(reference))
        matched = (
            relation_matches(parts.get('a', ''), 'h≤125/4')
            and _simple_numbers(parts.get('b', '')) == [sp.Integer(124)]
        )
        return _audit('integer perimeter from a square-side bound', 'h ≤ 125/4; 124 cm', matched, ['4h≤125'])
    if 62 <= number <= 67:
        models = {
            62: ('x', '≥', '(2*x-7)/3', '4*(x+1)'),
            63: ('x', '≥', '(3-x)/5', '(1-2*x)/2'),
            64: ('a', '<', '2*(1-a)/3-5*(a+2)/2', '0'),
            65: ('y', '≥', '3*(y-3)/2+11', '(2-2*y)/3'),
            66: ('y', '<', '(y+1)/4', '(2*y-3)/5-y/2'),
            67: ('q', '≤', '2*((q-3)/5-q)', '(2*q+1)/3'),
        }
        variable, operator, left, right = models[number]
        solved_variable, solved_operator, endpoint = _solve_relation(variable, operator, left, right)
        parts = subparts(clean_text(reference))
        relation_ok = relation_matches(
            parts.get('a', ''),
            f'{solved_variable}{solved_operator}{sp.sstr(endpoint)}',
        )
        if number == 62:
            integer_result = math.floor(float(endpoint))
        elif number == 63:
            integer_result = math.ceil(float(endpoint))
        elif number == 64:
            integer_result = sum(value < 0 and value > float(endpoint) for value in range(-100, 0))
        elif number == 65:
            integer_result = [value for value in range(-100, 0) if value >= endpoint]
        elif number == 66:
            integer_result = math.ceil(float(endpoint)) - 1
        else:
            integer_result = max(0, math.ceil(float(endpoint)))
        if isinstance(integer_result, list):
            integer_ok = sorted(_simple_numbers(parts.get('b', ''))) == sorted(integer_result)
        else:
            integer_ok = _simple_numbers(parts.get('b', '')) == [integer_result]
        calculated = f'{solved_variable} {solved_operator} {endpoint}; integer part {integer_result}'
        return _audit(
            'linear inequality solver and integer-set extraction',
            calculated,
            relation_ok and integer_ok,
            [f'{left}{operator}{right}', f'{solved_variable}{solved_operator}{sp.latex(endpoint)}'],
        )
    if number == 68:
        endpoint = sp.Rational(50, 3)
        return _audit('greatest integer below a class-size bound', 16, _simple_numbers(reference) == [16], [r'x+\left(\frac{x}{2}+9\right)<34'])
    if number == 69:
        return _audit('least integer above a monthly-sales bound', 44, _simple_numbers(reference) == [44], ['12(8000+200n)>200000'])
    if number == 70:
        cups = math.ceil(float(sp.Rational(135) / sp.Rational(8, 5)))
        return _audit('break-even number of discounted purchases', cups, _simple_numbers(reference) == [cups], ['16(0.1)n>135'])
    if number == 71:
        cookies = 11
        return _audit('maximum chocolate cookies below a price limit', cookies, _simple_numbers(reference) == [cookies], ['3n+2(20-n)<52'])
    if number == 72:
        two_coins = math.floor(sp.Rational(35, 3))
        five_coins = 30 - two_coins
        parts = subparts(clean_text(reference))
        matched = (
            _simple_numbers(parts.get('a', '')) == [two_coins]
            and _simple_numbers(parts.get('b', '')) == [five_coins]
        )
        return _audit('coin-count integer optimisation', (two_coins, five_coins), matched, ['2x+5(30-x)≥115'])
    if number == 73:
        correct = 12
        score = 5 * correct - 3 * (30 - correct)
        return _audit('minimum positive weighted-test score', score, _simple_numbers(reference) == [score], ['5n-3(30-n)>0'])
    if number == 74:
        return _audit('rectangle perimeter bound', 'x > 14', relation_matches(reference, 'x>14'), ['2(x+x-3)>50'])
    if number == 75:
        answer = clean_text(reference).lower()
        matched = 'c' in answer and 'd' in answer and (
            'greatest' in answer and 'smallest' in answer
            or '最大' in answer and '最小' in answer
        )
        return _audit('ordered sums of five integers', 'greatest c, smallest d', matched, ['d<b<e<c'])
    if number == 76:
        possibilities = [
            value for value in range(11)
            if 200 * value + 150 * (10 - value) <= 1800
            and 20 * value + 30 * (10 - value) <= 280
        ]
        return _audit(
            'simultaneous cake ingredient bounds',
            possibilities,
            _integer_values(reference) == possibilities,
            ['200n+150(10-n)≤1800', '20n+30(10-n)≤280'],
        )
    if number == 77:
        candidates = [value for value in range(1, 1000) if value >= 7 and (value - 7) % 16 == 0 and (value - 7) / 16 < 7]
        value = max(candidates)
        return _audit('greatest divisible marble count below a strict bound', value, _simple_numbers(reference) == [value], [r'\frac{n-7}{16}<7'])
    if number == 78:
        return _choice(reference, 'A', [r'2x>2y,\quad -x<-y,\quad \frac2x<\frac2y'])
    if number == 79:
        return _choice(reference, 'A', [r'x-y<0,\quad x+y<0,\quad xy>0'])
    if number == 80:
        return _choice(reference, 'A', [r'x+k<y+k,\quad k^2x<k^2y'])
    if 81 <= number <= 86:
        model = {
            81: ('x', '≤', '3*(2-5*x)', '-9'),
            82: ('x', '≥', '(x-1)/3', '-(2*x-3)/2'),
            83: ('x', '<', '2*(3-x)', '5*x-7'),
            84: ('x', '<', '3*x-8', '4*(2*x+1)-3'),
            85: ('x', '≥', '3*(1-x)/2+4*x', '(2*x-1)/4-7'),
        }.get(number)
        if model:
            variable, operator, left, right = model
            _, solved_operator, endpoint = _solve_relation(variable, operator, left, right)
            expected_letters = {81: 'D', 82: 'C', 83: 'C', 84: 'B', 85: 'B'}
            if number in {83, 84}:
                integer = math.ceil(float(endpoint))
                if number == 84:
                    integer = max(0, integer)
                candidates = [letter for letter, value in options.items() if _simple_numbers(value) == [integer]]
            elif number == 85:
                count = sum(1 for value in range(-100, 0) if value >= endpoint)
                candidates = [letter for letter, value in options.items() if _simple_numbers(value) == [count]]
            else:
                expected_relation = f'{variable}{solved_operator}{sp.sstr(endpoint)}'
                candidates = [letter for letter, value in options.items() if relation_matches(value, expected_relation)]
            letters = ''.join(candidates)
            return _choice(reference, expected_letters[number], [
                f'{left}{operator}{right}',
                f'{variable}{solved_operator}{sp.latex(endpoint)}',
                f'option {letters}',
            ])
        expected_relation = 'x+x/2+24≤900'
        candidates = [letter for letter, value in options.items() if relation_matches(value, expected_relation)]
        return _choice(reference, 'D', [r'x+\frac12x+24\le900'])
    return None


def inequality_figures(key, language):
    section, number = key
    if section == 1:
        if number == 6:
            return _four_line_figure([
                ('(a)', '8', '>', -2, 12),
                ('(b)', r'-\frac{3}{4}', '<', -2, 2),
                ('(c)', '0.27', '≤', -1, 1),
                ('(d)', '-3', '≥', -6, 2),
            ], show_relation=False), None
        if number == 7:
            return _four_line_figure([
                ('(a)', 'a', '<', -3, 7),
                ('(b)', '-b', '≥', -3, 7),
                ('(c)', '-c', '>', -3, 7),
                ('(d)', 'd', '≤', -3, 7),
            ], show_relation=False), None
        if number in {8, 9}:
            lines = (
                [
                    ('(a)', '3', '≥', -2, 6),
                    ('(b)', r'\frac{3}{7}', '>', -1, 2),
                    ('(c)', '0.4', '<', -1, 2),
                    ('(d)', '-2.4', '≤', -5, 1),
                ] if number == 8 else [
                    ('(a)', '-6', '<', -9, -2),
                    ('(b)', '2.3', '≥', 0, 5),
                    ('(c)', '-1.4', '≥', -4, 2),
                    ('(d)', r'\frac{1}{5}', '≤', -1, 1),
                ]
            )
            return None, _four_line_figure(lines)
        if number == 10:
            return None, _four_line_figure([
                ('(a)', '40', '≤', 20, 60),
                ('(b)', '150', '≤', 100, 200),
                ('(c)', '60', '≥', 30, 100),
            ], columns=1)
        if number in {18, 19, 20, 27}:
            lines = {
                18: [('', '4.2', '≤', 1, 7)],
                19: [('', r'-3\frac{2}{3}', '≥', -6, 1)],
                20: [('', '2.7', '<', -1, 5)],
                27: [('', '1', '<', -5, 2), ('', '-4', '≥', -5, 2)],
            }[number]
            return None, _four_line_figure(lines, columns=1)
        if number == 28:
            return _four_line_figure([
                ('', '-2', '≤', -5, 2),
                ('', '-2', '≥', -5, 2),
            ], columns=1), None
        if number == 31:
            return _choice_line_figure([
                ('A', 0, '<', False),
                ('B', 0, '>', False),
                ('C', 0, '≤', True),
                ('D', 0, '≥', True),
            ]), None
        if number == 32:
            return _four_line_figure([('', '5', '>', 1, 9)], columns=1), None
    return None, None


def _svg(width, height, content):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        '<style>text{font-family:Arial,Helvetica,sans-serif;font-size:17px;fill:#111}</style>'
        + content + '</svg>'
    ).encode(), width, height


def _text(x, y, value, anchor='middle'):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">{escape(value)}</text>'


def _line(x1, y1, x2, y2, width=2):
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="#111" stroke-width="{width}" stroke-linecap="round"/>'
    )


def _circle(x, y, radius, fill):
    return f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{fill}"/>'


def _marker(x, y, closed):
    if closed:
        return _circle(x, y, 6, '#111')
    return _circle(x, y, 7, '#111') + _circle(x, y, 4, 'white')


def _format_axis(value):
    if value.is_Integer:
        return str(value)
    return f'{float(value):.2g}'


def _display_endpoint(value):
    value = value.replace('−', '-').replace('\\,', '')
    mixed = re.fullmatch(r'(-?)(\d+)\\frac\{(\d+)\}\{(\d+)\}', value)
    if mixed:
        sign, whole, numerator, denominator = mixed.groups()
        return f'{sign}{whole} {numerator}/{denominator}'
    fraction = re.fullmatch(r'(-?)\\frac\{(\d+)\}\{(\d+)\}', value)
    if fraction:
        sign, numerator, denominator = fraction.groups()
        return f'{sign}{numerator}/{denominator}'
    return value


def _number_line(x, y, width, endpoint, operator, low, high, label='', show_relation=True):
    left, right = float(x + 52), float(x + width - 28)
    axis_y = y + 34
    low, high = sp.sympify(low), sp.sympify(high)
    try:
        endpoint_value = expression(endpoint, mixed=True)
    except (ValueError, TypeError):
        endpoint_value = None
    endpoint_is_numeric = (
        endpoint_value is not None
        and endpoint_value.is_number is True
        and endpoint_value.is_real is True
        and endpoint_value.is_finite is True
    )
    if endpoint_is_numeric and low <= endpoint_value <= high and high != low:
        marker_x = float(left + (endpoint_value - low) * (right - left) / (high - low))
    else:
        marker_x = float((left + right) / 2)
    parts = [
        _text(x + 14, y + 20, label, 'start') if label else '',
        _line(left, axis_y, right, axis_y, 2),
        _line(right - 10, axis_y - 5, right, axis_y, 2),
        _line(right - 10, axis_y + 5, right, axis_y, 2),
        _marker(marker_x, axis_y, operator in {'≤', '≥'}),
    ]
    for index in range(5):
        tick_x = left + index * (right - left) / 4
        value = low + index * (high - low) / 4
        parts.append(_line(tick_x, axis_y - 5, tick_x, axis_y + 5, 1.5))
        if endpoint_is_numeric:
            parts.append(_text(tick_x, axis_y + 23, _format_axis(value)))
    if operator in {'<', '≤'}:
        parts.append(_line(left, axis_y, marker_x, axis_y, 4))
        parts += [
            _line(left, axis_y - 5, left + 10, axis_y, 2),
            _line(left, axis_y + 5, left + 10, axis_y, 2),
        ]
    else:
        parts.append(_line(marker_x, axis_y, right, axis_y, 4))
    if show_relation:
        relation = f'x {operator} {_display_endpoint(endpoint)}'
        parts.append(_text((left + right) / 2, y + 88, relation))
    else:
        parts.append(_text(marker_x, axis_y - 16, _display_endpoint(endpoint)))
    return ''.join(parts)


def _four_line_figure(lines, columns=2, show_relation=True):
    row_height, panel_width = 130, 390
    width = 820
    rows = math.ceil(len(lines) / columns)
    height = max(150, rows * row_height + 20)
    content = []
    for index, (label, endpoint, operator, low, high) in enumerate(lines):
        row, column = divmod(index, columns)
        x = 15 + column * panel_width
        y = 15 + row * row_height
        content.append(_number_line(x, y, panel_width - 15, endpoint, operator, low, high, label, show_relation))
    return _svg(width, height, ''.join(content))


def _choice_line_figure(options):
    width, height = 760, 390
    content = []
    for index, (label, endpoint, operator, closed) in enumerate(options):
        y = 15 + index * 92
        content.append(_text(28, y + 48, label, 'middle'))
        content.append(_number_line(50, y, 680, str(endpoint), operator, -3, 3, '', False))
    return _svg(width, height, ''.join(content))
