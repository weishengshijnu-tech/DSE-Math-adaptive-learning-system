"""Independent checks for recognisable exercise families. Unknown tasks require review."""

from decimal import Decimal, ROUND_HALF_UP, localcontext
from itertools import permutations, product
from math import atan, degrees, lcm
import re

import sympy as sp

UNICODE = str.maketrans({'−': '-', '–': '-', '—': '-', '×': '*', '÷': '/', '·': '*', '°': ''})
MIXED_NUMERAL = re.compile(r'(?<![\w})])([1-9]\d*)\s*\\(?:d|t)?frac\s*\{(\d+)\}\s*\{(\d+)\}')


def expand_tex(text, *, mixed=False):
    """Translate a restricted arithmetic notation. The resulting expression is never evaluated as Python."""
    text = text.replace(r'\(', '').replace(r'\)', '').translate(UNICODE)
    text = re.sub(r'(?<=\d)[ \u00a0](?=\d{3}(?!\d))', '', text)
    text = re.sub(r'\\(?:left|right|,|;|!)', '', text)
    text = re.sub(r'\\(?:times|cdot)\b', '*', text)
    text = re.sub(r'\\div\b', '/', text)
    text = re.sub(r'(?<![\d.])(\d+(?:\.\d+)?)\s*\\%', r'(\1/100)', text)
    text = re.sub(r'\\textsuperscript\{([+\-])\}\\textsuperscript\{(\d+)\}',
                  r'\\textsuperscript{\1\2}', text)
    text = re.sub(r'\\textsuperscript(?=\{)', '^', text)
    text = re.sub(r'\\(?:text|mathrm)\{([A-Za-z0-9.\- ]+)\}', r'\1', text)

    def mixed_number(match):
        whole, numerator, denominator = map(int, match.groups())
        if not mixed or not 0 < numerator < denominator:
            raise ValueError('ambiguous mixed numeral')
        return f'({whole}+({numerator}/{denominator}))'

    text = MIXED_NUMERAL.sub(mixed_number, text)
    if re.search(r'\d\s*\\(?:d|t)?frac\s*\{\d+\}', text):
        raise ValueError('ambiguous adjacency before a fraction')
    fraction = re.compile(r'\\(?:d|t)?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}')
    # Normalise exponent groups first so they do not obstruct innermost fractions.
    text = re.sub(r'\^\{([^{}]+)\}', r'^(\1)', text)
    for _ in range(12):
        before = text
        text = fraction.sub(r'((\1)/(\2))', text)
        text = re.sub(r'\\sqrt\[([2-9])\]\{([^{}]+)\}', r'√(\1,\2)', text)
        text = re.sub(r'\\sqrt\{([^{}]+)\}', r'√(\1)', text)
        if text == before:
            break
    text = text.replace(r'\pi', 'π').replace('^', '**').replace('[', '(').replace(']', ')')
    return re.sub(r'\s+', '', text)


def expression(source, *, evaluate=True, mixed=False):
    translated = expand_tex(source.strip().rstrip('。'), mixed=mixed)
    if re.search(r'[a-zA-Z]{4}', translated):
        raise ValueError('prose in arithmetic')
    tokens = re.findall(r'\d+(?:\.\d+)?|[A-Za-zπ√]|\*\*|[+\-*/(),]', translated)
    if ''.join(tokens) != translated or not tokens or len(tokens) > 160:
        raise ValueError('unsupported arithmetic notation')
    cursor = 0

    def peek():
        return tokens[cursor] if cursor < len(tokens) else ''

    def take():
        nonlocal cursor
        token = peek()
        if not token:
            raise ValueError('incomplete arithmetic')
        cursor += 1
        return token

    def atom():
        token = take()
        if token == '(':
            result = addends()
            if take() != ')':
                raise ValueError('unclosed group')
            return result
        if token == '√':
            if take() != '(':
                raise ValueError('expected a radical group')
            term = addends()
            if peek() == ',':
                take()
                if not term.is_Integer or not 2 <= term <= 9:
                    raise ValueError('unsupported root index')
                term = sp.real_root(addends(), term)
            else:
                term = sp.sqrt(term)
            if take() != ')':
                raise ValueError('unclosed radical group')
            return term
        if token[0].isdigit():
            return sp.Rational(token)
        if token.isalpha():
            return sp.pi if token == 'π' else sp.Symbol(token, real=True)
        raise ValueError('expected an arithmetic term')

    def factor():
        if peek() in {'+', '-'}:
            sign = take()
            term = factor()
            return sp.Mul(-1, term, evaluate=evaluate) if sign == '-' else term
        base = atom()
        if peek() == '**':
            take()
            exponent = factor()
            if exponent.is_number:
                if not exponent.is_real or abs(exponent) > 1000:
                    raise ValueError('exponent outside exercise checker range')
                if exponent.is_Integer and abs(exponent) > 48 and (not base.is_Rational or len(str(base)) > 16):
                    raise ValueError('large power of a non-scalar expression')
            return sp.Pow(base, exponent, evaluate=evaluate)
        return base

    def juxtaposed():
        result = factor()
        while peek() and (peek()[0].isalnum() or peek() in {'(', '√'}):
            result = sp.Mul(result, factor(), evaluate=evaluate)
        return result

    def products():
        result = juxtaposed()
        while peek() in {'*', '/'}:
            op = take()
            rhs = juxtaposed()
            result = sp.Mul(result, rhs if op == '*' else sp.Pow(rhs, -1, evaluate=evaluate), evaluate=evaluate)
        return result

    def addends():
        result = products()
        while peek() in {'+', '-'}:
            op = take()
            rhs = products()
            result = sp.Add(result, rhs if op == '+' else sp.Mul(-1, rhs, evaluate=evaluate), evaluate=evaluate)
        return result

    result = addends()
    if peek():
        raise ValueError('unexpected arithmetic symbol')
    return result


