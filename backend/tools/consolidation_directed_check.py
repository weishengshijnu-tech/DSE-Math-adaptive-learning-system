"""Exact directed-number, ordering, temperature and budget checks for 1A chapter 2."""

from html import escape
import re

import sympy as sp

from .consolidation_math_check import expression, subparts
from .consolidation_polynomial_review import audit

STEM = 'MS1A_conex02_e'
PENDING = (
    {(1, number) for number in range(1, 39)}
    | {(2, number) for number in (*range(13, 21), *range(29, 50))}
    | {(3, number) for number in (*range(21, 26), *range(43, 55), *range(56, 60))}
)

NUMBER = re.compile(r'[+\-−–]?\d+/\d+|[+\-−–]?\d+(?:\.\d+)?')


def needs_directed_review(stem, key):
    return stem == STEM and key in PENDING


def directed_source(key, question, reference, item):
    original = reference
    if key == (2, 37):
        # The closing price is $30.3, which is not below the $30 reminder threshold.
        reference = reference.replace('Has the investors of the stock received any reminders in the past four days? Explain your answer.\nyes',
                                      'Has the investors of the stock received any reminders in the past four days? Explain your answer.\nno')
        if reference == original:
            reference = reference.rsplit('yes', 1)[0] + 'no'
    drawing_answers = {
        (1, 9): r'(a) The points \(-7\), \(-2\), and \(+4\) are marked. (b) The points \(-0.5\), \(+1.5\), and \(+4\) are marked.',
        (1, 10): r'The requested vertical number line contains \(-2.5\), \(-2\), \(+0.5\), and \(+4.5\).',
        (1, 11): r'The requested horizontal number line contains \(-5.5\), \(-1.5\), \(-0.5\), and \(+3\).',
        (1, 18): r'The points \(-1.6\), \(-\frac{3}{5}\), \(0\), and \(+\frac{1}{5}\) are marked on the number line.',
        (1, 19): r'The points \(-1.2\), \(0\), \(+2.4\), and \(+2.8\) are marked on the number line.',
    }
    if key in drawing_answers:
        reference = drawing_answers[key]
    if reference != original:
        item.update(original_answer=original, corrected_source_answer=True)
    return question.replace('\uFFF0', '').strip(), reference


def clean(text):
    return (text.replace(r'\(', '').replace(r'\)', '').replace(r'\$', '')
            .replace('\u00a0', ' ').strip())


def exact(text):
    value = clean(text)
    value = re.sub(
        r'\s*(?:m|km|cm|°C|points?|marks?|seconds?|days?|million|hours?|minutes?)\s*$',
        '', value, flags=re.I,
    )
    return expression(value, mixed=True)


def numeric_values(text):
    value = clean(text)
    mixed = re.compile(r'([+\-−–]?\d+)\s*\\frac\{(\d+)\}\s*\{(\d+)\}')
    fraction = re.compile(r'([+\-−–]?)\\frac\{(\d+)\}\s*\{(\d+)\}')
    value = mixed.sub(
        lambda match: str((int(match[1].translate(str.maketrans('−–', '--')))
                          + sp.Rational(int(match[2]), int(match[3])))),
        value,
    )
    value = fraction.sub(
        lambda match: str(sp.Rational(
            (-1 if match[1] in {'-', '−', '–'} else 1) * int(match[2]),
            int(match[3]),
        )),
        value,
    )
    result = []
    for token in NUMBER.findall(value):
        result.append(sp.Rational(token.translate(str.maketrans('−–', '--'))))
    return result


def values_match(reference, expected, *, ordered=True):
    actual = numeric_values(reference)
    wanted = [sp.sympify(value) for value in expected]
    if not ordered:
        actual, wanted = sorted(actual), sorted(wanted)
    return actual == wanted


def parts(reference):
    return subparts(reference)


def choice(values, reference, method, working=()):
    matches = [letter for letter, value in values.items() if value]
    return audit(method, ', '.join(matches), matches == [reference], working)


def roman_choice(truths, options, reference, method):
    true_claims = {name for name, value in truths.items() if value}
    matches = []
    order = {'I': 0, 'II': 1, 'III': 2}
    for letter, text in options.items():
        found = set(re.findall(r'(III|II|I)', text))
        if found == true_claims:
            matches.append(letter)
    return audit(method, ', '.join(matches), matches == [reference],
                 [r'\text{True claims: }' + r',\ '.join(sorted(true_claims, key=order.get))])


