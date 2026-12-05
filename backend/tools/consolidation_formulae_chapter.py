"""Audit algebraic fractions and formula manipulation in Math Smart 2A chapter 5."""

from html import escape
import re

import sympy as sp

from .consolidation_latex import ASSET, FORMULA_ERROR
from .consolidation_math_check import (
    algebraically_equal,
    expression,
    subparts,
)


CHAPTER = 'MS2A_conex05'
PENDING_KEYS = {
    (1, 67), (1, 68), (1, 69), (1, 70), (1, 71), (1, 72),
    *((2, number) for number in range(75, 85)),
    *((3, number) for number in range(1, 39)),
    *((4, number) for number in range(47, 67)),
}
TRUE_WORDS = {'agree', 'yes', 'true', '同意', '是', '正確'}
FALSE_WORDS = {'disagree', 'no', 'false', '不同意', '否', '不正確'}
MINUS = str.maketrans({'−': '-', '–': '-', '—': '-'})


def needs_formulae_review(stem, key):
    return stem.startswith(CHAPTER + '_') and key in PENDING_KEYS


def clean_text(text):
    return (
        text.replace(ASSET, '')
        .replace(FORMULA_ERROR, '')
        .replace('\ufff0', '')
        .replace('\ufff1', '')
        .strip()
    )


def formula_source(key, question, reference, item):
    original_question, original_answer = question, reference
    question = clean_text(question)
    reference = clean_text(reference)
    if key == (3, 23):
        # Both editions print +4/3 in the answer line, while the worked
        # substitution independently gives -4/3.
        item.update(original_answer=reference, corrected_source_answer=True)
        reference = r'\(-\frac{4}{3}\)'
    if question != original_question:
        item.update(original_question=original_question, corrected_source_question=True)
    if reference != original_answer and key != (3, 23):
        item.update(original_answer=original_answer, corrected_source_answer=True)
    return question, reference


def clean_options(options):
    return {letter: clean_text(value).rstrip('。.').strip() for letter, value in options.items()}


def _math(latex):
    return r'\(' + latex + r'\)'


def _audit(method, calculated, matched, working=()):
    return (method, str(calculated), bool(matched)), [_math(line) for line in working]


def _normalise(text):
    text = clean_text(text).replace(r'\(', '').replace(r'\)', '')
    text = text.replace(r'\$', '').replace('$', '').translate(MINUS)
    text = re.sub(r'(?<=\d)\s+(?=\d{3}(?:\D|$))', '', text)
    return text.strip().rstrip('。.')


def _number(text):
    text = _normalise(text)
    text = re.sub(
        r'(?i)\s*(?:cm|m|j|km|marks?|hours?)(?:\\textsuperscript\{[23]\})?\s*$',
        '',
        text,
    )
    text = re.sub(r'\s*(?:分|小時|度|朵)\s*$', '', text)
    return expression(text, mixed=True)


def _parts(text):
    return subparts(clean_text(text))


def _numeric_parts(text):
    return {part: _number(value) for part, value in _parts(text).items()}


def _same_parts(reference, expected):
    proposed = _numeric_parts(reference)
    return expected.keys() <= proposed.keys() and all(
        sp.simplify(proposed[part] - value) == 0 for part, value in expected.items()
    )


def _contains_answer(text, answer, *, positive=True):
    normal = _normalise(text).lower()
    if positive:
        return bool(
            re.search(r"(?:increase|increased|增加|増加|上升).*" + str(answer), normal)
            or re.search(str(answer) + r".*(?:increase|increased|增加|増加|上升)", normal)
        )
    return bool(
        re.search(r"(?:decrease|decreased|減少|下降).*" + str(answer), normal)
        or re.search(str(answer) + r".*(?:decrease|decreased|減少|下降)", normal)
    )


def _agreement(text, expected):
    words = set(re.findall(r'[A-Za-z]+|[\u3400-\u9fff]+', _normalise(text).lower()))
    if expected:
        return bool(words & {word.lower() for word in TRUE_WORDS})
    return bool(words & {word.lower() for word in FALSE_WORDS})