PART = re.compile(r'\(([a-h])\)(?=\s|$)\s*')
INEQUALITY = re.compile(r'(?:\\(?:leq?|geq?)\b|[≤≥<>])')


def subparts(text):
    markers = list(PART.finditer(text))
    if not markers or text[:markers[0].start()].strip():
        return {'': text.strip()}
    return {m[1]: text[m.end():markers[i + 1].start() if i + 1 < len(markers) else len(text)].strip()
            for i, m in enumerate(markers)}


def answer_variants(text):
    text = text.strip()
    match = re.fullmatch(r'(.+?)[（(]\s*(?:or\b|或)\s*(.+?)[）)]', text, re.I)
    return [match[1].strip(), match[2].strip()] if match else re.split(r'\s+or\s+|[；;]\s*或\s*', text, flags=re.I)


def compare_values(stem, reference, compare, *, mixed=False):
    source_parts, expected_parts = subparts(stem), subparts(reference)
    if source_parts.keys() != expected_parts.keys():
        return None
    computed, matched = [], []
    for key in source_parts:
        value = expression(source_parts[key], mixed=mixed)
        variants = answer_variants(expected_parts[key])
        computed.append(str(value))
        matched.extend(compare(value, variant) for variant in variants)
    return ', '.join(computed), all(matched)


def complete_factorization(reference):
    not_expanded = expression(reference, evaluate=False)

    def factors(value):
        if isinstance(value, sp.Mul):
            return [factor for piece in value.args for factor in factors(piece)]
        if isinstance(value, sp.Pow) and value.exp.is_Integer and value.exp > 0:
            return factors(value.base)
        return [value]

    for value in factors(not_expanded):
        if value.is_number:
            continue
        polynomial = sp.expand(value)
        if not polynomial.is_polynomial():
            return False
        coefficient, grouped = sp.factor_list(polynomial)
        if (len(grouped) != 1 or grouped[0][1] != 1
                or abs(coefficient) != 1 and all(c.is_Integer for c in sp.Poly(polynomial).coeffs())):
            return False
    return True


def linear_inequality(value):
    pieces = INEQUALITY.split(value)
    comparison = INEQUALITY.search(value)
    if len(pieces) != 2 or not comparison:
        return None
    direction = {'\\le': '≤', '\\leq': '≤', '\\ge': '≥', '\\geq': '≥'}.get(comparison[0], comparison[0])
    lhs, rhs = map(expression, pieces)
    relation = lhs - rhs
    if len(relation.free_symbols) != 1:
        return None
    variable = next(iter(relation.free_symbols))
    poly = sp.Poly(relation, variable)
    if poly.degree() != 1:
        return None
    a, b = poly.all_coeffs()
    if a < 0:
        direction = {'<': '>', '>': '<', '≤': '≥', '≥': '≤'}[direction]
    return str(variable), direction, -b / a


