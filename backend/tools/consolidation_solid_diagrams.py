"""Calculate volumes and surface areas from dimensions in the original diagrams."""

import re

import pymupdf
import sympy as sp

from .consolidation_shaded_areas import AreaEquation
from .consolidation_figures import redraw_workbook_diagram
from .consolidation_foundation_check import Algebra
from .consolidation_latex import ASSET
from .consolidation_math_check import algebraically_equal, expression, subparts
from .consolidation_measurement_check import Amount
from .consolidation_percentage_check import Comparison, evaluate, percentage_review

METHOD = 'prism cross-sections and surface areas'
VOLUMES = {
    1:'18*6',2:'25*5',3:'26*8',4:'(13*4/2)*7',5:'(4+6)*5/2*8',6:'10*8*15',
    7:'((6+8)*6/2+8*6/2)*12',8:'(9^2+9*8)*12',9:'(3*4/2+5*2/2)*6',
    10:'(10*6-(10-5-3)*3/2)*9',11:'(6*10-2*7/2-6*(10-7)/2)*15',
    12:'(11*2+(11-(8-2))*(8-2)-(11-(8-2))*(8-2)/2)*20',
    26:'8*9*20-3*8*3',27:'10*12*18+(26-10)*(12-7)*(18-10)',
    28:'(16*18-(16-4)*(18-4))*2',29:'((7+15)*10/2-7*5)*3',30:'(12*2+10*2-2^2)*5',
    31:'(20*4+(20-4)*4+4^2+8*4)*5',32:'(8*9+8*(7+3)/2-8*7/2)*2',
    33:'(2*4*(8+4+8)-4*(4/2))*8',
    49:'(10*12*12)/(24*8)',51:'(120*80*90-(120-10)*(80-10)*(90-5))*.05',
}
VOLUME_EQUATIONS = {
    13:('x*5/2*8',120),14:('(3+7)*3/2*x',30),15:('5*x*7',210),
    16:('((3+5)*x/2+5*6/2)*9',279),17:('(8*(4+5)-(8-5)*5)*x',627),
    18:('(4*8/2-4*x/2)*5',50),19:('(5+3+1)*x',27),20:('(10*(7+3)-2*(10-6)*7)*x',572),
    21:('(6*x+6*5/2-6*x/2)*10',240),24:('12*x*9',864),25:('(6^2+(x-6)*6/2)*8',456),
    34:('((2+6)*x/2+2*(2*x)/2)*5',60),35:('(10*x+16*x)*20',1560),
    36:('((5+7)*x/2+7*5-3*4/2)*2',94),37:('(3*4+(6+x)*(5+5)/2-x*5/2)*6',312),
    38:('(8*(x+2)+12*(3+x+2)-1*2/2)*3',465),39:('(14*x/2+14*x/2-5*4)*8',848),
    52:('8*9*x/2',360),
}
SURFACES = {
    1:('5*6','2*(5+6)',7),2:('14*10','2*(12+14)',18),3:('(16+4)*8/2','10+4+10+16',20),
    4:('80','4+6+5+5+7+3+2',10),5:('120','4*9+2*6+12',8),6:('64','6+3+3+4*4',2),
    7:('15*8+12*9/2','12+9+8+15+8',3),8:('12*9+6*8/2','10+12+8+6+12',13),
    9:('(14+17)*4/2+(17+5)*5/2+12*5/2','14+5+13+13+12+5+4',3),
    20:('10*6-4*3/2','2*(10+8)-4+3+5',2),21:('18*10-11*8','2*(10+18)+2*9',15),
    22:('16*(9+6)/2-16*6/2','2*(17+10)',5),
    23:('4^2+16*(20-4)-10^2','2*(20+16)+4*10',4),
    24:('12^2+12*8/2-10*12/2','3*12+3*10+2*13',3),
    25:('8*(2+6)+(8+9)*8/2-8*(2+6)/2','4*8+2+5+9',5),
    46:('(37+16)*12/2+16*12/2','37+20+12+20+13',11),
    47:('(7+11+2)*(6+8)-11*8','2*(15+7+11+2)+2*8',4),
}
SURFACE_EQUATIONS = {
    10:('2*(6*8/2)+(6+8+10)*x',192),11:('2*10*x+2*(9+10)*6',388),
    12:('2*((113+56)*60/2)+(68+113+56+x)*30',19200),
    13:('2*(5*2+9*2)+(9+5+6*2)*x',134),14:('2*(10*(12+12)/2)+4*13*x',500),
    15:('2*((10+24)*12/2+24*11)+(x+10+13+11+24+11)*5',1356),
    26:('2*(12*(9+x)/2+9*(9+x)/2-9^2)+(12+29+x+2*9)*8',818),
    27:('2*((x+16)*(17-9)/2+9*x)+(17+x+9+10+16)*5',636),
    28:('2*(10*12/2+8*x/2)+(13+13+8+x)*6',408),
    29:('2*(16^2-16*(16-x)/2)+(16*3+17*2)*7',846),
    30:('2*(12*x+5*x/2)+(x+5+13*3)*9',852),
    31:('2*((21+15)*4/2+15*2*x)+(15+2*x+x+21+x+2*x)*3',642),
    48:('2*(4*(4+4+x)/2)+(x+4+4+4+5)*3',104),49:('(x+40+50+80+70)*60',18600),
}
VOLUME_DRAWINGS = set(VOLUMES)|set(VOLUME_EQUATIONS)|{22,23,40,41,50,54,56,58,59,62,63,64,65}
SURFACE_DRAWINGS = set(SURFACES)|set(SURFACE_EQUATIONS)|{33,34,35,36,38,39,40,41,44}
LARGE_LAYOUT = {
    3:{24,25,49,50,51,52,54,56,58,59,62,63,64,65},
    4:{33,34,35,36,38,39,40,41,44,46,47,48,49},
}
DRAWING_EXERCISES = {22, 23, 40, 41}


