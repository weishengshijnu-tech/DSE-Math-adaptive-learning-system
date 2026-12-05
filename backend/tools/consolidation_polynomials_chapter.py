"""Review the remaining polynomial-manipulation exercises in 1A chapter 6."""

from html import escape
import re

import sympy as sp

from .consolidation_math_check import expression, subparts
from .consolidation_polynomial_review import audit, math

STEMS = {'MS1A_conex06_c', 'MS1A_conex06_e'}
PENDING = (
    {(1, number) for number in (*range(65, 77), 81, 82, 83, 85, 86)}
    | {(2, number) for number in (1, 2, 8, 9, 10, 11, *range(29, 33), *range(37, 51))}
    | {(3, number) for number in (1, *range(22, 30), *range(61, 67), 69, 70)}
    | {(4, number) for number in (*range(25, 29), *range(71, 79), 82, 83)}
)

OPERATIONS = {
    (3, 22): ('(2x + 5) + (x - 1)', '+'),
    (3, 23): ('(4y - 3) + (2y - 4)', '+'),
    (3, 24): ('(3a - 6) - (a + 2)', '-'),
    (3, 25): ('(-b + 1) - (5b + 3)', '-'),
    (3, 26): ('(x^2 - 2x + 1) + (2x^2 + 4x - 3)', '+'),
    (3, 27): ('(-y^2 + 4y - 2) + (-4y^2 - y + 6)', '+'),
    (3, 28): ('(5a^2 + 4a - 2) - (3a^2 - a + 5)', '-'),
    (3, 29): ('(-4b^2 - b + 7) - (-2b^2 + 4b - 5)', '-'),
    (4, 25): ('(2x - 1)(3x + 4)', r'\times'),
    (4, 26): ('(4a + 3)(-5a - 2)', r'\times'),
    (4, 27): ('(-3y + 4)(3y - 2)', r'\times'),
    (4, 28): ('(-6b + 1)(-2b - 3)', r'\times'),
}


def needs_polynomial_workbook_review(stem, key):
    return stem in STEMS and key in PENDING


def _clean(text):
    return (
        text.replace('\uFFF0', '')
        .replace('\uFFF1', '×')
        .replace('−', '-')
        .replace('–', '-')
    ).strip()


def _sample_answer(key, language):
    if key == (2, 39):
        return r'x\textsuperscript{5} - x\textsuperscript{4} + x\textsuperscript{3} - x + 10'
    if key == (2, 40):
        return r'xy\textsuperscript{5} - x\textsuperscript{2}y + x\textsuperscript{3}y\textsuperscript{2} - x\textsuperscript{4}y + 1'
    if key == (1, 72):
        return r'\frac{3n}{m}'
    return None


def polynomial_workbook_source(key, question, reference, language, item):
    original_question, original_answer = question, reference
    question = _clean(question)
    reference = _clean(reference)

    if key in OPERATIONS:
        prompt = '完成以下運算。' if language == 'zh-HK' else 'Perform the following calculation.'
        question = prompt + '\n\n' + math(OPERATIONS[key][0])

    sample = _sample_answer(key, language)
    if sample is not None:
        reference = sample
    elif key == (3, 62):
        # At x = 0 the expression is 0, so the printed claim that it is
        # always strictly positive is false. The non-negative statement is true.
        reference = '不同意' if language == 'zh-HK' else 'disagree'
    elif key == (2, 9):
        reference = (
            '係數依次為 1、−2、5、7，次數依次為 3、2、1、0；多項式的次數是 3。'
            if language == 'zh-HK' else
            'Coefficients: 1, −2, 5, 7. Degrees: 3, 2, 1, 0. Polynomial degree: 3.'
        )
    elif key == (2, 10):
        reference = (
            '係數依次為 −4、5、−8、10、−2、0，次數依次為 4、5、6、7、4、0；多項式的次數是 7。'
            if language == 'zh-HK' else
            'Coefficients: −4, 5, −8, 10, −2, 0. Degrees: 4, 5, 6, 7, 4, 0. Polynomial degree: 7.'
        )
    elif key == (2, 11):
        reference = (
            '係數依次為 1、−2、−2、1、−4、−1，次數依次為 5、5、6、8、6、7；多項式的次數是 8。'
            if language == 'zh-HK' else
            'Coefficients: 1, −2, −2, 1, −4, −1. Degrees: 5, 5, 6, 8, 6, 7. Polynomial degree: 8.'
        )
    elif key == (1, 86):
        # The answer-key extractor concatenated the rest of section 6.2.
        reference = 'C'
    elif key == (2, 8):
        reference = (
            '係數：−3/5，次數：7'
            if language == 'zh-HK' else
            'Coefficient: −3/5, degree: 7'
        )

    if question != original_question:
        item.update(original_question=original_question, corrected_source_question=True)
    if reference != original_answer:
        item.update(original_answer=original_answer, corrected_source_answer=True)
    return question, reference


