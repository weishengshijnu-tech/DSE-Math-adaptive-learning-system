"""Independent checks for divisibility, prime factors, HCF/LCM and arithmetic."""

from math import gcd
import re

import sympy as sp

from .consolidation_math_check import answer_variants, expression, subparts
from .consolidation_polynomial_review import audit

STEM = 'MS1A_conex01_c'
PENDING = (
    {(1, number) for number in (31, 32, 33, 36, 37, 38, 39, 41, 42, 43, 48, 49, 50, 51)}
    | {(2, number) for number in range(1, 43)}
    | {(3, number) for number in (1, 2, 3, 4, 26, 27, 28, 29, 46, 47, 48, 49, 50,
                                  51, 52, 53, 54, 55, 56, 57, 58, 60, 62, 63, 64)}
)

UNIT = re.compile(
    r'\s*(?:kg|cm|mL|L|km/h|呎|塊|件|人|天|盒|支|分鐘|m|km)\s*[。.]?\s*$',
    re.I,
)
ROMAN = re.compile(r'(III|II|I)')


def needs_numeracy_review(stem, key):
    return stem == STEM and key in PENDING


def numeracy_source(key, question, reference, item):
    original = reference
    if key == (2, 7):
        reference = '(a) 12 (b) 10'
    elif key == (2, 8):
        reference = '(a) 15 (b) 18'
    if reference != original:
        item.update(original_answer=original, corrected_source_answer=True)
    return question.replace('\uFFF0', '').strip(), reference


def clean_value(text):
    text = text.replace(r'\(', '').replace(r'\)', '').replace(r'\$', '').strip()
    text = text.replace('H.C.F.', '').replace('L.C.M.', '').strip(' =:：')
    return UNIT.sub('', text).strip().rstrip('。.')


def exact(text):
    return expression(clean_value(text), mixed=True)


def equation_value(text):
    value = clean_value(text)
    sides = [side.strip() for side in value.split('=')]
    if len(sides) > 1:
        values = [exact(side) for side in sides]
        if any(sp.simplify(left - right) != 0 for left, right in zip(values, values[1:])):
            return None, False
        return values[-1], True
    return exact(value), True


def numeric_review(reference, targets, method, working=()):
    answers = subparts(reference)
    if set(answers) != set(targets):
        return audit(method, targets, False, working)
    calculated, checks = {}, []
    for part, text in answers.items():
        value, consistent = equation_value(text)
        if not consistent or not sp.simplify(value - sp.sympify(targets[part])) == 0:
            checks.append(False)
        else:
            checks.append(True)
        calculated[part or 'answer'] = value
    return audit(method, calculated, all(checks), working)


def yes_no(reference, truth, method, working=()):
    expected = 'yes' if truth else 'no'
    answer = reference.strip().rstrip('。.').lower()
    if answer in {'同意', '是', '有'}:
        answer = 'yes'
    elif answer in {'不同意', '否', '沒有', '没有'}:
        answer = 'no'
    return audit(method, expected, answer == expected, working)


def unique_choice(values, reference, method, working=()):
    matches = [letter for letter, value in values.items() if value]
    return audit(method, ', '.join(matches), matches == [reference], working)


def roman_choice(truths, options, reference):
    true_claims = {name for name, value in truths.items() if value}
    matches = []
    for letter, text in options.items():
        if set(ROMAN.findall(text)) == true_claims:
            matches.append(letter)
    return audit('finite divisibility conditions and simultaneous tests',
                 ', '.join(matches), matches == [reference],
                 [r'\text{True claims: }' + r',\ '.join(sorted(true_claims, key=('I', 'II', 'III').index))])


def prime_factors_string(number):
    factors = sorted(sp.factorint(number).items())
    pieces = []
    for prime, power in factors:
        pieces.append(str(prime) if power == 1 else f'{prime}^{{{power}}}')
    return r'\times '.join(pieces)


def expression_answer(text):
    return exact(text.replace(r'\textsuperscript', '^'))