def has_solid_diagram(key):
    section, number=key
    return section == 3 and number in VOLUME_DRAWINGS or section == 4 and number in SURFACE_DRAWINGS


def inserted_equation(formula,target,reference,options):
    return percentage_review(AreaEquation(formula,str(target),'x'),reference,options,method=METHOD)


def symbolic_solid(formula,reference,options):
    model=Algebra(formula)
    proposed={k:v.replace(ASSET,'').strip().rstrip('。') for k,v in options.items()}
    return percentage_review(model,reference,proposed,method=METHOD)


def volume_review(number,reference,options,language):
    if number in VOLUMES:
        return percentage_review(Amount(VOLUMES[number]),reference,options,method=METHOD)
    if number in VOLUME_EQUATIONS:
        return inserted_equation(*VOLUME_EQUATIONS[number],reference,options)
    if number == 50:
        model=Comparison('26*15*20','>','30*18*14')
    elif number == 54:
        # At exactly 15 cm, the three blocks have just become submerged.
        model=Comparison('(25*10-8*3)*15*.8','>=','(25*10-3*8*3)*15')
    elif number in (56,58):
        formula, substitution, multiplier = ('(10+x)*(10-x)*20/2',6,'2/(10*10)') if number==56 else (
            '60*20*40-(60-2*x)*(20-2*x)*(40-x)',2,'.25')
        parts=subparts(reference)
        proposed=re.sub(r'\s*(?:cm\\textsuperscript\{3\}|立方厘米)$','',parts['a']).strip()
        expected=evaluate(formula)
        x=sp.Symbol('x',real=True)
        target=expected.subs(x,substitution)*evaluate(multiplier)
        correct=algebraically_equal(expression(proposed),expected) and Amount(str(target)).matches(parts['b'])
        return (METHOD,str((expected,target)),correct),[
            rf'\(V={sp.latex(expected)},\quad V({substitution})={expected.subs(x,substitution)}\)',
            rf'\({sp.latex(evaluate(multiplier))}\cdot V({substitution})={sp.latex(target)}\)',
        ]
    elif number==59:
        initial=evaluate('50*.68')
        fill_a=evaluate('100/(20*20)')
        fill_b=evaluate('100/(10*12/2)')
        duration=initial/(fill_b-fill_a)
        depth=fill_b*duration
        return percentage_review((Amount(str(duration)),Amount(str(depth))),reference,options,method=METHOD)[0],[
            r'\(34+\frac{100t}{20(20)}=\frac{100t}{10(12)/2},\quad t=24,\quad d=40\)',
        ]
    elif number in (62,63,64,65):
        formulas={62:'((2*x)^2-x^2)*x/2',63:'4*x^2*2*x',64:'(4*x-x)*(3*x-x)*x',65:'(3*x)*(2*x)*(3*x)/((4*x)*(3*x))'}
        return symbolic_solid(formulas[number],reference,options)
    else:
        return None
    return percentage_review(model,reference,options,method=METHOD)


