"""Audit introductory expressions, formulas, and sequences in the 1A workbook."""

from dataclasses import dataclass
from itertools import combinations
import re

import sympy as sp

from .consolidation_math_check import algebraically_equal, answer_variants, assignments, expression, subparts
from .consolidation_figures import foundation_cells, foundation_dots
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import Comparison, evaluate, formula_latex, percentage_review

METHOD = 'algebraic expressions, substitution and sequences'
DECORATIONS = ({28, 51, 57, 59}, {34, 40, 45}, {12, 13, 14, 16, 35, 43, 45, 46})


def naked(text):
    text = text.replace(r'\(', '').replace(r'\)', '').replace(r'\$', '').strip().rstrip('.')
    return re.sub(r'\s+(?:cm|m|h|km/h|g|marks)(?:\\textsuperscript\{2\})?$', '', text).strip()


@dataclass(frozen=True)
class Algebra:
    formula: str

    def compute(self):
        return evaluate(self.formula)

    def matches(self, answer):
        return all(algebraically_equal(expression(naked(value)), self.compute()) for value in answer_variants(answer))

    def working(self):
        return rf'\({formula_latex(self.formula)}\)'


@dataclass(frozen=True)
class Formula(Algebra):
    subject: str

    def matches(self, answer):
        for variant in answer_variants(answer):
            sides = naked(variant).split('=')
            if len(sides) != 2 or sides[0].strip() != self.subject:
                return False
            if not algebraically_equal(expression(sides[1]), self.compute()):
                return False
        return True

    def working(self):
        return rf'\({self.subject}={formula_latex(self.formula)}\)'


@dataclass(frozen=True)
class EvaluatedFormula:
    left: object
    right: object
    given: dict
    variable: object

    def reduced(self):
        left, right = (side.subs(self.given) for side in (self.left, self.right))
        return left, right

    def compute(self):
        left, right = self.reduced()
        equation, denominator = sp.fraction(sp.cancel(left - right))
        if equation.free_symbols != {self.variable}:
            raise ValueError('formula has more unknown symbols than requested')
        polynomial = sp.Poly(equation, self.variable)
        if polynomial.degree() != 1:
            raise ValueError('expected a unique linear substitution')
        coefficient, constant = polynomial.all_coeffs()
        value = -constant / coefficient
        if not value.is_real or not value.is_finite or denominator.subs(self.variable, value) == 0:
            raise ValueError('formula substitution out of domain')
        return value

    def matches(self, answer):
        value = self.compute()
        return all(expression(naked(part)) == value for part in answer_variants(answer))

    def working(self):
        left, right = map(sp.latex, self.reduced())
        equation = f'{left}={right}'
        result = f'{self.variable}={sp.latex(self.compute())}'
        return r'\(' + (result if equation == result else equation + r',\quad ' + result) + r'\)'


def parsed_formula(body):
    body = body.replace(r'\(', '').replace(r'\)', '')
    statement = re.fullmatch(r'Consider the formula (.+?)\.\s*(If .+|\(a\).+)', body.strip(), re.I | re.S)
    if not statement:
        return None
    lhs, rhs = map(expression, statement[1].split('='))
    problems = subparts(statement[2])
    checks = []
    for problem in problems.values():
        request = re.fullmatch(r'If (.+),\s*(?:find|then)\s+([A-Za-z])\s*=?\.?', problem.strip(), re.I | re.S)
        if not request:
            return None
        given = assignments(request[1])
        if not given:
            return None
        variable = sp.Symbol(request[2], real=True)
        checks.append(EvaluatedFormula(lhs, rhs, given, variable))
    return tuple(checks)


def formula_definition(text):
    sides = naked(text).split('=')
    return len(sides) == 2 and len(set().union(*(expression(side).free_symbols for side in sides))) >= 2


def formula_classification(body, reference, options):
    if options:
        letters = [letter for letter, text in options.items() if formula_definition(text)]
        return (METHOD, ', '.join(letters), letters == [reference]), []
    parts, answers = subparts(body), subparts(reference)
    if parts.keys() != answers.keys():
        return None
    values = [formula_definition(text) for text in parts.values()]
    keys = [text.strip().lower() == 'yes' for text in answers.values()]
    if any(text.strip().lower() not in {'yes','no'} for text in answers.values()):
        return None
    return (METHOD, str(values), values == keys), []


