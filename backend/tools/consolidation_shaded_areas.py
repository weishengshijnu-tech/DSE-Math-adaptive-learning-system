"""Audit shaded areas using decompositions from the workbook diagrams."""

from dataclasses import dataclass
import re

import pymupdf
import sympy as sp

from .consolidation_figures import redraw_workbook_diagram
from .consolidation_coordinate_areas import polygon_area
from .consolidation_math_check import algebraically_equal, expression, subparts
from .consolidation_measurement_check import Amount
from .consolidation_percentage_check import evaluate, formula_latex, percentage_review

METHOD = 'shaded-area decomposition and shape classification'

AREAS = {
    1: '4*4+4*2/2',
    2: '(6+7)*5/2+7*5/2',
    3: '8*7+(8+16)*9/2',
    4: '(8+(5+8+3))*4/2+8*14/2',
    5: '8*4/2+(8+10)*7/2+10*2/2',
    6: '(22+(6+12))*5/2+6*7/2+12*(7+3)/2',
    7: '8*11-(8-6)*(11-4)/2',
    8: '6*6/2+3*10/2',
    9: '7*5/2+(6+3)*9/2',
    10: '(5+5)*(8+4)/2-5*4/2',
    11: '(6+14)*(5+3)/2-(4+14)*3/2',
    12: '10*8-10*4/2',
    13: '(4+7)*(5+3)-4*5/2-7*(5+3-6)/2',
    14: '9^2-(3+7)*3/2-(9-7)*(9-4)/2',
    15: '(2+3+4+5)*8/2-3*3/2-4*3',
    16: '10*5-4*5/2-10*(5-2)/2-(10-4)*2/2',
    17: '(4+8)*(2+6)-8*2/2-4*6/2-(4+8)*2/2',
    18: '(7+5)*(3+8)-7*8/2-5*3/2-(7+5-9)*8/2',
    26: '(6+7)*10/2-2*4/2',
    27: '8*5+(8-6+3)*(8-5)/2',
    28: '7*4+(6+7)*(6-4)/2-(6+3)*(6-4)/2',
    29: '5*3+(5+14)*4/2+14*4-6*4',
    30: '(5-2)*2+2*(3+4+2)/2+4*3',
    31: '12*4+12*7-8*6',
    32: '8*(3+2+3)-8*3/2-8*3/2+10*3/2',
    33: '(2+7+2)*(2+3+4)-(7+3)*2/2-6*4/2+4*(2+3+4-6)/2',
    34: '12*(6+4)-(12-6-2)*4/2-6*4/2+6*3/2',
    35: '(3+6)*(4+2)/2+6*(4+2+3)-6*4/2',
    36: '9^2+14*(1+4)/2-9*4/2',
    41: '(10*8-(10-2)*(8-2))*5',
    43: '10^2+10*(10+6)-(10+10)*(10+6)/2',
    45: '8*8/2+(6+4)*6/2+(4+8-6)*4/2',
    47: '12^2-2*8/2-4*8/2-4*12/2',
    48: '96/2+96/2',
    53: '12*9-(5+12)*4/2-5*2/2',
    54: '12*(10+5)+4*5/2-(12+4)*(10+5-4)/2',
    55: '9*8+9*(12-8)+(12-9)*8',
    59: '4*12-12-12/2',
    60: '32+3*(32/2)',
}
TWO_METHODS = {
    19: ('10*(3+3)-(10-8)*3/2', '10*3+(10+8)*3/2'),
    20: ('8*(9+3)/2-8*3/2', '6*9/2+6*3/2'),
}
AREA_EQUATIONS = {
    21: ('10*x/2+(8+9)*10/2', '125', 'x'),
    22: ('10*4+(x+10)*4/2', '66', 'x'),
    23: ('12*8-12*x/2', '60', 'x'),
    24: ('(10+18)*(10+x)/2-10*10/2', '132', 'x'),
    25: ('8*b+(b-6)*4/2', '(5+8+7)*(9+4)/2-8*4', 'b'),
    37: ('14*5+(14+(14-2*x))*5/2', '125', 'x'),
    38: ('(4+(x+4))*10/2+(2*x+4)*3/2', '66', 'x'),
    39: ('2*x*(3+7)/2+(5+x)*(8+3+7)/2-x*7/2', '169', 'x'),
    40: ('(5+18)*12/2+13*x/2', '18*12', 'x'),
    56: ('10*8/2+(x+6)*5/2', '60', 'x'),
    57: ('(10+7+11)*(x+12)/2-(3+7)*4/2-11*12/2', '138', 'x'),
    58: ('10*x-4*x/2-(3+11)*5/2', '37', 'x'),
}
POLYHEDRON = (True, True, False, False, True, False, False, True)
# Paragraphs and nearby artwork overlap the automatic exercise boxes for these
# figures. These bounds were checked on the English original and used in both editions.
RECTANGLES = {
    (1, 17): (1, (231, 380, 391, 489)), (1, 18): (1, (406, 374, 562, 513)),
    (1, 25): (2, (269, 368, 559, 465)), (1, 27): (2, (240, 584, 360, 685)),
    (1, 35): (3, (80, 535, 238, 660)), (1, 36): (3, (338, 536, 530, 652)),
    (1, 41): (4, (395, 366, 517, 501)), (1, 42): (4, (375, 546, 560, 673)),
    (1, 44): (5, (386, 164, 541, 299)), (1, 45): (5, (392, 332, 515, 425)),
    (1, 46): (5, (352, 454, 558, 581)), (1, 47): (5, (403, 612, 513, 725)),
    (1, 48): (6, (371, 86, 562, 204)), (1, 49): (6, (374, 266, 532, 375)),
    (1, 50): (6, (323, 436, 477, 587)), (1, 51): (7, (175, 141, 371, 263)),
    (1, 52): (7, (168, 334, 336, 453)), (1, 53): (7, (329, 608, 513, 715)),
    (1, 54): (8, (338, 73, 540, 213)), (1, 55): (8, (334, 241, 498, 383)),
    (1, 56): (8, (320, 416, 525, 548)), (1, 57): (8, (324, 593, 531, 730)),
    (1, 58): (9, (323, 61, 510, 190)), (1, 59): (9, (352, 250, 523, 381)),
    (1, 60): (9, (378, 488, 525, 630)), (4, 53): (28, (444, 363, 563, 495)),
}
NEAR_FIGURE = {21,22,23,24,37,38,39}