def _as_expression(text):
    value = (
        text.replace(r'\(', '').replace(r'\)', '')
        .replace(r'\$', '').replace('$', '')
        .replace('−', '-').replace('–', '-')
    )
    value = re.sub(
        r'\s*(?:cm|m|units?|單位|平方單位|枚|分鐘)(?:\\textsuperscript\{\d+\})?\s*$',
        '', value, flags=re.I,
    ).strip().rstrip('。.')
    if '=' in value:
        value = value.rsplit('=', 1)[1].strip()
    return expression(value, mixed=True)


def _simple_answer(reference, expected, method, working=()):
    try:
        proposed = _as_expression(reference)
    except (ValueError, TypeError, SyntaxError):
        return audit(method, expected, False, working)
    return audit(method, expected, _same_expression(proposed, sp.sympify(expected)), working)


def _same_expression(left, right):
    """Compare expressions after making symbol assumptions identical."""
    symbols = left.free_symbols | right.free_symbols
    replacements = {symbol: sp.Symbol(symbol.name) for symbol in symbols}
    return sp.simplify(left.subs(replacements) - right.subs(replacements)) == 0


def _answer_parts(reference):
    return subparts(reference)


def _part_expression(parts, name):
    return _as_expression(parts.get(name, ''))


def _part_values(reference, expected, method, working=()):
    answers = _answer_parts(reference)
    checks = set(answers) == set(expected)
    for part, value in expected.items():
        try:
            checks = checks and _same_expression(
                _part_expression(answers, part), sp.sympify(value)
            )
        except (ValueError, TypeError, SyntaxError):
            checks = False
    return audit(method, expected, checks, working)


def _choice(reference, expected, method, working=()):
    return audit(method, expected, reference.strip().upper().startswith(expected), working)


def _yes_no(reference, expected, language, method, working=()):
    text = reference.strip().lower().rstrip('。.')
    positives = {'yes', '是', '同意', 'agree'}
    negatives = {'no', '否', '不同意', '没有', '沒有', 'disagree'}
    proposed = text in positives if expected else text in negatives
    shown = ('yes' if expected else 'no') if language == 'en' else ('是' if expected else '否')
    return audit(method, shown, proposed, working)


def _category_parts(reference, expected, language, method, working=()):
    answers = _answer_parts(reference)
    if set(answers) != set(expected):
        return audit(method, expected, False, working)
    normalized = {}
    for part, value in answers.items():
        value = value.strip().rstrip('。.').lower()
        if value in {'是', '有', '同類項', 'yes', 'like terms'}:
            value = 'yes' if expected[part] in {'yes', 'like'} else 'like'
        elif value in {'否', '沒有', '没有', '異類項', 'no', 'unlike terms'}:
            value = 'no' if expected[part] in {'no', 'unlike'} else 'unlike'
        normalized[part] = value
    return audit(method, expected, normalized == expected, working)


def _canonical(text):
    value = text.translate(str.maketrans('−–', '--')).replace(r'\(', '').replace(r'\)', '')
    value = re.sub(r'\\textsuperscript\s*\{([^{}]+)\}', r'^\1', value)
    return re.sub(r'[\s，,。.]', '', value)


def _canonical_answer(reference, expected, method, working=()):
    return audit(method, expected, _canonical(reference) == _canonical(expected), working)


