"""Review the coordinate-area exercises against the original diagrams."""

import re

import sympy as sp

from .consolidation_figures import draw_coordinate_polygon
from .consolidation_math_check import subparts
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import Comparison, percentage_review

METHOD = 'coordinate geometry and polygon areas'
DIAGRAMS = {
    1: ('ABCD', ((-4, 4), (-4, -2), (2, -2), (2, 4))),
    2: ('PQRS', ((-6, 2), (-6, -3), (2, -3), (2, 2))),
    3: ('ABCD', ((-2, 6), (-3, 0), (2, 0), (3, 6))),
    4: ('PQR', ((-3, 5), (4, -1), (4, 5))),
    5: ('ABCD', ((-1, 3), (-4, -2), (5, -2), (4, 3))),
    6: ('PQR', ((-4, 4), (-4, -2), (3, 2))),
    7: ('ABCD', ((-2, 5), (-2, -3), (4, -3), (4, 5))),
    8: ('PQRS', ((-4, 5), (-3, -3), (2, -3), (1, 5))),
    9: ('ABCD', ((-8, 8), (-8, -8), (2, -6), (2, 2))),
    10: ('PQR', ((-12, 15), (-12, -3), (9, -15))),
    11: ('ABCDE', ((-3, 4), (1, -4), (5, -4), (5, 2), (1, 2))),
    12: ('PQRS', ((-1, 5), (-3, -1), (-1, -2), (5, 2))),
    13: ('ABCDEFGH', ((-2, 4), (-2, 2), (1, 2), (1, -1), (-2, -1), (-2, -4), (3, -4), (3, 4))),
    14: ('PQRST', ((-4, 4), (-3, -2), (2, 2), (6, -2), (5, 4))),
    15: ('ABC', ((-9, -3), (5, -10), (5, -3))),
    16: ('PQR', ((5, 7), (-2, -1), (8, -1))),
    19: ('ABCDE', ((2, 4), (-2, -3), (2, 1), (7, -2), (6, 1))),
    20: ('PQRSTUV', ((-1, 5), (-3, 1), (-1, -3), (3, -3), (5, 1), (3, 4), (1, 1))),
    21: ('ABCDEF', ((-4, 5), (-4, -4), (1, -1), (5, -1), (5, 5), (-3, 2))),
    22: ('PQR', ((-2, 5), (-4, -3), (4, 1))),
    23: ('ABCD', ((-3, 4), (-5, 1), (-5, -3), (2, -1))),
    24: ('PQRS', ((2, 6), (-2, 4), (4, -2), (5, 3))),
    25: ('ABCDEFGH', ((-2, 2), (-2, -2), (-1, 1), (3, 1), (2, -2), (5, -2), (5, 2), (8, 4))),
    26: ('PQRSTUVW', ((-5, 5), (-5, -2), (-2, -1), (-2, 1), (4, -3), (2, 1), (2, 4), (-2, 4))),
    27: ('ABCD', ((-3, 7), (-8, -1), (0, 2), (6, -1))),
    28: ('PQRST', ((0, 4), (-6, 4), (-6, 0), (-4, 0), (0, -6))),
    29: ('ABCD', ((-28, 46), (-28, 21), (-12, 9), (0, 25))),
    30: ('PQR', ((3, 8), (-12, 0), (3, 0))),
    34: ('ABCDEFGH', ((-4, 6), (-2, 3), (-3, -1), (-4, -1), (-4, -3), (1, -2), (0, 1), (3, 4))),
    35: ('OPQRS', ((0, 0), (14, 0), (15, 10), (6, 4), (-10, 12))),
    40: ('PQR', ((-2, 8), (-6, -2), (8, 8))),
    41: ('PQRS', ((6, 8), (-2, 6), (2, -4), (8, 6))),
    42: ('PQRS', ((-2, 5), (-2, -1), (6, -1), (6, 5))),
}
DRAWN = {17: 'ABC', 18: 'PQRS', 31: 'ABC', 32: 'PQRS'}
DECORATIONS = {32, 36, 37}


def determinant(a, b):
    return a[0] * b[1] - a[1] * b[0]


def signed_double_area(vertices):
    return sum(determinant(a, b) for a, b in zip(vertices, vertices[1:] + vertices[:1]))


def polygon_area(vertices):
    return abs(signed_double_area(vertices)) / sp.S(2)


def point_list(text):
    translated = text.translate(str.maketrans('–−', '--'))
    return [tuple(map(int, point)) for point in re.findall(r'\(\s*(-?\d+)\s*[,，]\s*(-?\d+)\s*\)', translated)]