@dataclass(frozen=True)
class AreaEquation:
    left: str
    right: str
    variable: str

    def compute(self):
        unknown = sp.Symbol(self.variable, real=True)
        result, = sp.solve(evaluate(self.left)-evaluate(self.right), unknown)
        if result <= 0:
            raise ValueError('expected a positive dimension')
        return result

    def matches(self, answer):
        return Amount(str(self.compute())).matches(answer)

    def working(self):
        return rf'\({formula_latex(self.left)}={formula_latex(self.right)},\quad {self.variable}={sp.latex(self.compute())}\)'


def polyhedron_review(number, reference, language):
    is_polyhedron = POLYHEDRON[number-1]
    yes, no = ('是','否') if language=='zh-HK' else ('yes','no')
    proposed = reference.strip(' 。.').casefold()
    if language=='zh-HK' and proposed=='不是':
        proposed = no
    expected = yes if is_polyhedron else no
    reason = ('立體由平多邊形面圍成。' if is_polyhedron else '立體有曲面。') if language=='zh-HK' else (
        'The solid is bounded by flat polygonal faces.' if is_polyhedron else 'The solid has a curved surface.')
    return (METHOD, expected, proposed==expected),[reason]


def shaded_area_review(key, reference, options, language):
    section, number = key
    if section == 2:
        return polyhedron_review(number, reference, language)
    if section == 4:
        depth = '(30*20*10-15*10*10)/(30*20)'
        return percentage_review(Amount(f'30*20+2*(30+20)*({depth})'),reference,options,method=METHOD)
    if number in AREAS:
        return percentage_review(Amount(AREAS[number]), reference, options, method=METHOD)
    if number in TWO_METHODS:
        methods = [Amount(formula) for formula in TWO_METHODS[number]]
        distinct = all(method.matches(reference) for method in methods)
        return (METHOD, str(methods[0].compute()), distinct),[method.working() for method in methods]
    if number in AREA_EQUATIONS:
        return percentage_review(AreaEquation(*AREA_EQUATIONS[number]),reference,options,method=METHOD)
    if number == 44:
        expected = evaluate('4*k*(4*k+4*k)-(4*k+3*k)*(4*k)/2')
        parts = subparts(reference)
        symbolic = expression(parts['a'].split(' cm',1)[0])
        k = sp.Symbol('k',real=True)
        target = expected.subs(k,4)
        return (METHOD,str(target),algebraically_equal(symbolic,expected) and Amount(str(target)).matches(parts['b'])), [
            r'\(A=4k(8k)-\frac12(4k+3k)(4k)=18k^2,\quad DG=4k-3k=k\)',
            r'\(k=4,\quad A=18(4)^2=288\)',
        ]
    if number == 46:
        width = '(25-3)/2'
        model = f'(25+3)*({width})/2+3*({width})'
        return percentage_review((Amount(model),Amount(f'.03*500*({model})')),reference,options,method=METHOD)
    if number in (49,50):
        if number == 49:
            value = evaluate('2*72/90-1')
            target = value*evaluate('A*D')
            proposed = expression(reference)
            working = r'\(\frac{BE}{AD}=\frac{2[ BED ]}{[ABCD]}=\frac{144}{90}=\frac85,\quad CE=BE-AD=\frac35AD\)'
        else:
            value = polygon_area(((1,3),(0,0),(2,1)))/4
            target = value*evaluate('k')
            proposed = expression(reference.split(' cm',1)[0])
            working = r'\(E=(s,3s),\quad B=(0,0),\quad M=(2s,s),\quad k=(2s)^2,\quad [EBM]=5s^2/2=5k/8\)'
        return (METHOD,str(target),algebraically_equal(proposed,target)),[working]
    if number == 51:
        rate = '(275+550)-(550*450+300*400/2)/450'
        result = Amount(rate,significant=3)
        return percentage_review(result,reference,options,method=METHOD)
    if number == 52:
        value = 4*(12-4+28)
        reason = (
            '設半長為 x、半闊為 y。以下用方括號表示面積。' if language == 'zh-HK' else
            'Let the half-length be x and the half-width be y. Square brackets denote areas.'
        )
        return (METHOD,str(value),Amount(str(value)).matches(subparts(reference)['b'])),[
            reason,
            r'\([ADE]=[ABF]=[CDF]=xy\)',
            r'\([BEG]=[ABF]-[AEGF]=[ADE]-[AEGF]=[FGD]\)',
            r'\([HCD]=[CDF]-[DFH]=[ADE]-[DFH]=[AEHF]\)',
            r'\(xy=[CDF]=[HCD]+[DFH]=28+(12-4)=36,\quad [ABCD]=4xy=144\)',
        ]
    if number == 42:
        p = '((4*x-20)+5*x+2*x+(7*x-20)+6*x)'
        area = '(6*x*(7*x-20)-(3*x)*(4*x)/2)'
        parts = subparts(reference)
        found = [evaluate(formula) for formula in (p,area)]
        proposed = [expression(text) for text in re.findall(r'\(([^()]+)\)\s*m',parts['a'])]
        x = sp.Symbol('x',real=True)
        value, = sp.solve(found[0]-920,x)
        target = found[1].subs(x,value)
        consistent = len(proposed)==2 and all(algebraically_equal(a,b) for a,b in zip(proposed,found))
        return (METHOD,str(target),consistent and Amount(str(target)).matches(parts['b'])), [
            rf'\(P={formula_latex(p)}={sp.latex(found[0])}\)',
            rf'\(A={formula_latex(area)}={sp.latex(found[1])}\)',
            rf'\(P=920\Longrightarrow x={value},\quad A={target}\)',
        ]
    return None


