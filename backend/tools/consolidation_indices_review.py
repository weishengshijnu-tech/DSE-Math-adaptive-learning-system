"""Exact exponent, scientific notation and positional-notation audits."""

from itertools import permutations
import re

import sympy as sp

from .consolidation_latex import ASSET
from .consolidation_math_check import (
    algebraically_equal, assignments, expand_tex, expression, round_significant, subparts,
)
from .consolidation_polynomial_review import audit, math

GROUPS = (
    {37,38,39,52,53,54,57,58,59,60,61,62,63,64,65,71,72},
    {*range(41,56),60,61,62},
    {*range(1,7),9,10,12,17,18,23,24,*range(31,41),*range(53,61)},
)


def needs_indices_review(stem, key):
    return stem == 'MS3A_conex02_e' and 1 <= key[0] <= len(GROUPS) and key[1] in GROUPS[key[0]-1]


def huge_expression(text):
    # The shared parser bounds individual exponents. Divide a large exponent
    # into small exact powers before evaluating the printed expressions.
    def lower(match):
        value = int(match[2])
        if abs(value)<=1000:
            return match[0]
        q,r = divmod(value,100)
        base = match[1]
        return f'(({base}^{{100}})^{{{q}}}*{base}^{{{r}}})'
    prepared = re.sub(r'(\d+)(?:\^|\\textsuperscript)\{\s*([+-]?\d+)\s*\}',lower,text.translate(str.maketrans('–−','--')))
    return expression(prepared)


def notation(value):
    return re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\*10\*\*\(?([+-]?\d+)\)?',expand_tex(value))


def latex_value(value):
    return sp.latex(value) if abs(value)<10**100 else str(value)[:12]+r'\ldots'


def numeric_choice(stem, reference, options, label, evaluator=expression):
    target = evaluator(stem)
    matched = [k for k,v in options.items() if evaluator(v.rstrip('.。'))==target]
    return audit(label, target if abs(target)<10**100 else reference, matched==[reference],
                 [latex_value(target)] if abs(target)<10**100 else [])


def sorted_list(values, reference, calculate, descending=False):
    models = [(calculate(s), s) for s in values]
    actual = sorted(models,reverse=descending)
    proposed = [calculate(t.strip()) for t in re.split(r'[<>]',reference)]
    operator = '>' if descending else '<'
    display = operator.join(convert_fragment(s) for _,s in actual)
    return audit('exact comparison of place values or powers',display,[value for value,_ in actual]==proposed,[display])


def convert_fragment(value):
    value = value.replace(r'\(', '').replace(r'\)', '').translate(str.maketrans('–−','--'))
    return (re.sub(r'\\text(superscript|subscript)(?=\{)', lambda m:'^' if m[1]=='superscript' else '_', value)
            .replace('×',r'\times ').replace('·',r'\cdot '))


