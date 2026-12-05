"""Check coordinate transformations using compositions of exact affine maps."""

import re

import sympy as sp

from .consolidation_coordinate_areas import point_list, polygon_area
from .consolidation_figures import draw_coordinate_polygon
from .consolidation_math_check import algebraically_equal, expression, subparts
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import percentage_review

METHOD = 'coordinate transformations by exact affine maps'
DECORATIONS = {35, 36, 46, 49, 50}
DIAGRAMS = {
    1: ('AB', ((1, 3), (-3, 1))),
    2: ('CD', ((-1, 2), (4, -1))),
    3: ('PQ', ((-1, -2), (2, 3))),
    4: ('AB', ((4, 1), (-3, -2))),
    5: ('CD', ((2, -2), (-3, 4))),
    18: ('S', ((3, 1),)),
}
MOVEMENTS = re.compile(
    r'(?P<translation>(?P<direction>rightwards|leftwards|upwards|downwards)\s+by\s+(?P<distance>\d+)\s+units?)'
    r'|(?P<rotation>rotated\s+(?:(?P<clock>anti-clockwise|clockwise)\s+)?about the origin(?: O)? through\s+(?P<angle>\d+)°)'
    r'|(?P<reflection>reflect(?:ed)?\s+with respect(?:ed)? to\s+(?P<mirror>(?:the\s+)?[xy]-axis|L[12]?))',
)
ZH_MOVEMENTS = re.compile(
    r'(?P<translation>向(?P<direction>[右左上下])平移\s*(?P<distance>\d+)\s*單位)'
    r'|(?P<rotation>繞原點(?:O)?(?:按(?P<clock>逆時針|順時針)方向)?旋轉\s*(?:至\s*)?(?P<angle>\d+)°)'
    r'|(?P<reflection>沿\s*(?P<mirror>[xy]軸|L[12]?)\s*反射)',
)
CENTERS = {
    'en': re.compile(r'(L[12]?)\s+is a line passing through\s+\((-?\d+),\s*(-?\d+)\)\s+and parallel to the\s+([xy])-axis'),
    'zh-HK': re.compile(r'(L[12]?)是一條通過\s+\((-?\d+),\s*(-?\d+)\)\s*及平行於\s*([xy])軸的直線'),
}
DIRECTIONS = {
    'rightwards': (1, 0), 'leftwards': (-1, 0), 'upwards': (0, 1), 'downwards': (0, -1),
    '右': (1, 0), '左': (-1, 0), '上': (0, 1), '下': (0, -1),
}


def clean(text):
    text = re.sub(r'\\textsubscript\{(\d+)\}', r'\1', text)
    return ' '.join(text.translate(str.maketrans('–−', '--')).split())


def mirror_lines(text, language):
    return {name: ('y', int(y)) if parallel == 'x' else ('x', int(x))
            for name, x, y, parallel in CENTERS[language].findall(text)}