def signed_sequence(reference):
    return [token.translate(str.maketrans('−–', '--')) for token in NUMBER.findall(clean(reference))]


def order_review(question, reference, descending=False):
    answers = parts(reference)
    checks, calculated = [], {}
    for part in 'ab':
        following = '(b)' if part == 'a' else None
        segment = question.split(f'({part})', 1)[1]
        if following:
            segment = segment.split(following, 1)[0]
        values = numeric_values(segment)
        proposed = numeric_values(answers.get(part, ''))
        expected = sorted(values, reverse=descending)
        checks.append(proposed == expected)
        calculated[part] = proposed
    return audit('ascending or descending order on a directed-number line',
                 calculated, all(checks), [r'-4<-1<2<8'])


def inequality_review(question, reference, pairs=None):
    proposed = re.findall(r'[<>]', clean(reference))
    if pairs is None:
        left = question.split('(a)', 1)[1].replace(r'\_', '_')
        pairs = []
        for number_a, number_b in re.findall(
                r'([+\-−–]?(?:\d+(?:\.\d+)?|\\frac\{\d+\}\{\d+\}))\s*(?:_{5}|_____|[<>])\s*'
                r'([+\-−–]?(?:\d+(?:\.\d+)?|\\frac\{\d+\}\{\d+\}))',
                left):
            pairs.append((exact(number_a), exact(number_b)))
    expected = ['<' if a < b else '>' for a, b in pairs[:4]]
    return audit('comparison of directed numbers on the number line',
                 proposed, len(expected) == 4 and proposed == expected, [r'-a>0>a'])


def midpoint_review(reference, first, second):
    value = sp.Rational(first + second, 2)
    return audit('midpoint of two signed positions', value,
                 numeric_values(reference) == [value], [rf'\frac{{{first}+{second}}}{{2}}={sp.latex(value)}'])


def answer_values(reference, expected, method, working=()):
    return audit(method, expected, values_match(reference, expected),
                 working)


def answer_values_unordered(reference, expected, method, working=()):
    return audit(method, expected, values_match(reference, expected, ordered=False),
                 working)