def index_cases(number, body, reference, options):
    if number in {37,38,39}:
        tasks = subparts(body[body.index('(a)'):])
        keys = subparts(reference)
        extracted = {k:re.split(r'\b(?:as a positive|without using)\b',v)[0].strip().rstrip('.') for k,v in tasks.items()}
        if number==39:
            extracted = {k:v.removeprefix('Write ').removeprefix('Evaluate ').strip() for k,v in extracted.items()}
        calculated = {k:expression(v) for k,v in extracted.items()}
        return audit('powers with positive indices and reciprocal bases',calculated,
                     calculated.keys()==keys.keys() and all(calculated[k]==expression(keys[k]) for k in calculated),
                     [rf'\mathrm{{({k})}}\quad '+convert_fragment(extracted[k])+'='+convert_fragment(keys[k]) for k in calculated])
    if 52<=number<=54:
        actual,answer = expression(body),expression(reference)
        return audit('prime-base exponent laws',str(answer),algebraically_equal(actual,answer),[convert_fragment(body)+'='+convert_fragment(reference)])
    if 57<=number<=60:
        actual = huge_expression(body)
        prime_exponents = {57:'2^{-8000+7998}',58:'2^{1025-6144+5120}',59:'2^{2020-2020}7^{2019-2020}',60:'2^{80+1020-1100}3^{2040-2040}'}
        return audit('exact cancellation of large prime powers',actual,actual==expression(reference),
                     [convert_fragment(body)+'='+prime_exponents[number]+'='+sp.latex(actual)])
    if number==61:
        a,b = sp.symbols('a b',real=True)
        n = sp.Symbol('n',real=True)
        texts = subparts(body[body.index('(a)'):])
        values = []
        for term in texts.values():
            exp = expression(term.strip().rstrip('.'))
            exp = sp.expand_power_base(exp,force=True)
            for prime,letter in ((2,a),(3,b)):
                def transform(node):
                    constant,variable = node.exp.expand().as_coeff_Add()
                    return prime**constant * letter**variable.coeff(n)
                exp = exp.replace(lambda node: node.is_Pow and node.base.is_Integer and node.base>0 and n in node.exp.free_symbols,
                                  lambda node: sp.Mul(*(p**(m*node.exp) for p,m in sp.factorint(node.base).items()),evaluate=False)
                                  if node.base not in (2,3) else node)
                exp = exp.replace(lambda node: node.is_Pow and node.base==prime and n in node.exp.free_symbols,transform)
            values.append(sp.simplify(exp))
        answer = subparts(reference)
        return audit('prime base substitution',str(values),values==[expression(answer[k]) for k in 'ab'],[sp.latex(v) for v in values])
    if number==62:
        a,b = sp.symbols('a b',real=True)
        expected, = sp.solve((a+2*b-5,a-b+1),(a,b),dict=True)
        return audit('matching exponents of like terms',expected,assignments(reference)==expected,
                     [r'\frac{2(xy)^a}{x^{-2b}y^b}=2x^{a+2b}y^{a-b}',r'a+2b=5,\quad a-b=-1\Rightarrow a=1,\ b=2'])
    if number==63:
        left,right = re.split(r'\s*>\s*',body.split('claims that',1)[1].split('Do you',1)[0].strip().rstrip('. '))
        truth = huge_expression(left)>huge_expression(right)
        return audit('comparison after factoring a common power',str(truth),truth and reference=='agree',
                     [r'3^{1024}=\left(3^8\right)^{128}=6561^{128}>6560^{128}'])
    if number==64:
        values = re.split(r',\s*',body.split('numbers',1)[1].split('in ascending order',1)[0].strip())
        return sorted_list(values,reference,huge_expression)
    if number==65:
        formula = re.split(r',\s*then\s*',body)[1].strip().rstrip('=')
        return numeric_choice(formula,reference,options,'inverse powers for a nonzero base')
    if number==71:
        return numeric_choice(body.rstrip().rstrip('='),reference,options,'exact arithmetic with prime powers',huge_expression)
    if number==72:
        values = {k:huge_expression(v.rstrip('.')) for k,v in options.items()}
        return audit('comparison using a common exponent',max(values,key=values.get),max(values,key=values.get)==reference,
                     [r'81<225<343,\quad 25<343',r'7^{333}=343^{111}>225^{111},\ 81^{111},\ 25^{111}'])
    raise ValueError(number)


def sci_check(calculated, reference, places=None):
    reference = re.sub(r'\s+(?:m|s|kg)$','',reference.strip())
    ref = notation(reference)
    expected = round_significant(calculated,places) if places else calculated
    if not ref:
        return False
    mantissa = sp.Rational(ref[1])
    if places and len(ref[1].lstrip('+-').replace('.','')) != places:
        return False
    return 1<=abs(mantissa)<10 and mantissa*10**sp.Integer(ref[2])==expected