def transform_points(point, steps, *, inverse=False):
    result = [tuple(map(sp.sympify, point))]
    for op, value in (reversed(steps) if inverse else steps):
        x, y = result[-1]
        if op == 'move':
            dx, dy = value
            sign = -1 if inverse else 1
            result.append((x + sign*dx, y + sign*dy))
        elif op == 'angle':
            direction = -value if inverse else value
            result.append(((x, y), (-y, x), (-x, -y), (y, -x))[(direction // 90) % 4])
        else:
            axis, where = value
            result.append((2*where-x, y) if axis == 'x' else (x, 2*where-y))
    return result


def movements(text, lines, language):
    pattern = MOVEMENTS if language == 'en' else ZH_MOVEMENTS
    steps = []
    for match in re.finditer(pattern, text):
        if match['translation']:
            dx, dy = DIRECTIONS[match['direction']]
            amount = int(match['distance'])
            steps.append(('move', (dx*amount, dy*amount)))
        elif match['rotation']:
            angle = int(match['angle'])
            if match['clock'] in ('clockwise', '順時針'):
                angle = -angle
            steps.append(('angle', angle))
        else:
            mirror = match['mirror'].removeprefix('the ')
            axes = {'x-axis': ('y', 0), 'y-axis': ('x', 0), 'x軸': ('y', 0), 'y軸': ('x', 0)}
            steps.append(('mirror', lines[mirror] if mirror in lines else axes[mirror]))
    return steps


def format_point(point):
    return '(' + ','.join(map(sp.latex, point)) + ')'


def point_working(paths):
    return [r'\(' + r'\longrightarrow'.join(map(format_point, path)) + r'\)' for path in paths]


def outcome(expected, reference, working=()):
    return (METHOD, str(expected), expected == reference), list(working)


def choice(outcomes, options, reference, working):
    return outcome([k for k, option in options.items() if outcomes(option)], [reference], working)


def subpart_source(body):
    start = re.search(r'\(a\)\s*', body)
    if not start:
        return '', {}
    return body[:start.start()], subparts(body[start.start():])


def standard_review(number, body, reference, language):
    intro, tasks = subpart_source(body)
    lines = mirror_lines(body, language)
    answers = subparts(reference)
    inverse = number in {21, 22, 23, 30, 31, 32, 33, 34}
    if not tasks:
        tasks = {'': body}
    shown = DIAGRAMS[number][1] if number in DIAGRAMS else ()
    paths = []
    for index, (letter, task) in enumerate(tasks.items()):
        points = point_list(task)
        if inverse:
            start = points[-1]
        elif len(shown) > 1:
            start = shown[index]
        elif shown:
            start = shown[0]
        else:
            start = (points or point_list(intro))[0]
        steps = movements(task, lines, language)
        if not steps:
            return None
        paths.append(transform_points(start, steps, inverse=inverse))
    actual = [point for value in answers.values() for point in point_list(value)]
    return outcome([path[-1] for path in paths], actual, point_working(paths))


def advanced_paths(number, body, language):
    intro, tasks = subpart_source(body)
    narrative = intro if tasks and number != 51 else body
    points = point_list(narrative)
    lines = mirror_lines(narrative, language)
    steps = movements(narrative, lines, language)
    if number in (35, 36, 47):
        return [transform_points(point, steps[offset:offset+2]) for offset, point in zip((0, 2), points[:2])]
    if number in (37, 38, 39, 40, 41, 42, 58):
        return [transform_points(points[0], steps)]
    if number == 51:
        return [transform_points(point, steps) for point in points]
    if number == 52:
        return [transform_points(point, steps) for point in points[:3]]
    if number == 59:
        return [transform_points(points[0], [step]) for step in steps]
    return None


def complex_coordinates(number, body, reference, options, language):
    xy = tuple(re.findall(r'\(([- a-z0-9+]+),\s*([- a-z0-9+]+)\)', body))
    initial, target = [tuple(map(expression, point)) for point in xy[:2]]
    moved = transform_points(initial, movements(body, mirror_lines(body, language), language))[-1]
    equations = [sp.Eq(value, expected) for value, expected in zip(moved, target)]
    symbols = sorted(set().union(*(value.free_symbols for value in (*initial, *target))), key=str)
    solutions = sp.solve(equations, symbols, dict=True)
    if len(solutions) != 1:
        return None
    solved = solutions[0]
    points = [tuple(value.subs(solved) for value in point) for point in (initial, target)]
    working = [rf'\({sp.latex(left)}={sp.latex(right)}\)' for left, right in zip(moved,target)]
    if number == 46:
        return outcome(points, point_list(reference), working)
    parts = subparts(reference)
    return outcome(([solved[symbol] for symbol in symbols], points),
                   (numbers(parts['a']), point_list(parts['b'])), working)


def transformations_review(number, body, reference, options, language):
    raw = clean(body)
    # Keep the original line breaks around subparts. Inline subpart markers
    # appear after complete sentences in the extracted Word paragraphs.
    body = re.sub(r'\s*(\([a-d]\))\s*', r'\n\1 ', raw).strip()
    zh = language == 'zh-HK'
    if number <= 34:
        return standard_review(number, body, reference, language)
    if number in (43, 44, 45, 46):
        return complex_coordinates(number, body, reference, options, language)
    parts = subparts(reference)
    paths = advanced_paths(number, body, language)
    if paths:
        working = point_working(paths)
        endpoints = [path[-1] for path in paths]
        if number in (35, 36):
            result = endpoints[0][1] == endpoints[1][1] if number == 35 else (endpoints[0][0], 3-endpoints[0][1]) == endpoints[1]
            return outcome((endpoints, result), (point_list(parts['a']), parts['b'].casefold() in {'agree','同意'}), working)
        if 37 <= number <= 42:
            vertices = paths[0]
            if number == 40:
                vertices = [vertices[0], (0, 0), vertices[-1]]
            return outcome((paths[0][1:], [polygon_area(vertices)]),
                           (point_list(parts['a']), numbers(parts['b'])), working)
        if number == 47:
            first, second = endpoints
            assert first[1] == second[1]
            variants = {'向右平移8單位', '沿y軸反射'} if zh else {'rightwards by 8 units', 'with respect to the y-axis'}
            valid = first[0] + 8 == second[0] and -first[0] == second[0]
            return outcome(True, valid and all(text in reference for text in variants), working)
        if number == 51:
            a, b = [path[0] for path in paths]
            ap, bp = endpoints
            origin = (0, 0)
            areas = [polygon_area((origin, a, b)), polygon_area((origin, b, bp, a, ap))]
            return outcome(areas, numbers(reference), working + [r'\([OAB]=8.5,\quad [OBB^\prime AA^\prime]=23\)'])
        if number == 52:
            vertices = [path[0] for path in paths] + endpoints[::-1]
            return outcome((endpoints, [polygon_area(vertices)], True),
                           (point_list(parts['a']), numbers(parts['b']), parts['c'].casefold() in {'yes','是'}),
                           working + [r'\(x=2\)'])
        if number == 58:
            return choice(lambda value: point_list(value) == endpoints, options, reference, working)
        vertices = [paths[0][0], *endpoints]
        return percentage_review(Amount(str(polygon_area(vertices))), reference, options, method=METHOD)
    if number == 48:
        initial = tuple(map(expression, re.search(r'\((2p[^,]+),([^)]*p)\)', body).groups()))
        output = transform_points(initial, movements(body, {}, language))[-1]
        p, = initial[0].free_symbols
        solution, = sp.solve(output[0]-initial[0], p)
        result = [tuple(value.subs(p, solution) for value in initial)]
        return outcome(result, point_list(reference), [r'\(2p+1=9-2p,\quad p=2\)'])
    if number == 49:
        examples = point_list(reference)
        valid = len(set(examples)) == 2 and all(transform_points(point, [('mirror', ('y', 0))])[-1] == point for point in examples)
        return outcome(True, valid, [r'\((x,y)=(x,-y)\Longrightarrow y=0\)'])
    if number == 50:
        a, b = point_list(body)
        # Verify both published constructions independently.
        paths = [transform_points(a, [('move', (-5, 0)), ('move', (0, 5))]),
                 transform_points(a, [('angle', 90), ('mirror', ('x', 0))])]
        expected = ('向左平移5單位', '向上平移5單位', '逆時針方向旋轉90°', '沿y軸反射') if zh else (
            'leftwards by 5 units', 'upwards by 5 units', 'anti-clockwise about the origin through 90°', 'with respect to the y-axis')
        correct = all(path[-1] == b for path in paths) and all(part in clean(reference) for part in expected)
        return outcome(True, correct, point_working(paths))
    steps = movements(body, mirror_lines(body, language), language)
    if number in (54, 56):
        x, y = sp.symbols('x y', real=True)
        initial = (-x, y) if number == 54 else (y, x)
        path = transform_points(initial, steps)
        target = path[-1][0 if number == 54 else 1]
        return choice(lambda value: algebraically_equal(expression(value.rstrip('。.')), target), options, reference,
                      point_working([path]))
    initial, = point_list(body)
    path = transform_points(initial, steps, inverse=number == 57)
    return choice(lambda value: point_list(value) == [path[-1]], options, reference, point_working([path]))


def transformation_figures(number, body, language):
    if number in DIAGRAMS:
        names, points = DIAGRAMS[number]
        labels = {name: f'{name}{format_point(point)}' for name, point in zip(names, points)}
        lines = ()
        if number == 18:
            lines = (('L₁', ((-2, 2), (5, 2))), ('L₂', ((-1, -2), (-1, 4))))
        return draw_coordinate_polygon(names, points, labels, connections=(), reference_lines=lines), None
    if number == 52:
        paths = advanced_paths(number, clean(body), language)
        vertices = tuple(tuple(map(int, point)) for point in
                         ([path[0] for path in paths] + [path[-1] for path in paths[::-1]]))
        # The plotting and area answers are calculated from the same coordinates.
        figure = draw_coordinate_polygon(('A', 'B', 'C', 'C′', 'B′', 'A′'), vertices, {},
                                         grid=True, dashed=((2, -3), (2, 7)))
        return None, figure
    return None, None