def round_significant(value, digits):
    if not value.is_real or not value.is_finite:
        raise ValueError('rounding requires a finite real number')
    with localcontext() as context:
        context.prec = 85
        decimal = Decimal(str(sp.N(value, 75)))
        if not decimal:
            return sp.S.Zero
        place = Decimal(1).scaleb(decimal.adjusted() - digits + 1)
        if value.is_Rational:
            # Handle exact half-way cases without approximating rational values.
            scaled = abs(value / sp.Rational(str(place)))
            return sp.sign(value) * sp.floor(scaled + sp.Rational(1, 2)) * sp.Rational(str(place))
        return sp.Rational(str(decimal.quantize(place, rounding=ROUND_HALF_UP)))


def significant_figures(text):
    match = re.search(r'([1-9一二三四五六七八九])\s*(?:significant figures|位有效數字)', text, re.I)
    if not match:
        return None
    return int(match[1].translate(str.maketrans('一二三四五六七八九', '123456789')))


def numeric_answers(body, reference, *, digits=None, scientific=False):
    def compare(actual, proposed):
        answer = expression(proposed, mixed=True)
        if not actual.is_number or not answer.is_number or not actual.is_real or not answer.is_real:
            raise ValueError('unsupported numerical notation')
        if scientific:
            normal = expand_tex(proposed)
            match = re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\*10\*\*\(?([+-]?\d+)\)?', normal)
            if not match or not 1 <= abs(sp.Rational(match[1])) < 10:
                return False
        return sp.simplify((round_significant(actual, digits) if digits else actual) - answer) == 0

    return compare_values(body, reference, compare, mixed=True)


def coordinate_distance(directions, body, reference):
    if not re.search(r'(?:distance between the two given points|兩點之間的距離)', directions, re.I):
        return None
    src, key = subparts(body), subparts(reference)
    if src.keys() != key.keys():
        return None
    rounded = significant_figures(directions)
    answers, checks = [], []
    for part, text in src.items():
        pure = text.replace(r'\(', '').replace(r'\)', '')
        match = re.fullmatch(r'\s*[A-Za-z]\s*\(([^,，()]+)[,，]([^()]+)\)\s*[,，;、]\s*'
                             r'[A-Za-z]\s*\(([^,，()]+)[,，]([^()]+)\)\s*[。.]?\s*', pure)
        if not match:
            return None
        x1, y1, x2, y2 = map(expression, match.groups())
        if not all(v.is_real and v.is_number for v in (x1, y1, x2, y2)):
            return None
        target = sp.sqrt((x1 - x2)**2 + (y1 - y2)**2)
        if rounded:
            target = round_significant(target, rounded)
        answer = expression(re.sub(r'\s*(?:units?|單位)[。.]?\s*$', '', key[part], flags=re.I))
        answers.append(str(target))
        checks.append(sp.simplify(target - answer) == 0)
    return 'distance by the Pythagorean theorem', ', '.join(answers), all(checks)


def binary_answers(directions, body, reference):
    base2_output = re.search(r'(?:express each of the following as a binary number|化為二進制數)', directions, re.I)
    denary_output = re.search(r'(?:express each of the following as a denary number|binary numbers into a denary number|化為十進制數)', directions, re.I)
    if not base2_output and not denary_output:
        return None

    def decode(text):
        content = text.strip().replace(r'\(', '').replace(r'\)', '')
        match = re.fullmatch(r'([01]+)\s*(?:\\textsubscript\{2\}|_\{?2\}?)', content)
        return sp.Integer(int(match[1], 2)) if match else None

    src, key = subparts(body), subparts(reference)
    if src.keys() != key.keys():
        return None
    values, checks = [], []
    for part, value in src.items():
        actual = expression(value) if base2_output else decode(value)
        if actual is None and denary_output and not re.search(r'binary numbers into|二進制數', directions):
            actual = expression(value)
        expected = decode(key[part]) if base2_output else expression(key[part])
        if actual is None or not actual.is_Integer or actual < 0 or expected is None:
            return None
        values.append(format(int(actual), 'b') if base2_output else str(actual))
        checks.append(actual == expected)
    return 'exact binary place-value conversion', ', '.join(values), all(checks)


