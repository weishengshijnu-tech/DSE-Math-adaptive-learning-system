"""Review coordinates, axes, intersections, and plotting exercises."""

from itertools import combinations
import re

import sympy as sp

from .consolidation_coordinate_areas import point_list
from .consolidation_coordinate_distances import (
    compare_numbers, compare_points, distance, edge_lengths, labelled_choice, midpoint, outcome, point_math,
)
from .consolidation_figures import draw_coordinate_polygon
from .consolidation_math_check import subparts
from .consolidation_measurement_check import numbers

DECORATIONS = {24, 26, 30, 31, 32, 33}
ORIGINALS = {
    1: ('ABC', ((-4, 3), (1, -4), (4, 1))),
    3: ('ABCDE', ((0, 2), (-4, 0), (-2, -3), (0, -3), (2, 0))),
    5: ('ABCDEF', ((-4, 2), (-3, -2), (-1, -3), (6, -2), (1, 3), (4, 6))),
    14: ('ABCDE', ((2, 0), (0, -3), (-2, 0), (0, 1), (4, 3))),
    20: ('PQRS', ((-3, 3), (-3, -3), (3, -3), (3, 3))),
    28: ('MLRSCP', ((-2, 6), (4, 6), (-2, 0), (4, 0), (-2, -4), (4, -4))),
    34: ('PQRS', ((4, 1), (-1, 4), (-4, 1), (1, -4))),
    35: ('PQ', ((-4, 2), (-2, -3))),
}
PLOTTING = {
    6: ('ABCD', ()), 7: ('PQRS', ()), 8: ('ABCD', ('AB', 'AC', 'DC')),
    9: ('PQRS', ('PQ', 'PR', 'QS')), 10: ('PQRS', ('PS', 'QR')),
    11: ('AB', ('AB',)), 12: ('PQR', ('PR',)), 13: ('ABC', ()),
    15: ('AB', ('AB',)), 16: ('PQRS', ('PQ', 'RS')), 17: ('ABCDE', ('BE',)),
    18: ('PQRS', ('PQ', 'QR', 'RS', 'SP')), 19: ('ABC', ('AB', 'BC')),
    21: ('ABCD', ('AB', 'CD')), 22: ('PQRS', ('PQ', 'QR', 'RS', 'SP', 'PR', 'QS')),
    24: ('ABCPQ', ('AB', 'BQ', 'CP')), 25: ('PQRS', ('PS',)),
    26: ('ABCD', ('AB', 'BC', 'CD', 'DA', 'AC', 'BD')), 31: ('AB', ()),
}
SHOW_GRID = {6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19}


def quadrant(point):
    x, y = point
    if x == 0 or y == 0:
        return ''
    return {(True, True): 'I', (False, True): 'II', (False, False): 'III', (True, False): 'IV'}[x > 0, y > 0]


def line(a, b):
    return sp.Line(sp.Point(*a), sp.Point(*b))


def intersect(first, second):
    point, = first.intersection(second)
    return tuple(point)


def on_line(first, point):
    return first.contains(sp.Point(*point))


def distance_square(a, b):
    return sum((x-y)**2 for x,y in zip(a,b))


