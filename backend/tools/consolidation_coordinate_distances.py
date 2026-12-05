"""Verify lengths, perimeters, and coordinates on axis-aligned diagrams."""

import re

import sympy as sp

from .consolidation_coordinate_areas import point_list
from .consolidation_figures import draw_coordinate_polygon
from .consolidation_math_check import expression, subparts
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import percentage_review

METHOD = 'coordinate distances and perimeters'
DECORATIONS = {10, 12, 32, 33, 37}
DIAGRAMS = {
    1: ('AB', ((1, 3), (6, 3))),
    2: ('AB', ((-8, 4), (4, 4))),
    3: ('AB', ((-12, -3), (-1, -3))),
    4: ('AB', ((6, 12), (6, 3))),
    5: ('AB', ((-15, 20), (-15, -10))),
    6: ('AB', ((15, -4), (15, -20))),
    11: ('ABCDEF', ((1, 4), (5, 4), (5, -3), (-6, -3), (-6, 3), (-2, 3))),
    13: ('ABCD', ((-2, 1), (-2, -5), (4, -5), (4, 1))),
    14: ('PQRS', ((-5, 6), (-5, -2), (7, -2), (7, 6))),
    15: ('AB', ((-9, -5), (6, -5))),
    16: ('PQ', ((8, 11), (8, -3))),
    17: ('ABCD', ((-6, 5), (-6, -2), (3, -2), (3, 5))),
    18: ('ABCDEF', ((-8, 7), (-8, -8), (8, -8), (8, -3), (4, -3), (4, 7))),
    19: ('OABCDE', ((0, 0), (-24, 0), (-24, -15), (-16, -15), (-16, -25), (0, -25))),
    20: ('PQRS', ((-9, 4), (-9, -8), (6, -8), (6, 4))),
    21: ('ABC', ((17, 14), (-15, -10), (17, -10))),
    22: ('PQRS', ((-4, 6), (-4, 1), (8, -1), (8, 4))),
    35: ('PabcdefghiQ', ((-6, 4), (-3, 4), (-3, 3), (1, 3), (1, -2), (3, -2),
                         (3, -4), (8, -4), (8, -6), (9, -6), (9, -8))),
    36: ('AabcdefgB', ((-6, 8), (-2, 8), (-2, 6), (1, 6), (1, -1), (2, -1),
                       (2, -2), (4, -2), (4, -4))),
    41: ('PQR', ((3, 4), (-3, 4), (-3, -2))),
}


def distance(a, b):
    return sp.sqrt(sum((x-y)**2 for x, y in zip(a, b)))


def edge_lengths(vertices, closed=True):
    return [distance(a, b) for a, b in zip(vertices, vertices[1:] + vertices[:1] if closed else vertices[1:])]


def midpoint(a, b):
    return tuple(sp.Rational(x+y, 2) for x, y in zip(a, b))


def point_math(point):
    return '(' + ','.join(map(sp.latex, point)) + ')'


def outcome(actual, expected, working):
    return (METHOD, str(expected), actual == expected), working


def compare_points(reference, expected, working):
    return outcome(point_list(reference), list(expected), working)


def compare_numbers(reference, expected, working):
    return outcome(numbers(reference), list(expected), working)


def labelled_choice(reference, options, matcher, working):
    return outcome([reference], [key for key, value in options.items() if matcher(value)], working)