def audit(provided, result, working):
    return (METHOD, str(result), provided == result), working


def answer_point(reference, result, working):
    return audit(point_list(reference), result, working)


def answer_numbers(reference, result, working):
    return audit(numbers(reference), result, working)


def area_model(vertices):
    return Amount(str(polygon_area(vertices)))


def coordinate_area_review(number, body, reference, options, language):
    if number in DRAWN:
        vertices = point_list(body)
        if len(vertices) != len(DRAWN[number]):
            return None
        working = rf'\(A=\frac{{1}}{{2}}\left|{signed_double_area(vertices)}\right|={sp.latex(polygon_area(vertices))}\)'
        return answer_numbers(subparts(reference)['b'], [polygon_area(vertices)], [working])
    if number in (15, 16, 27, 28, 30):
        return solve_area_diagram(number, reference)
    if number in DIAGRAMS:
        _, vertices = DIAGRAMS[number]
        if number == 42:
            height = abs(vertices[1][1] - vertices[0][1])
            return percentage_review(Amount(f'{height}*(28/2-{height})'), reference, options, method=METHOD)
        doubled = signed_double_area(vertices)
        model = area_model(vertices)
        result = percentage_review(model, reference, options, method=METHOD)
        working = rf'\(A=\frac{{1}}{{2}}\left|{doubled}\right|={sp.latex(model.compute())}\)'
        return result[0], [working]
    return coordinate_area_text(number, body, reference, options, language)