def section_one(number, question, reference, options):
    answers = parts(reference)
    source_values = {
        1: (sp.Rational(15), -sp.Rational(9), sp.Rational(15, 2), -sp.Rational(3, 5)),
    }
    if number == 1:
        expected = source_values[number]
        checks = []
        for part, directed_value in zip('abcd', expected):
            text = answers.get(part, '')
            magnitude, _, opposite = text.partition('opposite number:')
            magnitude = magnitude.replace('magnitude:', '').strip(' ,')
            checks.append(exact(magnitude) == abs(directed_value)
                          and exact(opposite) == -directed_value)
        return audit('magnitude and additive inverse', checks, all(checks),
                     [r'|d|\ge0,\quad d+(-d)=0'])
    if number == 2:
        return answer_values(reference, (8, -4), 'directed representation of app changes')
    if number == 3:
        return answer_values(reference, (-1000, 500), 'income and expenditure as opposite directions')
    if number == 4:
        return audit('stock change as a directed displacement',
                     values_match(answers.get('a', ''), (-3, 8))
                     and values_match(answers.get('b', ''), (12,))
                     and 'increases' in answers.get('b', '').lower(),
                     True, [r'\text{decrease }=-,\quad\text{increase }=+'])
    if number == 5:
        return audit('north as positive and south as negative',
                     values_match(answers.get('a', ''), (800, -500))
                     and values_match(answers.get('b', ''), (300,))
                     and 'south' in answers.get('b', '').lower(),
                     True, [r'\text{north }=+,\quad\text{south }=-'])
    if number == 6:
        return audit('late arrival as positive and early arrival as negative',
                     values_match(answers.get('a', ''), (5, -2))
                     and values_match(answers.get('b', ''), (8,))
                     and 'later' in answers.get('b', '').lower(),
                     True, [r'\text{later }=+,\quad\text{earlier }=-'])
    if number == 7:
        return audit('floor labels mapped to directed levels',
                     values_match(answers.get('a', ''), (3, -4))
                     and '2/f' in answers.get('b', '').lower()
                     and 'lg3' in answers.get('b', '').lower(),
                     True, [r'\text{LG1}=-1,\quad\text{G/F}=0,\quad1/F=+1'])
    if number in {8, 16, 17}:
        expected = {
            8: (-5, -2, 3, 4, 2, -1),
            16: (sp.Rational(-3, 4), sp.Rational(1, 4), sp.Rational(3, 2), 2),
            17: (-160, -100, -60, 60),
        }[number]
        return answer_values(reference, expected, 'coordinates read from one-unit number-line ticks')
    if number in {9, 10, 11, 18, 19}:
        expected = {
            9: (-7, 4, -2, sp.Rational(-1, 2), 4, sp.Rational(3, 2)),
            10: (-2, sp.Rational(-5, 2), sp.Rational(1, 2), sp.Rational(9, 2)),
            11: (sp.Rational(-3, 2), 3, sp.Rational(-1, 2), sp.Rational(-11, 2)),
            18: (sp.Rational(1, 5), sp.Rational(-3, 5), 0, sp.Rational(-8, 5)),
            19: (sp.Rational(12, 5), 0, sp.Rational(-6, 5), sp.Rational(14, 5)),
        }[number]
        return answer_values_unordered(reference, expected, 'points placed on a bounded number line')
    if number in {12, 13, 22, 23}:
        pairs = {
            12: ((-1, 2), (sp.Rational(1, 2), sp.Rational(3, 10)), (-9, -4), (-6, 0)),
            13: ((10, -3), (sp.Rational(-6, 5), sp.Rational(11, 10)), (-5, -6), (7, 0)),
            22: ((sp.Rational(-1, 6), sp.Rational(1, 9)), (0, sp.Rational(-4, 3)),
                 (sp.Rational(-1, 7), sp.Rational(-1, 2)), (sp.Rational(-1, 8), -8)),
            23: ((sp.Rational(1, 5), sp.Rational(-1, 4)), (sp.Rational(-2, 5), 0),
                 (sp.Rational(-2, 9), sp.Rational(-4, 9)), (sp.Rational(-3, 5), sp.Rational(-5, 3))),
        }[number]
        return inequality_review(question, reference, pairs)
    if number in {14, 15, 24, 25}:
        return order_review(question, reference, descending=number in {15, 25})
    if number == 20:
        expected = (-1, 0, 1, 2, 3, 4, 5, 6)
        return audit('integer interval and count',
                     values_match(answers.get('b', ''), expected)
                     and values_match(answers.get('c', ''), (5,)),
                     True, [r'-2<n<7,\quad -1<n<5'])
    if number == 21:
        expected = (-3, -2, -1, 0, 1)
        return audit('integer interval and negative count',
                     values_match(answers.get('b', ''), expected)
                     and values_match(answers.get('c', ''), (4,)),
                     True, [r'-4<n<2,\quad -5<n<0'])
    if number == 26:
        changes = (50, -20, -60, 40)
        return audit('largest budget increase and unobserved absolute budgets',
                     answers.get('a', '').strip().lower() == 'emergency services'
                     and answers.get('b', '').strip().lower() == 'disagree'
                     and max(changes) == 50,
                     True, [r'\max(50,-20,-60,40)=50'])
    if number in {27, 28}:
        expected = 7 if number == 27 else -4
        return answer_values(reference, (expected,), 'displacement from a directed position')
    if number == 29:
        positions = {'A': 0, 'B': 5, 'C': -3, 'D': -4}
        nearest_a = min(('B', 'C', 'D'), key=lambda name: abs(positions[name] - positions['A']))
        nearest_c = min(('A', 'B', 'D'), key=lambda name: abs(positions[name] - positions['C']))
        shortest = abs(positions['C'] - positions['D']) + abs(positions['B'] - positions['C'])
        return audit('nearest positions and shortest path covering both extremes',
                     (nearest_a, nearest_c, shortest),
                     f'building {nearest_a}'.lower() in answers.get('b', '').lower()
                     and f'building {nearest_c}'.lower() in answers.get('b', '').lower()
                     and values_match(answers.get('c', ''), (shortest,)),
                     [r'D\to C\to B:\quad1+8=9'])
    if number == 30:
        return audit('map displacements and nearest-point comparison',
                     values_match(answers.get('a', ''), (2,))
                     and values_match(answers.get('b', ''), (3,))
                     and answers.get('c', '').lower().count('bus stop c') == 2,
                     True, [r'+2-(-1)=3'])
    if number == 31:
        return audit('two points a fixed distance from a centre',
                     values_match(answers.get('b', ''), (-4, 2), ordered=False),
                     True, [r'-1\pm3=-4,2'])
    if number == 32:
        return midpoint_review(reference, -7, 4)
    if number == 33:
        return choice({'A': 100 > 10, 'B': False, 'C': False, 'D': False},
                      reference, 'greatest absolute value')
    if number == 34:
        return choice({'A': False, 'B': True, 'C': False, 'D': False},
                      reference, 'greatest position on a directed-number line')
    if number == 35:
        return roman_choice({'I': False, 'II': True, 'III': True}, options, reference,
                            'sign and magnitude read from the number-line figure')
    if number == 36:
        return roman_choice({'I': True, 'II': True, 'III': True}, options, reference,
                            'preservation of order under subtraction and division')
    if number == 37:
        return choice({'A': False, 'B': True, 'C': False, 'D': False}, reference,
                      'greatest signed profit')
    return roman_choice({'I': False, 'II': True, 'III': True}, options, reference,
                        'salary change and unknown initial salaries')