def points_review(number, body, reference, options, language):
    points = point_list(body)
    answers = subparts(reference)
    x_axis, y_axis = (line((0,0),(x,y)) for x,y in ((1,0),(0,1)))
    if number in ORIGINALS:
        return original_figure_review(number, points, reference, answers, options, language)
    if number == 2:
        return compare_numbers(reference, [points[0][0], points[1][1]], [r'\(x=7,\quad y=8\)'])
    if number == 4:
        actual = [set(point_list(answers[key])) for key in ('a','b')]
        target = [set(p for p in points if p[axis] == 0) for axis in (1,0)]
        return outcome(actual,target,[r'\(x\text{-axis}:y=0,\quad y\text{-axis}:x=0\)'])
    if number in (6,7):
        names, _ = PLOTTING[number]
        axis = 1 if number == 6 else 0
        quad = 'II' if number == 6 else 'IV'
        on_axis = next(n for n,p in zip(names,points) if p[axis]==0)
        in_quad = next(n for n,p in zip(names,points) if quadrant(p)==quad)
        return outcome([answers['b'],answers['c']],[on_axis,in_quad],[])
    if number in (8,9):
        a,b,c,d = points
        # Two vertical strokes connect through a rising diagonal in N.
        # The 4 uses a vertical stem, a horizontal bar, and a rising diagonal.
        pattern = (a[0]==b[0] and c[0]==d[0] and a[1]>c[1]) if number==8 else (
            a[0]==c[0] and b[1]==d[1] and a[0]>b[0] and a[1]>b[1])
        return outcome((pattern,answers['b']),(True,'N' if number==8 else '4'),[])
    if number == 10:
        p,q,r,s = points
        actual = re.findall(r'\b(?:PS|QR)\b', answers['b'])
        return outcome((actual,p[1]==s[1],q[0]==r[0]),(['PS','QR'],True,True),[r'\(y_P=y_S=4,\quad x_Q=x_R=2\)'])
    if number in (11,12,13,15,16,17,21,22,24,25,29,30,31):
        return line_review(number,points,reference,answers,x_axis,y_axis)
    if number == 18:
        p,q,r,s = points
        rectangle = p[1]==q[1] and r[1]==s[1] and p[0]==s[0] and q[0]==r[0]
        return outcome((rectangle,answers['b'].removeprefix('a ')),
                       (True,'長方形' if language=='zh-HK' else 'rectangle'),[])
    if number == 19:
        a,b,c = points
        dot = sum((x-y)*(z-y) for x,y,z in zip(a,b,c))
        acute = answers['b'] in {'an acute angle','鋭角','銳角'}
        return outcome(acute,dot>0, [rf'\(\overrightarrow{{BA}}\cdot\overrightarrow{{BC}}={dot}>0\)'])
    if number == 23:
        a,b = points
        target = (a[0],b[1])
        return compare_points(reference,[target], [r'\(L_1:x=5,\quad L_2:y=-2\)'])
    if number == 26:
        a,b,c,d = points
        center=midpoint(a,c)
        actual=(answers['b'].removeprefix('a '),answers['c'] in {'disagree','不同意'})
        square=len(set(edge_lengths(points)))==1 and distance_square(a,c)==distance_square(b,d)
        return outcome((actual,square),(('正方形' if language=='zh-HK' else 'square',quadrant(center)!='III'),True),
                       [r'\(AB^2=BC^2=CD^2=DA^2=40,\quad AC^2=BD^2=80\)',r'\(AC\cap BD=(-2,1)\)'])
    if number == 27:
        p,r,s = points
        return compare_points(reference,[(p[0]+r[0]-s[0],p[1]+r[1]-s[1])],[r'\(Q=P+R-S=(-5,-3)\)'])
    if number == 32:
        a,b = points
        side=distance(a,b)
        center=midpoint(a,b)
        left={(x-side,y) for x,y in points}
        right={(x+side,y) for x,y in points}
        diagonals={(center[0]+sign*side/2,center[1]) for sign in (-1,1)}
        return outcome((set(point_list(answers['a'])),set(point_list(answers['b']))),(left|right,diagonals),
                       [r'\(AB=6,\quad M_{AB}=(2,0)\)'])
    if number == 33:
        expected={tuple(sum(p[i] for p in points)-2*point[i] for i in (0,1)) for point in points}
        return outcome(set(point_list(reference)),expected,[r'\(D=A+B-C,\quad A+C-B,\quad B+C-A\)'])
    if number <= 39:
        condition = {36: lambda p: quadrant(p)=='III',37: lambda p: quadrant(p)=='IV',
                     38: lambda p: p[0]==0,39: lambda p: p[1]==0}[number]
        return labelled_choice(reference, options, lambda value: condition(point_list(value)[0]), [])
    return labelled_choice(reference,options,lambda value: len({y for x,y in point_list(value)})==1, [])