def _symbol(text):
    return sp.Symbol(text, real=True)


def _solved_expression(text, variable):
    value = _normalise(text)
    value = re.sub(rf'^\s*{re.escape(variable)}\s*=\s*', '', value)
    value = value.removesuffix(r'\%').strip()
    return expression(value, mixed=True)


def _subject_match(text, variable, equation):
    proposed = _solved_expression(text, variable)
    symbol = _symbol(variable)
    solutions = sp.solve(expression(equation), symbol, dict=True)
    return any(
        algebraically_equal(proposed, solution[symbol])
        for solution in solutions
        if symbol in solution
    ), proposed


def _option_value(text, *, equation=None, variable=None):
    text = _normalise(text)
    if equation and variable:
        symbol = _symbol(variable)
        relation = expression(equation)
        match = re.fullmatch(r'(.+?)=(.+)', text)
        if match:
            candidate = expression(match[0], evaluate=False)
            return candidate
        return expression(text, mixed=True)
    return expression(text, mixed=True)


def _choice_by_value(reference, options, expected):
    values = {}
    for letter, value in options.items():
        try:
            values[letter] = _number(value)
        except (ValueError, TypeError):
            continue
    matched = [letter for letter, value in values.items() if sp.simplify(value - expected) == 0]
    return matched, values


def _choice_by_expression(reference, options, target):
    matched = [
        letter
        for letter, option in options.items()
        if algebraically_equal(expression(_normalise(option), mixed=True), target)
    ]
    return matched


def _math_fragments(text):
    return re.findall(r'\\\((.*?)\\\)', text, re.S)


def _pairs(text, first, second):
    values = []
    for a, b in re.findall(
        rf'{first}\s*=\s*([-−–]?\d+)\s*[,，]\s*{second}\s*=\s*([-−–]?\d+)',
        _normalise(text),
    ):
        values.append((int(a.translate(MINUS)), int(b.translate(MINUS))))
    return list(dict.fromkeys(values))