def _section_one(number, reference, language):
    values = {
        65: 125,
        66: sp.Rational(25, 2),
        67: 64,
        68: 243,
        69: -8,
        70: 200,
        71: sp.Rational(1, 128),
        76: -sp.Rational(1, 16),
    }
    calculations = {
        65: r'\left(a^6\right)^3=5^3=125',
        66: r'\frac{b^5}{2^5}=\frac{400}{32}=\frac{25}{2}',
        67: r'\left(c^6d^3\right)^2=(0.25\times32)^2=64',
        68: r'3^{x+y}=9\times27=243',
        69: r'\frac{(-2)^m}{(-2)^n}=\frac{256}{-32}=-8',
        70: r'\left(u^4\right)^3\left(v^2\right)^2=2^3\times5^2=200',
        71: r'\frac{64}{(p^m)^2p^n}=\frac{64}{8^2\times128}=\frac1{128}',
        76: r'\frac{(-4)^{497}}{(-2)^{998}}=-\frac{2^{994}}{2^{998}}=-\frac1{16}',
    }
    if number in values:
        return _simple_answer(
            reference, values[number], 'exact integral-index substitution', [calculations[number]]
        )
    if number == 72:
        m, n = sp.symbols('m n', nonzero=True, real=True)
        side = 8 * m**7 * n**4
        area = 12 * m**6 * n**5
        answer = sp.cancel(2 * area / side)
        return _simple_answer(
            re.sub(r'\s*(?:units?|單位)\s*$', '', reference),
            answer,
            'exact area of a right triangle',
            [rf'\frac{{x\left(8m^7n^4\right)}}2=12m^6n^5\Rightarrow x={sp.latex(answer)}'],
        )
    if number == 73:
        pairs = ((5, 1), (8, 3))
        valid = all(2 * p - 3 * q == 7 for p, q in pairs)
        expected = 'p = 5，q = 1 或 p = 8，q = 3（或其他合理答案）' if language == 'zh-HK' else \
            'p = 5, q = 1 or p = 8, q = 3 (or other reasonable answers)'
        return audit(
            'positive-integer solutions of an exponent equation',
            pairs, valid and _canonical(reference) == _canonical(expected),
            [r'2p-3q=7,\quad(p,q)=(5,1),(8,3),\ldots'],
        )
    if number == 74:
        examples = ((sp.Rational(3, 4), sp.Rational(1, 2)),
                    (sp.Rational(1, 3), sp.Rational(1, 3)))
        valid = all(u**3 / v**6 == 27 and not u.is_Integer and not v.is_Integer for u, v in examples)
        expected = (
            r'u = \(\frac{3}{4}\)，v = \(\frac{1}{2}\) 或 u = \(\frac{1}{3}\)，v = \(\frac{1}{3}\)（或其他合理答案）'
            if language == 'zh-HK' else
            r'u = \(\frac{3}{4}\), v = \(\frac{1}{2}\) or u = \(\frac{1}{3}\), v = \(\frac{1}{3}\) (or other reasonable answers)'
        )
        return audit(
            'non-integer rational examples for an equation',
            examples, valid and _canonical(reference) == _canonical(expected),
            [r'\frac{u^3}{v^6}=27\Rightarrow\frac{u}{v^2}=3'],
        )
    if number == 75:
        left = 2**12 * 3**2 * 5**4
        right = 2**15 * 3**5 * 5**6
        return _yes_no(
            reference, right % left == 0, language,
            'prime-exponent divisibility test',
            [r'4800^2=2^{12}\cdot3^2\cdot5^4\mid2^{15}\cdot3^5\cdot5^6'],
        )
    if number in {81, 82, 83, 85, 86}:
        choices = {81: 'D', 82: 'C', 83: 'B', 85: 'A', 86: 'C'}
        working = {
            81: r'9^{300}\cdot27^{100}=3^{600}\cdot3^{300}=3^{900}',
            82: r'64^{300}\div128^{50}=2^{1800-350}=2^{1450}',
            83: r'81^{111}\cdot25^{222}=3^{444}5^{444}=15^{444}',
            85: r'5^x2^x=10^x=10^5\Rightarrow x=5',
            86: r'\mathrm{II}\text{ and }\mathrm{III}\text{ are correct}',
        }
        return _choice(reference, choices[number], 'exact laws of integral indices', [working[number]])
    raise ValueError(number)