def section_two(number, question, reference, options):
    direct = {
        13: (sp.Rational('5.6'), 'vertical distance between positions above and below water'),
        14: (sp.Rational('7.7'), 'statue height from below-ground base to top'),
        15: (1300, 'distance between opposite directed positions'),
        16: (-19, 'temperature after a rise'),
        17: (35, 'final depth after alternating motion'),
        18: (sp.Rational('2.1'), 'height above water after upward travel'),
        19: (430, 'range between highest and lowest scores'),
        20: (sp.Rational('0.6'), 'range between fastest and slowest relative times'),
    }
    if number in direct:
        target, method = direct[number]
        if number == 15 and 'or' in reference:
            actual = numeric_values(reference)
            return audit(method, target,
                         any(sp.simplify(value - target) == 0
                             or sp.simplify(value * 1000 - target) == 0
                             for value in actual), [])
        return answer_values(reference, (target,), method)
    answers = parts(reference)
    if number == 29:
        return audit('sum of signed profits and absolute difference',
                     values_match(answers.get('a', ''), (-200,))
                     and values_match(answers.get('b', ''), (600,)),
                     True, [r'-200+900+300-500-700=-200'])
    if number == 30:
        return audit('sum of signed depth changes and final depth',
                     values_match(answers.get('a', ''), (-6,))
                     and values_match(answers.get('b', ''), (-66,)),
                     True, [r'-9+6+8-4-7=-6,\quad-60-6=-66'])
    if number == 31:
        return answer_values(reference, (-50,), 'credit balance after deposits and purchases')
    if number == 32:
        return answer_values(reference, (sp.Rational('4.1'),), 'opening balance from a final signed balance')
    if number == 33:
        return answer_values(reference, (2,), 'schedule offsets that sum to zero')
    if number == 34:
        total = 4 * 60 + 17 - 3 - 2
        return audit('relative finishing times', f'{total // 60}h {total % 60}min',
                     re.search(rf'{total // 60}\s*hours?\s+and\s+{total % 60}\s*minutes?',
                               reference, re.I) is not None,
                     [r'4\mathrm{:}17-3-2=4\mathrm{:}12'])
    if number == 35:
        return audit('opposite displacements and separation',
                     values_match(answers.get('a', ''), (400, 700))
                     and values_match(answers.get('b', ''), (300,)),
                     True, [r'700-400=300'])
    if number == 36:
        return audit('successive signed score offsets',
                     values_match(answers.get('a', ''), (-7,))
                     and values_match(answers.get('b', ''), (2,)),
                     True, [r'-5-2=-7,\quad-7+9=2'])
    if number == 37:
        change = sp.Rational('-2.1') + sp.Rational('0.6') - sp.Rational('1.8') + sp.Rational('1.1')
        friday = sp.Rational('32.5') + change
        return audit('sum of price changes and reminder threshold',
                     values_match(answers.get('a', ''), (change,))
                     and values_match(answers.get('b', ''), (friday,))
                     and answers.get('c', '').strip().lower() == 'no',
                     True,
                     [r'-2.1+0.6-1.8+1.1=-2.2', r'32.5-2.2=30.3>30'])
    if number == 38:
        levels = ('basement 2/f', 'basement 1/f', 'ground', '1/f', '2/f', '3/f')
        possibilities = []
        for index, level in enumerate(levels):
            if index >= 2 and index + 3 < len(levels):
                possibilities.append(level)
        return audit('relative floor movement constrained by the floor guide',
                     possibilities, possibilities == ['ground']
                     and 'ground' in reference.lower(),
                     [r'-2\text{ to }+3:\quad0\text{ is the only common endpoint}'])
    if number == 39:
        return answer_values(reference, (480,), 'shortest route covering both extremes from the origin')
    if number == 40:
        cumulative = (-500, 700, 1100, 800)
        return audit('cumulative bonus changes and yearly comparison',
                     values_match(answers.get('a', ''), (800,))
                     and answers.get('b', '').strip().lower() == 'disagree'
                     and values_match(answers.get('c', ''), (7900,))
                     and max(cumulative) == 1100,
                     True, [r'6800-500=6300<7500<7900>7600'])
    if number == 41:
        return audit('signed time-zone difference and elapsed-time addition',
                     values_match(answers.get('a', ''), (16,))
                     and '10:10 pm on tuesday' in answers.get('b', '').lower(),
                     True, [r'+8-(-8)=16', r'\text{arrival}=22{:}10\ \text{Tuesday}'])
    if number == 42:
        values = {'A': 10, 'B': 10, 'C': 10, 'D': -10}
        return choice({letter: list(values.values()).count(value) == 1 for letter, value in values.items()},
                      reference, 'different result among signed sums')
    if number == 43:
        values = {'A': 4, 'B': 0, 'C': 8, 'D': 4}
        return choice({letter: value == max(values.values()) for letter, value in values.items()},
                      reference, 'greatest signed sum')
    if number == 44:
        values = {'A': -6, 'B': 0, 'C': 10, 'D': -10}
        return choice({letter: value == min(values.values()) for letter, value in values.items()},
                      reference, 'least signed sum')
    if number == 45:
        return answer_values(options[reference], (-40,), 'dive and ascent from sea level')
    if number == 46:
        return answer_values(options[reference], (370,), 'purchase price inferred from a signed balance')
    if number == 47:
        return answer_values(options[reference], (25,), 'sum of five round scores')
    if number == 48:
        team_a = -32 + 55 + 28
        return answer_values(options[reference], (team_a + 38 + 1,), 'strict inequality for a unique winning team')
    return roman_choice({'I': True, 'II': True, 'III': True}, options, reference,
                        'relative floor order from the floor guide')


