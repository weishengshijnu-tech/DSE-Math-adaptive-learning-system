"""Check ratio exercises using common units and exact proportional relationships."""

from math import gcd, lcm
import re

from sympy import Matrix, linear_eq_to_matrix
from sympy.solvers.solveset import NonlinearError

from .consolidation_math_check import expression, linear_equation, subparts

UNITS = {
    'km': ('length', 1_000_000), 'm': ('length', 1000), 'cm': ('length', 10), 'mm': ('length', 1),
    'kg': ('mass', 1000), 'g': ('mass', 1), 'L': ('volume', 1000), 'mL': ('volume', 1),
    'h': ('time', 3600), '小時': ('time', 3600), 'min': ('time', 60), '分鐘': ('time', 60),
    's': ('time', 1), '秒': ('time', 1),
}
UNIT_SUFFIX = re.compile(r'\s*(' + '|'.join(sorted(UNITS, key=len, reverse=True)) + r')$')
RATIO_SEPARATOR = re.compile(r'\s*[:：︰]\s*')


def measured_value(text):
    text = text.strip()
    suffix = UNIT_SUFFIX.search(text)
    if suffix is None:
        return expression(text), None
    kind, scale = UNITS[suffix[1]]
    return expression(text[:suffix.start()]) * scale, kind


def reduced_ratio(values):
    if not all(value.is_Rational and value.is_positive for value in values):
        raise ValueError('expected positive rational ratio terms')
    common = lcm(*(int(value.q) for value in values))
    integers = [int(common * value) for value in values]
    divisor = gcd(*integers)
    return tuple(value // divisor for value in integers)


def simple_ratio(text):
    entries = [measured_value(term) for term in RATIO_SEPARATOR.split(text)]
    values, units = zip(*entries)
    if len(values) < 2 or len(set(units)) != 1:
        raise ValueError('incompatible units or incomplete ratio')
    return reduced_ratio(values)


def proportion_lhs(text):
    lhs, rhs = text.split('=')
    left = RATIO_SEPARATOR.split(lhs.strip())
    right = RATIO_SEPARATOR.split(rhs.strip())
    if len(left) == len(right) == 2:
        a, b, c, d = map(expression, (*left, *right))
        return a * d - b * c, (b, d)
    if len(left) == len(right) == 1:
        return expression(lhs) - expression(rhs), ()
    raise ValueError('incomplete proportion')


def solve_ratio(text):
    lhs, rhs = text.split('=')
    if ':' not in text:
        solved = linear_equation(text)
        if solved:
            return solved[1]
        raise ValueError('expected one unknown in proportion')
    a, b = RATIO_SEPARATOR.split(lhs)
    c, d = RATIO_SEPARATOR.split(rhs)
    solved = linear_equation(f'({a})({d})=({b})({c})')
    if solved is None:
        raise ValueError('expected one unknown in proportion')
    variable, value = solved
    if not all(expression(den).subs(variable, value) != 0 for den in (b, d)):
        raise ValueError('zero denominator in proportion')
    return value


def divide_by_ratio(body, reference):
    statement = re.fullmatch(r'(?:divide\s+(.+?)\s+into.+?\ssuch that|把\s*(.+?)\s*分成.+?使)\s*'
                             r'([A-Z](?:\s*:\s*[A-Z])+)\s*=\s*([\d\s:]+)[.。]\s*(?:find|求)(.+?)[.。]?',
                             body, re.S | re.I)
    if statement is None:
        return None
    total, unit = measured_value(statement[1] or statement[2])
    names = RATIO_SEPARATOR.split(statement[3])
    ratios = list(map(expression, RATIO_SEPARATOR.split(statement[4].strip())))
    expected = dict(zip(names, (total * ratio / sum(ratios) for ratio in ratios)))
    statements = [RATIO_SEPARATOR.split(part, maxsplit=1) for part in re.split(r'[,，;；]', reference)]
    if len(ratios) != len(names) or len(names) != len(statements) or any(len(part) != 2 for part in statements):
        return None
    provided = {name.strip(): measured_value(value) for name, value in statements}
    return 'proportional division of a quantity', str(expected), provided == {name: (v, unit) for name, v in expected.items()}


def ratio_from_relations(given, target):
    conditions = [proportion_lhs(relation) for relation in re.split(r'\s+and\s+|及', given)]
    equations, denominators = zip(*conditions)
    terms = tuple(map(expression, RATIO_SEPARATOR.split(target)))
    unknowns = sorted(set().union(*(p.free_symbols for p in (*equations, *terms))), key=str)
    if len(terms) < 2 or not 2 <= len(unknowns) <= 3:
        return None
    try:
        system, constants = linear_eq_to_matrix(equations, unknowns)
    except NonlinearError:
        return None
    if constants != Matrix.zeros(len(conditions), 1):
        return None
    basis = system.nullspace()
    if len(basis) != 1:
        return None
    substitute = dict(zip(unknowns, basis[0]))
    if any(den.subs(substitute) == 0 for row in denominators for den in row):
        return None
    return reduced_ratio([term.subs(substitute) for term in terms])


def check_ratios(stem, body, reference):
    division = divide_by_ratio(body, reference)
    if division:
        return division
    coin = re.fullmatch(r'(?:(?:there are )(\d+) coins in a box, (\d+) of them are gold coins and the rest are silver coins'
                        r'\.\s*find the ratio of the number of (gold|silver) coins to that of (gold|silver) coins\.?'
                        r'|一個盒子中有(\d+)枚硬幣，其中(\d+)枚是金幣，餘下的是銀幣。求(金|銀)幣與(金|銀)幣的數量之比。)',
                        ' '.join(body.split()), re.I)
    if coin:
        total, gold = int(coin[1] or coin[5]), int(coin[2] or coin[6])
        names = {'gold': gold, 'silver': total - gold, '金': gold, '銀': total - gold}
        ordered = names[coin[3] or coin[7]], names[coin[4] or coin[8]]
        common = gcd(*ordered)
        result = tuple(value // common for value in ordered)
        proposed = tuple(map(expression, RATIO_SEPARATOR.split(reference)))
        return 'part-to-part ratio of counts', ' : '.join(map(str, result)), result == proposed
    target = None
    if re.search(r'simplify each of the following ratios|化簡以下的比', stem, re.I):
        method = 'common units and lowest terms'
        check = simple_ratio
    elif re.search(r'the two ratios are in proportion|兩個比成比例', stem, re.I):
        method = 'exact unknown in a proportion'
        check = solve_ratio
    else:
        intro = re.fullmatch(r'(?:in each of the following, find\s+|以下各題中[，,]求)\s*'
                             r'([a-z](?:\s*:\s*[a-z])+)[.。]\s*(\(a\).+)', body, re.I | re.S)
        if intro:
            target, body = intro.groups()
        method = 'homogeneous relations between ratios'
        check = None
    tasks, answers = subparts(body), subparts(reference)
    if tasks.keys() != answers.keys() or '' in tasks:
        return None
    computed, matches = [], []
    for key, task in tasks.items():
        if check:
            result = check(task)
        elif target:
            result = ratio_from_relations(task, target)
        else:
            question = re.fullmatch(r'(?:if|若)\s*(.+?)[,，]\s*(?:find|求)\s*(.+?)[.。]?', task, re.I | re.S)
            result = ratio_from_relations(*question.groups()) if question else None
        if result is None:
            return None
        expected = tuple(map(expression, RATIO_SEPARATOR.split(answers[key]))) if isinstance(result, tuple) else expression(answers[key])
        computed.append(str(result))
        matches.append(result == expected)
    return method, ', '.join(computed), all(matches)