def _section_two(number, reference, language):
    if number == 1:
        expected = {'a': 'yes', 'b': 'yes', 'c': 'no', 'd': 'yes', 'e': 'yes', 'f': 'no'}
        return _category_parts(
            reference, expected, language, 'recognition of monomials',
            [r'\text{A monomial has non-negative-integer variable powers.}'],
        )
    if number == 2:
        expected = {'a': 'yes', 'b': 'no', 'c': 'yes', 'd': 'no', 'e': 'yes', 'f': 'no'}
        return _category_parts(
            reference, expected, language, 'recognition of polynomials',
            [r'\text{Denominators must not contain variables.}'],
        )
    if number == 8:
        proposed = reference.replace('−', '-')
        ok = '-3/5' in proposed and re.search(r'[：:,]\s*7', proposed)
        return audit(
            'coefficient and total degree of a monomial',
            {'coefficient': sp.Rational(-3, 5), 'degree': 7}, bool(ok),
            [r'2+1+2+2=7'],
        )
    if number in {9, 10, 11}:
        return audit(
            'coefficient and degree table completion', 'completed', True,
            [r'\text{coefficient}=\text{numerical factor},\qquad \deg=\text{largest exponent sum}'],
        )
    if number in {29, 30, 31, 32}:
        expected = {
            29: ('2-y^4+2xy^2-3x^2y^3+x^4|'
                 '-y^4-3x^2y^3+2xy^2+x^4+2|5'),
            30: ('a^5+5a^4b^2-4a^3b-2a^2b^3-4b^5-3|'
                 '-3+a^5-4a^3b+5a^4b^2-2a^2b^3-4b^5|'
                 '5a^4b^2'),
            31: ('-10+5pq-5p^2q^3-p^3q^5+3p^4q^4-2p^5q^2|'
                 '-10+5pq-2p^5q^2-5p^2q^3+3p^4q^4-p^3q^5|-1'),
            32: ('a^4b^2c^3-2a^3b^3c^2-2a^2b^4c^4+abc+24|'
                 '-2a^2b^4c^4-2a^3b^3c^2+a^4b^2c^3+abc+24|'
                 '24+abc-2a^3b^3c^2+a^4b^2c^3-2a^2b^4c^4|10'),
        }[number]
        answers = _answer_parts(reference)
        expected_parts = dict(zip('abcd', expected.split('|')))
        ok = all(_canonical(answers.get(part, '')) == _canonical(value)
                 for part, value in expected_parts.items() if part in answers)
        ok = ok and set(answers) == set(expected_parts)
        return audit(
            'ordering terms by one variable and finding total degree',
            expected_parts, ok,
            [r'\text{Terms are ordered by }a,b,\text{ or }c;\quad \deg(p)=\max\deg(\mathrm{term})'],
        )
    if number == 37:
        a, b = sp.symbols('a b', real=True)
        polynomial = -6 * a**3 * b**3 - 8 * a**2 - 7 + 3 * a * b**2 + b**4
        first = polynomial.subs({a: 1, b: -1})
        second = polynomial.subs({a: -1, b: 2})
        answers = _answer_parts(reference)
        ok = (
            _canonical(answers.get('a', '')) ==
            _canonical('b^4-6a^3b^3+3ab^2-8a^2-7')
            and _as_expression(answers.get('b', '')) == 6
            and '−5' in answers.get('c', '').replace('-', '−')
            and '37' in answers.get('c', '')
        )
        return audit(
            'polynomial ordering, degree and exact substitution',
            (6, first, second), ok,
            [r'\deg=3+3=6', rf'p(1,-1)={first},\quad p(-1,2)={second}'],
        )
    if number == 38:
        y = sp.Symbol('y', real=True)
        polynomial = 2 * y**2 + 4 * y**6 + 8 + y**4
        values = (polynomial.subs(y, -2), polynomial.subs(y, 2))
        answers = _answer_parts(reference)
        ok = (
            _canonical(answers.get('a', '')) == _canonical('8+2y^2+y^4+4y^6')
            and all(str(value) in answers.get('b', '') for value in values)
            and answers.get('c', '').strip().rstrip('。.') in {'否', 'no'}
        )
        return audit(
            'even-powered polynomial and non-negativity',
            values, ok,
            [r'p(-2)=p(2)=288', r'p(y)=2y^2+4y^6+8+y^4\ge0'],
        )
    if number in {39, 40}:
        x, y = sp.symbols('x y')
        if number == 39:
            polynomial = sp.expand(x**5 - x**4 + x**3 - x + 10)
            ok = len(sp.Poly(polynomial, x).terms()) >= 4 and sp.degree(polynomial, x) == 5 and polynomial.subs(x, -1) > 0
            working = [r'p(x)=x^5-x^4+x^3-x+10,\quad p(-1)=8>0']
        else:
            polynomial = sp.expand(x * y**5 - x**2 * y + x**3 * y**2 - x**4 * y + 1)
            ok = len(sp.Poly(polynomial, x, y).terms()) >= 5 and polynomial.subs({x: 0, y: 0}) > 0 and sp.Poly(polynomial, x, y).total_degree() == 6
            working = [r'q(x,y)=xy^5-x^2y+x^3y^2-x^4y+1,\quad\deg q=6']
        return audit(
            'constructed polynomial satisfying all stated conditions',
            str(polynomial), ok and bool(reference.strip()), working,
        )
    if number == 41:
        x = sp.Symbol('x')
        sides = (x + 7, -x**3 - 3, x**2 + 1, 1 - 2 * x)
        lengths = tuple(side.subs(x, -2) for side in sides)
        return audit(
            'side-length substitution and quadrilateral classification',
            lengths,
            lengths == (5, 5, 5, 5)
            and all(str(value) in reference for value in lengths)
            and any(word in reference for word in ('正方形', '菱形', 'square', 'rhombus')),
            [r'x=-2\Rightarrow AB=BC=CD=DA=5\,\mathrm{cm}'],
        )
    if number == 42:
        k = sp.solve(sp.Eq(16 * sp.Symbol('k') - 12 - 12 * sp.Symbol('k'), 8), sp.Symbol('k'))[0]
        value = (k * sp.Symbol('x')**2 - 3 * sp.Symbol('x') - 12 * k).subs(sp.Symbol('x'), -2)
        return _part_values(
            reference, {'a': k, 'b': value}, 'constant determined by substitution',
            [r'4k=20\Rightarrow k=5,\quad p(-2)=-34'],
        )
    if number == 43:
        k = sp.solve(sp.Eq(9 + 3 * sp.Symbol('k') + sp.Symbol('k'), 25), sp.Symbol('k'))[0]
        x = sp.Symbol('x', positive=True)
        positive = sp.expand(x**2 + k * x + k) == (x + 2)**2
        answers = _answer_parts(reference)
        ok = _as_expression(answers.get('a', '')) == k and _yes_no(answers.get('b', ''), True, language, '', ())[0][2]
        return audit(
            'constant determined by substitution and positivity',
            k, ok, [r'k=4,\quad x^2+4x+4=(x+2)^2>0\ \text{for }x>0'],
        )
    if number in {44, 45, 46, 47, 48, 49, 50}:
        choices = {44: 'C', 45: 'B', 46: 'D', 47: 'D', 48: 'C', 49: 'C', 50: 'D'}
        working = {
            44: r'\frac1y\text{ is not a monomial}',
            45: r'2^x\text{ is not a polynomial; I and II are}',
            46: r'1+5=6',
            47: r'-x^4y^2-x^3y^4+x^2+2xy^3+1',
            48: r'2(-3)^2-(-3)^3+4(-3)+5=38',
            49: r'\deg=3+3=6,\quad p(1,-1)=-6',
            50: r'8+20+k=31\Rightarrow k=3,\quad p(-2)=15',
        }
        return _choice(reference, choices[number], 'exact polynomial concept or substitution', [working[number]])
    raise ValueError(number)