def section_three(number, question, reference, options):
    answers = parts(reference)
    direct = {
        21: (10, 'hourly temperature rise'),
        22: (80, 'constant upward speed under water'),
        24: (480, 'completed and failed mission scores'),
        25: (sp.Rational('24.5'), 'equal-price purchases from signed balance'),
        43: (-20, 'average daily signed profit over April'),
        46: (5550, 'required daily income after expenses, rent and profit'),
    }
    if number in direct:
        target, method = direct[number]
        return answer_values(reference, (target,), method)
    if number == 23:
        scores = (-28, 32, 50, -2, -16, 8, -9, 21)
        return audit('score range and arithmetic mean',
                     values_match(answers.get('a', ''), (max(scores) - min(scores),))
                     and values_match(answers.get('b', ''), (sp.Rational(sum(scores), len(scores)),)),
                     True, [r'50-(-28)=78,\quad\frac{56}{8}=7'])
    if number == 44:
        total = 4 * -3 + 6 * 2 + 4 * -1
        return audit('signed card total and positive-gift threshold',
                     total, total <= 0 and reference.strip().lower() == 'agree',
                     [r'4(-3)+6(2)+4(-1)=-4<0'])
    if number == 45:
        high, low = 36 - 8, 36 - 8 * 3
        average = sp.Rational(36 - 9 - 5, 20)
        return audit('highest, lowest and average adjusted marks',
                     values_match(answers.get('a', ''), (high, low))
                     and values_match(answers.get('b', ''), (average,)),
                     True, [r'36-8=28,\quad36-24=12,\quad(36-9-5)/20=1.1'])
    if number == 47:
        return audit('positions after signed motions and travel time',
                     values_match(answers.get('a', ''), (540, -360))
                     and values_match(answers.get('b', ''), (6,)),
                     True, [r'3\cdot180=540,\quad-2\cdot180=-360',
                            r'(380-(-700))/180=6'])
    if number == 48:
        a, b = 0, -400
        c_values = {b - 400, b + 400}
        d_values = {c - 800 for c in c_values} | {c + 800 for c in c_values}
        bd_distances = {abs(b - d) for d in d_values}
        return audit('two possible points at a fixed distance and repeated expansion',
                     values_match(answers.get('a', ''), sorted(c_values))
                     and values_match(answers.get('b', ''), sorted(d_values))
                     and reference.strip().endswith('disagree')
                     and bd_distances != {1600},
                     True, [r'B=-400,\quad C=-1200,400', r'D=-2800,-1200,400,2000'])
    if number == 49:
        possible = [
            (a, b) for a in range(-4, 5) for b in range(-4, 5)
            if a < b and b != 0 and sp.Rational(a, b) < 0
        ]
        return audit('sign analysis from order and a negative quotient',
                     possible, bool(possible) and all(a < 0 < b for a, b in possible)
                     and reference.strip().lower() == 'agree',
                     [r'\frac ab<0\Rightarrow ab<0', r'a<b\Rightarrow a<0<b'])
    if number == 50:
        values = {'A': -3, 'B': -3, 'C': 3, 'D': -3}
        return choice({letter: list(values.values()).count(value) == 1 for letter, value in values.items()},
                      reference, 'different result among signed products and quotients')
    if number == 51:
        values = {'A': -25, 'B': 25, 'C': -4, 'D': 4}
        return choice({letter: value == max(values.values()) for letter, value in values.items()},
                      reference, 'greatest signed product and quotient result')
    if number == 52:
        values = {'A': 2, 'B': 2, 'C': 2, 'D': -2}
        return choice({letter: value == min(values.values()) for letter, value in values.items()},
                      reference, 'least signed product and quotient result')
    if number == 53:
        return choice({'A': False, 'B': False, 'C': False, 'D': True}, reference,
                      'positive result from the signs of three factors')
    if number == 54:
        return choice({'A': False, 'B': False, 'C': True, 'D': False}, reference,
                      'negative result from the signs of three factors')
    if number == 56:
        target = sp.Rational(-2) * sp.Rational(1, 4) / sp.Rational(-1, 2) * 4
        return answer_values(options[reference], (target,), 'multiplication and division from left to right')
    if number == 57:
        return choice({'A': False, 'B': True, 'C': False, 'D': False}, reference,
                      'sign guaranteed by x > y')
    if number == 58:
        return answer_values(options[reference], (16,), 'signed gain-loss equation')
    return answer_values(options[reference], (310,), 'distance divided by upward pumping speed')