def surface_review(number,reference,options,language):
    if number in SURFACES:
        area,perimeter,height=SURFACES[number]
        formula=f'2*({area})+({perimeter})*{height}'
        return percentage_review(Amount(formula),reference,options,method=METHOD)
    if number in SURFACE_EQUATIONS:
        return inserted_equation(*SURFACE_EQUATIONS[number],reference,options)
    zh=language=='zh-HK'
    if number==33:
        model=('2*(8*15/2)+(8+15+17)*3','8*15/2*3')
    elif number==34:
        surface='2*((4+7)*4/2)+(4+4+5+7)*(110/((4+7)*4/2))'
        model=(surface,f'({surface})/36*20')
    elif number==35:
        model=Amount('(2*1.25*.8+2*(1.25+.8)*.9+2*(1.25+.8-.16)*(.9-.04))*6.25',nearest='.01')
    elif number==36:
        x=evaluate('16*6*10/(10*12)')
        model=(Amount(str(x)),Comparison('2*(16*6+6*10+16*10)','>','2*(10*8+8*12+10*12)',
                                         'cuboid P|長方體P','cuboid Q|長方體Q'))
    elif number==38:
        model='6*(28^2+14^2+7^2)-2*(14^2+7^2)'
    elif number==39:
        proposed=reference.strip().casefold() in {'yes','是','相同'}
        x,y,h=sp.symbols('x y h',positive=True)
        offset=sp.Symbol('u',positive=True)
        riser=sp.Symbol('v',positive=True)
        combined=2*(x+y)
        stepped=x+offset+(x-riser)+(y-offset)+riser+y
        return (METHOD,str(sp.expand(h*stepped)),proposed and sp.expand(h*(stepped-combined))==0),[
            r'\(P_A=P_B=2(x+y),\quad S_A=S_B=2h(x+y)\)',
        ]
    elif number==40:
        model='18*12+2*(18+13)*(10/2)'
    elif number==41:
        lower='16*6'
        upper='(432-16*6*4)/(2*2*6)'
        model=(f'{lower}+2*(16+6)*(288/({lower}))',
               f'{lower}+2*(16+6)*4+(16-2-2)*6+2*(2*2+2*6)*({upper})')
    elif number==44:
        after='3024/(30*12-24)'
        before='3024/(30*12)'
        model=(Amount(f'24*({after})'),Amount(f'(({after})-({before}))/({before})',percent=True,significant=3))
    else:
        return None
    return percentage_review(model,reference,options,method=METHOD)


def solid_diagram_review(key,reference,options,language):
    section,number=key
    check=volume_review if section==3 else surface_review
    return check(number,reference,options,language)


def prism_drawing_answers(pdf, number):
    """Reproduce the two checked projections on their respective grids."""
    page_index, isometric, oblique = {
        22: (14, (309, 307, 425, 404), None),
        23: (14, (309, 437, 432, 538), (432, 437, 550, 539)),
        40: (17, (55, 440, 176, 543), (175, 440, 292, 544)),
        41: (17, (56, 606, 175, 710), (175, 606, 290, 710)),
    }[number]
    assets = []
    for bounds in (isometric, oblique):
        if bounds is None:
            assets.append(draw_oblique_triangle())
            continue
        region = pymupdf.Rect(bounds)
        result = redraw_workbook_diagram(pdf[page_index], region, max_paths=400)
        if result is None:
            return None
        assets.append(result)
    return assets


def draw_oblique_triangle():
    from xml.etree import ElementTree as ET

    width,height = 220,180
    root=ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':f'0 0 {width} {height}',
                          'width':str(width),'height':str(height),'role':'img'})
    for position in range(10,220,15):
        ET.SubElement(root,'path',{'d':f'M{position},0V180','stroke':'#ccd4dc','stroke-width':'.6'})
    for position in range(0,181,15):
        ET.SubElement(root,'path',{'d':f'M0,{position}H220','stroke':'#ccd4dc','stroke-width':'.6'})
    # The top and bottom cross-sections share a vertical translation.
    for d, dash in (('M55,75H145L175,45Z M55,75V135H145L175,105V45 M145,75V135', ''),
                    ('M55,135L175,105', '4,3')):
        attributes={'d':d,'fill':'none','stroke':'#222','stroke-width':'1.5'}
        if dash:
            attributes['stroke-dasharray']=dash
        ET.SubElement(root,'path',attributes)
    return ET.tostring(root,encoding='utf-8'),width,[]