WORD_FORMULAS = {
    17: Amount('15000+1200'), 18: Amount('5+3*30'), 19: Amount('2000*8-5000'),
    21: Amount('(60+3*72)/4'),
    22: (Formula('l*w', 'A'), Amount('800*600')),
    34: Amount('45.6/6'),
    35: Comparison('(6*84+7*94+5*88)/18','>','90'),
    36: (Formula('20*x+50*y','A'), Amount('20*8+50*5')),
    37: (Formula('100*(a-b)','D'), Amount('100*(1.85-1.68)')),
    38: (Formula('3600*k','n'), Amount('3600*5.5')),
    39: (Formula('l*w*h/k^3','N'), Amount('(100/20)*(80/20)*(120/20)')),
    40: (Formula('8*m+12*n','P'), Comparison('8*60+12*50','>','1000')),
    41: (Formula('b*h/2','A'), Amount('2*144/32')),
    42: (Formula('P-(380*x+180*y)','C'), Amount('380*5+180*6+20')),
    43: (Formula('a+a/2+(2*(a/2)+30)','T'), Amount('(120-30)+(120-30)/2+120')),
    44: (Formula('(l/2)*(6*w)-l*w','D'), Amount('60*3/2')),
    45: (Formula('(M-a-b)/c','R'), Comparison('3000/2','<','1000+800')),
    51: Formula('(N*x-k)/y','n'), 52: Amount('18*18/5'),
}


TO_EXPRESSION = {
    1: ('4*a/(5*b)','x*7*y'),
    2: ('6+a*2*b','x^3-y^2'),
    3: ('7*(a+b)','8/(3*x*y)'),
    4: ('9-(a+8*b)','3*(4*x+4*y)'),
    30: ('(2*a+2*b)*a*b','(3*x*y)/z^2'),
    31: ('(7*a+b)+7*a*b','(5*x+y)-(x+5*y)'),
    32: ('(3*a/(5*b))*c^2','5/(2*x-x*8*y)'),
    33: ('9*a*b-a^2','(y+x)/(3*x+y)'),
    61: '6*x*(2*a+b)',
}

FROM_WORDING = {
    5: ('2+a','y-x'), 6: ('a^2*b^2','3*x*y/5'), 7: ('a*(4*b-1)','(4*x*y)^2'),
    8: ('-1*(a/b)','1-(x+y)'), 34: ('(5*a*b)*(2+a)','y^k*6*x'),
    35: ('4*3*a-(3*b+4)','x^2-(x*y-6*x)'), 36: ('(c+1)/(a-b)','x*y/(x+y)-1'),
    37: ('(a+2*b)*(2*a+b)/3','a^3-b^3/(2*a)'),
}

WORD_EXPRESSIONS = {
    24: 'a-b', 25: 'y/x', 26: '6*m+8*n', 27: '3*r/t', 28: ('4*k','k^2'),
    29: ('a+2*b+a+3*b','(2*b+3*b)*h/2'),
    46: 'x/2+y', 47: '(3*m+8*n)/(3+8)', 48: 'k+(k+80)+(k+80-20)', 49: 'x/4-3',
    50: 'y-500-300', 51: 'q/(p-12)', 53: ('60/n','x/(60/n)'), 54: '500*h/100', 55: '5000+2*m',
    56: ('2*6-(n-6)','2*(n-6)-6'), 58: '(2*x-6)+6-4', 59: '(m-10)+(n+10)/3',
    60: 'k/(k/20+2)', 66: '(n-15)/(n+m)', 68: '200/(y-6)-200/y',
}


def terms(text):
    result = expression(naked(text), evaluate=False)
    return addends(result)


def addends(result):
    if result.is_Add:
        return tuple(term for child in result.args for term in addends(child))
    return (sp.cancel(result),)


def symbol_part(term):
    return term.as_coeff_Mul()[1]


def check_terms(body, reference):
    values = terms(body)
    parts = subparts(' '.join(reference.split()))
    if set(parts) != {'a','b','c'}:
        return None
    groups = {}
    for term in values:
        groups.setdefault(symbol_part(term), []).append(term)
    constants = sum(groups.get(sp.S.One, ()), sp.S.Zero)
    like = [term for group in groups.values() if len(group)>1 for term in group]
    proposed_like = [expression(naked(value)) for value in re.split(r',| and ',parts['b']) if value.strip()]
    proposed_unlike = re.split(r',',parts['c'].split('(any one',1)[0].strip())
    valid_pairs = [{a,b} for a,b in combinations(values,2) if symbol_part(a) != symbol_part(b)]
    for proposed in proposed_unlike:
        pair = [expression(naked(value)) for value in proposed.split(' and ')]
        if len(pair)!=2 or set(pair) not in valid_pairs:
            return (METHOD, str(values), False), []
    consistent = expression(naked(parts['a'])) == constants and sorted(like,key=str) == sorted(proposed_like,key=str)
    return (METHOD, str(values), consistent), []