def solve_area_diagram(number, reference):
    _, vertices = DIAGRAMS[number]
    if number == 15:
        a, b, _ = vertices
        c = (b[0], a[1])
        area = polygon_area((a, b, c))
        parts = subparts(reference)
        return audit((point_list(parts['a']), numbers(parts['b'])), ([c], [area]),
                     [r'\(C=(5,-3),\quad A=\frac12(5-(-9))(-3-(-10))=49\)'])
    if number == 16:
        _, q, r = vertices
        p = (5, q[1] + 2 * 40 // (r[0] - q[0]))
        return answer_point(reference, [p], [r'\(40=\frac12(8-(-2))(a-(-1)),\quad a=7\)'])
    if number == 27:
        a, b, c, _ = vertices
        d = sp.Symbol('d', positive=True)
        solved = sp.solve(polygon_area((a, b, c, (d, -1))) - 35, d)
        return answer_numbers(reference, solved, [r'\(35=\frac{5(8+d)}{2},\quad d=6\)'])
    if number == 28:
        a = sp.Symbol('a', positive=True)
        q, s = (-3*a, 4), (-2*a, 0)
        shape = ((0, 4), q, (-3*a, 0), s, (0, -6))
        solution, = sp.solve(polygon_area(shape) - 36, a)
        result = [tuple(sp.sympify(value).subs(a, solution) for value in point) for point in (q, s)]
        return answer_point(reference, result, [r'\(36=4(3a)+\frac12(2a)6=18a,\quad a=2\)'])
    p, _, _ = vertices
    r = (p[0], 0)
    q = (r[0] - 2 * 60 // p[1], 0)
    return answer_point(reference, [q, r], [r'\(QR=2(60)/8=15,\quad R=(3,0),\quad Q=(3-15,0)\)'])


def coordinate_area_text(number, body, reference, options, language):
    points = point_list(body)
    if number == 33:
        a, b = points
        return percentage_review(Comparison(f'{abs(b[0]-a[0])}*{a[1]}/2', '=', '16'), reference, options, method=METHOD)
    if number == 36:
        p, q = points
        side = abs(p[1] - q[1])
        expected = [(x, y) for x in (p[0] + side, p[0] - side) for y in (q[1], p[1])]
        return answer_point(reference, expected, [r'\(PQ=6,\quad x_R=x_S=-2\pm 6,\quad y_R=-2,\quad y_S=4\)'])
    if number == 37:
        a, d = points
        side = d[0] - a[0]
        triangle = side * a[1] // 2
        b = (d[0] - 2 * triangle // side, 0)
        parts = subparts(reference)
        return audit((numbers(parts['a']), point_list(parts['b'])), ([2*triangle], [b]), [
            r'\([ABD]=\frac12(4)(6)=12=[CBD],\quad [ABCD]=24\)',
            r'\(12=\frac12(4)(3-x_B),\quad B=(-3,0)\)',
        ])
    if number == 38:
        p, q, s = points
        area = (s[0]-q[0]) * ((p[1]-q[1])+q[1]) // 2
        return answer_numbers(reference, [area], [r'\([PQRS]=[PQS]+[QRS]=\frac12(10)(8+4)=60\)'])
    if number == 39:
        a, b, c = points
        sides = [sp.sqrt((x-u)**2+(y-v)**2) for (x,y), (u,v) in ((a,b),(b,c),(c,a))]
        return answer_numbers(reference, [sum(sides)], [r'\(AB=15,\quad BC=25,\quad AC=\sqrt{25^2-15^2}=20\)'])
    if number == 43:
        p, q = points
        model = Amount(f'{p[1]}-2*21/({p[0]}-({q[0]}))')
    elif number == 44:
        p, q, r = points
        side = 2 * 33 // (p[1] - q[1]) - (r[0] - q[0])
        coordinates = (p[0] + side, p[1])
        matches = [letter for letter, value in options.items() if point_list(value) == [coordinates]]
        return audit(matches, [reference], [r'\(QR=6,\quad 33=\frac12(6+PS)(6),\quad S=(6,4)\)'])
    elif number == 45:
        q, s = points
        width, height = abs(s[0]-q[0]), abs(s[1]-q[1])
        perimeter, area = 2*(width+height), width*height
        matches = [letter for letter, value in options.items() if numbers(value) == [perimeter, area]]
        return audit(matches, [reference], [r'\(P=2(8+4)=24,\quad A=8(4)=32\)'])
    elif number == 46:
        model = area_model(points)
    elif number == 47:
        q, s = points[:2]
        side = abs(q[0] - s[0])
        claims = (False, side * 4 == 20, side**2 == 36)
        matches = [letter for letter, value in options.items()
                   if tuple(i in re.findall(r'I{1,3}', value) for i in ('I', 'II', 'III')) == claims]
        variants = r'\(P=(-3,2)\quad\text{or}\quad P=(3,-4)\)'
        if language == 'zh-HK':
            variants = r'\(P=(-3,2)\) 或 \(P=(3,-4)\)'
        return audit(matches, [reference], [variants, r'\(P_{\mathrm{square}}=4(6)=24,\quad A=6^2=36\)'])
    else:
        return None
    return percentage_review(model, reference, options, method=METHOD)


def coordinate_area_figures(number, body):
    if number in DIAGRAMS:
        names, points = DIAGRAMS[number]
        labelled = (number <= 14 and number not in {3, 4, 5, 6}) or number in {15, 16, *range(19, 27), 40, 41}
        labels = {name: f'{name}({x}, {y})' for name, (x, y) in zip(names, points)} if labelled else {}
        if number == 15:
            labels['C'] = 'C'
        if number == 16:
            labels['P'] = 'P(5, a)'
        extras = {29: ((-12, 9), (0, 0)), 35: (((0, 0), (6, 4)), ((6, 4), (14, 0)))}
        angles = {15: (('C', -1, -1),), 28: (('P', -1, -1), ('R', 1, 1)), 30: (('R', -1, 1),)}
        figure = draw_coordinate_polygon(names, points, labels, grid=number <= 6, dashed=extras.get(number, ()),
                                         right_angles=angles.get(number, ()))
        return figure, None
    if number in DRAWN:
        points = point_list(body)
        return None, draw_coordinate_polygon(DRAWN[number], points, {}, grid=True, shaded=False)
    return None, None


def coordinate_area_source(number, question, answer, language, item):
    zh = language == 'zh-HK'
    if number == 47 and answer == 'D':
        item.update(original_answer=answer, corrected_source_answer=True)
        answer = 'B'
    if number in (16, 27, 30, 44):
        captions = {
            16: (r'As shown, \(P\) is above the \(x\)-axis.', r'如圖所示，\(P\) 在 \(x\) 軸上方。'),
            27: (r'As shown, \(D\) is to the right of the \(y\)-axis.', r'如圖所示，\(D\) 在 \(y\) 軸右方。'),
            30: (r'As shown, \(Q\) is on the negative \(x\)-axis and \(R\) is directly below \(P\) on the \(x\)-axis.',
                 r'如圖所示，\(Q\) 在 \(x\) 軸的負半軸上，\(R\) 在 \(P\) 正下方的 \(x\) 軸上。'),
            44: (r'Assume \(PQRS\) is a simple quadrilateral and its vertices are listed in boundary order.',
                 r'設 \(PQRS\) 為簡單四邊形，四個頂點依周界順序排列。'),
        }
        caption = captions[number][zh]
        item.update(original_question=question, added_source_condition=caption)
        question += '\n' + caption
    return question, answer