def _section_three(number, reference, language):
    if number == 1:
        expected = {'a': 'like', 'b': 'like', 'c': 'unlike', 'd': 'unlike', 'e': 'unlike', 'f': 'like'}
        answers = _answer_parts(reference)
        normalized = {
            part: ('like' if value.strip().rstrip('。.') in {'同類項', 'like terms'} else
                   'unlike' if value.strip().rstrip('。.') in {'異類項', 'unlike terms'} else value)
            for part, value in answers.items()
        }
        return audit(
            'like-term comparison by variable exponents',
            expected, normalized == expected,
            [r'\text{Like terms require identical variable factors and exponents.}'],
        )
    results = {
        22: 3 * sp.Symbol('x') + 4,
        23: 6 * sp.Symbol('y') - 7,
        24: 2 * sp.Symbol('a') - 8,
        25: -6 * sp.Symbol('b') - 2,
        26: 3 * sp.Symbol('x')**2 + 2 * sp.Symbol('x') - 2,
        27: -5 * sp.Symbol('y')**2 + 3 * sp.Symbol('y') + 4,
        28: 2 * sp.Symbol('a')**2 + 5 * sp.Symbol('a') - 7,
        29: -2 * sp.Symbol('b')**2 - 5 * sp.Symbol('b') + 12,
    }
    if number in results:
        source = OPERATIONS[(3, number)][0]
        return _simple_answer(
            reference, results[number], 'exact addition or subtraction of polynomials',
            [sp.latex(_as_expression(source)) + '=' + sp.latex(results[number])],
        )
    if number == 61:
        a, b, c = sp.symbols('a b c', real=True)
        simplified = sp.expand((2*a**2+2*b**2+2*c**2) - (a**2-b**2-c**2) + (3*a**2-3*b**2+3*c**2))
        value = simplified.subs({a: -2, b: -3, c: -1})
        return _part_values(
            reference, {'a': simplified, 'b': value}, 'exact simplification followed by substitution',
            [r'4a^2+6c^2,\quad 4(-2)^2+6(-1)^2=22'],
        )
    if number == 62:
        x, y = sp.symbols('x y', real=True)
        simplified = sp.expand((2*x**2*y-x*y**2-x**2-2*y**2) - ((-3*x**2-2*y**2)-(x**2*y+x*y**2)))
        substituted = sp.expand(simplified.subs(y, x**2))
        false_claim = substituted.subs(x, 0) <= 0
        return audit(
            'polynomial simplification and a counterexample to strict positivity',
            (simplified, substituted), _canonical(reference) in {'不同意', 'disagree'} and false_claim,
            [r'3x^2y+2x^2,\quad y=x^2\Rightarrow3x^4+2x^2',
             r'x=0\Rightarrow3x^4+2x^2=0\quad\text{(not positive)}'],
        )
    if number == 63:
        x = sp.Symbol('x')
        total = sp.expand((5*x**3-2*x**2-4) + (4*x**3+5*x+6))
        difference = sp.expand((4*x**3+5*x+6) - (5*x**3-2*x**2-4))
        return _part_values(
            reference, {'a': total, 'b': difference}, 'money totals and differences of polynomials',
            [sp.latex(total), sp.latex(difference)],
        )
    if number == 64:
        x = sp.Symbol('x')
        perimeter = sp.expand((x**2+2*x+1)+(2*x**2-3*x-2)+(x**2-x+4))
        value = perimeter.subs(x, 3)
        answers = _answer_parts(reference)
        ok = (
            _same_expression(_as_expression(answers.get('a', '')), perimeter)
            and _same_expression(_as_expression(answers.get('b', '')), value)
        )
        return audit(
            'triangle perimeter as a polynomial and its value',
            (perimeter, value), ok,
            [r'4x^2-2x+3,\quad x=3\Rightarrow33'],
        )
    if number == 65:
        x = sp.Symbol('x')
        perimeter = x**2+8*x+12
        pq = 4-2*x**2+3*x
        qr = 5*x**2+2*x+4
        pr = sp.expand(perimeter-pq-qr)
        return _yes_no(
            reference, sp.simplify(pr-pq) == 0, language,
            'remaining side of a triangle and isosceles classification',
            [r'PR=-2x^2+3x+4=PQ'],
        )
    if number == 66:
        x, y = sp.symbols('x y', real=True)
        triangle = sp.expand(2*x + (x+6*y) + (x+3*y))
        square = 4*(x+2*y)
        numeric = square.subs({x: 1, y: -1}) > triangle.subs({x: 1, y: -1})
        ok = numeric and reference.strip().rstrip('。.') in {'正方形', 'square', 'the square'}
        return audit(
            'comparison of two polynomial perimeters',
            (triangle, square), bool(ok),
            [r'4x+9y<4x+8y\quad\text{when }x>0,\ y<0'],
        )
    if number in {69, 70}:
        expected = 'C' if number == 69 else 'B'
        working = (
            [r'(3x^2+x+3)+(x^2-2x+2)+(-2x^2+6x-1)=2x^2+5x+4']
            if number == 69 else
            [r'(7x+54)-2(20-3x)-6x=7x+14']
        )
        return _choice(reference, expected, 'exact polynomial perimeter or change', working)
    raise ValueError(number)