def factor_expression_review(reference, targets, method, working):
    answers = subparts(reference)
    calculated = {}
    checks = []
    for part, target in targets.items():
        proposed = expression_answer(answers.get(part, ''))
        calculated[part] = str(proposed)
        checks.append(sp.simplify(proposed - target) == 0)
    return audit(method, calculated, all(checks), working)


def list_values(text):
    pieces = re.split(r'[，,]\s*', clean_value(text))
    return tuple(exact(piece) for piece in pieces if piece.strip())


def divisor_list_review(reference, numbers, method, working=()):
    values = tuple(list_values(reference))
    expected = tuple(sorted(sp.Integer(value) for value in numbers))
    return audit(method, tuple(map(str, values)), tuple(sorted(values)) == expected, working)


def factorization_equations(text, values):
    pairs = []
    for number, rhs in re.findall(r'(\d+)\s*=\s*([^，,]+)', text):
        pairs.append((int(number), exact(rhs)))
    expected = sorted((number, sp.Integer(number)) for number in values)
    calculated = sorted(pairs)
    checks = [number == int(value) and sp.simplify(value - number) == 0 for number, value in pairs]
    return calculated == expected and all(checks)


def common_divisors(numbers):
    common = set(range(1, min(numbers) + 1))
    for number in numbers:
        common &= {divisor for divisor in range(1, number + 1) if number % divisor == 0}
    return sorted(common)


def extract_labeled_expression(text, label):
    pattern = rf'{label}\.\s*=\s*([0-9\\textsuperscript{{}}^×. ]+?)(?=，|\s+[A-Z]\.|$)'
    match = re.search(pattern, text)
    return exact(match[1]) if match else None


def factor_section_review(number, reference):
    data = {
        17: ((144, 216), [144, 216], None, None),
        18: ((189, 441), [189, 441], None, None),
        19: ((168, 252, 882), [168, 252, 882], None, None),
        20: ((108, 162, 336), None, 6, 9072),
        21: ((175, 375, 625), None, 25, 13125),
        22: ((132, 363, 594), None, 33, 13068),
    }
    numbers, common_numbers, hcf, lcm = data[number]
    answers = subparts(reference)
    checks = [factorization_equations(answers.get('a', ''), numbers)]
    if common_numbers is not None:
        proposed = tuple(sorted(list_values(answers.get('b', ''))))
        expected = tuple(sp.Integer(value) for value in common_divisors(common_numbers))
        checks.append(proposed == expected)
    else:
        calculated_hcf = extract_labeled_expression(answers.get('b', ''), 'H.C.F')
        calculated_lcm = extract_labeled_expression(answers.get('b', ''), 'L.C.M')
        checks.extend((calculated_hcf == hcf, calculated_lcm == lcm))
    working = [
        r',\quad '.join(f'{value}={prime_factors_string(value)}' for value in numbers),
    ]
    return audit('complete prime factorisation and common-factor set', checks, all(checks), working)