def expression_review(key, body, reference, options):
    _, number = key
    if number in (9,10):
        cleaned = body.split('In each of the following algebraic expressions, write down')[0].strip()
        checks = tuple(Amount(str(len(terms(text)))) for text in subparts(cleaned).values())
        return percentage_review(checks, reference, options, method=METHOD)
    if 11 <= number <= 16:
        return check_terms(body, reference)
    if number == 52:
        base, height = evaluate('x'), evaluate('h')
        same_area = base * height == base * (2 * height) / 2
        return (METHOD, str(base * height), same_area and reference.lower() == 'agree'), [
            r'\(A_{\mathrm{parallelogram}}=xh,\quad A_{\mathrm{triangle}}=\frac{x(2h)}{2}=xh\)',
        ]
    if number == 62:
        target = re.search(r'‘([^’]+)’', body)
        if not target:
            return None
        interpretations = dict(zip('ABCD', ('5*b+4*c-3*a','3*a-(5*b+4*c)',
                                          '3*a-(5*b+4*c)','3*a-5*b+4*c')))
        candidates = [letter for letter, formula in interpretations.items()
                      if algebraically_equal(expression(target[1]), evaluate(formula))]
        return (METHOD, ', '.join(candidates), candidates == [reference]), [r'\((3a-5b)+4c\)']
    if number == 63:
        target = re.search(r'algebraic expression (.+?)\.', body)
        if not target:
            return None
        values = terms(target[1])
        claims = (len(values) == 4, symbol_part(evaluate('2*m^2')) == symbol_part(evaluate('6*m')),
                  sum(term for term in values if term.is_number) == 3)
        return statement_choice(claims, reference, options, [
            r'\(2m^2,\ 6m,\ -2n,\ -3\)',
            r'The two terms in \(m\) have different exponents. The constant term is \(-3\).',
        ])
    if number == 67:
        grace = evaluate('x')
        jason = 2 * grace - 4
        regina = jason / 2 + 4
        claims = {'A': (jason-grace).is_positive and (jason-regina).is_positive,
                  'B': (grace-regina).is_positive and (jason-regina).is_positive,
                  'C': regina == grace, 'D': (regina-grace).is_positive}
        candidates = [letter for letter in options if claims[letter]]
        return (METHOD, ', '.join(candidates), candidates == [reference]), [
            r'\(J=2x-4,\quad R=\frac{J}{2}+4=x+2>x\)',
        ]
    if number in FROM_WORDING:
        # The sample wording was translated clause by clause and checked
        # against the printed expressions for both subparts.
        parts = subparts(body)
        candidates = FROM_WORDING[number]
        if parts.keys() != subparts(reference).keys() or len(parts) != len(candidates):
            return None
        matches = all(Algebra(formula).matches(value) for formula,value in zip(candidates,parts.values()))
        return (METHOD, ', '.join(candidates), matches), [Algebra(value).working() for value in candidates]
    model = TO_EXPRESSION.get(number, WORD_EXPRESSIONS.get(number))
    if model is None:
        return None
    checks = tuple(map(Algebra,model)) if isinstance(model,tuple) else Algebra(model)
    return percentage_review(checks, reference, options, method=METHOD)


def formula_review(key, body, reference, options):
    number = key[1]
    if number <= 4 or number == 46:
        return formula_classification(body,reference,options)
    if number == 20:
        values = re.fullmatch(r'\s*(.+?) mL or (.+?) L\s*',reference)
        total = evaluate('300*8')
        correct = values is not None and evaluate(values[1]) == total and evaluate(values[2])*1000 == total
        return (METHOD, str(total), correct), [Amount('300*8').working()]
    model = WORD_FORMULAS.get(number) or parsed_formula(body)
    return percentage_review(model, reference, options, method=METHOD)


