"""Independently check the trigonometry workbook's degree measures and identities."""

import re
from string import ascii_uppercase

import sympy as sp

from .consolidation_math_check import answer_variants, expand_tex, expression, round_significant, subparts

HALF_ANGLE = sp.Symbol('t', positive=True)
SIN_THETA = 2 * HALF_ANGLE / (1 + HALF_ANGLE**2)
COS_THETA = (1 - HALF_ANGLE**2) / (1 + HALF_ANGLE**2)
FUNCTIONS = {'sin': sp.sin, 'cos': sp.cos, 'tan': sp.tan}
INVERSES = {'sin': sp.asin, 'cos': sp.acos, 'tan': sp.atan}
FUNCTION = re.compile(r'\\?(sin|cos|tan)(?:\*\*\((\d+)\)|\*\*(\d+))?(\([^()]+\)|θ|\d+(?:\.\d+)?)')
ANGLE_EXPRESSION = re.compile(r'\\?(sin|cos|tan)(θ|\([^()]+\))')


def degree_source(text):
    text = re.sub(r'\^\s*\{?\\circ\}?', '°', text)
    return expand_tex(text.replace(r'\theta', 'θ').strip().rstrip('。.'))


def exact_degree_function(function, angle):
    if angle.is_Rational and 45 < angle < 90:
        complement = (90 - angle) * sp.pi / 180
        if function == 'tan':
            return 1 / sp.tan(complement)
        return (sp.cos if function == 'sin' else sp.sin)(complement)
    return FUNCTIONS[function](angle * sp.pi / 180)


def trig_expression(text, parameters=()):
    prepared = degree_source(text)
    values = {}
    names = [name for name in ascii_uppercase if name not in {symbol.name for symbol in parameters}]

    def substitute(match):
        function, grouped_power, power, argument = match.groups()
        exponent = int(grouped_power or power or 1)
        if exponent > 10 or len(values) >= len(names):
            raise ValueError('unsupported trigonometric expression')
        name = names[len(values)]
        angle = expression(argument.replace('θ', 'x'))
        formal_angle = sp.Symbol('x', real=True)
        if angle.has(formal_angle):
            if angle == formal_angle:
                sine, cosine = SIN_THETA, COS_THETA
            elif angle == 90 - formal_angle:
                sine, cosine = COS_THETA, SIN_THETA
            else:
                raise ValueError('unsupported symbolic angle argument')
            trig_value = {'sin': sine, 'cos': cosine, 'tan': sine / cosine}[function]
        else:
            if not angle.is_Rational:
                raise ValueError('expected a rational angle measure')
            trig_value = exact_degree_function(function, angle)
        values[sp.Symbol(name, real=True)] = trig_value**exponent
        return name

    stripped = FUNCTION.sub(substitute, prepared)
    result = expression(stripped)
    if result.free_symbols - values.keys() - set(parameters):
        raise ValueError('unknown variable in trigonometric exercise')
    reduced = sp.cancel(result.xreplace(values))
    if reduced.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
        raise ValueError('undefined trigonometric expression')
    return reduced


def isolated_angle(task):
    """Isolate one linear trig term and apply the unique acute-argument inverse."""
    task = degree_source(task)
    if task.count('=') != 1:
        return None
    occurrences = list(ANGLE_EXPRESSION.finditer(task))
    unknown = [m for m in occurrences if 'θ' in m[2]]
    if len(unknown) != 1:
        return None
    term, = unknown
    name, raw_argument = term.groups()
    edited = task[:term.start()] + 'Z' + task[term.end():]
    z = sp.Symbol('Z', real=True)
    lhs, rhs = (trig_expression(side, (z,)) for side in edited.split('='))
    numerator, denominator = sp.fraction(sp.cancel(lhs - rhs))
    relation = sp.Poly(numerator, z)
    if relation.degree() != 1:
        return None
    coefficient, constant = relation.all_coeffs()
    ratio = sp.simplify(-constant / coefficient)
    if not ratio.is_real or denominator.subs(z, ratio) == 0:
        return None
    x = sp.Symbol('x', real=True)
    angle = sp.Poly(expression(raw_argument.replace('θ', 'x')), x)
    if angle.degree() != 1:
        return None
    slope, base = angle.all_coeffs()
    minimum, maximum = sorted((base, slope * 90 + base))
    # The full allowed range for θ must map into a monotonic branch.
    low, high = (0, 180) if name == 'cos' else (-90, 90)
    if minimum < low or maximum > high or (name != 'tan' and abs(ratio) > 1):
        return None
    result = sp.simplify((180 * INVERSES[name](ratio) / sp.pi - base) / slope)
    return result if 0 < result < 90 else None