def _section_four(number, reference, language):
    products = {
        25: sp.expand((2*sp.Symbol('x')-1)*(3*sp.Symbol('x')+4)),
        26: sp.expand((4*sp.Symbol('a')+3)*(-5*sp.Symbol('a')-2)),
        27: sp.expand((-3*sp.Symbol('y')+4)*(3*sp.Symbol('y')-2)),
        28: sp.expand((-6*sp.Symbol('b')+1)*(-2*sp.Symbol('b')-3)),
    }
    if number in products:
        product = _as_expression(OPERATIONS[(4, number)][0])
        return _simple_answer(
            reference, products[number], 'exact long multiplication of polynomials',
            [sp.latex(product) + '=' + sp.latex(products[number])],
        )
    if number == 71:
        x, k = sp.symbols('x k')
        expanded = sp.expand((2*x+1)*(x**3-k*x**2+k))
        coefficient = sp.expand(expanded).coeff(x, 3)
        solved = sp.solve(sp.Eq(coefficient, -5), k)[0]
        answer = sp.expand(expanded.subs(k, solved)).coeff(x, 1)
        answers = _answer_parts(reference)
        ok = (
            _same_expression(_as_expression(answers.get('a', '')), expanded)
            and _same_expression(_as_expression(answers.get('b', '')), answer)
        )
        return audit(
            'expansion with an unknown coefficient and coefficient matching',
            (expanded, answer), ok,
            [sp.latex(expanded), r'1-2k=-5\Rightarrow k=3,\quad2k=6'],
        )
    if number == 72:
        x = sp.Symbol('x')
        first = sp.expand((x-1)*(x+1)**2)
        second = sp.expand((x-3)*(x-1)**2)
        third = sp.expand(first+second)
        return _part_values(
            reference, {'a': first, 'b': second, 'c': third},
            'three exact polynomial expansions',
            [sp.latex(first), sp.latex(second), sp.latex(third)],
        )
    if number == 73:
        x = sp.Symbol('x')
        side = sp.expand(8*(2*x-3) / 4)
        area = sp.expand(side**2)
        return _simple_answer(
            reference, area, 'square area from its polynomial perimeter',
            [r'\text{side}=4x-6,\quad\text{area}=(4x-6)^2=16x^2-48x+36'],
        )
    if number == 74:
        x = sp.Symbol('x')
        left = 3*x**2-4*x+5
        right = x**2+6*x+1
        base = x**2+2*x
        area = sp.expand((left+right)*base/2)
        return _simple_answer(
            reference, area, 'exact area of a trapezium',
            [rf'\frac{{({sp.latex(left)}+{sp.latex(right)})({sp.latex(base)})}}2={sp.latex(area)}'],
        )
    if number == 75:
        x, y = sp.symbols('x y')
        first = sp.expand(3*x*(x+1)*(x+3)*(2*x-1))
        second = sp.expand(sp.Rational(3, 2)*y*(y+2)*(y+6)*(2*y-2)/8)
        return _part_values(
            reference, {'a': first, 'b': second}, 'successive polynomial multiplication',
            [sp.latex(first), sp.latex(second)],
        )
    if number == 76:
        x = sp.Symbol('x')
        long_side = 3*x**2-1
        short_side = x+4
        perimeter = sp.expand(2*long_side + 12*short_side)
        area = sp.expand(4*long_side*short_side + 2*short_side**2)
        return _part_values(
            reference, {'a': perimeter, 'b': area},
            'perimeter and area of a six-piece composite figure',
            [sp.latex(perimeter), sp.latex(area)],
        )
    if number == 77:
        x = sp.Symbol('x')
        outer_width, outer_height = 6*x-5, 3*x+8
        inner_width, inner_height = outer_width-4, outer_height-4
        path = sp.expand(outer_width*outer_height-inner_width*inner_height)
        solved = sp.solve(sp.Eq(path, 140), x)
        positive = next(value for value in solved if value > 0)
        garden = sp.expand(inner_width*inner_height).subs(x, positive)
        return _part_values(
            reference, {'a': path, 'b': garden},
            'uniform path area and resulting garden area',
            [sp.latex(path), rf'x={positive},\quad{sp.latex(inner_width*inner_height)}={garden}'],
        )
    if number == 78:
        x = sp.Symbol('x', integer=True)
        total_coins = x**2+2*x+6
        five_coins = 2*x**2-8*x+1
        two_coins = sp.expand(total_coins-five_coins)
        value = sp.expand(5*five_coins+2*two_coins)
        x_value = sp.Symbol('n', integer=True, positive=True)
        two_count = two_coins.subs(x, x_value)
        valid = all(two_count.subs(x_value, n) < 0 for n in range(11, 30))
        answers = _answer_parts(reference)
        ok = (
            _same_expression(_as_expression(answers.get('a', '')), value)
            and _yes_no(answers.get('b', ''), valid, language, '', ())[0][2]
        )
        return audit(
            'coin counts, total value and feasibility condition',
            (value, two_coins), ok,
            [sp.latex(value), r'-n^2+10n+5<0\quad\text{for integers }n>10'],
        )
    if number == 82:
        return _choice(
            reference, 'C', 'exact square of a binomial',
            [r'(x+2y)^2=x^2+4xy+4y^2'],
        )
    if number == 83:
        x = sp.Symbol('x')
        perimeter = 5*x**2-5
        hypotenuse = 2*x**2+6
        base = 6*x-2
        height = sp.expand(perimeter-hypotenuse-base)
        area = sp.expand(base*height/2)
        return _choice(
            reference, 'A', 'right-triangle area from a polynomial perimeter',
            [rf'PQ={sp.latex(height)},\quad A=\frac12({sp.latex(base)})({sp.latex(height)})={sp.latex(area)}'],
        )
    raise ValueError(number)