def _substitution_case(number, reference):
    expected = {
        1: {'': sp.Integer(23)},
        2: {'': sp.Integer(-32)},
        3: {'': sp.Integer(48)},
        4: {'': sp.Integer(576) * sp.pi},
        5: {'': sp.Integer(85)},
        6: {'': sp.Integer(4)},
        7: {'': sp.Integer(46)},
        8: {'': sp.Integer(1000)},
        9: {'': sp.Integer(460) * sp.pi},
        10: {'': sp.Integer(30)},
        11: {'': sp.Rational(15, 2)},
        12: {'': sp.Integer(575)},
        13: {'': sp.Integer(104)},
        14: {'': sp.Integer(240_000)},
        15: {'a': sp.Rational(1, 3), 'b': sp.Integer(8)},
        16: {'': sp.Integer(3)},
        17: {'': sp.Integer(-1)},
        18: {'': sp.Integer(-5)},
        19: {'': sp.Integer(1)},
        20: {'': sp.Integer(5100)},
        21: {'': sp.Integer(-55)},
        22: {'': sp.Integer(5)},
        23: {'': sp.Rational(-4, 3)},
        24: {'': sp.Rational(-9, 4)},
        25: {'a': sp.Rational(114562, 100), 'b': sp.Rational(15, 2)},
        26: {'a': sp.Integer(30), 'b': sp.Integer(10)},
        27: {'a': sp.Integer(7), 'b': sp.Integer(9)},
        28: {'a': sp.Rational(1, 3), 'b': sp.Integer(3)},
        30: {'a': sp.Integer(65), 'b': sp.Integer(62)},
        31: {'a': sp.Integer(729_000)},
        32: {'a': sp.Integer(9200), 'b': sp.Integer(260)},
        33: {'a': sp.Integer(4200), 'b': sp.Integer(75_600)},
    }
    working = {
        1: [r'y=3(5)+8=23'],
        2: [r'y=-5(7)+3=-32'],
        3: [r'E=(3)(4)^2=48'],
        4: [r'A=4\pi(12)^2=576\pi'],
        5: [r'z=6^2+7^2=85'],
        6: [r'z=(3-(-5)+(-10))^2=4'],
        7: [r'y=(-2(6)+3)^2-5(7)=46'],
        8: [r'F=(2)(5)(10)^2=1000'],
        9: [r'A=2\pi(10)^2+2\pi(10)(13)=460\pi'],
        10: [r'S=(-5)(3)+\frac12(10)(3)^2=30'],
        11: [r'S=\frac{\frac12(1-2^4)}{1-2}=\frac{15}{2}'],
        12: [r'A=\frac{(16+30)(25)}2=575'],
        13: [r'A=2(6\cdot5+5\cdot2+6\cdot2)=104'],
        14: [r'E=\frac12(1200)(20)^2=240000'],
        15: [r'P(15)=\frac{2+0.2(15)}{15}=\frac13', r'30P(30)=30\cdot\frac{2+0.2(30)}{30}=8'],
        16: [r'4=\frac12(u+1)(2)\Rightarrow u=3'],
        17: [r'95=3^3+8^2-4z\Rightarrow z=-1'],
        18: [r'\frac1{20}=\frac1u+\frac14\Rightarrow u=-5'],
        19: [r'12\pi=3\pi l+9\pi\Rightarrow l=1'],
        20: [r'20=\frac{34000(3)}A\Rightarrow A=5100'],
        21: [r'9^2=\left(\frac{-2}{2}\right)^2+\left(\frac{-10}{2}\right)^2-F\Rightarrow F=-55'],
        22: [r'\frac{21}{7}=\frac{42}{m+9}\Rightarrow m=5'],
        23: [r'-10=\frac{(5)(4)+5c}{c}\Rightarrow -15c=20\Rightarrow c=-\frac43'],
        24: [r'\frac{3-6}{3+c}=\frac9c\Rightarrow -12c=27\Rightarrow c=-\frac94'],
        25: [r'E=9.8(1.67)(70)=1145.62', r'308.7=9.8(4.2)h\Rightarrow h=7.5'],
        26: [r'150=k+30(4)\Rightarrow k=30', r'330=30+30n\Rightarrow n=10'],
        27: [r'58=k+8.5(6)\Rightarrow k=7', r'83.5=7+8.5s\Rightarrow s=9'],
        28: [r'48\pi=(4)^2\pi(9)k\Rightarrow k=\frac13', r'36\pi=6^2\pi h\left(\frac13\right)\Rightarrow h=3'],
        30: [r'S=\frac{70+60}{2}=65', r'S=\frac{70+4(60)}{1+4}=62'],
        31: [r'90000=90(500)+500x\Rightarrow x=90,\quad x^3=729000'],
        32: [r'13000=k+60(30)+50(40)\Rightarrow k=9200', r'26000-13000=50\Delta m\Rightarrow \Delta m=260'],
        33: [r'75600=1.2c(50-35)\Rightarrow c=4200', r'E=1.2(4200)(35-20)=75600'],
    }
    if number == 29:
        r = sp.Symbol('r', real=True)
        k = sp.Rational(4, 3)
        matched = _normalise(_parts(reference)['a']).replace(r'\(', '').replace(r'\)', '')
        configured = expression(matched, mixed=True) == k
        phrase = _normalise(_parts(reference)['b']).lower()
        larger = bool(
            re.search(r'(?<!\d)8(?!\d)', phrase)
            and not re.search(r'\b(?:two|both)\b|兩個|两个', phrase)
        )
        larger = larger and (k * sp.pi * 8**3 > 2 * k * sp.pi * 6**3)
        return _audit(
            'formula constant and exact volume comparison',
            {'a': k, 'b': 'one radius-8 sphere'},
            configured and larger,
            [r'36\pi=k\pi(3)^3\Rightarrow k=\frac43', r'\frac43\pi(8)^3>\frac83\pi(6)^3'],
        )
    if number == 31:
        semantic = _agreement(_parts(reference)['b'], False)
        return _audit(
            'formula substitution and doubled-side comparison',
            {'a': 729_000, 'b': 'no'},
            sp.simplify(_number(_parts(reference)['a']) - 729_000) == 0 and semantic,
            [
                r'90000=90(500)+500x\Rightarrow x=90,\quad x^3=729000',
                r'C(2x)-2C(x)=2xn\neq0',
            ],
        )
    calculated = expected[number]
    return _audit(
        'formula substitution and equation solving',
        calculated,
        _same_parts(reference, calculated),
        working.get(number, ()),
    )