@dataclass(frozen=True)
class TermsAt:
    formula: str
    indices: tuple[int, ...]
    initial: tuple[str, ...] = ()

    def term(self, index):
        if self.formula == 'n!/6':
            return sp.factorial(index)/6
        return evaluate(self.formula).subs(sp.Symbol('n',real=True),index)

    def compute(self):
        return tuple(self.term(i) for i in self.indices)

    def matches(self, answer):
        entries = [value.split('=',1)[-1] for value in answer.split(',')]
        if len(entries) != len(self.indices):
            return False
        if self.initial and any(self.term(i) != evaluate(a) for i,a in enumerate(self.initial,1)):
            return False
        return all(algebraically_equal(expression(naked(value)), term) for value,term in zip(entries,self.compute()))

    def working(self):
        rule = formula_latex(self.formula)
        entries = r',\quad '.join(rf'a_{{{index}}}={sp.latex(value)}' for index,value in zip(self.indices,self.compute()))
        return rf'\(a_n={rule},\quad {entries}\)'


NEXT = {
    1: TermsAt('3+4*(n-1)',(5,6),('3','7','11','15')),
    2: TermsAt('19-9*(n-1)',(5,6),('19','10','1','-8')),
    3: TermsAt('(2*n-1)/(2*n+1)',(5,6),('1/3','3/5','5/7','7/9')),
    4: TermsAt('(-1)^n/(n+4)',(5,6),('-1/5','1/6','-1/7','1/8')),
    5: TermsAt('(-3)^(n-1)',(5,6),('1','-3','9','-27')),
    6: TermsAt('64/2^(n-1)',(5,6),('64','32','16','8')),
    7: TermsAt('n+6',(1,2,3)), 8: TermsAt('5*n-1',(1,2,3)),
    9: TermsAt('8*(n-2)',(1,2,3)), 10: TermsAt('(3*n+2)/5',(1,2,3)),
    11: TermsAt('3*n/2-1',(1,2,3)), 12: TermsAt('-2*(-n+5)',(1,2,3)),
    13: TermsAt('-4-5*(n-1)',(5,6),('-4','-9','-14','-19')),
    14: TermsAt('(-1)^(n-1)*(n+1)',(5,6),('2','-3','4','-5')),
    15: TermsAt('5*2^(n-1)',(6,),('5','10','20','40')),
    16: TermsAt('6/3^(n-1)',(6,),('6','2','2/3','2/9')),
    17: TermsAt('(-1/12)*(-3)^(n-1)',(7,),('-1/12','1/4','-3/4','9/4')),
    18: TermsAt('3*n^2+1',(1,2,3)), 19: TermsAt('(10-5*n)/2',(8,10)),
    20: TermsAt('6-8*n^2',(1,2,3)), 21: TermsAt('4/(1-3*n)',(7,12)),
    22: Amount('(-2)^2-3*(-2)+1'), 23: Amount('(6*5-1)/5'),
    24: TermsAt('3-n*(n+1)/2',(5,6),('2','0','-3','-7')),
    25: TermsAt('2*n^2',(5,6),('2','8','18','32')),
    26: TermsAt('n!/6',(5,6),('1/6','1/3','1','4')),
    27: TermsAt('(n-1)/(n+1)',(5,6),('0','1/3','1/2','3/5')),
    28: TermsAt('(n+1)/4',(5,6),('1/2','3/4','1','5/4')),
    29: TermsAt('n^2/(n+1)',(5,6),('.5','4/3','2.25','3.2')),
    30: TermsAt('(n+2)/(2*n+3)',(1,2,3)), 31: TermsAt('(n+1)/(2*n^2+n+1)',(6,9)),
    32: TermsAt('2^n-2*n',(4,5)), 33: TermsAt('(n-2)/(5-3*n)',(1,2,3)),
    34: TermsAt('2*n/(-n^2-2*n+3)',(5,8)), 35: TermsAt('3^(2*n-1)/4^n',(1,2,3)),
    39: Amount('5-(-2)'), 40: Amount('3*(3*(-3)-2*8)-2*(-3)'), 41: Amount('-12+3*(-12-3*7)'),
    46: (Amount('(-1)^(10-1)*10'),Amount('5*(20-10)')),
    49: TermsAt('1-3*n',(6,)), 50: TermsAt('2^(n+1)',(7,)),
    58: Amount('18+2*(18-(-10))'), 59: Amount('(26+(14+26)/2)/2'),
    60: Amount('4*(-3)-3'), 61: Amount('(-1)^3-2*(-1)^2+3*(-1)'),
}