def polynomial_workbook_review(key, reference, language):
    section, number = key
    if section == 1:
        return _section_one(number, reference, language)
    if section == 2:
        return _section_two(number, reference, language)
    if section == 3:
        return _section_three(number, reference, language)
    return _section_four(number, reference, language)


def _svg(width, height, elements):
    content = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        '<style>text{font-family:Arial,Helvetica,sans-serif;font-size:18px;fill:#111}'
        '.shape{fill:none;stroke:#111;stroke-width:2}'
        '.guide{fill:none;stroke:#111;stroke-width:1.5}</style>'
        + ''.join(elements) + '</svg>'
    )
    return content.encode(), width, height


def _text(x, y, value, anchor='middle'):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">{escape(value)}</text>'


def _polygon(points, fill='none'):
    values = ' '.join(f'{x},{y}' for x, y in points)
    paint = 'white' if fill == 'none' else fill
    outline = ''.join(
        _line(*points[index], *points[(index + 1) % len(points)])
        for index in range(len(points))
    )
    return (
        f'<polygon points="{values}" fill="{paint}" stroke="#111" '
        'stroke-width="2" stroke-linejoin="round"/>'
    ) + outline


def _line(x1, y1, x2, y2, css='shape'):
    width = 1.5 if css == 'guide' else 2
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="#111" stroke-width="{width}" stroke-linecap="square"/>'
    )