def _choice_numeric(number, reference, options):
    expected = {34: sp.Rational(11, 2), 35: 8, 36: 16, 37: 8, 38: -9}[number]
    matched, values = _choice_by_value(reference, options, expected)
    working = {
        34: [r'l=\frac{15}{2}-2=\frac{11}{2}'],
        35: [r'n=\frac{7803+37}{5(14)^2}=8'],
        36: [r'a=\frac{2048}{2^7}=16'],
        37: [r'd=\frac{15-3}{5-1}=3,\quad T=5+(2-1)3=8'],
        38: [r'A=\frac{(3x+y)(3x-y)}{3x+y}=3x-y=-9'],
    }[number]
    return _audit('choice by formula evaluation', matched, matched == [reference], working), values


def _transposition_case(number, reference):
    parts = _parts(reference)
    if number == 47:
        ok_x, x_expr = _subject_match(parts['a'], 'x', 'z-(a*x-b*y)/(x+y)')
        ok_y, y_expr = _subject_match(parts['b'], 'y', 'z-(a*x-b*y)/(x+y)')
        return _audit(
            'make each variable the subject',
            {'a': str(x_expr), 'b': str(y_expr)},
            ok_x and ok_y,
            [r'x=\frac{y(z+b)}{a-z}', r'y=\frac{x(a-z)}{z+b}'],
        )
    if number == 48:
        ok_w, w_expr = _subject_match(parts['a'], 'w', '4/v-(5/u-6/w)')
        ok_u, u_expr = _subject_match(parts['b'], 'u', '4/v-(5/u-6/w)')
        return _audit(
            'make each variable the subject of reciprocal fractions',
            {'a': str(w_expr), 'b': str(u_expr)},
            ok_w and ok_u,
            [r'w=\frac{6uv}{5v-4u}', r'u=\frac{5vw}{4w+6v}'],
        )
    if number == 49:
        ok_y, y_expr = _subject_match(parts['a'], 'y', '(x+3)/y-1/(y+2)')
        solved_y = y_expr.subs(_symbol('x'), 3)
        return _audit(
            'rational equation rearrangement and substitution',
            {'a': str(y_expr), 'b': str(solved_y)},
            ok_y and sp.simplify(_number(parts['b']) - solved_y) == 0,
            [r'y=-\frac{2(x+3)}{x+2}', r'x=3\Rightarrow y=-\frac{12}{5}'],
        )
    if number == 50:
        ok_h, h_expr = _subject_match(parts['a'], 'h', 'k-(1/(h*t)+sp.Rational(3,2)*t**2)'.replace('sp.Rational(3,2)', '(3/2)'))
        solved_h = h_expr.subs({_symbol('k'): 3, _symbol('t'): 4})
        return _audit(
            'rearrange a reciprocal formula and substitute',
            {'a': str(h_expr), 'b': str(solved_h)},
            ok_h and sp.simplify(_number(parts['b']) - solved_h) == 0,
            [r'h=\frac{2}{t(2k-3t^2)}', r'k=3,\ t=4\Rightarrow h=-\frac{1}{84}'],
        )
    if number == 51:
        ok_s, s_expr = _subject_match(parts['a'], 's', 'A-(3*s*t+4*c*t**3)')
        solved_s = s_expr.subs({_symbol('A'): 9, _symbol('t'): 2, _symbol('c'): 1})
        return _audit(
            'rearrange a monomial formula and substitute',
            {'a': str(s_expr), 'b': str(solved_s)},
            ok_s and sp.simplify(_number(parts['b']) - solved_s) == 0,
            [r's=\frac{A-4ct^3}{3t}', r'A=9,\ t=2,\ c=1\Rightarrow s=-\frac{23}{6}'],
        )
    if number == 52:
        ok_x, x_expr = _subject_match(parts['a'], 'x', 'y-3*(x-5)/5')
        delta = sp.simplify(x_expr.subs(_symbol('y'), _symbol('y') - 3) - x_expr)
        return _audit(
            'rearrange a linear formula and calculate the change',
            {'a': str(x_expr), 'b': str(delta)},
            ok_x and delta == -5 and _contains_answer(parts['b'], 5, positive=False),
            [r'x=\frac{5y}{3}+5', r'\Delta x=-5'],
        )
    if number == 53:
        ok_k, k_expr = _subject_match(parts['a'], 'k', '(3*h+2*k)-(7*k-8)/3')
        delta = sp.simplify(k_expr.subs(_symbol('h'), _symbol('h') + 2) - k_expr)
        return _audit(
            'rearrange a linear formula and calculate the change',
            {'a': str(k_expr), 'b': str(delta)},
            ok_k and delta == 18 and _contains_answer(parts['b'], 18),
            [r'k=9h+8', r'\Delta k=18'],
        )
    if number == 54:
        ok_y, y_expr = _subject_match(parts['a'], 'y', '9*(7-x-y)-(3*x+y+3)')
        k = _symbol('k')
        old = y_expr.subs(_symbol('x'), k)
        new = y_expr.subs(_symbol('x'), 2 * k)
        percent = sp.factor((new - old) / old * 100)
        proposed_percent = _solved_expression(parts['b'], '')
        return _audit(
            'make y the subject and calculate a symbolic percentage change',
            {'a': str(y_expr), 'b': str(percent)},
            ok_y and algebraically_equal(percent, proposed_percent),
            [r'y=6-\frac{6x}{5}', r'\frac{\Delta y}{y}\times100\%=\frac{100k}{k-5}\%'],
        )
    if number == 55:
        ok_n, n_expr = _subject_match(parts['a'], 'n', '3*(m-n+1)-2*(2*m+n-9)')
        slope = sp.diff(n_expr, _symbol('m'))
        return _audit(
            'rearrange a linear formula and determine monotonic change',
            {'a': str(n_expr), 'b': 'agree'},
            ok_n and slope.is_negative and _agreement(parts['b'], True),
            [r'n=\frac{21-m}{5}', r'\frac{dn}{dm}=-\frac15<0'],
        )
    if number == 56:
        ok_t, t_expr = _subject_match(parts['a'], 't', 'P-(w*t*k-500)/3')
        exact_hours = t_expr.subs({_symbol('k'): 100, _symbol('P'): 5000, _symbol('w'): 15})
        hours = sp.floor(exact_hours + sp.Rational(1, 2))
        return _audit(
            'rearrange a linear formula and evaluate hours',
            {'a': str(t_expr), 'b': str(hours)},
            ok_t and sp.simplify(_number(parts['b']) - hours) == 0,
            [r't=\frac{3P+500}{wk}', r't=\frac{3(5000)+500}{(15)(100)}=10'],
        )
    if number == 57:
        h_value = sp.Integer(85 * 30 - 70 * 30)
        k = _symbol('k')
        c = _symbol('C')
        relation = c - (h_value + 70 * k) / k
        solution = [value[k] for value in sp.solve(relation, k, dict=True) if k in value]
        ok_formula = len(solution) == 1 and _subject_match(parts['b'], 'k', f'C-({h_value}+70*k)/k')[0]
        people = solution[0].subs(c, 115) if solution else None
        return _audit(
            'determine a constant, rearrange and substitute',
            {'a': h_value, 'b': str(solution[0]) if solution else None, 'c': people},
            sp.simplify(_number(parts['a']) - h_value) == 0
            and ok_formula
            and sp.simplify(_number(parts['c']) - people) == 0,
            [r'85=\frac{h+70(30)}{30}\Rightarrow h=450', r'k=\frac{450}{C-70}', r'C=115\Rightarrow k=10'],
        )
    if number == 58:
        k_value = sp.Rational(150)
        r, t, a, c = sp.symbols('r t a C', real=True)
        relation = c - ((17 * r + 21 * t) / (3 * k_value) + 153 * a)
        solutions = sp.solve(relation, r, dict=True)
        roses = solutions[0][r].subs({c: 9314, a: 60, t: 1560}) if solutions else None
        ok_formula = bool(solutions) and _subject_match(
            parts['b'], 'r', 'C-((17*r+21*t)/(3*150)+153*a)',
        )[0]
        return _audit(
            'determine a constant, rearrange and evaluate a linear cost formula',
            {'a': k_value, 'b': str(solutions[0][r]) if solutions else None, 'c': roses},
            sp.simplify(_number(parts['a']) - k_value) == 0
            and ok_formula
            and sp.simplify(_number(parts['c']) - roses) == 0,
            [r'k=150', r'r=\frac{450(C-153a)-21t}{17}', r'r=1620'],
        )
    if number == 59:
        ok_x, x_expr = _subject_match(parts['a'], 'x', '3*x*y-2*x-(5*y-2)')
        pairs = _pairs(parts['b'], 'x', 'y')
        valid = len(pairs) >= 2 and len(set(pairs)) == len(pairs)
        for x_value, y_value in pairs:
            valid = valid and sp.simplify(x_value - x_expr.subs(_symbol('y'), y_value)) == 0
        return _audit(
            'make x the subject and validate two integer pairs',
            {'a': str(x_expr), 'b': pairs},
            ok_x and valid,
            [r'x=\frac{5y-2}{3y-2}', r'(x,y)=(3,1),(2,2)'],
        )
    if number == 60:
        ok_y, y_expr = _subject_match(parts['a'], 'y', 'y*(x**2+9)-(20-6*x*y)')
        positive = sp.simplify(y_expr - 20 / (sp.Symbol('x', real=True) + 3)**2) == 0
        return _audit(
            'rearrange a rational formula and assess a sign claim',
            {'a': str(y_expr), 'b': 'disagree'},
            ok_y and positive and _agreement(parts['b'], False),
            [r'y=\frac{20}{x^2+6x+9}=\frac{20}{(x+3)^2}', r'(x+3)^2\geq0'],
        )
    if number == 61:
        c_value = sp.Integer(20000 - 1200 * 20)
        p, m = sp.symbols('P m', real=True)
        solution = sp.solve(p - (c_value + 1200 * m), m, dict=True)
        m_expr = solution[0][m] if solution else None
        proposed = _subject_match(parts['b'], 'm', 'P-(-4000+1200*m)')[0]
        at_target = m_expr.subs(p, 30000) if m_expr is not None else None
        integral = at_target.is_Integer if at_target is not None else False
        return _audit(
            'rearrange a linear profit formula and assess integral feasibility',
            {'a': c_value, 'b': str(m_expr), 'c': 'disagree'},
            sp.simplify(_number(parts['a']) - c_value) == 0
            and proposed
            and not integral
            and _agreement(parts['c'], False),
            [r'c=20000-1200(20)=-4000', r'm=\frac{P+4000}{1200}', r'P=30000\Rightarrow m=\frac{85}{3}'],
        )
    raise ValueError(number)