def line_review(number,points,reference,answers,x_axis,y_axis):
    if number == 17:
        triples=[''.join('ABCDE'[i] for i in idx) for idx in combinations(range(len(points)),3)
                 if on_line(line(points[idx[0]],points[idx[1]]),points[idx[2]])]
        return outcome(''.join(re.findall('[A-E]',answers['b'])),triples[0],[r'\(BE:y=\frac12x+\frac12\)'])
    a,b = points[:2] if number!=29 else ((-4,0),(0,-2))
    first=line(a,b)
    if number==11:
        letters=[name for name,point in zip('CDEFGHIJ',points[2:]) if on_line(first,point)]
        return outcome(re.findall('[C-J]',answers['b']),letters,[r'\(AB:y=x+1\)'])
    if number in (12,13):
        yes=answers['b'].lower() in {'yes','是'}
        return outcome(yes,on_line(first,points[2]),[])
    if number==15:
        proposed=answers['c'].lower() in {'yes','是'}
        return outcome((point_list(answers['b']),proposed),([intersect(first,y_axis)],on_line(first,points[-1])),
                       [r'\(AB:y=\frac{x}{2}+1\)'])
    if number in (16,21):
        second=line(*points[2:4])
        x_cross=intersect(first,x_axis)
        y_cross=intersect(second,y_axis)
        actual=[point_list(answers[k])[0] for k in ('b','c')] if number==16 else [
            int(answers['b']),int(answers['c'])]
        result=[x_cross,y_cross] if number==16 else [x_cross[0],y_cross[1]]
        return outcome([*actual,point_list(answers['d'])[0]],[*result,intersect(first,second)],[])
    if number==22:
        p,q,r,s=points
        trapezium = first.is_parallel(line(r,s)) or line(q,r).is_parallel(line(s,p))
        agrees=answers['c'].lower() in {'yes','是'}
        return outcome((answers['b'] in {'a trapezium','梯形'},agrees,int(answers['d'].replace('−','-'))),
                       (trapezium,on_line(line(p,r),(0,0)),intersect(line(q,s),x_axis)[0]), [r'\(QS:y=-\frac12x-3\)'])
    if number in (24,25):
        p,q=intersect(first,x_axis),intersect(first,y_axis)
        if number==24:
            yes=answers['c'].lower() in {'agree','同意'}
            return outcome((point_list(answers['b']),yes),([p,q],first.is_perpendicular(line(points[2],p))),
                           [r'\(m_{AB}=-2,\quad m_{CP}=\frac12,\quad m_{AB}m_{CP}=-1\)'])
        return outcome((point_list(answers['b']),answers['b'].lower().startswith(('yes','是'))),
                       ([p,q],all(on_line(first,point) for point in points)),[r'\(y=5-\frac{x}{2}\)'])
    if number==29:
        examples=point_list(reference)
        return outcome(len(set(examples))==2 and all(on_line(first,p) for p in examples),True,[r'\(y=-\frac{x}{2}-2\)'])
    if number==30:
        values=[intersect(first,line((x,0),(x,1)))[1] for x in (-5,-2,0)]
        return compare_numbers(reference,values,[r'\(PQ:y=x+2\)'])
    proposed=point_list(answers['b'])
    def check(point):
        return point not in (a,b) and distance_square(a,point)+distance_square(b,point)==distance_square(a,b)
    alternative=(-4,1)
    is_counterexample = check(alternative) and alternative[0] not in (a[0],b[0])
    return outcome((len(set(proposed))==2 and all(map(check,proposed)),answers['c'].lower() in {'disagree','不同意'}),
                   (True,is_counterexample),[r'\(N=(-4,1):\ \overrightarrow{NA}\cdot\overrightarrow{NB}=0\)'])