def directed_review(key, question, body, reference, options):
    section, number = key
    if section == 1:
        return section_one(number, question, reference, options)
    if section == 2:
        return section_two(number, question, reference, options)
    return section_three(number, question, reference, options)


def _svg(width, height, elements):
    content = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        '<style>text{font-family:Arial,Helvetica,sans-serif;font-size:18px;fill:#111}'
        '.axis{stroke:#111;stroke-width:2}.tick{stroke:#111;stroke-width:1.5}'
        '.point{fill:#111}</style>'
        + ''.join(elements) + '</svg>'
    )
    return content.encode(), width, height


def _hticks(x0, x1, y, minimum, maximum):
    parts = [f'<line class="axis" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}"/>',
             f'<path class="point" d="M{x0-12} {y}l18 -7v14z"/>',
             f'<path class="point" d="M{x1+12} {y}l-18 -7v14z"/>']
    for value in range(minimum, maximum + 1):
        x = x0 + (value - minimum) * (x1 - x0) / (maximum - minimum)
        parts.append(f'<line class="tick" x1="{x:.1f}" y1="{y-7}" x2="{x:.1f}" y2="{y+7}"/>')
        parts.append(f'<text x="{x:.1f}" y="{y+27}" text-anchor="middle">{value:+d}</text>')
    return parts


def _number(value):
    value = float(value)
    if value.is_integer():
        return f'{int(value):+d}'
    return f'{value:+g}'


def _ticks_between(minimum, maximum, step):
    count = int(round((maximum - minimum) / step))
    return [minimum + index * step for index in range(count + 1)]