def diagram_for_area(pdf, exercises, key):
    if key in {(1, 19), (1, 20), (1, 26), (1, 28), (1, 29), (1, 30), (1, 43)}:
        return redraw_small_area(key[1])
    if key in RECTANGLES:
        index, rect = RECTANGLES[key]
        patches = [(index, pymupdf.Rect(rect))]
    else:
        patches = list(reversed(exercises[key].clips))
    for index, clip in patches:
        page = pdf[index]
        clip = pymupdf.Rect(clip)
        if key[0] == 2:
            drawings = [d for d in page.get_drawings() if clip.contains(d['rect'])]
            if not drawings:
                continue
            clip = pymupdf.Rect(drawings[0]['rect'])
            for drawing in drawings[1:]:
                clip |= drawing['rect']
            clip += (-1,-1,1,1)
        if key[0] == 1 and key[1] in NEAR_FIGURE:
            first = next((line for line in page.get_text('blocks',clip=clip) if 'area' in line[4]),None)
            if first:
                clip.y0 = first[3] + 1
        figure = redraw_workbook_diagram(page,clip)
        if figure:
            return figure
    return None


def redraw_small_area(number):
    from xml.etree import ElementTree as ET

    width,height = 260,205
    root=ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':f'0 0 {width} {height}',
                          'width':str(width),'height':str(height),'font-family':'serif','font-size':'14','role':'img'})
    def path(commands, **attributes):
        ET.SubElement(root,'path',{'d':commands,'fill':'none','stroke':'#222',**attributes})
    if number == 19:
        path('M45,47H182L202,99V150H110Z', fill='#ccc')
        path('M182,47L223,150H202 M202,99H225', **{'stroke-dasharray':'4 3'})
        path('M234,47V150 M229,47H239 M229,99H239 M229,150H239')
        labels=((40,40,'A'),(185,41,'E'),(106,165,'B'),(203,167,'C'),(214,101,'D'),
                (113,37,'10 cm'),(155,167,'8 cm'),(247,79,'3 cm'),(247,133,'3 cm'))
    elif number == 20:
        path('M110,28L197,174L46,140Z', fill='#ccc')
        path('M46,140H176 M46,174H197 M35,28V174 M29,28H41 M29,140H41 M29,174H41',
             **{'stroke-dasharray':'4 3'})
        path('M47,187H197 M47,181V193 M197,181V193')
        labels=((109,22,'A'),(51,133,'B'),(205,178,'C'),(18,87,'9 cm'),(18,158,'3 cm'),
                (105,133,'6 cm'),(124,203,'8 cm'))
    elif number == 26:
        path('M44,154L110,35L207,94L110,154Z', fill='#ccc')
        path('M82,128L105,85V128Z', fill='#fff')
        path('M110,35V154 M110,145H119V154', **{'stroke-dasharray':'4 3'})
        path('M31,35V154 M26,35H36 M26,154H36 M44,181H207 M44,175V187 M110,175V187 M207,175V187')
        path('M97,121H104V128 M82,128H105 M113,106H145L157,114')
        labels=((112,29,'A'),(43,167,'B'),(114,167,'C'),(217,100,'D'),
                (101,81,'E'),(75,126,'F'),(105,144,'G'),(17,102,'10 cm'),
                (144,106,'4 cm'),(81,147,'2 cm'),(74,199,'6 cm'),(163,199,'7 cm'))
    elif number == 28:
        path('M46,38L81,79H134L154,38L185,79V162H46Z', fill='#ccc')
        path('M46,38H154 M46,79H185', **{'stroke-dasharray':'4 3'})
        path('M46,47H55V38 M46,153H55V162 M176,162V153H185')
        labels=((43,29,'A'),(43,177,'B'),(188,178,'C'),(195,79,'D'),(154,28,'E'),
                (135,72,'F'),(82,72,'G'),(39,79,'H'),(98,31,'6 cm'),(17,104,'6 cm'),
                (212,127,'4 cm'),(107,96,'3 cm'),(115,181,'7 cm'))
    elif number==29:
        path('M104,43H158V76L221,122V174H168V122H96V174H43V122L104,76Z',fill='#ccc')
        path('M104,76H158 M43,122H96 M168,122H221 M96,174H168',**{'stroke-dasharray':'4 3'})
        path('M45,34H220 M45,30V38 M104,30V38 M158,30V38 M220,30V38 M31,43V174 M26,43H36 M26,76H36 M26,122H36 M26,174H36 M43,191H221 M43,186V196 M221,186V196')
        labels=((70,29,'6 cm'),(131,29,'5 cm'),(191,29,'7 cm'),(15,62,'3 cm'),(15,103,'4 cm'),
                (15,150,'4 cm'),(131,140,'6 cm'),(131,202,'14 cm'),
                (99,44,'A'),(99,76,'B'),(39,115,'C'),(39,174,'D'),(91,172,'E'),(96,115,'F'),
                (169,115,'G'),(170,172,'H'),(227,173,'I'),(227,119,'J'),(164,76,'K'),(164,44,'L'))
    elif number==30:
        path('M65,32H158V59H92V114H174V158H92Z',fill='#ccc')
        path('M65,32V158H92 M92,59V114',**{'stroke-dasharray':'4 3'})
        path('M65,23H158 M65,18V28 M158,18V28 M65,178H174 M65,172V184 M92,172V184 M174,172V184')
        labels=((111,16,'5 cm'),(171,51,'2 cm'),(112,90,'4 cm'),(191,140,'3 cm'),(76,194,'2 cm'),(135,194,'4 cm'))
    else:
        path('M34,35H124V125H34Z M124,35H214V179H124Z')
        path('M34,35L124,107V125H34Z M124,107L214,179H124Z',fill='#ccc')
        labels=((30,28,'A'),(26,137,'B'),(118,138,'C'),(122,28,'D'),
                (121,196,'E'),(221,195,'F'),(220,28,'G'),(134,105,'H'))
    for x,y,label in labels:
        ET.SubElement(root,'text',{'x':str(x),'y':str(y),'text-anchor':'middle'}).text=label
    return ET.tostring(root,encoding='utf-8'),width,[label for _,_,label in labels]


def shaded_source(key, question, answer):
    if key == (4,53):
        answer=answer.split(None,1)[0]
    return question,answer
