"""Check text-only volume, displacement, and surface-area problems."""

import re

import sympy as sp

from .consolidation_foundation_check import Algebra, naked
from .consolidation_math_check import expression, subparts
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import Comparison, evaluate, percentage_review

METHOD = 'areas, volumes and displacement'
DECORATIONS = (set(), set(), {47,48,55}, {37,42,43,45})


def sum_faces(a,b,c):
    return 2*(a*b+b*c+c*a)


def volume_model(number):
    return {
        42: '6^3/(30*10)', 43: '5-5^3/(25*8)',
        44: '18*12*8*5/(160*120)', 45: '180*150*.5/(10*5*6)',
        46: ('11250/(30*25)', '1875/(30*25)'),
        47: ('37120/(40*32)', '(40*32)*3.5/160'),
        48: Comparison('(80*60-4400)/2.5', '=', '150'),
        53: '2*20*15*24/(90*8*2)',
        55: ('(80*60-12^2)*(12/2)', Comparison('17*12^3', '<', '80*60*12-(80*60-12^2)*(12/2)',
                                              additional=(('18*12^3','>=','80*60*12-(80*60-12^2)*(12/2)'),))),
        57: '(.8*60^3-(60^2*20-20^3))/100',
        60: '1326/17', 61: '10*(48/6)*6',
    }.get(number)


def surface_model(number):
    return {
        16: '136+2*68', 17: '25*6+2*70',
        18: '(1328-2*8*18)/(2*(8+18))',
        19: ('594/(11*9)', str(sum_faces(11,sp.Rational(594,11*9),9))),
        42: '6*(18*12*8)^(2/3)',
        50: str(sum_faces(10,9,sp.Rational(15*4*3*2,10*9))),
    }.get(number)


def symbolic_options(model, reference, options):
    def algebraic_part(value):
        return re.sub(r'\s*cm\\textsuperscript\{[23]\}$', '', naked(value.rstrip('。')))
    matches = [letter for letter, value in options.items() if model.matches(algebraic_part(value))]
    return (METHOD, str(model.compute()), matches == [reference]), [model.working()]


def solids_review(key, body, reference, options, language):
    section, number = key
    zh = language=='zh-HK'
    if section == 3:
        if number == 66:
            return symbolic_options(Algebra('(4*k)^3/(8*k)'), reference, options)
        model = volume_model(number)
        if number == 67:
            dims = (10,9,8)
            count = sp.prod(n//2 for n in dims)
            model = Amount(str(count))
            return percentage_review(model,reference,options,method=METHOD)[0], [
                r'\(\lfloor10/2\rfloor\lfloor9/2\rfloor\lfloor8/2\rfloor=5\cdot4\cdot4=80\)',
            ]
        return percentage_review(model,reference,options,method=METHOD)
    if section != 4:
        return None
    if number == 32:
        parts = subparts(reference)
        k = sp.Symbol('k',real=True)
        dimensions = (3*k,2*k,k)
        scaled = tuple(2*value for value in dimensions)
        expected = [(sp.prod(shape),sum_faces(*shape)) for shape in (dimensions,scaled)]
        proposed = [tuple(expression(value) for value in re.findall(r'[0-9]+k\\textsuperscript\{[23]\}', parts[p]))
                    for p in ('a','b')]
        working = [rf'\(V={sp.latex(v)},\quad S={sp.latex(s)}\)' for v,s in expected]
        return (METHOD,str(expected),expected==proposed),working
    if number == 37:
        count = sp.floor(sp.Rational(10*8*5,3**3))
        return percentage_review((Amount(str(count)),Comparison(f'{count}*6*3^2','>',str(sum_faces(10,8,5)),
                                                                'greater than|大於','smaller than|小於')),
                                 reference,options,method=METHOD)
    if number == 43:
        side = int(sp.real_root(64,3))
        # Every regular cuboid assembled from six cubes has a 1×1×6 or 1×2×3 arrangement.
        candidates = [(sum_faces(a,b,c)-a*b)*(side**2) for a,b,c in ((1,6,1),(1,1,6),(1,2,3),(1,3,2),(2,3,1))]
        result = percentage_review((Amount('6*4^2'),Amount(f'{min(candidates)}*8')),reference,options,method=METHOD)
        return result[0], [r'\(6=1\cdot1\cdot6=1\cdot2\cdot3,\quad S_{\min}=16(4^2)=256,\quad 8(256)=2048\)']
    if number == 45:
        parts = subparts(reference)
        amount = Amount('24*56/12544',percent=True,significant=3)
        initial_depth = evaluate('12544/(32*28)')
        wall_area = 2*(32+28)*initial_depth
        subdivisions = re.split(r'\((?:i|ii)\)',parts['b'])
        consistent = numbers(parts['a'])==[wall_area] and len(subdivisions)==3
        consistent = consistent and amount.matches(subdivisions[1]) and subdivisions[2].strip().lower() in {'agree','同意'}
        return (METHOD,str((wall_area,amount.compute())),consistent), [
            r'\(h=\frac{12544}{32(28)}=14,\quad S=2(32+28)h=1680\)',
            amount.working(), r'\(\frac{\Delta S}{S}=\frac{2(32+28)\Delta h}{2(32+28)h}=\frac{\Delta h}{h}\)',
        ]
    if number == 51:
        return symbolic_options(Algebra('2*((4*k)*(3*k)+(3*k)*(2*k)+(2*k)*(4*k))'),reference,options)
    if number == 52:
        perimeter = evaluate('184/8')
        area = evaluate('(264-184)/2')
        volume = 8*area
        claims = (perimeter==33,area==40,volume==320)
        matched = [letter for letter,value in options.items()
                   if tuple(i in re.findall('I{1,3}',value) for i in ('I','II','III'))==claims]
        return (METHOD,str((perimeter,area,volume)),matched==[reference]), [
            rf'\(P={perimeter},\quad A={area},\quad V={volume}\)',
        ]
    return percentage_review(surface_model(number),reference,options,method=METHOD)


def solids_source(key, question, answer, language, item):
    zh = language == 'zh-HK'
    assumptions = {
        (3,48): ('Assume that the marbles fit below the water surface and use the tank capacity to find the limit.',
                 '假設彈珠可全部放在水面下，根據水缸容量求上限。'),
        (3,55): ('Count all the cubes, including the first one. Assume the cubes sit on the bottom in a single layer with horizontal faces.',
                 '總數包括最初放入的一個。假設所有正方體單層放在缸底，並各有一面水平貼着缸底。'),
        (3,67): ('Assume these are the internal dimensions and all cubes are aligned with the sides of the container.',
                 '假設所給的是容器內部尺寸，所有正方體的面都與容器對應的面平行。'),
    }
    if key in assumptions:
        condition=assumptions[key][zh]
        item.update(original_question=question,added_source_condition=condition)
        question += '\n' + condition
    if key == (4,43) and zh and r'\$8/m' in question:
        item.update(original_question=question,corrected_source_question=True)
        question = question.replace(r'\$8/m',r'\$8/m\textsuperscript{2}',1)
    return question,answer


def solids_note(key, language):
    if key == (4,42):
        explanation = ('等體積長方體中，正方體的總表面面積最小。' if language=='zh-HK' else
                       'The surface area is minimized when the three side lengths are equal.')
        return explanation + r' \(ab+bc+ca\ge 3(abc)^{2/3}\).'
    return ''