def scientific_cases(number, body, reference, options):
    if number in {41,42}:
        values = re.split(r',\s*',body.split('.',1)[1].strip())
        return sorted_list(values,reference,expression,descending=number==42)
    if number in {43,44,45,46,47,48,50,54,55}:
        formulae = {43:'9.58*149597870700',44:'145900000/2.815',45:'8.681*10^25+1.024*10^26',
                    46:'2.5*10^8*8*60',47:'3*10^8/(1235*1000/3600)',48:'10*365*24*60*60',
                    50:'(2.52/90000)/100',54:'((9^31-1)/8)^2',55:'(4*10^(-9)-1/(3*10^8))/(1/(2.25*10^8)-1/(3*10^8))'}
        formula = formulae[number]
        actual = expression(formula)
        if number==55:
            return audit('travel time in air and water',actual,actual==expression(reference.removesuffix(' m')),
                         [r'\frac{1-h}{3\times10^8}+\frac{h}{2.25\times10^8}=4\times10^{-9}',r'h=0.6'])
        expected = reference.split(':')[-1] if number==47 else reference
        if number==54:
            actual = sp.Integer(sum(3**i for i in range(4, 61, 2)) + 10) ** 2
        places = 3 if number in {43,44,45,47,54} else None
        return audit('exact calculation and stated scientific rounding',str(actual),sci_check(actual, expected, places),
                     [convert_fragment(expected.strip().split(' ')[0] + ' ' + ' '.join(expected.strip().split(' ')[1:])).replace(' kg',r'\,\mathrm{kg}').replace(' m',r'\,\mathrm{m}').replace(' s',r'\,\mathrm{s}')])
    if number==49:
        ideal = expression('500*1000/(1.28*10^(-4))')
        claim = expression('4*10^9')
        return audit('capacity as an upper bound on particle count',ideal,ideal<claim and reference=='disagree',
                     [r'4\times10^9\cdot1.28\times10^{-4}=512000\ \mathrm{mm}^3>500000\ \mathrm{mm}^3'])
    if number==51:
        mass = expression('(2*3.82+1.99+3*2.66)*10^(-26)')
        count = 10/mass
        parts = subparts(reference)
        return audit('atomic mass sum and scientific rounding',(mass,count),sci_check(mass,parts['a'],3) and sci_check(count,parts['b'],3),
                     [r'(2\cdot3.82+1.99+3\cdot2.66)\times10^{-26}=1.761\times10^{-25}\approx1.76\times10^{-25}',
                      r'10/(1.761\times10^{-25})\approx5.68\times10^{25}'])
    if number==52:
        side = sp.real_root(expression('5.832*10^12'),3)
        parts = subparts(reference)
        check = all(text.split(':')[-1].strip()=='1' for text in parts.values())
        return audit('cube root of a volume ratio and squared side ratio',(side,side**2),
                     check and all(sci_check(v,parts[k].split(':')[0]) for k,v in zip('ab',(side,side**2))),
                     [r'\sqrt[3]{5.832\times10^{12}}=1.8\times10^4',r'(1.8\times10^4)^2=3.24\times10^8'])
    if number==53:
        model = sp.Integer(40)*sp.prod(20**i for i in range(2,11))/sp.prod(2**i for i in range(2,11))
        return audit('products of successive powers',model,sci_check(model,reference),[r'2\cdot(20/2)^{2+3+\cdots+10}\cdot20=4\times10^{55}'])
    if number in {60,61}:
        actual = expression(body.strip().rstrip('='))
        matches = []
        for label,option in options.items():
            number_text,rounding = option.split(',',1)
            places = int(re.search(r'[23]',rounding)[0])
            if sci_check(actual,number_text,places):
                matches.append(label)
        selected = options[reference].split(',')[0]
        return audit('scientific notation rounded to the precision of each choice',matches,matches==[reference],
                     [convert_fragment(body.strip().rstrip('='))+r'\approx '+convert_fragment(selected)])
    if number==62:
        values = {k:expression(v.rstrip('.')) for k,v in options.items()}
        return audit('comparison of exact scientific quantities',max(values,key=values.get),max(values,key=values.get)==reference,
                     [r'7.5\times10^{-7}>7.28\times10^{-7}>2.5814\times10^{-8}>3.18\times10^{-7}'
                      if False else r'7.5\times10^{-7}>7.28\times10^{-7}>3.18\times10^{-7}>2.5814\times10^{-8}'])
    raise ValueError(number)


RADIX = re.compile(r'([01]+(?:\.[01]+)?)\s*(?:\\textsubscript\{\s*2\s*\}|_\{?2\}?)')


def place_digits(text):
    match = re.fullmatch(r'(\d+)(?:\.(\d+))?(?:\\textsubscript\{\s*(2|10)\s*\})?',text.strip())
    if not match:
        raise ValueError('invalid positional number')
    before,after,base = match[1],match[2] or '',int(match[3] or 10)
    return before+after,base,tuple(range(len(before)-1,-len(after)-1,-1))


def radix_value(text):
    clean = text.strip().rstrip('.').replace(r'\(', '').replace(r'\)', '')
    match = RADIX.fullmatch(clean)
    if match:
        whole,dot,fraction = match[1].partition('.')
        return sp.Integer(int(whole,2)) + (sp.Rational(int(fraction,2),2**len(fraction)) if dot else 0)
    return expression(clean)


def binary_display(value):
    value = sp.Rational(value)
    places = int(value.q).bit_length()-1
    if int(value.q) != 2**places:
        raise ValueError('nonterminating binary expansion')
    integers = format(int(value.p),'b').zfill(places+1)
    return (integers if places==0 else integers[:-places]+'.'+integers[-places:])+'_{2}'