def identity_proof(stem, body):
    """Prove polynomial identities by expansion, or refute them by substitution."""
    heading = stem.split('\n', 1)[0]
    if re.search(r'^prove (?:that each of the following equations is|each of the following)\b.*identit|^證明以下各方程(?:是|不是)恆等式', heading, re.I):
        relation = body
        negative = bool(re.search(r'\bnot\b|不是', heading, re.I))
    else:
        single = re.fullmatch(r'prove that\s+(.+?)\s+is\s+(not\s+)?an identity[.]?', body, re.I | re.S)
        if not single:
            single = re.fullmatch(r'證明\s*(.+?)\s*(不是|是)恆等式[。.]?', body, re.S)
        if not single:
            return None
        relation, negative = single[1], single[2] is not None and single[2] != '是'
    if not re.fullmatch(r'[^=≡]+[=≡][^=≡]+', relation):
        return None
    left, right = map(expression, re.split(r'[=≡]', relation))
    symbols = sorted(left.free_symbols | right.free_symbols, key=str)
    if not symbols or not left.is_polynomial(*symbols) or not right.is_polynomial(*symbols):
        return None
    left, right = sp.expand(left), sp.expand(right)
    if left == right:
        if negative:
            return False, None
        step = r'\(\mathrm{LHS} = ' + sp.latex(left) + r' = \mathrm{RHS}\)'
        return True, step
    if not negative:
        return False, None
    points = (product((0, 1, -1, 2, -2), repeat=len(symbols)) if 2 <= len(symbols) <= 3
              else ((point,) * len(symbols) for point in (0, 1, -1, 2, -2, 3, -3)))
    for point in points:
        substitutions = dict(zip(symbols, point))
        a, b = left.subs(substitutions), right.subs(substitutions)
        if a != b:
            displayed = ', '.join(f'{symbol} = {value}' for symbol, value in substitutions.items())
            return True, (f'\\({displayed}\\)\n'
                          r'\(\mathrm{LHS} = ' + sp.latex(a) + r' \neq '
                          + sp.latex(b) + r' = \mathrm{RHS}\)')
    return None


def algebraically_equal(left, right):
    if any(value.has(sp.nan, sp.zoo, sp.oo, -sp.oo) for value in (left, right)):
        return False
    if sp.cancel(left - right) == 0:
        return True

    def prime_powers(value):
        """Normalise small positive integer bases without assuming the sign of a variable."""
        return value.replace(lambda node: node.is_Pow and node.base.is_Integer and 1 < node.base <= 1000,
                             lambda node: sp.prod(p**(power * node.exp) for p, power in sp.factorint(node.base).items()))

    return sp.powsimp(prime_powers(left) - prime_powers(right)) == 0


def algebraic_choice(stem, reference, options):
    """Verify a unique option for an explicit calculation or a polynomial identity."""
    stem = stem.strip()
    if re.fullmatch(r'(?:which of the following is an identity[?]?|以下(?:哪個(?:方程|等式)|何者)是恆等式[？?]?)', stem, re.I):
        def matches(option):
            left, right = map(expression, re.split(r'[=≡]', option.rstrip('.。')))
            return sp.expand(left - right) == 0

        matched = [key for key, option in options.items() if matches(option)]
        return 'choice by polynomial identity', ', '.join(matched), matched == [reference]
    target = stem.rstrip(' =') if stem.endswith('=') else None
    if target is None:
        calculation = re.fullmatch(r'(?:find the value of\s+|求)(.+?)(?:的值)?[。.]?', stem, re.I | re.S)
        if calculation:
            target = calculation[1]
    if not target:
        return None
    value = expression(target, mixed=True)
    proposed = {letter: expression(option.rstrip('。.'), mixed=True) for letter, option in options.items()}
    if any(result.has(sp.nan, sp.zoo, sp.oo, -sp.oo) for result in (value, *proposed.values())):
        return None
    matched = [letter for letter, result in proposed.items() if algebraically_equal(result, value)]
    return 'choice by algebraic equivalence', f'{", ".join(matched)} = {sp.powsimp(value)}', matched == [reference]


def linear_equation(source):
    if source.count('=') != 1:
        return None
    lhs, rhs = map(expression, source.split('='))
    if len(lhs.free_symbols | rhs.free_symbols) != 1:
        return None
    variable, = lhs.free_symbols | rhs.free_symbols
    numerator, denominator = sp.fraction(sp.cancel(lhs - rhs))
    model = sp.Poly(numerator, variable)
    if model.degree() != 1:
        return None
    a, b = model.all_coeffs()
    result = -b / a
    if denominator.subs(variable, result) == 0:
        return None
    return variable, result