def _choice_symbolic(number, body, reference, options):
    if number in {62, 63, 64}:
        variable = {62: 'x', 63: 'b', 64: 'x'}[number]
        equation = {
            62: 'y-(2*x+1)/3+x',
            63: 'a-(5-(2*a+1)/b)',
            64: 'x*y*z-(x*y+y*z+x*z)',
        }[number]
        symbol = _symbol(variable)
        solutions = sp.solve(expression(equation), symbol, dict=True)
        target = solutions[0][symbol] if len(solutions) == 1 and symbol in solutions[0] else None
        matched = _choice_by_expression(reference, options, target) if target is not None else []
        return _audit(
            'choice by rearranging an equation',
            matched,
            matched == [reference],
            [sp.latex(symbol) + '=' + sp.latex(target) if target is not None else ''],
        )
    if number in {65, 66}:
        if number == 65:
            x_expr = 2 * _symbol('y') * (2 - _symbol('n')) / (2 * _symbol('m'))
            delta = sp.simplify(
                x_expr.subs(_symbol('y'), _symbol('y') + 1) - x_expr
            )
            expected_positive, expected_expr = True, delta
            working = [r'x=\frac{(2-n)y}{m},\quad \Delta x=\frac{2-n}{m}']
        else:
            x_expr = (_symbol('y') - _symbol('c')) / _symbol('m')
            delta = sp.simplify(
                x_expr.subs(_symbol('y'), _symbol('y') + 1) - x_expr
            )
            expected_positive, expected_expr = True, delta
            working = [r'x=\frac{y-c}{m},\quad \Delta x=\frac1m']
        matches = []
        for letter, text in options.items():
            normal = _normalise(text)
            positive = bool(re.search(r'increase(?:d)?|增加|増加', normal, re.I))
            negative = bool(re.search(r'decrease(?:d)?|減少', normal, re.I))
            formula = re.sub(
                r'^(?:increased|decreased|increase|decrease|增加|増加|減少)(?:\s+by)?\s*',
                '',
                normal,
                flags=re.I,
            )
            candidate = expression(formula, mixed=True) if formula else None
            if candidate is not None and algebraically_equal(candidate, expected_expr):
                if expected_positive and positive:
                    matches.append(letter)
                if not expected_positive and negative:
                    matches.append(letter)
        return _audit(
            'choice by symbolic change in a formula',
            matches,
            matches == [reference],
            working,
        )
    if number in {71, 72}:
        matches = []
        for letter, option in options.items():
            numerator, denominator = sp.fraction(expression(_normalise(option), mixed=True))
            variables = denominator.free_symbols
            if number == 71:
                if not variables:
                    matches.append(letter)
            else:
                symbols = tuple(sorted(numerator.free_symbols | denominator.free_symbols, key=str))
                common = sp.gcd(sp.Poly(numerator, *symbols), sp.Poly(denominator, *symbols))
                if common.as_expr() != 1:
                    matches.append(letter)
        return _audit(
            'choice by denominator and simplest-form structure',
            matches,
            matches == [reference],
            [r'71:\ \text{denominator must contain a variable}', r'72:\ \mathrm{D}\ \mathrm{has\ a\ common\ factor}'],
        )
    expression_text = _math_fragments(body)
    if number in {79, 80, 81, 82} and expression_text:
        target = expression(expression_text[0].strip().rstrip('='), mixed=True)
        matches = _choice_by_expression(reference, options, target)
        return _audit(
            'choice by exact algebraic-fraction simplification',
            matches,
            matches == [reference],
            [r'\mathrm{simplified\ value}=' + sp.latex(sp.cancel(target))],
        )
    if number == 83:
        matches = [
            letter
            for letter, option in options.items()
            if not algebraically_equal(expression(_normalise(option), mixed=True), sp.Integer(-1))
        ]
        return _audit(
            'choice by testing exact equivalence to minus one',
            matches,
            matches == [reference],
            [r'\mathrm{C}=\frac{-(a-b)^2}{(a+b)^2}\neq-1'],
        )
    if number == 84:
        matches = []
        for letter, option in options.items():
            left, right = map(expression, _normalise(option).split('=', 1))
            if algebraically_equal(left, right):
                matches.append(letter)
        return _audit(
            'choice by testing algebraic identities',
            matches,
            matches == [reference],
            [r'\frac{2}{3x}\div\frac{3}{2x}\times\frac{9}{4x}=\frac1x'],
        )
    raise ValueError(number)