def sequence_membership(formula, value):
    n = sp.Symbol('n',real=True)
    frac = sp.cancel(evaluate(formula)-value)
    numerator, denominator = sp.fraction(frac)
    polynomial = sp.Poly(numerator,n)
    if polynomial.degree() != 1:
        return None
    a,b = polynomial.all_coeffs()
    index = -b/a
    return index.is_integer and index > 0 and denominator.subs(n,index) != 0, index


def statement_choice(claims, reference, options, working):
    candidates = [letter for letter, text in options.items()
                  if tuple(bool(re.search(rf'\b{i}\b', text)) for i in ('I', 'II', 'III')) == claims]
    return (METHOD, ', '.join(candidates), candidates == [reference]), working


def square_pattern_review(reference):
    rows = [line.split('&') for line in reference.splitlines() if re.match(r'F\\textsubscript', line)]
    published = [tuple(numbers(value)[0] for value in row[1:]) for row in rows if len(row) == 3]
    measured = []
    for n in (1, 2, 3):
        cells = set(foundation_cells(n))
        perimeter = sum((x + dx, y + dy) not in cells for x, y in cells
                        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)))
        measured.append((len(cells), perimeter))
    target_area = (60 - 2) // 2
    consistent = published == measured and numbers(subparts(reference)['b']) == [target_area]
    return (METHOD, str((measured, target_area)), consistent), [
        r'Each new square shares one edge with an adjacent square in the chain. '
        r'For \(N\) squares there are \(N-1\) shared edges.',
        r'\(P=4N-2(N-1)=2N+2,\quad 60=2N+2,\quad N=29\)',
    ]


def sequence_review(key, body, reference, options):
    number = key[1]
    if number in (36, 37, 38, 56, 57):
        rule, index = {
            36: ('2*(n+2)', 5), 37: ('5+3*(n-1)', 8), 38: ('7+4*(n-1)', 9),
            56: ('9+4*(n-1)', 9), 57: ('(n+1)^2+4*n', 7),
        }[number]
        model = TermsAt(rule, (index,))
        if any(len(foundation_dots(number, n)) != model.term(n) for n in (1, 2, 3)):
            return None
        return percentage_review(model, reference, options, method=METHOD)
    if number == 47:
        side = '2*n+1'
        area_sum = '(2*n+1)^2+(2*n+3)^2'
        parts = subparts(reference)
        models = (TermsAt(side, (8,)), TermsAt(area_sum, (8,), ('34', '74', '130', '202')))
        consistent = parts.keys() == {'a', 'b'} and all(model.matches(text) for model, text in zip(models, parts.values()))
        return (METHOD, str([model.compute()[0] for model in models]), consistent), [
            r'\(s_8=3+7(2)=17,\quad s_9=19\)',
            r'Add the areas of consecutive squares. \(a_8=17^2+19^2=650\).',
        ]
    if number == 48:
        return square_pattern_review(reference)
    if number in (42,43):
        result,index = sequence_membership('4*n-2' if number==42 else '(3-2*n)/4',38 if number==42 else -120)
        return (METHOD,str(index),reference.lower()==('yes' if result else 'no')),[rf'\(n={sp.latex(index)}\)']
    if number == 44:
        return (METHOD, 'upper bound -1', reference.lower()=='disagree'), [r'\(-2^n+1\le -1<257\quad(n\ge1)\)']
    if number == 45:
        group = (TermsAt('n*x',(5,6),('x','2*x','3*x','4*x')),
                 TermsAt('n*x+n-1',(5,6),('x','2*x+1','3*x+2','4*x+3')),
                 TermsAt('x^n/(n*y)',(5,6),('x/y','x^2/(2*y)','x^3/(3*y)','x^4/(4*y)')))
        parts = subparts(reference)
        if set(parts) != {'a','b','c'}:
            return None
        correct = all(rule.matches(text) for rule,text in zip(group,parts.values()))
        return (METHOD,str([rule.compute() for rule in group]),correct),[rule.working() for rule in group]
    if number in (51,52):
        formula = '-1-n' if number==51 else '(n+1)/(2*n)'
        indexes = {letter: sequence_membership(formula,expression(naked(text))) for letter,text in options.items()}
        candidates = [letter for letter, (is_member,_) in indexes.items() if not is_member]
        working = [rf'\({letter}:\ n={sp.latex(index)}\)' for letter,(_,index) in indexes.items()]
        return (METHOD, ', '.join(candidates), candidates==[reference]),working
    if number in (54,55,62):
        if number==54:
            claims = (TermsAt('(3-2*n)/n',(12,)).compute()[0]==-sp.Rational(7,4),
                      bool(sequence_membership('(3-2*n)/n',-1)[0]), TermsAt('(3-2*n)/n',(1,)).compute()[0]<=0)
            working = [r'\(a_{12}=-7/4,\quad a_3=-1,\quad a_1=1>0\)']
        elif number==55:
            n=sp.Symbol('n',integer=True)
            claims = (TermsAt('6*n-3',(18,)).compute()[0]==105, bool(sequence_membership('6*n-3',87)[0]),
                      ((6*n-3)/3).is_integer)
            working = [r'\(a_{18}=105,\quad a_{15}=87,\quad a_n=3(2n-1)\)']
        else:
            x=sp.Symbol('x',real=True)
            polynomial=(x-1)**2*(x+2)**2+1
            claims = (polynomial.subs(x,2)==17, polynomial.subs(x,1)==polynomial.subs(x,-2),
                      sp.ask(sp.Q.nonnegative((x-1)**2*(x+2)**2)) is True)
            working = [r'\(y(2)=17,\quad y(1)=y(-2)=1,\quad (x-1)^2(x+2)^2\ge0\)']
        return statement_choice(claims, reference, options, working)
    if number==53:
        n=sp.Symbol('n',real=True)
        condition=sp.solve_univariate_inequality(n**2-2*n-4<0,n,relational=False)
        if not isinstance(condition,sp.Interval):
            return None
        count=int(sp.ceiling(condition.end))-1
        return percentage_review(Amount(str(count)),reference,options,method=METHOD)
    return percentage_review(NEXT.get(number),reference,options,method=METHOD)