def assignments(text):
    result = {}
    for item in re.split(r'[,，、]|\s+and\s+', text.strip().rstrip('.。')):
        match = re.fullmatch(r'\s*([A-Za-z])\s*=\s*(.+)', item, re.S)
        if not match:
            return None
        variable = sp.Symbol(match[1], real=True)
        value = expression(match[2])
        if variable in result or not value.is_real or not value.is_number:
            return None
        result[variable] = value
    return result


def matching_coefficients(stem, body, reference):
    if '≡' not in body or not re.search(r'\bconstants\b|常數', stem, re.I):
        return None
    names = r'[A-Za-z](?:(?:\s*,\s*|\s+and\s+|、|和|及)[A-Za-z]){1,2}'
    symbol_name = r'(?<![A-Za-z])[A-Za-z](?![A-Za-z])'
    first_line = stem.split('\n', 1)[0]
    declared = re.search(rf'({names})\s*(?:are (?:positive )?constants|都是(?:正)?常數)', first_line, re.I)
    declaration = declared[1] if declared else None
    if re.fullmatch(r'[^=≡]+≡[^=≡]+', body) and not re.search(r'\bconstants\b|常數', body, re.I):
        equation = body
    else:
        inline = re.fullmatch(rf'(?:if |it is given that |若|已知)\s*(.+?)(?:,\s*where|[，,]\s*其中)\s*'
                              rf'({names})\s*(?:are (?:positive )?constants|(?:都是|是)(?:正)?常數)'
                              rf'[.。。，,]\s*(?:find|求)\s*({names})(?:的值)?[。.]?',
                              re.sub(r'[ \t]*\n\s*', ' ', body).strip(), re.I)
        if inline is None or re.findall(symbol_name, inline[2]) != re.findall(symbol_name, inline[3]):
            return None
        equation, declaration = inline[1], inline[2]
    if declaration is None or equation.count('≡') != 1:
        return None
    constants = tuple(sp.Symbol(name, real=True) for name in re.findall(symbol_name, declaration))
    provided = assignments(reference)
    if not provided or set(constants) != provided.keys():
        return None
    lhs, rhs = map(expression, equation.split('≡'))
    polynomial_variable = (lhs.free_symbols | rhs.free_symbols) - set(constants)
    if len(polynomial_variable) != 1:
        return None
    independent, = polynomial_variable
    coefficients = sp.Poly(lhs - rhs, independent).all_coeffs()
    if any(not coefficient.is_polynomial(*constants) for coefficient in coefficients):
        return None
    solutions = sp.solve(coefficients, constants, dict=True)
    if any(solution.keys() != set(constants) or any(not val.is_number for val in solution.values()) for solution in solutions):
        return None
    if re.search(r'\bpositive constants\b|正常數', stem, re.I):
        solutions = [solution for solution in solutions if all(val.is_positive for val in solution.values())]
    if len(solutions) != 1:
        return None
    calculated, = solutions
    summary = ', '.join(f'{name} = {calculated[name]}' for name in constants)
    return 'polynomial coefficient comparison', summary, calculated == provided


def polynomial_details(stem, body, reference):
    first_line = stem.split('\n', 1)[0]
    monomial = re.search(r'coefficient and the degree of each of the following monomials|各單項式的係數和次數', first_line, re.I)
    properties = re.search(r'degree of the polynomial, its number of terms and its constant term|各多項式的次數、項的數目和常數項', first_line, re.I)
    ordered = re.search(r'(ascending|descending) powers of ([A-Za-z])\b|按([A-Za-z])的(升|降)冪次序排列', first_line, re.I)
    if monomial or properties or ordered:
        value = expression(body)
        poly = sp.Poly(value, *(value.free_symbols or {sp.Dummy('constant')}))
        if monomial:
            key = re.fullmatch(r'(?:coefficient|係數)\s*[:：]\s*(.+?)[,，]\s*(?:degree|次數)\s*[:：]\s*(\d+)[。.]?', reference, re.I)
            if not key or len(poly.terms()) != 1:
                return None
            result = poly.LC(), poly.total_degree()
            return 'monomial coefficient and degree', str(result), result == (expression(key[1]), int(key[2]))
        if properties:
            key = re.fullmatch(r'(?:degree|次數)\s*[:：]\s*(\d+)[,，]\s*(?:number of terms|項的數目)\s*[:：]\s*(\d+)'
                               r'[,，]\s*(?:constant term|常數項)\s*[:：]\s*(.+)', reference, re.I)
            if not key:
                return None
            result = poly.total_degree(), len(poly.terms()), poly.TC()
            return 'polynomial degree, term count and constant', str(result), result == (int(key[1]), int(key[2]), expression(key[3]))
        variable = sp.Symbol(ordered[2] or ordered[3], real=True)
        desc = ordered[1] == 'descending' or ordered[4] == '降'
        # Preserve the order of the displayed addends, including an initial minus sign.
        unsimplified = expression(reference, evaluate=False)
        terms = unsimplified.args if unsimplified.is_Add else (unsimplified,)
        def flattened_sum(addends):
            for term in addends:
                if term.is_Add:
                    yield from flattened_sum(term.args)
                else:
                    yield term
        degrees = [sp.degree(term, variable) for term in flattened_sum(terms)]
        consistent = sp.expand(unsimplified - value) == 0 and degrees == sorted(degrees, reverse=desc) and len(degrees) == len(poly.terms())
        return 'polynomial expression and term order', str(degrees), consistent
    return None