def original_figure_review(number,points,reference,answers,options,language):
    names, data=ORIGINALS[number]
    chart=dict(zip(names,data))
    if number==1:
        result=[[p[i] for p in data] for i in (0,1)]
        return outcome([numbers(answers[key]) for key in ('a','b')],result,[])
    if number==3:
        actual=[re.findall('[A-E]',answers[key]) for key in ('a','b')]
        expected=[[name for name,p in chart.items() if p[i]==0] for i in (1,0)]
        return outcome(actual,expected,[])
    if number==5:
        actual=re.findall(r'I{1,3}V?',answers['b'])
        return outcome((point_list(answers['a']),actual),(list(data),list(map(quadrant,data))),[])
    if number==14:
        a,b,c,d,e = data
        return compare_points(reference,[a,b,c,d,intersect(line(a,b),line(c,d))],
                              [r'\(L_1:y=\frac32x-3,\quad L_2:y=\frac12x+1\)'])
    if number==20:
        p,q,r,s=data
        categorization=[]
        for x,y in points:
            if max(abs(x),abs(y))>3: label=('outside','外')
            elif max(abs(x),abs(y))==3: label=('on the edges','邊上')
            else: label=('inside','內')
            categorization.append(label[language=='zh-HK'])
        actual=re.split(r'\([iv]+\)',answers['b'])[1:]
        return outcome((point_list(answers['a']),[v.strip() for v in actual],point_list(answers['c'])),
                       (list(data),categorization,[midpoint(p,r)]),[])
    if number==28:
        mall,lib,rest,market,school,play=data
        station=intersect(line(mall,market),line(rest,lib))
        store=intersect(line(rest,play),line(school,market))
        label='遊樂場' if language=='zh-HK' else 'the playground'
        no=answers['e'].lower() in {'disagree','不同意'}
        return outcome((point_list(answers['a']),answers['b'],point_list(answers['c']),point_list(answers['d']),no),
                       (list(data),label,[station],[store],station[1]!=store[1]),[])
    if number==34:
        return labelled_choice(reference,options,lambda value: chart[value.strip(' .。')]==points[0],[])
    return labelled_choice(reference,options,lambda value: point_list(value)==list(data),[])


def points_source(number,question,answer,language,item):
    zh=language=='zh-HK'
    if number==25:
        coordinates=point_list(answer)
        if coordinates==[(0,5),(10,0)]:
            item.update(original_answer=answer,corrected_source_answer=True)
            answer=re.sub(r'\(0,\s*5\)\s*[,，]\s*\(10,\s*0\)','(10, 0), (0, 5)',answer)
    if number==33 and not zh:
        original=question
        question=question.replace('are the vertices of a parallelogram','are four points')
        item.update(original_question=original,corrected_source_question=True)
    return question,answer


def points_figures(number,body,language):
    points=point_list(body)
    if number in ORIGINALS:
        names,data=ORIGINALS[number]
        if number==14:
            lines=(('L₁',((-1,-4),(5,sp.Rational(9,2)))),('L₂',((-4,-1),(5,sp.Rational(7,2)))))
            decimal_lines=tuple((name,tuple(tuple(float(c) for c in p) for p in segment)) for name,segment in lines)
            return draw_coordinate_polygon('',(),{},grid=True,grid_bounds=((-5,-4),(6,5)),connections=(),
                                           reference_lines=decimal_lines),None
        if number==28:
            names=('商場','圖書館','餐廳','超級市場','學校','遊樂場') if language=='zh-HK' else (
                'Mall','Library','Restaurant','Supermarket','School','Playground')
            return draw_coordinate_polygon(names,data,dict(zip(names,names)),grid=True,connections=()),None
        connections=None if number==20 else ()
        return draw_coordinate_polygon(names,data,{},grid=True,connections=connections),None
    if number in PLOTTING:
        names,links=PLOTTING[number]
        data=points[:len(names)]
        if number==24:
            data=tuple(points[:3])+((-2,0),(0,-4))
        if number==31:
            names=('A','B','N₁','N₂')
            data=tuple(points[:2])+((-6,-5),(2,-1))
            links=(('A','N₁'),('N₁','B'),('A','N₂'),('N₂','B'))
        bounds=((-5,-5),(6,6)) if number in SHOW_GRID else ()
        figure=draw_coordinate_polygon(names,data,{},grid=True,connections=links,grid_bounds=bounds)
        empty=draw_coordinate_polygon('',(),{},grid=True,connections=(),grid_bounds=bounds) if bounds else None
        return empty,figure
    if number==23:
        lines=(('L₁',((5,-4),(5,2))),('L₂',((-1,-2),(6,-2))))
        return None,draw_coordinate_polygon('',(),{},grid=True,connections=(),reference_lines=lines)
    if number==33:
        a,b,c=points
        figures=[]
        for left,right,opposite in ((a,b,c),(a,c,b),(b,c,a)):
            d=tuple(x+y-z for x,y,z in zip(left,right,opposite))
            point_names={a:'A',b:'B',c:'C',d:'D'}
            polygon=(opposite,left,d,right)
            figures.append(draw_coordinate_polygon(tuple(point_names[p] for p in polygon),polygon,{},grid=True,shaded=False))
        return None,figures
    return None,None