def _simplification_case(number, body, reference):
    parts = _parts(reference)
    fragments = _math_fragments(body)
    if number in {67, 68}:
        if not fragments:
            raise ValueError('missing algebraic fraction')
        actual = expression(fragments[0].strip(), mixed=True)
        proposed = expression(_normalise(parts['']), mixed=True)
        return _audit(
            'exact algebraic-fraction simplification',
            str(sp.cancel(actual)),
            algebraically_equal(actual, proposed),
            [r'\mathrm{simplified}=' + sp.latex(sp.cancel(actual))],
        )
    if number == 69:
        if not fragments:
            raise ValueError('missing the algebraic fraction')
        z = sp.Symbol('z', real=True)
        expanded = sp.expand((z**2 + z - 1)**2)
        fraction = sp.cancel(expression(fragments[-1], mixed=True))
        expected_a = expression(_normalise(parts['a']), mixed=True)
        expected_b = expression(_normalise(parts['b']), mixed=True)
        return _audit(
            'expand and simplify consecutive algebraic fractions',
            {'a': str(expanded), 'b': str(fraction)},
            algebraically_equal(expanded, expected_a) and algebraically_equal(fraction, expected_b),
            [sp.latex(expanded), sp.latex(fraction)],
        )
    if number == 70:
        if not fragments:
            raise ValueError('missing algebraic fraction')
        actual = sp.cancel(expression(fragments[0], mixed=True))
        proposed = expression(_normalise(parts['']), mixed=True)
        return _audit(
            'cancellation after reconstructing a common factor',
            str(actual),
            algebraically_equal(actual, proposed),
            [sp.latex(actual)],
        )
    if number == 75:
        x, y = sp.symbols('x y', real=True)
        expected_factor = expression(_normalise(parts['a']), mixed=True)
        numeric = sp.Rational(16 * 1050**2 - 4 * 100**2, 4 * 2000)
        return _audit(
            'factor a difference of squares and evaluate without a calculator',
            {'a': str(expected_factor), 'b': str(numeric)},
            algebraically_equal(sp.expand(expected_factor), sp.expand(4 * x**2 - y**2))
            and sp.simplify(_number(parts['b']) - numeric) == 0,
            [r'4x^2-y^2=(2x+y)(2x-y)', r'\frac{16(1050)^2-4(100)^2}{4(2000)}=2200'],
        )
    if number == 76:
        x, y = sp.symbols('x y', real=True)
        expected_factor = expression(_normalise(parts['a']), mixed=True)
        source_polynomial = 4 * x**2 - 20 * x + 25 - y**2 + 4 * y - 4
        if not fragments:
            raise ValueError('missing rational expression')
        simplified = sp.cancel(expression(fragments[-1], mixed=True))
        return _audit(
            'grouping into a difference of squares and rational cancellation',
            {'a': str(expected_factor), 'b': str(simplified)},
            algebraically_equal(sp.expand(expected_factor), sp.expand(source_polynomial))
            and sp.simplify(_number(parts['b']) - simplified) == 0,
            [r'(2x-5)^2-(y-2)^2=(2x-y-3)(2x+y-7)', r'\mathrm{simplified}=6'],
        )
    if number in {77, 78}:
        first, second = ('m', 'n') if number == 77 else ('b', 'c')
        pairs = _pairs(parts[''], first, second)
        a, b = sp.symbols(f'{first} {second}', real=True)
        relation = a / (2 * b) - sp.Rational(1, 4) if number == 77 else (b - 1) * (a + 1)
        valid = len(pairs) >= 2 and len(set(pairs)) == len(pairs)
        for first_value, second_value in pairs:
            valid = valid and sp.simplify(relation.subs({a: first_value, b: second_value})) == 0
        return _audit(
            'validate two integer parameter pairs after cancellation',
            pairs,
            valid,
            [
                r'\frac{x}{n}\cdot\frac{m}{y}\div\frac{2x}{y}=\frac{m}{2n}=\frac14'
                if number == 77 else r'(c-1)(b+1)=0',
            ],
        )
    raise ValueError(number)


def formulae_review(key, body, reference, options, language):
    section, number = key
    if section == 3 and 1 <= number <= 33:
        return _substitution_case(number, reference)
    if section == 3 and 34 <= number <= 38:
        return _choice_numeric(number, reference, options)[0]
    if section == 4 and 47 <= number <= 61:
        return _transposition_case(number, reference)
    if ((section == 4 and number in {62, 63, 64, 65, 66})
            or (section == 1 and number in {71, 72})
            or (section == 2 and number in {79, 80, 81, 82, 83, 84})):
        return _choice_symbolic(number, body, reference, options)
    if ((section == 1 and number in {67, 68, 69, 70})
            or (section == 2 and number in {75, 76, 77, 78})):
        return _simplification_case(number, body, reference)
    return None