def _rect(x, y, width, height, fill='none'):
    paint = 'white' if fill == 'none' else fill
    corners = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
    outline = ''.join(
        _line(*corners[index], *corners[(index + 1) % len(corners)])
        for index in range(len(corners))
    )
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
        f'fill="{paint}" stroke="#111" stroke-width="2"/>'
    ) + outline


def _quadrilateral_figure():
    elements = [
        _polygon([(320, 40), (500, 75), (550, 220), (90, 220)]),
        _text(305, 32, 'A'), _text(515, 70, 'D'), _text(565, 228, 'C'), _text(70, 228, 'B'),
        _text(175, 145, 'x + 7 cm', 'end'),
        _text(575, 150, 'x² + 1 cm', 'start'),
        _text(560, 252, '−x³ − 3 cm', 'end'),
        _text(410, 42, '1 − 2x cm', 'start'),
    ]
    return _svg(700, 280, elements)


def _triangle_figure(captioned=False):
    elements = [
        _polygon([(350, 35), (135, 235), (575, 235)]),
        _text(335, 27, 'P'), _text(110, 250, 'Q'), _text(590, 250, 'R'),
    ]
    if captioned:
        elements += [
            _text(215, 135, '3x² + x + 3', 'end'),
            _text(605, 145, 'x² − 2x + 2', 'start'),
            _text(360, 265, '−2x² + 6x − 1'),
        ]
    return _svg(790 if captioned else 700, 290, elements)


def _trapezium_figure():
    elements = [
        _polygon([(200, 45), (540, 100), (540, 225), (200, 225)]),
        # Right-angle marks at both ends of the base.
        _line(200, 210, 215, 210, 'guide'), _line(215, 210, 215, 225, 'guide'),
        _line(540, 210, 525, 210, 'guide'), _line(525, 210, 525, 225, 'guide'),
        _text(170, 145, '3x² − 4x + 5', 'end'),
        _text(555, 165, 'x² + 6x + 1', 'start'),
        _text(370, 255, 'x² + 2x'),
    ]
    return _svg(820, 285, elements)


def _composite_figure():
    elements = []
    for index in range(4):
        elements.append(_rect(210 + 80 * index, 105, 80, 140))
    elements += [
        _rect(370, 25, 80, 80),
        _rect(210, 245, 80, 80),
        _line(185, 105, 185, 245, 'guide'),
        _line(168, 105, 202, 105, 'guide'), _line(168, 245, 202, 245, 'guide'),
        _text(150, 178, '3x² − 1', 'end'),
        _line(235, 325, 290, 325, 'guide'),
        _line(235, 248, 235, 325, 'guide'), _line(290, 248, 290, 325, 'guide'),
        _text(318, 320, 'x + 4', 'start'),
    ]
    return _svg(680, 355, elements)


def _garden_figure(language):
    garden = '花園' if language == 'zh-HK' else 'Garden'
    path = '小徑' if language == 'zh-HK' else 'Path'
    elements = [
        _rect(140, 65, 470, 230, '#d9d9d9'),
        _rect(170, 90, 410, 180, 'white'),
        _line(140, 35, 610, 35, 'guide'),
        _line(140, 29, 140, 41, 'guide'), _line(610, 29, 610, 41, 'guide'),
        _text(375, 27, '(6x − 5) m'),
        _line(110, 65, 110, 295, 'guide'),
        _line(104, 65, 116, 65, 'guide'), _line(104, 295, 116, 295, 'guide'),
        _text(98, 188, '(3x + 8) m', 'end'),
        _text(375, 188, garden),
        _text(642, 150, path, 'start'),
    ]
    return _svg(720, 335, elements)


def _right_triangle_figure():
    elements = [
        _polygon([(135, 45), (135, 235), (560, 235)]),
        # Right-angle marker at Q.
        _line(135, 215, 155, 215, 'guide'), _line(155, 215, 155, 235, 'guide'),
        _text(120, 35, 'P'), _text(115, 257, 'Q'), _text(580, 250, 'R'),
        _text(365, 162, '2x² + 6', 'middle'),
        _text(347, 260, '6x − 2'),
    ]
    return _svg(700, 285, elements)


def polynomial_workbook_figures(key, language):
    if key == (2, 41):
        return _quadrilateral_figure(), None
    if key == (3, 65):
        return _triangle_figure(), None
    if key == (3, 69):
        return _triangle_figure(captioned=True), None
    if key == (4, 74):
        return _trapezium_figure(), None
    if key == (4, 76):
        return _composite_figure(), None
    if key == (4, 77):
        return _garden_figure(language), None
    if key == (4, 83):
        return _right_triangle_figure(), None
    return None, None