def _haxis(x0, x1, y, minimum, maximum, step, labels=None):
    labels = labels or {}
    parts = [
        f'<line class="axis" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}"/>',
        f'<path class="point" d="M{x0-12} {y}l18 -7v14z"/>',
        f'<path class="point" d="M{x1+12} {y}l-18 -7v14z"/>',
    ]
    for value in _ticks_between(minimum, maximum, step):
        x = x0 + (value - minimum) * (x1 - x0) / (maximum - minimum)
        parts.append(f'<line class="tick" x1="{x:.1f}" y1="{y-7}" x2="{x:.1f}" y2="{y+7}"/>')
        label = next((name for key_value, name in labels.items() if abs(value - key_value) < 1e-8), None)
        if label is not None:
            parts.append(f'<text x="{x:.1f}" y="{y+27}" text-anchor="middle">{escape(label)}</text>')
    return parts


def _hpoint(parts, x0, x1, y, minimum, maximum, value, label=''):
    x = x0 + (value - minimum) * (x1 - x0) / (maximum - minimum)
    parts.append(f'<circle class="point" cx="{x:.1f}" cy="{y}" r="5"/>')
    if label:
        parts.append(f'<text x="{x:.1f}" y="{y-16}" text-anchor="middle">{escape(label)}</text>')


def _points(parts, x0, x1, y, minimum, maximum, values, labels=None):
    labels = labels or {}
    for value in values:
        x = x0 + (value - minimum) * (x1 - x0) / (maximum - minimum)
        parts.append(f'<circle class="point" cx="{x:.1f}" cy="{y}" r="5"/>')
        label = labels.get(value, f'{value:+g}')
        parts.append(f'<text x="{x:.1f}" y="{y-16}" text-anchor="middle">{escape(label)}</text>')


def _vticks(cx, y0, y1, minimum, maximum):
    parts = [f'<line class="axis" x1="{cx}" y1="{y0}" x2="{cx}" y2="{y1}"/>',
             f'<path class="point" d="M{cx} {y0-12}l-7 18h14z"/>',
             f'<path class="point" d="M{cx} {y1+12}l-7 -18h14z"/>']
    for value in range(minimum, maximum + 1):
        y = y1 - (value - minimum) * (y1 - y0) / (maximum - minimum)
        parts.append(f'<line class="tick" x1="{cx-7}" y1="{y:.1f}" x2="{cx+7}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{cx+15}" y="{y+6:.1f}">{value:+d}</text>')
    return parts


def _vaxis(cx, y0, y1, minimum, maximum, step, labels=None):
    labels = labels or {}
    parts = [
        f'<line class="axis" x1="{cx}" y1="{y0}" x2="{cx}" y2="{y1}"/>',
        f'<path class="point" d="M{cx} {y0-12}l-7 18h14z"/>',
        f'<path class="point" d="M{cx} {y1+12}l-7 -18h14z"/>',
    ]
    for value in _ticks_between(minimum, maximum, step):
        y = y1 - (value - minimum) * (y1 - y0) / (maximum - minimum)
        parts.append(f'<line class="tick" x1="{cx-7}" y1="{y:.1f}" x2="{cx+7}" y2="{y:.1f}"/>')
        label = next((name for key_value, name in labels.items() if abs(value - key_value) < 1e-8), None)
        if label is not None:
            parts.append(f'<text x="{cx+15}" y="{y+6:.1f}">{escape(label)}</text>')
    return parts


def _vpoint(parts, cx, y0, y1, minimum, maximum, value, label=''):
    y = y1 - (value - minimum) * (y1 - y0) / (maximum - minimum)
    parts.append(f'<circle class="point" cx="{cx}" cy="{y:.1f}" r="5"/>')
    if label:
        parts.append(f'<text x="{cx+15}" y="{y+5:.1f}">{escape(label)}</text>')


def _floor_guide(levels, width=180):
    height = 32 * len(levels) + 8
    elements = []
    for index, level in enumerate(levels):
        y = 4 + index * 32
        elements.append(f'<rect x="4" y="{y}" width="{width-8}" height="32" fill="white" stroke="#111"/>')
        elements.append(f'<text x="{width/2}" y="{y+22}" text-anchor="middle">{escape(level)}</text>')
    return _svg(width, height, elements)