def section_one(number, question, reference, options):
    if number == 31:
        values = {
            f'{thousand}0{tens}0'
            for thousand in range(1, 10)
            for tens in range(10)
            if int(f'{thousand}0{tens}0') % 8 == 0
        }
        endings = sorted({value[-3:] for value in values})
        proposed = tuple(part.strip().zfill(3) for part in re.split(r'[，,]', reference))
        return audit('digit constraints and divisibility by 8', endings, proposed == tuple(endings),
                     [r'P=\_\,0\square0,\quad 8\mid P'])
    if number in {32, 33}:
        if number == 32:
            values = [digit for digit in range(10) if (729400 + 10 * digit + 6) % 4 == 0]
            base = 729406
            divisor = 4
        else:
            values = [digit for digit in range(10) if (206750 + 10000 * digit) % 6 == 0]
            base = 206750
            divisor = 6
        proposed = tuple(list_values(reference))
        return audit(f'two- or three-digit divisibility rule for {divisor}',
                     tuple(values), proposed == tuple(sp.Integer(value) for value in values),
                     [rf'{base}+{10 if number == 32 else 10000}A\equiv0\pmod{{{divisor}}}'])
    if number == 36:
        maximum = max(value for value in range(10000, 100000) if value % 6 == 0)
        proposed = exact(reference)
        return audit('largest five-digit multiple of 3 that is even', maximum,
                     proposed == maximum, [r'99996\equiv0\pmod6'])
    if number in {37, 38}:
        if number == 37:
            values = [digit for digit in range(10) if (65000 + 100 * digit) % 8 == 0]
            claim = len(values) == 1 and values == [0]
        else:
            values = [digit for digit in range(10) if (390258 + 1000 * digit) % 9 == 0]
            claim = len(values) == 1 and values == [9]
        return yes_no(reference, claim, 'complete digit enumeration under a divisibility rule',
                      [rf'\text{{permitting digits }}={values}'])
    if number == 39:
        lengths = [count for count in range(1, 10) if int('3' * count) % 9 == 0]
        proposed = re.findall(r'3+', reference.replace(' ', ''))
        values = [len(value) for value in proposed]
        return audit('digit sum for repdigits divisible by 9', values, values == lengths[:2],
                     [r'3n\equiv0\pmod9\Rightarrow9\mid n'])
    if number == 41:
        values = [
            digit for digit in range(10)
            if (650206 + 10 * digit) % 4 == 0 and (650206 + 10 * digit) % 9 == 0
        ]
        return yes_no(reference, not values,
                      'simultaneous divisibility by 4 and 9', [rf'\text{{permitting digits }}={values}'])
    if number == 42:
        values = [
            123000 + 100 * b + 50 + c
            for b in range(10)
            for c in range(10)
            if (123000 + 100 * b + 50 + c) % 6 == 0
            and (123000 + 100 * b + 50 + c) % 8 == 0
        ]
        proposed = tuple(list_values(reference))
        return audit('paired divisibility conditions by complete digit enumeration',
                     tuple(values), proposed == tuple(sp.Integer(value) for value in values),
                     [r'6\mid Y,\quad 8\mid Y'])
    if number == 43:
        candidates = [
            a + b for a in range(100, 1000) if a % 4 == 0
            for b in range(100, 1000) if b % 6 == 0 and a != b and a + b < 1000
        ]
        maximum = max(candidates)
        return audit('maximum sum under divisibility and three-digit constraints', maximum,
                     exact(reference) == maximum, [r'998=104+894'])
    truths = {
        48: {'I': True, 'II': False, 'III': True},
        49: {'I': True, 'II': False, 'III': True},
        50: {'I': True, 'II': True, 'III': True},
        51: {'I': True, 'II': True, 'III': True},
    }
    return roman_choice(truths[number], options, reference)