def diagram_review(number, reference, options, language):
    _, vertices = DIAGRAMS[number]
    lengths = edge_lengths(vertices, closed=number not in {1,2,3,4,5,6,11,35,36,41})
    perimeter = sum(lengths)
    parts = subparts(reference)
    if number <= 6:
        a, b = vertices
        index = 0 if a[1] == b[1] else 1
        return compare_numbers(reference, [lengths[0]], [rf'\(AB=|{a[index]}-({b[index]})|={lengths[0]}\)'])
    if number in (11, 13, 14, 18):
        side_names = ('AB,BC,CD,DE,EF' if number == 11 else
                      'PQ,QR,RS,SP' if number == 14 else
                      'AB,BC,CD,DE,EF,FA' if number == 18 else 'AB,BC,CD,DA')
        working = [rf'\(({side_names})=({",".join(map(str,lengths))})\)',
                   rf'\(\sum \ell={perimeter}\)']
        if number in (11, 18):
            return outcome((numbers(parts['a']), numbers(parts['b'])), (lengths, [perimeter]), working)
        square = len(set(lengths)) == 1
        name = ({True: '正方形', False: '長方形'} if language == 'zh-HK' else
                {True: 'square', False: 'rectangle'})[square]
        return outcome((numbers(parts['a']), parts['b'].removeprefix('a '), numbers(parts['c'])),
                       (lengths, name, [perimeter]), working)
    if number in (15, 16):
        a, b = vertices
        value = b[0]-15 if number == 15 else a[1]-14
        equation = r'a<0,\quad6-a=15,\quad a=-9' if number == 15 else r'q<0,\quad11-q=14,\quad q=-3'
        return compare_numbers(reference, [value], [rf'\({equation}\)'])
    if number in (17, 20, 22):
        if number == 17:
            a, _, _, d = vertices
            coordinates = [(a[0], a[1]-7), (d[0], d[1]-7)]
        elif number == 20:
            p, q, _, s = vertices
            coordinates = [(s[0],q[1])]
        else:
            p, _, r, s = vertices
            coordinates = [(p[0]+r[0]-s[0], p[1]+r[1]-s[1])]
            actual = expression(re.sub(r'\s*(?:units?|單位)$', '', parts['a']).strip())
            return outcome((actual, point_list(parts['b'])), (perimeter, coordinates), [
                r'\(PS=\sqrt{12^2+2^2}=2\sqrt{37},\quad RS=5\)',
                r'\(P=2(5+2\sqrt{37})=10+4\sqrt{37},\quad Q=(-4,1)\)',
            ])
        return outcome((numbers(parts['a']), point_list(parts['b'])), ([perimeter], coordinates),
                       [rf'\(P=2({lengths[0]}+{lengths[1]})={perimeter}\)', rf'\({",".join(map(point_math,coordinates))}\)'])
    if number == 19:
        _, _, b, _, d, _ = vertices
        a, c, e = (b[0], 0), (d[0], b[1]), (0, d[1])
        return outcome((point_list(parts['a']), numbers(parts['b'])), ([a,c,e], [perimeter]),
                       [r'\(A=(-24,0),\ C=(-16,-15),\ E=(0,-25)\)', r'\(P=2(24+25)=98\)'])
    if number == 21:
        a, b, _ = vertices
        c = (a[0], b[1])
        return outcome((point_list(parts['a']), numbers(parts['b'])), ([c], [perimeter]),
                       [r'\(C=(17,-10),\quad P=40+24+32=96\)'])
    if number == 35:
        a, b = vertices[0], vertices[-1]
        total = sum(abs(x-y) for x,y in zip(a,b))
        return compare_numbers(reference, [total], [r'\(L=(9-(-6))+(4-(-8))=27\)'])
    if number == 36:
        # The pictured path only goes right or down, and B is in quadrant IV.
        x, y = vertices[0]
        b = sp.Symbol('b', positive=True)
        value, = sp.solve((b-x)+(y+b)-22,b)
        return compare_points(reference, [(value,-value)], [r'\(22=(b+6)+(8+b),\quad B=(4,-4)\)'])
    return percentage_review(Amount(str(perimeter)), reference, options, method=METHOD)