def polynomial_substitution(body, reference):
    question = re.fullmatch(r'(?:find the value of the polynomial\s+(.+?)\s+when|求多項式\s*(.+?)\s*在以下各情況中的值[。.]?)\s*(\(a\).+)', body,
                            re.I | re.S)
    if question is None:
        return None
    value = expression(question[1] or question[2])
    cases, answers = subparts(question[3]), subparts(reference)
    if cases.keys() != answers.keys():
        return None
    results, checks = [], []
    for part, context in cases.items():
        given = assignments(context.strip().rstrip(',，'))
        if not given or given.keys() != value.free_symbols:
            return None
        result = value.subs(given)
        results.append(str(result))
        checks.append(sp.simplify(result - expression(answers[part])) == 0)
    return 'polynomial substitution', ', '.join(results), all(checks)


def expanded_parts(body, reference):
    tasks, answers = subparts(body), subparts(reference)
    if tasks.keys() != answers.keys() or '' in tasks:
        return None
    values, matches = [], []
    for part, task in tasks.items():
        instruction = re.fullmatch(r'(?:(?:hence,\s*|由此[，,]\s*)?(?:expand|展開)\s*)(.+?)[。.]?', task, re.I | re.S)
        if not instruction:
            return None
        model = sp.expand(expression(instruction[1]))
        proposed = expression(answers[part])
        values.append(str(model))
        matches.append(sp.expand(model - proposed) == 0)
    return 'expansion of each subpart', ', '.join(values), all(matches)


def contour_inclination(number, question, reference, labels):
    """Use the scale, map distances and contours at the route endpoints."""
    # Endpoint heights were read at the marked intersections in both editions.
    elevations = {16: (('A', 100, 'B', 200),),
                  17: (('A', 200, 'B', 300),),
                  18: (('P', 100, 'Q', 250), ('R', 250, 'S', 100))}
    scale = re.search(r'1\s*:\s*(\d{2}\s+\d{3})', question)
    lead = re.split(r'\(a\)', question, maxsplit=1)[0]
    lengths = re.findall(r'(\d+(?:\.\d+)?)\s*cm', lead)
    paths = elevations[number]
    if scale is None or len(lengths) != len(paths):
        return None
    if any(not re.search(rf'\b{point}\b', labels) or not re.search(rf'\b{height}\s*m\b', labels)
           for p, elev_p, q, elev_q in paths for point, height in ((p, elev_p), (q, elev_q))):
        return None
    metre_scale = sp.Rational(re.sub(r'\s+', '', scale[1]), 100)
    runs = [sp.Rational(length) * metre_scale for length in lengths]
    rises = [abs(end - start) for _, start, _, end in paths]
    ratios = [rise / run for rise, run in zip(rises, runs)]
    if number == 16:
        rounded = round(1 / ratios[0])
        proposed = re.fullmatch(r'1\s*:\s*(\d+)', reference.strip())
        working = rf'\(1:\frac{{{runs[0]}}}{{{rises[0]}}}=1:{sp.latex(1 / ratios[0])}\approx 1:{rounded}\)'
        audit = ('contour heights and map gradient', f'1 : {rounded}', bool(proposed and int(proposed[1]) == rounded))
        return audit, [working]
    angles = [degrees(atan(float(ratio))) for ratio in ratios]
    expected = [(angle, f'{angle:.3g}') for angle in angles]
    if number == 17:
        proposed = re.fullmatch(r'(\d+(?:\.\d+)?)\s*°', reference.strip())
        matched = bool(proposed and sp.Rational(proposed[1]) == sp.Rational(expected[0][1]))
    else:
        parts = subparts(reference)
        if parts.keys() != {'a', 'b'}:
            return None
        proposed = re.fullmatch(r'\(i\)\s*(\d+(?:\.\d+)?)°\s*\(ii\)\s*(\d+(?:\.\d+)?)°', parts['a'])
        steeper = 'PQ' if ratios[0] > ratios[1] else 'RS'
        matched = bool(proposed and all(sp.Rational(value) == sp.Rational(label)
                                       for value, (_, label) in zip(proposed.groups(), expected))
                       and parts['b'].strip() == steeper)
    working = []
    for run, rise, (angle, label) in zip(runs, rises, expected):
        relation = '=' if angle == float(label) else r'\approx'
        working.append(rf'\(\tan^{{-1}}\left(\frac{{{rise}}}{{{run}}}\right){relation}{label}^\circ\)')
    return ('contour heights and trigonometry', ', '.join(f'{value}°' for _, value in expected), matched), working