def radix_cases(number, body, reference, options):
    if 1<=number<=6:
        digits,base,powers = place_digits(body)
        table = reference.split(r'\\',1)
        printed_digits = tuple(re.findall(r'&\s*(\d)',table[0]))
        indices = re.findall(r'(\d+)\\textsuperscript\{([–−-]?\d+)\}',table[1])
        expected = tuple((base,power) for power in powers)
        candidates = tuple((int(b),int(e.translate(str.maketrans('–−','--')))) for b,e in indices)
        return audit('positional weights of individual digits',expected,printed_digits==tuple(digits) and expected==candidates,[])
    if number in {9,10,12,56}:
        digits,base,powers = place_digits(body.strip().rstrip('=').strip())
        calculated = tuple((int(d),base,p) for d,p in zip(digits,powers))
        def terms(text):
            return tuple((int(d),int(b),int(e.translate(str.maketrans('–−','--')))) for d,b,e in re.findall(r'(\d)\s*×\s*(\d+)\\textsuperscript\{([–−-]?\d+)\}',text))
        agree = [k for k,v in options.items() if terms(v)==calculated]==[reference] if options else terms(reference)==calculated
        return audit('expanded positional form',calculated,agree,['+'.join(rf'{d}\cdot{b}^{{{p}}}' for d,b,p in calculated)])
    if number in {17,18,23,24,*range(32,38),57,59,60}:
        value = radix_value(body.strip().rstrip('='))
        matches = [k for k,v in options.items() if radix_value(v)==value]==[reference] if options else value==radix_value(reference)
        display = binary_display(value) if number not in {17,18,59} else sp.latex(value)
        return audit('exact positional-notation conversion',display,matches,[convert_fragment(body.rstrip().rstrip('='))+'='+display])
    if number==31:
        values = sorted(set(permutations('0000111')))
        maximum = ''.join(values[-1])
        proposed = subparts(reference)
        decimal = int(maximum,2)
        return audit('greatest binary arrangement and its denary value',decimal,radix_value(proposed['a'])==decimal and expression(proposed['b'])==decimal,
                     [rf'{maximum}_2=2^6+2^5+2^4={decimal}'])
    if number==38:
        bits = (600).bit_length()
        return audit('binary display length',bits,bits>9 and reference=='no',[r'2^9\le600<2^{10},\quad 600=1001011000_2'])
    if number==39:
        values = re.split(r',\s*',body.split('.',1)[1].strip())
        return sorted_list(values,reference,radix_value)
    if number==40:
        values = (6,2**4+2**3+6)
        proposed = subparts(reference)
        return audit('denary to binary conversion',values,tuple(radix_value(proposed[k]) for k in 'ab')==values,
                     [str(v)+'='+binary_display(v) for v in values])
    if number==53:
        return audit('parity from the last binary digit', 'odd',reference=='odd number',[r'(\underbrace{11\ldots1}_{n})_2=2^n-1\equiv1\pmod2'])
    if number==54:
        return audit('binary addition with carrying', 'n',reference=='n',
                     [r'(2^{n+1}-1)+(2^n-1)=2^{n+1}+\sum_{j=1}^{n-1}2^j',r'1+(n-1)=n'])
    if number==55:
        digits,base,powers = place_digits('912.3045')
        exponent = powers[digits.index('4')]
        return audit('decimal place value',exponent,[k for k,v in options.items() if expression(v.rstrip('.'))==sp.Integer(base)**exponent]==[reference],[r'10^{-3}'])
    if number==58:
        text = re.split(r'the denary number\s+|\s+to a binary number',body)[1]
        return numeric_choice(text,reference,options,'exact binary expansion of a dyadic fraction',radix_value)
    raise ValueError(number)


def indices_review(key, question, body, reference, options):
    if key[0]==1:
        return index_cases(key[1],question if options else body,reference,options)
    if key[0]==2:
        return scientific_cases(key[1],question if options else body,reference,options)
    return radix_cases(key[1],question if options else body,reference,options)


def indices_source(key, question, reference, item):
    original_question,original_answer = question,reference
    if key in {(1,37),(1,38)}:
        question = re.sub(r'as a positive power of the base ([23])',r'using only positive powers of base \1',question)
    elif key==(2,51):
        reference = reference.replace('1.761 ×','1.76 ×')
    elif key==(3,38):
        question = 'Can a calculator display the binary representation of 600 in a single result if its screen can show at most nine digits? Explain your answer.'
    elif key==(3,54):
        question = r'Let \(n\) be a positive integer. One binary number consists of \(n+1\) consecutive 1s, and another consists of \(n\) consecutive 1s. How many 1s are in their sum when written in binary?'
    if question!=original_question:
        item.update(original_question=original_question,corrected_source_question=True)
    if reference!=original_answer:
        item.update(original_answer=original_answer,corrected_source_answer=True)
    return question,reference