def section_two(number, question, reference, options):
    if number == 1:
        return factor_expression_review(
            reference, {'a': sp.Integer(3)**2 * 7**4, 'b': sp.Integer(3) * 5**2 * 7**5},
            'prime bases with repeated-factor exponents', [r'3\times3\times7^4=3^2\times7^4'],
        )
    if number == 2:
        answers = subparts(reference)
        checks = {
            'a': answers.get('a', '').strip() == '質數' and sp.isprime(23),
            'b': answers.get('b', '').strip() == '合成數' and not sp.isprime(153),
        }
        return audit('prime test by factorisation', checks, all(checks.values()),
                     [r'23\text{ prime},\quad153=3^2\times17'])
    if number in {3, 4}:
        values = ({'a': 56, 'b': 210} if number == 3 else {'a': 384, 'b': 576})
        return factor_expression_review(
            reference, {part: sp.Integer(value) for part, value in values.items()},
            'prime factorisation by repeated division',
            [rf'{part}={value}={prime_factors_string(value)}' for part, value in values.items()],
        )
    if number in {5, 6}:
        base = 28 if number == 5 else 54
        answers = subparts(reference)
        factor_ok = exact(answers.get('a', '')) == base
        divisors = common_divisors((base,))
        proposed = tuple(sorted(list_values(answers.get('b', ''))))
        return audit('factorisation and exhaustive divisor products', tuple(divisors),
                     factor_ok and proposed == tuple(sp.Integer(value) for value in divisors),
                     [rf'{base}={prime_factors_string(base)}'])
    if number in {7, 8, 9, 10}:
        pairs = {
            7: ((24, 36), (50, 120)),
            8: ((45, 60), (72, 126)),
            9: ((18, 54), (32, 48)),
            10: ((12, 30), (75, 120)),
        }[number]
        operation = gcd if number in {7, 8} else sp.ilcm
        targets = {part: operation(*pair) for part, pair in zip('ab', pairs)}
        return numeric_review(reference, targets, 'HCF or LCM from common prime powers')
    if 11 <= number <= 16:
        groups = {
            11: ((18, 27), (60, 90)),
            12: ((20, 25), (42, 147)),
            13: ((40, 60, 120), (24, 32, 96)),
            14: ((14, 56, 98), (27, 63, 126)),
            15: ((33, 54, 216), (35, 105, 189)),
            16: ((42, 168, 196), (175, 490, 756)),
        }[number]
        operation = gcd if number in {11, 13, 14} else sp.ilcm
        targets = {part: operation(*group) for part, group in zip('ab', groups)}
        return factor_expression_review(reference, targets, 'HCF or LCM expressed in prime powers',
                                        [rf'{part}={targets[part]}={prime_factors_string(int(targets[part]))}'
                                         for part in 'ab'])
    if 17 <= number <= 22:
        return factor_section_review(number, reference)
    if number == 23:
        hcf = 2**2 * 3 * 5
        lcm = 2**3 * 3 * 5**2
        a = 2**2 * 3 * 5**2
        b = hcf * lcm // a
        return audit('HCF-LCM product relation', b, exact(reference) == b,
                     [r'B=\frac{\operatorname{HCF}\cdot\operatorname{LCM}}{A}',
                      rf'B={b}={prime_factors_string(b)}'])
    if number == 24:
        hcf = 2**2 * 5 * 7**2
        lcm = 2**2 * 5**2 * 7**3 * 11
        d = 2**2 * 5**2 * 7**3
        c = hcf * lcm // d
        larger = 'C' if c > d else 'D'
        return audit('HCF-LCM product relation and exact comparison', (c, d),
                     reference.strip().upper().startswith(larger), [rf'C={c}<D={d}'])
    if number == 25:
        side = gcd(30, 24)
        return numeric_review(reference, {'a': side, 'b': 30 * 24 // side**2},
                              'greatest square tile and minimum count')
    if number == 26:
        side = gcd(110, 75)
        return numeric_review(reference, {'': 110 * 75 // side**2},
                              'greatest square sod and minimum count')
    if number == 27:
        return numeric_review(reference, {'': sp.ilcm(16, 28)}, 'simultaneous publication via LCM')
    if number == 28:
        return numeric_review(reference, {'': 2 * sp.ilcm(8, 10)}, 'equal halves and simultaneous grouping')
    if number == 29:
        return numeric_review(reference, {'': sp.ilcm(2, 3, 4, 5, 6, 8, 9, 10)},
                              'least common multiple of all listed divisors')
    if number == 30:
        answers = subparts(reference)
        factor_ok = factorization_equations(answers.get('a', ''), (28, 42))
        return audit('common divisor closure under LCM', factor_ok and sp.ilcm(28, 42) == 84,
                     answers.get('b', '').strip() == '同意',
                     [r'28=2^2\times7,\quad42=2\times3\times7',
                      r'\operatorname{LCM}(28,42)=84'])
    if number == 31:
        side = gcd(450, 300, 250)
        return audit('greatest common edge and half-edge exact fitting',
                     (side, side / 2),
                     exact(subparts(reference)['a']) == side
                     and subparts(reference)['b'].strip() == '可以'
                     and all(value % (side // 2) == 0 for value in (450, 300, 250)),
                     [r'\gcd(450,300,250)=50,\quad25\mid450,300,250'])
    if number == 32:
        value = 3528 // 84
        return audit('prime-exponent differences in HCF and LCM', value,
                     exact(reference) == value, [r'abc=\frac{\operatorname{LCM}}{\operatorname{HCF}}=\frac{3528}{84}=42'])
    if number == 33:
        hcf = 36
        lcm = 7560
        ab = sp.sqrt(hcf)
        cd = lcm // (ab**3)
        prime_pairs = {(2, 3) if ab == 6 else ()}
        cd_pair = (5, 7)
        outputs = set()
        for a, b in prime_pairs:
            for c, d in (cd_pair, cd_pair[::-1]):
                p = a**2 * b**3 * c
                q = a**3 * b**2 * d
                outputs.add(tuple(sorted((p, q))))
        proposed = {
            tuple(sorted(map(int, pair)))
            for pair in re.findall(r'P\s*=\s*(\d+)\s*[，,]\s*Q\s*=\s*(\d+)', reference)
        }
        return audit('enumerated distinct prime assignments from HCF and LCM',
                     sorted(outputs), proposed == outputs,
                     [r'ab=6,\quad cd=35', r'(P,Q)=(540,504),(756,360)'])
    if number == 34:
        return unique_choice(
            {letter: bool(sp.isprime(int(clean_value(value)))) for letter, value in options.items()},
            reference, 'prime test of each choice',
        )
    if number == 35:
        value = sp.Integer(18900)
        return unique_choice(
            {letter: sp.simplify(expression_answer(value_text) - value) == 0
             for letter, value_text in options.items()},
            reference, 'exact match to the prime factorisation of 18900',
            [rf'18900={prime_factors_string(18900)}'],
        )
    if number == 36:
        numbers = (539, 847, 882)
        return unique_choice(
            {letter: all(value % int(clean_value(text)) == 0 for value in numbers)
             for letter, text in options.items()},
            reference, 'common divisor test on all three integers',
        )
    if number == 37:
        target = gcd(189, 294, 378)
        return unique_choice(
            {letter: exact(value) == target for letter, value in options.items()},
            reference, 'HCF by complete prime factorization', [rf'\operatorname{{HCF}}={target}'],
        )
    if number == 38:
        target = sp.ilcm(176, 484, 792)
        return unique_choice(
            {letter: exact(value) == target for letter, value in options.items()},
            reference, 'LCM by complete prime factorization', [rf'\operatorname{{LCM}}={target}'],
        )
    if number == 39:
        targets = (gcd(315, 735), sp.ilcm(315, 735))
        calculated = {}
        for letter, value in options.items():
            pieces = [piece for piece in re.split(r'\t+', value) if piece.strip()]
            calculated[letter] = len(pieces) == 2 and all(
                sp.simplify(exact(piece) - target) == 0 for piece, target in zip(pieces, targets)
            )
        return unique_choice(calculated, reference, 'paired HCF and LCM choice')
    if number in {40, 41}:
        truths = ({'I': True, 'II': True, 'III': False} if number == 40
                  else {'I': True, 'II': True, 'III': False})
        return roman_choice(truths, options, reference)
    minimum = sp.ilcm(8, 9, 15, 24)
    words = {2: '兩位數', 3: '三位數', 4: '四位數', 5: '五位數'}
    return unique_choice(
        {letter: words[len(str(minimum))] in text for letter, text in options.items()},
        reference, 'minimum common multiple and digit count', [rf'\operatorname{{LCM}}={minimum}'],
    )


def arithmetic_targets(number):
    formulas = {
        1: ('9+5', '6+10'), 2: ('28-22', '20-6'), 3: ('12*5', '4*9'), 4: ('50/10', '32/4'),
        26: ('2*5+3', '(6+9)/5'), 27: ('16-(4+7)', '18-2*8'),
        28: ('36/(3*4)', '3*(5+4)'), 29: ('45/9+6', '8*3/2'),
    }
    if number in formulas:
        return dict(zip('ab', map(lambda value: sp.sympify(value), formulas[number])))
    targets = {
        46: {'': sp.Rational('3.2') + 4 * 5},
        47: {'': 6 * sp.Rational('3.5') + 5 * sp.Rational('4.2')},
        48: {'': (8 + 10) / 9},
        49: {'': 50 - 4 * sp.Rational('8.8')},
        52: {'': sp.Rational(42, 147) + sp.Rational(82 - 19, 98)},
        53: {'': (130 + 150) / sp.Rational(240, 60)},
        54: {'': 2 * (56 - 2)},
        55: {'': 1 + 1 + sp.Rational(270 - 126 - 54) / (sp.Rational('0.1') * 60)},
    }
    return targets.get(number)


def section_three(number, question, reference, options):
    targets = arithmetic_targets(number)
    if targets is not None:
        return numeric_review(reference, targets, 'order-of-operations calculation')
    if number == 50:
        return yes_no(reference, 6 * 800 > 12 * 350,
                      'compare total poured volume with total cup capacity',
                      [r'6\cdot800-12\cdot350=600>0'])
    if number == 51:
        return numeric_review(reference, {'': 800 - 50 - 100 - 150},
                              'successive withdrawals from an initial balance')
    if number == 56:
        target = (sp.Rational('5.5') + sp.Rational('1.7')) / sp.Rational('1.2')
        return unique_choice(
            {letter: exact(value) == target for letter, value in options.items()},
            reference, 'evaluation after grouping the sum', [r'\frac{5.5+1.7}{1.2}=6'],
        )
    if number == 57:
        values = {'A': (20 - 2) * 10, 'B': (20 - 10) / 2, 'C': 20 * 2 - 10, 'D': 20 / 10 + 2}
        return unique_choice({letter: value == 5 for letter, value in values.items()},
                             reference, 'order-of-operations interpretation of each sentence')
    if number == 58:
        values = {
            'A': sp.Rational('12.2') - sp.Rational('1.8') * sp.Rational('3.5') + sp.Rational('2.6'),
            'B': sp.Rational('12.2') - sp.Rational('1.8') * sp.Rational('3.5') + sp.Rational('2.6'),
            'C': sp.Rational('12.2') - (sp.Rational('1.8') * sp.Rational('3.5') + sp.Rational('2.6')),
            'D': (sp.Rational('12.2') - sp.Rational('1.8') * sp.Rational('3.5')) + sp.Rational('2.6'),
        }
        counts = {value: list(values.values()).count(value) for value in values.values()}
        return unique_choice({letter: counts[value] == 1 for letter, value in values.items()},
                             reference, 'grouping changes in arithmetic expressions')
    if number in {60, 62}:
        target = (sp.Rational(1, 2) - (sp.Rational(1, 4) + sp.Rational(1, 8))) / sp.Rational(1, 4)
        if number == 62:
            target = 10 / ((sp.Rational(1, 2) + sp.Rational(1, 4)) * sp.Rational(1, 5))
        return unique_choice(
            {letter: exact(value) == target for letter, value in options.items()},
            reference, 'exact fraction and decimal arithmetic', [sp.latex(target)],
        )
    if number == 63:
        target = 5 * 20 + 6 * 10 + 4 * 2 + 7 * sp.Rational(1, 2)
        return unique_choice(
            {letter: exact(value) == target for letter, value in options.items()},
            reference, 'sum of the values of all coins', [r'5\cdot20+6\cdot10+4\cdot2+7\cdot0.5=171.5'],
        )
    target = 1200 // 40 + 1
    return unique_choice(
        {letter: exact(value) == target for letter, value in options.items()},
        reference, 'inclusive endpoint count at regular intervals', [r'1200/40+1=31'],
    )


def numeracy_review(key, question, body, reference, options):
    section, number = key
    if section == 1:
        return section_one(number, question, reference, options)
    if section == 2:
        return section_two(number, question, reference, options)
    return section_three(number, question, reference, options)