def paired_angle(task):
    normalized = degree_source(task)
    name_and_angle = r'\\?(sin|cos|tan)(θ|\([^()]+\)|\d+(?:\.\d+)?)'
    complement = re.fullmatch(name_and_angle + '=' + name_and_angle, normalized)
    product = re.fullmatch(r'\\?tan(θ|\([^()]+\)|\d+(?:\.\d+)?)\*?\\?tan(θ|\([^()]+\)|\d+(?:\.\d+)?)=1', normalized)
    if complement and {complement[1], complement[3]} == {'sin', 'cos'}:
        raw_angles = complement[2], complement[4]
    elif product:
        raw_angles = product.groups()
    else:
        return None
    x = sp.Symbol('x', real=True)
    a, b = (expression(raw.replace('θ', 'x')) for raw in raw_angles)
    if any(not term.is_polynomial(x) or sp.degree(term, x) > 1 for term in (a, b)):
        return None
    if complement:
        sine_angle, cosine_angle = (a, b) if complement[1] == 'sin' else (b, a)
        # cos(cosine_angle) = cos(90 - sine_angle) on the decreasing branch.
        if any(not 0 <= term.subs(x, point) <= 180
               for term in (cosine_angle, 90 - sine_angle) for point in (0, 90)):
            return None
        sums = (90,)
    else:
        # tan(a)tan(b) = 1 precisely when cos(a+b) = 0 and both tangents exist.
        low, high = sorted((a.subs(x, 0) + b.subs(x, 0), a.subs(x, 90) + b.subs(x, 90)))
        sums = [90 + 180 * n for n in range(sp.ceiling((low - 90) / 180), sp.floor((high - 90) / 180) + 1)]
    slope = (a + b).coeff(x)
    if not slope:
        return None
    candidates = [(value - (a + b).subs(x, 0)) / slope for value in sums]
    solutions = [value for value in candidates if 0 < value < 90 and
                 (not product or all((term.subs(x, value) - 90) % 180 != 0 for term in (a, b)))]
    return solutions[0] if len(solutions) == 1 else None


def trig_equal(left, right):
    difference = sp.cancel(left - right)
    return difference == 0 or (difference.has(sp.sin, sp.cos, sp.tan) and sp.trigsimp(difference) == 0)


def trig_proof(stem, body, language):
    heading = stem.split('\n', 1)[0]
    intro = '設 ' if language == 'zh-HK' else 'Let '
    explanation = intro + r'\(t=\tan\frac{\theta}{2}\)' + ('，則' if language == 'zh-HK' else '.')
    explanation += '\n' + (r'\(\sin\theta=\frac{2t}{1+t^2},\quad\cos\theta=\frac{1-t^2}{1+t^2}\)')
    if not re.search(r'^prove each of the following identities|^證明以下各?恆等式', heading, re.I):
        constant = re.fullmatch(r'prove that the value of (.+?) is a constant for all acute angles? θ[.]?'
                                r'|證明對於任何銳角θ[，,]\s*(.+?)的值都是一個常數[。.]?', body, re.I | re.S)
        if not constant:
            return None
        result = trig_expression(constant[1] or constant[2])
        return result.is_number, explanation + '\n' + r'\(' + sp.latex(result) + r'\)'
    sides = re.split(r'≡|\\equiv\b', body.replace(r'\(', '').replace(r'\)', ''))
    if len(sides) != 2:
        return None
    left, right = map(trig_expression, sides)
    verified = trig_equal(left, right)
    if not verified:
        return False, sp.latex(left) + r'\ne ' + sp.latex(right)
    explanation += '\n' + r'\(\mathrm{LHS}=\mathrm{RHS}=' + sp.latex(left) + r'\)'
    return verified, explanation


def check_trigonometry(stem, body, reference, options=None):
    heading = stem.split('\n', 1)[0]
    if options:
        identity = re.search(r'which of the following is an identity|(?:以下|下列)何者是恆等式'
                             r'|^if 0° < θ < 90°, which of the following must be true\??$'
                             r'|^若0° < θ < 90°，下列何者必為正確？$', stem, re.I)
        if identity:
            def matches(value):
                lhs, rhs = map(trig_expression, re.split(r'[=≡]', value))
                return trig_equal(lhs, rhs)
        elif stem.strip().endswith('='):
            target = trig_expression(stem.strip()[:-1])
            def matches(value):
                return trig_equal(trig_expression(value), target)
        else:
            return None
        choices = [letter for letter, value in options.items() if matches(value)]
        return 'choice by degree trigonometry', ', '.join(choices), choices == [reference]
    find_value = re.search(r'find the value of each of the following|求以下各(?:數式|題)的值', heading, re.I)
    simplify = re.search(r'simplify each of the following expressions|化簡以下各(?:數式|式)', heading, re.I)
    angle = re.search(r'find θ[. ]|求θ', heading, re.I)
    express = re.fullmatch(r'express (.+?) in terms of tan θ[.]?|以tan θ表示\s*(.+?)[。.]?', body, re.I | re.S)
    if express:
        value = trig_expression(express[1] or express[2])
        matches = all(trig_equal(value, trig_expression(answer)) and not re.search(r'sin|cos', answer)
                      for answer in answer_variants(reference))
        return 'rewrite in terms of tangent', str(value), matches
    if not (find_value or simplify or angle):
        return None
    calculator = bool(re.search(r'calculator|計算機', heading, re.I))
    tasks, answers = subparts(body), subparts(reference)
    if tasks.keys() != answers.keys():
        return None
    results, verified = [], []
    for part, task in tasks.items():
        value = (isolated_angle(task) or paired_angle(task)) if angle else trig_expression(task)
        if value is None or (find_value or angle) and not value.is_number:
            return None
        if calculator:
            value = round_significant(value, 3)
        proposed = [trig_expression(answer) for answer in answer_variants(answers[part])]
        verified.extend(trig_equal(value, answer) for answer in proposed)
        results.append(str(sp.trigsimp(value) if value.has(sp.sin, sp.cos, sp.tan) else value))
    method = ('degree inverse trigonometry' if angle else 'degree calculation' if find_value
              else 'trigonometric identity with half-angle substitution')
    return method, ', '.join(results), all(verified)