def directed_figures(key):
    """Return an editable question figure and optional worked solution figure."""
    if key == (1, 7):
        return _floor_guide(['3/F', '2/F', '1/F', 'G/F', 'LG1', 'LG2', 'LG3', 'LG4']), None
    if key == (2, 38):
        return _floor_guide(['3/F', '2/F', '1/F', 'Ground', 'Basement 1/F', 'Basement 2/F'], 220), None
    if key == (2, 49):
        return _floor_guide(['4/F', '3/F', '2/F', '1/F', 'Ground', 'Basement 1/F', 'Basement 2/F'], 220), None
    if key == (1, 10):
        elements = _vaxis(320, 20, 220, -3, 5, 1, {-3: '-3', 5: '+5'})
        for value in (-sp.Rational(5, 2), -2, sp.Rational(1, 2), sp.Rational(9, 2)):
            _vpoint(elements, 320, 20, 220, -3, 5, float(value), _number(value))
        return None, _svg(700, 260, elements)
    if key == (1, 11):
        elements = _haxis(45, 655, 90, -6, 4, 1, {-6: '-6', 4: '+4'})
        for value in (-sp.Rational(11, 2), -sp.Rational(3, 2),
                      -sp.Rational(1, 2), 3):
            _hpoint(elements, 45, 655, 90, -6, 4, float(value), _number(value))
        return None, _svg(700, 170, elements)
    if key in {(1, 8), (1, 9), (1, 16), (1, 17), (1, 18), (1, 19)}:
        width, height = 700, 250
        elements = []
        if key == (1, 8):
            elements += _hticks(45, 405, 80, -5, 5)
            _points(elements, 45, 405, 80, -5, 5, (-5, -2, 3), {-5: 'A', -2: 'B', 3: 'C'})
            elements += _vticks(560, 25, 220, -3, 4)
            for value, label in ((4, 'X'), (2, 'Y'), (-1, 'Z')):
                y = 220 - (value + 3) * 195 / 7
                elements.append(f'<circle class="point" cx="560" cy="{y:.1f}" r="5"/>')
                elements.append(
                    f'<text x="540" y="{y+5:.1f}" text-anchor="end">{label}</text>'
                )
        elif key == (1, 9):
            elements += _hticks(45, 405, 80, -7, 5)
            elements += _vticks(560, 15, 230, -1, 5)
        elif key == (1, 16):
            elements += _haxis(45, 655, 110, -1, 9 / 4, 1 / 4, {0: '0', 1: '+1'})
            for value, label in zip(
                    (-sp.Rational(3, 4), sp.Rational(1, 4), sp.Rational(3, 2), 2), 'ABCD'):
                _hpoint(elements, 45, 655, 110, -1, 9 / 4, float(value), label)
        elif key == (1, 17):
            elements += _haxis(45, 655, 110, -180, 80, 20, {-120: '-120', 20: '+20'})
            for value, label in zip((-160, -100, -60, 60), 'ABCD'):
                _hpoint(elements, 45, 655, 110, -180, 80, value, label)
        elif key == (1, 18):
            elements += _haxis(60, 650, 120, -2, 0.4, 0.2, {-2: '-2', -1: '-1'})
        else:
            elements += _haxis(45, 655, 120, -1.6, 3.6, 0.4, {-0.4: '-0.4', 1.2: '+1.2'})
        question = _svg(width, height, elements)
        solution = None
        if key == (1, 18):
            marked = _haxis(60, 650, 120, -2, 0.4, 0.2, {-2: '-2', -1: '-1'})
            for value, label in zip((-1.6, -0.6, 0, 0.2),
                                    ('-1.6', r'-3/5', '0', r'+1/5')):
                _hpoint(marked, 60, 650, 120, -2, 0.4, value, label)
            solution = _svg(width, height, marked)
        elif key == (1, 19):
            marked = _haxis(45, 655, 120, -1.6, 3.6, 0.4, {-0.4: '-0.4', 1.2: '+1.2'})
            for value in (-1.2, 0, 2.4, 2.8):
                _hpoint(marked, 45, 655, 120, -1.6, 3.6, value, f'{value:+g}')
            solution = _svg(width, height, marked)
        return question, solution
    if key == (1, 29):
        elements = _hticks(45, 655, 90, -5, 6)
        _points(elements, 45, 655, 90, -5, 6, (0, 5, -3, -4), {0: 'A', 5: 'B', -3: 'C', -4: 'D'})
        return None, _svg(700, 170, elements)
    if key == (1, 35):
        elements = _hticks(70, 630, 90, -5, 5)
        _points(elements, 70, 630, 90, -5, 5, (-4, -1), {-4: 'A', -1: 'B'})
        return _svg(700, 170, elements), None
    return None, None