def check_symbolic(stem, body, reference):
    directions = stem.split('\n', 1)[0]
    all_directions = stem[:-(len(body))].strip() if body and stem.endswith(body) else directions
    value = body.strip()
    if reference == '':
        return None
    additional = (matching_coefficients(stem, body, reference)
                  or polynomial_details(stem, value, reference)
                  or polynomial_substitution(value, reference)
                  or expanded_parts(value, reference))
    if additional:
        return additional
    distance = coordinate_distance(all_directions, value, reference)
    if distance:
        return distance
    binary = binary_answers(directions, value, reference)
    if binary:
        return binary
    if re.search(r'(?:solve each of the following equations|解以下各方程|解下列各方程)', directions, re.I):
        result = linear_equation(value)
        if result is None or '\n' in value:
            return None
        _, calculated = result
        proposed = expression(reference.strip())
        return ('exact linear solution', str(calculated), calculated == proposed)
    if re.search(r'(?:solve each of the following inequalities|解以下各不等式)', directions, re.I):
        result = linear_inequality(value)
        if result:
            return ('exact linear inequality', f'{result[0]} {result[1]} {result[2]}', result == linear_inequality(reference))
        return None
    if re.search(r'(?:make the letter in the square brackets the subject of the formula|令方括號內的字母成為公式的主項)', directions, re.I):
        target = re.search(r'\[([A-Za-z])\]\s*$', value)
        if not target or value.count('=') != 1 or reference.count('=') != 1:
            return None
        target_variable = sp.Symbol(target[1], real=True)
        left, right = map(expression, value[:target.start()].split('='))
        num, den = sp.fraction(sp.cancel(left - right))
        poly = sp.Poly(num, target_variable)
        if poly.degree() != 1:
            return None
        a, b = poly.all_coeffs()
        solution = sp.cancel(-b / a)
        if sp.simplify(den.subs(target_variable, solution)) == 0:
            return None
        actual_lhs, actual_rhs = map(expression, reference.split('='))
        matched = actual_lhs == target_variable and target_variable not in actual_rhs.free_symbols and sp.cancel(solution - actual_rhs) == 0
        return ('exact formula rearrangement', f'{target_variable} = {solution}', matched)
    if re.search(r'(?:determine whether each of the following equations is an identity|判斷以下各方程是否恆等式)', directions, re.I):
        if value.count('=') != 1 or '\n' in value:
            return None
        left, right = map(expression, value.split('='))
        answer = {'yes': True, 'no': False, '是': True, '否': False}.get(reference.lower().rstrip('。．.'))
        if answer is None:
            return None
        actual = sp.expand(left - right) == 0
        return ('identity by polynomial expansion', str(actual), answer == actual)

    simple = re.search(r'(?:simplify each of the following (?:algebraic (?:fractions|expressions)|expressions|and express the answer with positive indices)|化簡以下各(?:代數分式|式|數式))', directions, re.I)
    expand = re.search(r'(?:expand each of the following expressions|展開以下各(?:數式|式))', directions, re.I)
    factor = re.search(r'(?:factorize each of the following expressions|因式分解以下各數式)', directions, re.I)
    evaluate = re.search(r'(?:evaluate each of the following|find the value of each of the following(?: expressions)?'
                         r' (?:without using a calculator|correct to)|求以下各數式的值|利用(?:平方差|完全平方)的恆等式，計算以下各題'
                         r'|試不使用計算機，求以下各題的值|把以下各(?:帶分數化為假分數|假分數化為帶分數|分數化至最簡)'
                         r'|express each of the following (?:numbers (?:in scientific notation|as an integer or a decimal)|in the expanded form)'
                         r'|express each of the following surds in its simplest form|rationalize the denominator of each of the following expressions)', directions, re.I)
    if evaluate:
        accuracy = significant_figures(all_directions)
        if not accuracy and re.search(r'correct to|rounded|significant figures', all_directions, re.I):
            return None
        scientific = bool(re.search(r'scientific notation|科學記數', all_directions, re.I))
        result = numeric_answers(value, reference, digits=accuracy, scientific=scientific)
        description = 'exact arithmetic with significant-figure rounding' if accuracy else 'exact arithmetic evaluation'
        return (description, *result) if result else None
    if simple or expand or factor:
        result = compare_values(value, reference,
                                lambda a, b: algebraically_equal(a, expression(b)) and (not factor or complete_factorization(b)))
        method = 'exact polynomial factorization' if factor else 'exact polynomial expansion' if expand else 'exact algebraic equality on original domain'
        return (method, *result) if result else None
    return None