def solid_diagram_source(key,question,answer,language,item):
    zh=language=='zh-HK'
    if key==(4,34) and r'cm\textsuperscript{2}' in answer:
        item.update(original_answer=answer,corrected_source_answer=True)
        answer=answer.replace(r'cm\textsuperscript{2}',r'm\textsuperscript{2}',1)
    conditions={
        (3,51):('Use the outside dimensions of the open container.','所給的尺寸為開口容器的外部尺寸。'),
        (3,54):('Assume the blocks stand on the bottom and the tank is deep enough for the water to stay inside.',
                '假設積木直立在缸底，且水缸足夠深，水不會溢出。'),
        (4,35):('Use the outside dimensions of the open container. Paint includes both sides of the walls, the bottom and the top rim.',
                '所給的尺寸為開口容器的外部尺寸。油漆包括內外壁、內外底面及頂緣。'),
    }
    if key in conditions:
        condition=conditions[key][zh]
        item.update(original_question=question,added_source_condition=condition)
        question+='\n'+condition
    return question,answer


def artwork_rects(pdf, exercises, key):
    overrides = {
        (3,1):(11,(86,281,188,365)), (3,2):(11,(240,282,374,378)), (3,3):(11,(425,278,520,374)),
        (3,11):(12,(224,77,379,174)), (3,12):(12,(403,94,562,178)),
        (3,22):(13,(115,108,192,190)), (3,23):(13,(340,98,417,190)),
        (3,51):(16,(407,687,558,775)), (3,54):(17,(391,281,541,381)),
        (3,56):(17,(375,583,568,665)), (3,59):(18,(304,261,526,377)),
        (3,62):(18,(374,693,472,769)), (3,63):(19,(376,98,488,159)),
        (3,64):(19,(382,193,485,313)), (3,65):(19,(358,365,560,473)),
        (4,1):(21,(68,260,209,369)), (4,2):(21,(228,264,375,365)), (4,3):(21,(414,263,539,360)),
        (4,4):(21,(57,400,193,503)), (4,5):(21,(239,403,341,505)), (4,6):(21,(408,400,529,504)),
        (4,44):(26,(412,422,552,528)), (4,49):(27,(363,474,518,556)),
    }
    if key in overrides:
        index, bounds = overrides[key]
        yield pdf[index],pymupdf.Rect(bounds)
        return
    for page_index, clip in reversed(exercises[key].clips):
        page=pdf[page_index]
        clip=pymupdf.Rect(clip)
        section,n=key
        if n in LARGE_LAYOUT[section]:
            clip.x0 = 302 if key not in {(3,59),(4,39)} else 320
        position_filters={(4,39):(300,438,572,579)}
        if key in position_filters and clip.height > 50:
            clip=pymupdf.Rect(position_filters[key])
        candidates=[d for d in page.get_drawings() if clip.contains(d['rect'])
                    and (d['rect'].width > 1 or d['rect'].height > 1)]
        if len(candidates)<2:
            continue
        area=pymupdf.Rect(candidates[0]['rect'])
        for pic in candidates[1:]:
            area|=pic['rect']
        if area.width<20 or area.height<20:
            continue
        padded=area+(-37,-35,37,35)
        # Isolate geometry labels while keeping the editable directions outside the asset.
        clip=clip&padded
        spans=[line for line in page.get_text('blocks',clip=clip)
               if line[0]<area.x0+8 and re.search(r'\b(?:Find|volume|surface area|representations|following)\b',line[4],re.I)]
        for line in spans:
            if line[3]<area.y0+1:
                clip.y0=max(clip.y0,line[3]+1)
        yield page,clip


def draw_solid_diagram(pdf,exercises,key):
    for page,clip in artwork_rects(pdf,exercises,key):
        drawn=redraw_workbook_diagram(page,clip)
        if drawn:
            return drawn
    return None