def foundation_review(key, body, reference, options):
    body=body.strip()
    if key[0]==1 and key[1]==57:
        values=reference.split(' and ')
        model=('a-50/3','a+50/3')
        correct=len(values)==2 and all(Algebra(v).matches(a) for v,a in zip(model,values))
        return (METHOD,', '.join(model),correct),[r'\(a-50/3,\quad a+50/3\)', 'Keep the first value only if it is positive.']
    return (expression_review,formula_review,sequence_review)[key[0]-1](key,body,reference,options)


def foundation_source(key, question, answer, item):
    conditions={
        (1,56): 'For (b), assume that Ken answered all the questions.',
        (1,60): 'Assume that the new pieces use up the wire exactly.',
        (2,39): 'Treat l, w and h as the internal dimensions and assume each is a whole multiple of k.',
    }
    if key in conditions:
        condition=conditions[key]
        item.update(original_question=question,added_source_condition=condition)
        question += '\n' + condition
    if key == (1,10):
        question=question.removesuffix('In each of the following algebraic expressions, write down').strip()
    if key[0]==1 and 11<=key[1]<=16:
        question='For the following expression, write down\n'+question
    if key == (3,60) and 'y = 4n' in question:
        item.update(original_question=question,corrected_source_question=True)
        question=question.replace('y = 4n','y = 4x')
    if key == (2,45):
        item.update(original_question=question, added_source_condition='In (a), assume the monster survives skills A and B.')
        question=question.replace('(a)\t', '(a)\tAssume the monster survives skills A and B. ', 1)
    if key == (3,51):
        question=question.replace(r'a\textsubscript{n} = –1\textsuperscript{2n} – n', r'\(a_n=-1^{2n}-n\)')
    if key == (3,34):
        item.update(original_question=question, added_source_condition=r'The rule is defined for \(n\ge2\).')
        question=question.replace('The nth term', r'For \(n\ge2\), the nth term', 1)
    return question,answer


def foundation_note(key):
    return {
        (2,45): ('For (b), use skill C first to reduce the monster’s health to 1500. '
                 'Skills A and B can then deal 1800 damage in total.'),
        (3,34): r'At \(n=1\), the denominator is zero. Both requested indices are in the domain.',
        (3,53): r'The inequality holds for \(1-\sqrt5<n<1+\sqrt5\), giving \(n=1,2,3\).',
        (3,57): r'Pattern \(n\) has an \((n+1)\)-by-\((n+1)\) square and \(n\) additional dots on each of its four arms.',
    }.get(key,'')