def check_divisibility(stem, reference, options=None):
    """Recompute integer divisibility, small digit permutations, and extrema."""
    tests = None
    rule = re.search(r'可(?:否)?(?:同時)?被([\d、和及與\s]+)整除', stem)
    if rule:
        tests = tuple(map(int, re.findall(r'\d+', rule[1])))
    if not tests or not all(tests):
        return None

    def integers(text):
        return [int(part.replace(' ', '').replace('\u00a0', ''))
                for part in re.findall(r'\d{1,3}(?:[ \u00a0]\d{3})+|\d+', text)]

    def divisible(n):
        return all(n % d == 0 for d in tests)

    if stem.startswith('判斷以下各整數') and re.search(r'\(a\)', stem):
        listed = integers(stem.split('(a)', 1)[1])
        parts = re.findall(r'\([a-z]\)\s*(不可以|可以)', reference)
        if len(listed) == len(parts) == 2:
            actual = [divisible(n) for n in listed]
            return ('integer remainder', str(actual), actual == [answer == '可以' for answer in parts])
    digits = re.match(r'利用數字([\d、和及與]+)組成(.*)四位數', stem)
    if digits:
        values = {int(''.join(p)) for p in permutations(re.findall(r'\d', digits[1]), 4) if p[0] != '0'}
        permitted = sorted(n for n in values if divisible(n))
        proposed = integers(reference)
        return ('enumerated four-digit permutations', str(permitted), len(proposed) == len(set(proposed)) and sorted(proposed) == permitted)
    offset = re.search(r'(?:(\d+)最少要加上|最少要從(\d+)減去)', stem)
    if offset:
        number = int(offset[1] or offset[2])
        step = (-(number) if offset[1] else number) % lcm(*tests)
        return ('minimal offset by remainder', str(step), integers(reference) == [step])
    if options and stem.startswith('以下哪個整數'):
        candidates = [letter for letter, content in options.items() if len(integers(content)) == 1 and divisible(integers(content)[0])]
        return ('unique divisible choice', str(candidates), candidates == [reference])
    if '最大' in stem or '最小' in stem:
        digits = next((n for marker, n in (('四位', 4), ('五位', 5)) if marker in stem), None)
        if digits and not re.search(r'字|其中|條件|整數C', stem):
            divisor = lcm(*tests, 2) if '偶數' in stem else lcm(*tests)
            bound = 10**digits - 1 if '最大' in stem else 10**(digits - 1)
            actual = bound - bound % divisor if '最大' in stem else bound + (-bound) % divisor
            accepted = (integers(options[reference].replace('。', '')) if options and reference in options else integers(reference))
            return ('integer extremum by remainder', str(actual), accepted == [actual])
    return None


def check_triangle(labels, right_angle, reference):
    terms = [expression(label) for label in labels]
    if right_angle:
        terms.append(sp.Integer(90))
    if len(terms) != 3:
        return None
    relation = sum(terms) - 180
    if len(relation.free_symbols) != 1:
        return None
    variable = next(iter(relation.free_symbols))
    model = sp.Poly(relation, variable)
    if model.degree() != 1:
        return None
    a, b = model.all_coeffs()
    answer = -b / a
    valid = all(0 < term.subs(variable, answer) < 180 for term in terms)
    return ('triangle interior angle sum', f'{variable} = {answer}°', valid and expression(reference) == answer)