def coordinate_distance_review(number, body, reference, options, language):
    if number in DIAGRAMS:
        return diagram_review(number, reference, options, language)
    points = point_list(body)
    parts = subparts(reference)
    if number == 10:
        lengths = [distance(a, b) for a,b in zip(points[::2], points[1::2])]
        return compare_numbers(reference, lengths, [r'\(|2-(-9)|=11,\quad |-18-(-12)|=6\)'])
    if number == 12:
        p, q, r = points
        candidates = [(p,q),(q,r)]
        names = [re.findall(r'[PQR]', parts[part]) for part in ('a','b')]
        lengths = [numbers(parts[part])[-1] for part in ('a','b')]
        return outcome((names,lengths), ([['P','Q'],['Q','R']], [distance(a,b) for a,b in candidates]),
                       [r'\(y_P=y_Q=6,\ PQ=3;\quad x_Q=x_R=-4,\ QR=4\)'])
    if number == 23:
        return compare_numbers(reference, [-3+10,-3-10], [r'\(|a+3|=10,\quad a=-3\pm10\)'])
    if number == 24:
        return compare_numbers(reference, [9+15,9-15], [r'\(|d-9|=15,\quad d=9\pm15\)'])
    if number == 25:
        return compare_numbers(reference, [-6,17+21,17-21], [r'\(p=-6,\quad |q-17|=21,\quad q=17\pm21\)'])
    if number == 26:
        return compare_numbers(reference, [-6//3,10+15,10-15], [r'\(3r=-6,\quad |(s-1)-9|=15,\quad s=10\pm15\)'])
    if number == 27:
        a, b = points
        c = (a[0],0)
        return outcome((point_list(parts['a']),numbers(parts['b'])), ([c],[distance(a,c),distance(b,c)]),
                       [r'\(C=(6,0),\quad AC=|9|=9,\quad BC=|-5|=5\)'])
    if number == 28:
        return compare_points(reference, [midpoint(*points)], [r'\(M=\left(\frac{-11+5}{2},4\right)=(-3,4)\)'])
    if number == 29:
        a, c = sp.symbols('a c')
        solved = sp.solve([3-(2*a-1)-12, 2-(2*c+1)-5], [a,c])
        return compare_numbers(reference, [solved[a],solved[c]], [r'\(3-(2a-1)=12,\quad 2-(2c+1)=5\)'])
    if number == 30:
        p, r = points
        q,s = (p[0],r[1]),(r[0],p[1])
        return outcome((set(point_list(parts['a'])),numbers(parts['b'])), ({q,s},[sum(edge_lengths((p,q,r,s)))]),
                       [r'\(\{Q,S\}=\{(-8,1),(2,6)\},\quad P=2(10+5)=30\)'])
    if number == 31:
        b, = points
        side = 24//4
        return compare_points(reference, [(b[0],b[1]+side),(b[0]+side,b[1]),(b[0]+side,b[1]+side)],
                              [r'\(AB=BC=24/4=6\)'])
    if number == 32:
        a,b = sp.symbols('a b')
        solved = sp.solve([b+1-(2*b-1),(2*a+1)-(-a-1)-11],[a,b])
        return compare_numbers(reference, [solved[a],solved[b]], [r'\(b+1=2b-1,\quad (2a+1)-(-a-1)=11\)'])
    if number in (33,34):
        a,b = point_list(reference)
        target = 10 if number == 33 else 9
        valid = (a[0]==b[0] if number == 33 else a[1]==b[1] and max(*a,*b)<0) and distance(a,b)==target
        return outcome(valid, True, [rf'\({point_math(a)},\ {point_math(b)},\quad d={target}\)'])
    if number == 37:
        m = sp.Symbol('m', negative=True)
        value, = sp.solve(2*((1-m)-2*m+3-m)-40,m)
        a,b,c,d = (2*value,3),(2*value,value),(1-value,value),(1-value,3)
        return compare_points(reference,[a,b,c,d], [r'\(2[(1-3m)+(3-m)]=40,\quad m=-4\)'])
    if number == 38:
        (x,y), = points
        side = 20//4
        vertices = set(point_list(reference))
        expected = {(x,y-side),(x+side,y-side),(x+side,y),(x+side,y+side),(x,y+side)}
        return outcome((vertices, reference.casefold().startswith(('agree','同意'))), (expected,True), [
            r'\(s=5,\quad x=1-5=-4<0,\quad x=1+5=6>0\)',
        ])
    if number == 39:
        return percentage_review(Amount(str(distance(*points))),reference,options,method=METHOD)
    if number == 40:
        m = sp.Symbol('m')
        value, = sp.solve((3*m-1)-(2-2*m)-12, m)
        return percentage_review(Amount(str(value)),reference,options,method=METHOD)
    if number == 42:
        p = midpoint(*points)
        return labelled_choice(reference, options, lambda text: point_list(text)==[p],
                               [rf'\(M={point_math(p)}\)'])
    if number == 43:
        p,q = points[:2]
        width = 2*distance(p,q)
        s,r = (p[0]+width,p[1]),(q[0]+width,q[1])
        claims = (2*(width+distance(p,q))==9,r==(3,-1),s==(3,2))
        return labelled_choice(reference,options,lambda text: tuple(i in re.findall(r'I{1,3}',text)
                               for i in ('I','II','III'))==claims, [r'\(R=(3,-1),\ S=(3,2),\quad P=2(3+6)=18\)'])
    return None


def coordinate_distance_source(number, question, answer, language, item):
    zh = language == 'zh-HK'
    conditions = {
        15: (r'As shown, \(A\) lies to the left of the \(y\)-axis.', r'如圖所示，\(A\) 位於 \(y\) 軸左方。'),
        16: (r'As shown, \(Q\) lies below the \(x\)-axis.', r'如圖所示，\(Q\) 位於 \(x\) 軸下方。'),
        35: ('Each segment of the path goes right or down.', '路徑上的每一段都向右或向下。'),
        36: (r'Each segment of the path goes right or down, and \(B\) lies in quadrant IV.',
             r'路徑上的每一段都向右或向下，且 \(B\) 位於象限 IV。'),
    }
    if number in conditions:
        condition = conditions[number][zh]
        item.update(original_question=question, added_source_condition=condition)
        question += '\n' + condition
    if number == 30:
        clarify = 'Find the coordinates of the other two vertices Q and S in either order.' if not zh else '求其餘兩個頂點 Q 和 S 的坐標，次序不限。'
        item.update(original_question=question, added_source_condition=clarify)
        question += '\n' + clarify
    if number == 22:
        item.update(original_question=question, original_answer=answer, corrected_source_question=True,
                    corrected_source_answer=True)
        question = question.replace('PS = 13', r'\(PS=2\sqrt{37}\)')
        answer = answer.replace('36', r'\(10+4\sqrt{37}\)', 1)
    return question, answer


def coordinate_distance_figure(number):
    if number not in DIAGRAMS:
        return None
    names, vertices = DIAGRAMS[number]
    labels = {name: name for name in names}
    if number <= 6 or number in (11,13,14,18):
        labels = {name: name + point_math(point) for name,point in zip(names,vertices)}
    if number == 15:
        labels = {'A':'A(a,-5)','B':'B(6,-5)'}
    if number == 16:
        labels = {'P':'P(8,11)','Q':'Q(8,q)'}
    if number == 17:
        labels.update(A='A(-6,5)', D='D(3,5)')
    if number == 41:
        labels.update(P='P(3,4)',R='R(-3,-2)')
    if number in (35,36):
        # Place the intermediate steps at integer plotting coordinates to
        # reproduce the original monotone path without assigning extra labels.
        paths = tuple((a,b) for a,b in zip(vertices,vertices[1:]))
        shown_points = (vertices[0],vertices[-1])
        shown_names = names[0]+names[-1]
        return draw_coordinate_polygon(shown_names,shown_points,{},connections=(),
                                       reference_lines=tuple(('',path) for path in paths))
    connections = tuple(zip(names,names[1:])) if number <= 6 or number in (11,15,16,41) else None
    return draw_coordinate_polygon(names,vertices,labels,shaded=False,connections=connections)
