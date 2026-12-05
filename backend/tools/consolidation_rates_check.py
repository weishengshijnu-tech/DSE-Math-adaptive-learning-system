"""Check the bilingual rates, ratios, and proportionality workbook."""

from dataclasses import dataclass
import re

import sympy as sp

from .consolidation_foundation_check import Formula
from .consolidation_math_check import expression, linear_equation, subparts
from .consolidation_measurement_check import Amount, numbers
from .consolidation_percentage_check import Comparison, decimal_or_latex, evaluate, formula_latex, percentage_review
from .consolidation_ratio_check import RATIO_SEPARATOR, proportion_lhs, ratio_from_relations, reduced_ratio, solve_ratio

METHOD = 'rates, ratios and proportionality'
DECORATIONS = {
    'en': ({15, 29, 30, 31, 32, 33, 38, 43, 44, 45}, {38, 47, 50, 51, 61, 62, 65, 66, 67, 68}, {28, 31}),
    'zh-HK': ({14, 15, 21, 29, 30, 31, 32, 33, 38, 42, 44, 45},
              {38, 47, 50, 51, 61, 62, 63, 65, 66, 67}, {29, 30}),
}


@dataclass(frozen=True)
class Ratio:
    terms: tuple[str, ...]
    scale: bool = False

    def compute(self):
        values = tuple(map(evaluate, self.terms))
        return tuple(value / values[0] for value in values) if self.scale else reduced_ratio(values)

    def matches(self, answer):
        return self.proposed(answer) == self.compute()

    def proposed(self, answer):
        terms = RATIO_SEPARATOR.split(answer.strip(' 。.'))
        try:
            return tuple(expression(term.strip()) for term in terms)
        except ValueError:
            return ()

    def equivalent(self, answer):
        values = self.proposed(answer)
        return len(values) == len(self.terms) and reduced_ratio(values) == self.compute()

    def working(self):
        operands = ' : '.join(formula_latex(t) for t in self.terms)
        result = ' : '.join(decimal_or_latex(sp.sympify(value)) for value in self.compute())
        return rf'\({operands}={result}\)'


@dataclass(frozen=True)
class Quantities:
    formulas: tuple[str, ...]

    def compute(self):
        return tuple(map(evaluate, self.formulas))

    def matches(self, answer):
        return tuple(numbers(answer)) == self.compute()

    def working(self):
        return r'\(' + r',\quad '.join(Amount(formula).working()[2:-2] for formula in self.formulas) + r'\)'


def rate_model(number):
    return {
        1: '20/5', 2: '285/3', 3: '45000/3', 4: '10200/12',
        5: Amount('100/90', significant=3), 6: '4675/4.25', 7: '39/6', 8: '86/2',
        9: '54/.6', 10: '8/100', 11: '1400/50', 12: '12*3.5', 13: ('154/110', '110*(90/60)'),
        14: ('35*30', '189000/35/60'),
        15: Comparison('2*60', '>', '75', 'speedboat|快艇', 'car|汽車'),
        16: Comparison('3/(60+5)', '>', '4/(60+40)', 'Barry|傲然', 'Adrian|焯康'),
        17: ('1020/6', '1020/(6*2)'), 18: ('15345/5.5', '15345/(5.5*9)'),
        19: ('28/8', '28/(8*(350/1000))'), 20: ('30*24', '2448/(30*24)'),
        21: ('90/12', Amount('12/90', significant=3), '1500*(12/90)'),
        22: ('15/48', Amount('15*400/(48*60)', significant=3)),
        23: ('324/(90/60)', '324*1000/(90*60)'),
        24: Amount('2*384400*1000/2.65', significant=3),
        25: ('900/3', '900/3*10*10'), 27: ('(2250/2.5-200)*.75', '(2250/2.5+200)*135/60'),
        28: ('25.2/6', '(25.2/6)*12/14'),
        29: ('6/60', Comparison('6/60*1024*2', '>=', '200')),
        30: ('28.2/6', Comparison('250', '>=', '28.2/6*60*.95')),
        31: (Comparison('80/3', '>', '60/(150/60)', 'Daisy|詠詩', 'Christine|皓欣'),
             Comparison('80/3*7.5', '>=', '210')),
        32: ('100/5', Comparison('100/5*3', '>=', '10*5')),
        33: ('3*7/.5', Comparison('3*7/.5*4*2', '>=', '50*7', when_false='no|不能')),
        34: ('.12*15', '540/(.12*15)'), 35: ('1.125/.3', '.3*5*3.4'),
        36: ('42.5/50', '156/25', '510/(42.5/50)*(156/25)'),
        37: ('4/2', '5/2', '34/(4/2)+20/(5/2)'),
        38: ('2400/60', Comparison('(2400/60+2400/60-10)*90', '>=', '6000')),
        39: '(2700+(2700/60-9)*120)/180',
        40: '(360-8*10)/(10+30)',
        41: ('(5*(9*60)-2100)/(5-3)/60', '5*(9*60-(5*(9*60)-2100)/(5-3))'),
        43: Quantities(('(2*15-15)/(2+1)', '15+(2*15-15)/(2+1)')),
        44: '300/(1/(1.8+1)-1/(1.8+1.2))/1000',
        46: '279*1000/(5*3600)',
        47: Comparison('1020/25.5', '=', '1200/30',
                       'They have the same average typing speed|兩人的平均速率相同', ''),
        48: '150/((110-50)*1000/3600)', 49: '200*(193.75/25)*(43.5/50)',
        50: '(4*(45/60)+4.6*(2-45/60))/2',
        51: '48*(56*2.75-144)/(56-48)',
    }.get(number)


def minimum_packs(reference):
    # Costs are represented in cents, and every additional pack raises the cost.
    packs = [(a, b, 1400*a + 2970*b) for a in range(7) for b in range(4) if 4*a + 9*b >= 21]
    a, b, price = min(packs, key=lambda bundle: bundle[2])
    parts = subparts(reference)
    if parts.keys() != {'a', 'b'}:
        return None
    per_orange = Amount(f'{price}/100/21', significant=3)
    consistent = numbers(parts['a']) == [sp.Rational(7, 2), sp.Rational(33, 10)] and numbers(parts['b']) == [a, b, per_orange.compute()]
    costs = r',\quad '.join(f'{i}A+{j}B:{cost/100:g}' for i, j, cost in packs
                           if i == max(0, (21 - 9*j + 3)//4))
    return (METHOD, str((a, b, per_orange.compute())), consistent), [rf'\({costs}\)', per_orange.working()]


def two_pipes(reference):
    a, b = sp.symbols('a b')
    simultaneous = 10*60
    first, second = evaluate('4.5*60'), evaluate('(17+1/3)*60')
    speeds = sp.solve([simultaneous*(a+b)-8400, first*a+second*b-8400], (a, b))
    times = [divmod(int(8400 / speeds[pipe]), 60) for pipe in (a, b)]
    parts = subparts(reference)
    consistent = parts.keys() == {'a', 'b'} and numbers(parts['a']) == [speeds[a], speeds[b]]
    consistent = consistent and numbers(parts['b']) == [value for time in times for value in time]
    return (METHOD, str((speeds, times)), consistent), [
        r'\(600(a+b)=8400,\quad 270a+1040b=8400\)',
        rf'\(a={speeds[a]},\quad b={speeds[b]},\quad 8400/a=1050,\quad 8400/b=1400\)',
    ]


def ratio(*terms, scale=False):
    return Ratio(tuple(map(str, terms)), scale)


def ratio_model(number):
    return {
        20: ratio(14, '14+16'), 22: ratio('.5-.15', '.5'), 23: ratio('200+300', 200),
        24: ratio('8+10', '17+10'), 25: (ratio(20, 30), ratio('20+30', 20)),
        26: ratio(150, '1.75*100', 165), 27: ratio(36, 60, '120-36-60'),
        28: '252*3/(25+3)', 29: Quantities(('60*7/10', '60*3/10')),
        30: Quantities(('3000*5/15', '3000*4/15', '3000*6/15')),
        31: '180/2*3', 32: '2/4*(7+9+4)', 33: '45/3*(2+3+7)',
        34: (ratio(2, '100*100', scale=True), ratio('4*10', 8, scale=True), ratio(5, '6*100000', scale=True)),
        35: ('800*100/4000', '3/10/.06'), 36: ('7*6000/100', '9*21000/100'),
        37: ratio('4.5', '1035*100', scale=True), 38: '.8*10/100',
        39: (Quantities(('4*150/100', '3.6*150/100')), '(4*150/100)*(3.6*150/100)'),
        42: (ratio(2, 1), ratio('7*2', '4*1'), ratio('2*2-3', '3*2+1'), ratio('2+10', '3*2+2')),
        43: (Quantities(('3*2', '24/3')), Quantities(('(8/4*3-6)/2', '8/4*5/2+1'))),
        44: (ratio('10*9/3', 9, 1), ratio('42/7', '42/21', '42/6')),
        45: (ratio('9+8+20', '2*(9+8+10)'), ratio('9-8+10', '20-9-8')),
        46: ratio(12, '2*(12+4)'), 47: ratio(70, '25*3600/1000'),
        48: Comparison('180*3/(1+3+2)', '=', '90'),
        49: ratio(1, '2^3/(3*2)'),
        50: (Quantities(('30*2/6', '30*3/6', '30*1/6')), Comparison('2*30*2/6+30*1/6', '>=', '30')),
        51: '112/4*5*(1-3/7)', 52: '(5*12/2)*(2/(5+12-13))^2',
        53: '8/(5-3)*(20*5+50*3+100*2)', 54: ratio('192*3/(7+9+8)*9', '192*3/(7+9+8)*8', 204),
        55: (ratio(5, 8, '8*3/4'), '50/(8*3/4-5)*8'),
        56: (ratio(3, 12, 4), '7/(3+4)*12*12'),
        58: ('(340-170)/(4-3)*3+340', '(170*4+170*3+170*3+340)/.85'),
        59: (ratio(2, 4, 1), '150/(2-1)*7', ratio(2, '(4+1)/2', '(4+1)/2')),
        60: '(8-2)/(6-5)*(5+6+3)',
        61: (ratio(24, '1.584*100', scale=True), Comparison('64*1.584/24', '>', '4.2')),
        62: Comparison('12.5*1500/100/1.5', '<=', '120', when_false='no|不能|否'),
        63: Comparison('8.2*1.5', '>', '7*(350000/2)/100000', 'town C|市鎮C', 'town B|市鎮B'),
        64: ('(9*150/100)*(6*150/100)', Comparison('250*(9*150/100)*(6*150/100)', '<', '40000', 'Company A|公司A', 'Company B|公司B')),
        65: ('4/(4-2-1)*(2+4+1)', Comparison('28-3*9', '=', '0')),
        67: Comparison('5*3/10', '=', '1'),
        69: '1000/(200*3+100*2+100*4)*3*3.6',
        71: ratio(11, 23), 73: ratio('12/3', '12/4', '12/6'),
        74: ratio('8+6', '8+5'), 75: ratio('2*6+9', '9+3*8'),
        76: ratio('36-30', '30-28'),
    }.get(number)


def named_unknowns(body, reference, number):
    if number == 40:
        tasks = subparts(body[body.index('(a)'):])
        models = tuple(str(solve_ratio(text)) for text in tasks.values())
    elif number == 41:
        tasks = subparts(body[body.index('(a)'):])
        models = []
        for text in tasks.values():
            condition, _ = proportion_lhs(text)
            numerator, _ = sp.fraction(sp.cancel(condition))
            result = ratio_from_relations(f'{numerator}=0', 'a:b')
            if not result:
                return None
            models.append(ratio(*result))
        models = tuple(models)
    else:
        solution = linear_equation('7*(2*x+4)=5*(3*x+4)')
        models = str(solution[1])
    return percentage_review(models, reference, {}, method=METHOD)


PROPORTIONS = {
    1: ('direct proportion', '正比例', r'y=tx'), 2: ('direct proportion', '正比例', r'y=wx'),
    3: ('inverse proportion', '反比例', r'xy=S'), 4: ('inverse proportion', '反比例', r'xy=W'),
    5: ('direct proportion', '正比例', r'x=vy'),
    6: ('neither of them', '兩者皆不是', ''),
    16: ('neither of them', '兩者皆不是', r'y=x^2'),
    17: ('direct proportion', '正比例', r'y=\frac{a+b}{2}x'),
    18: ('neither of them', '兩者皆不是', ''),
    19: ('direct proportion', '正比例', r'y=nx'),
    20: ('inverse proportion', '反比例', r'xy=V'),
}


def complete_table(body, reference, inverse):
    given = [line.split('&')[1:] for line in body.splitlines() if re.match(r'[xy]\s*&', line)]
    expected = [line.split('&')[1:] for line in reference.splitlines() if re.match(r'[xy]\s*&', line)]

    def as_number(cell):
        contents = cell.strip().rstrip('\\').strip()
        return expression(contents) if contents else None

    x, y = [list(map(as_number, row)) for row in given]
    k = next(a*b if inverse else b/a for a, b in zip(x, y) if a is not None and b is not None)
    completed = ([a if a is not None else (k/b if inverse else b/k) for a,b in zip(x,y)],
                 [b if b is not None else (k/a if inverse else k*a) for a,b in zip(x,y)])
    correct = [list(map(as_number,row)) for row in expected] == list(completed)
    formula = rf'xy={sp.latex(k)}' if inverse else rf'y={sp.latex(k)}x'
    return (METHOD, str(completed), correct), [rf'\({formula}\)']


def proportionality_model(number):
    return {
        9: '30/6*7', 10: '8*3/4', 11: '38/5*3', 12: '6*4/3', 13: '9840/24*22',
        14: '200/4', 15: '20/40*50', 21: '540/(2.5/5)/60', 22: '60*1.2/80*1000',
        23: '700/20*8*4', 24: '12*8/(4*8)', 25: ('1000/2*6*5*3', '(500/(1000/2))^(1/3)'),
        26: '30*20/(30+10)', 27: '90/1.2/3*.5',
        28: (Formula('40*6/s','t'), Amount('1/2-1', percent=True)),
        29: Comparison('5*1.25', '<=', '6'),
        30: '50/(1-1/1.25)/(1+1.5)', 31: '(5*4-5*1)/(5-2)',
        36: '128/(64/8)', 37: '12*12/18', 38: '2/50*(2*1000)', 39: '10*15/(10-2)-15',
    }.get(number)


def rates_review(key, body, reference, options, language):
    section, number = key
    if section == 1:
        if number == 42:
            return minimum_packs(reference)
        if number == 45:
            return two_pipes(reference)
        if number == 26:
            price = evaluate('348/24')
            return percentage_review((Amount('348/24'), Amount(str(sp.floor(200/price)))), reference, options, method=METHOD)
        return percentage_review(rate_model(number), reference, options, method=METHOD)
    if section == 2:
        if number in (40, 41, 57):
            return named_unknowns(body, reference, number)
        if number == 68:
            distance = evaluate('3/2*(5-1)')
            values = numbers(reference)
            result = sorted([2-distance, 2+distance])
            return (METHOD, str(result), sorted(values) == result), [r'\(|n-2|=6,\quad n=8\text{ or }-4\)']
        if number == 70:
            x, y, z = 2, 3, 4
            claims = (sp.Rational(x, y) == sp.Rational(x**2, y**2),
                      x*(y+1) == y*(x+1) and y*(z+1) == z*(y+1), True)
            matches = [letter for letter, value in options.items()
                       if tuple(i in re.findall(r'I{1,3}', value) for i in ('I', 'II', 'III')) == claims]
            reason = (r'取 \(x=2,\ y=3,\ z=4\) 可否定 I 和 II。\(2x:2y=x:y\) 恆成立。' if language == 'zh-HK' else
                      r'\(x=2,\ y=3,\ z=4\) disproves I and II. \(2x:2y=x:y\) for all allowed \(x,y\).')
            return (METHOD, ', '.join(matches), matches == [reference]), [reason]
        if number == 72:
            result = ratio_from_relations('9x=4y', 'x:y')
            matches = algebraic_ratio_options(result, options)
            return (METHOD, str(result), matches == [reference]), [r'\(9(x+4)=4(y+9)\implies9x=4y\implies x:y=4:9\)']
        if number == 66:
            total = evaluate('78/(7+6)*(7+4+6)')
            needed = (-total) % evaluate('5+7+6')
            return percentage_review((Amount('78/(7+6)*(7+4+6)'), Amount(str(needed))), reference, options, method=METHOD)
        model = ratio_model(number)
        if options and isinstance(model, Ratio):
            matches = [letter for letter, text in options.items() if model.equivalent(text)]
            return (METHOD, str(model.compute()), matches == [reference]), [model.working()]
        if isinstance(model, tuple) and any(isinstance(part, Quantities) for part in model):
            parts = subparts(reference)
            if len(parts) != len(model):
                return None
            checks = [Amount(part) if isinstance(part, str) else part for part in model]
            consistent = all(check.matches(value) for check, value in zip(checks, parts.values()))
            return (METHOD, str([check.compute() for check in checks]), consistent), [check.working() for check in checks]
        return percentage_review(model, reference, options, method=METHOD)
    if number in PROPORTIONS:
        en, zh, formula = PROPORTIONS[number]
        label = en if language == 'en' else zh
        return (METHOD, label, reference.strip().casefold() == label.casefold()), [rf'\({formula}\)'] if formula else []
    if number in (7, 8):
        return complete_table(body, reference, number == 8)
    if 32 <= number <= 35:
        choice, reason = {
            32: ('A', r'\(x=ky\) with \(k>0\), so \(\Delta x=k\Delta y>0\) when \(\Delta y>0\).'),
            33: ('C', r'\(y_2=\frac{k}{2x}=\frac{y_1}{2}\)'),
            34: ('B', r'\(x=ay,\quad y=bz\quad\Longrightarrow\quad x=(ab)z\)'),
            35: ('C', r'\(k(1.10x)^2=(1.10)^2kx^2=1.21y\)'),
        }[number]
        if language == 'zh-HK' and number == 32:
            reason = r'由 \(x=ky\) 及 \(k>0\)，若 \(\Delta y>0\)，則 \(\Delta x=k\Delta y>0\)。'
        return (METHOD, choice, reference == choice), [reason]
    return percentage_review(proportionality_model(number), reference, options, method=METHOD)


def algebraic_ratio_options(result, options):
    matches = []
    for letter, value in options.items():
        terms = re.search(r'x\s*:\s*y\s*=\s*([\d\s:]+)', value)
        fraction = re.search(r'\\frac\{x\}\{y\}\s*=\s*(\\frac\{\d+\}\{\d+\})', value)
        if terms and ratio(*result).matches(terms[1]) or fraction and expression(fraction[1]) == sp.Rational(*result):
            matches.append(letter)
    return matches


def rates_source(key, question, answer, options, language, item):
    zh = language == 'zh-HK'
    if key == (1, 21) and zh:
        original = question
        question = question.replace('港元兑換成美元的兑換率', '以港元／美元表示的兑換率', 1)
        question = question.replace('美元兑換成港元的兑換率', '以美元／港元表示的兑換率', 1)
        item.update(original_question=original, corrected_source_question=True)
    if key == (1, 22) and not zh:
        original = question
        question = re.sub(r'(?s)\(Give the answers? correct to 3 significant figures\.\)', '', question)
        question = question.rstrip() + ' Give the answer to (b) correct to 3 significant figures.'
        item.update(original_question=original, corrected_source_question=True)
    if key == (1, 41) and not zh and 'Gray' in question:
        item.update(original_question=question, corrected_source_question=True)
        question = question.replace('Gray', 'Gary')
    if key == (2, 25) and not zh and re.search(r'\(b\)\s*AC$', question):
        item.update(original_question=question, corrected_source_question=True)
        question += ' : AB'
    if key == (2, 39) and zh:
        question = question.replace('圖中所示為為', '圖中所示為')
    if key == (2, 64):
        if zh:
            prices = (r'公司 A 的清潔費為 \$250／m\textsuperscript{2}。'
                      '\n' r'公司 B 的清潔費為面積小於 100 m\textsuperscript{2} 時 \$30 000，'
                      r'面積大於 100 m\textsuperscript{2} 時 \$40 000。')
            marker = '經理應選用'
        else:
            prices = (r'Company A charges \$250 per m\textsuperscript{2}.'
                      '\n' r'Company B charges \$30 000 for areas below 100 m\textsuperscript{2}, '
                      r'and \$40 000 for areas above 100 m\textsuperscript{2}.')
            marker = 'Which company'
        question = question.replace(marker, prices + '\n\n' + marker, 1)
    if zh and key in {(2, 74), (2, 75)}:
        item.update(original_options=options.copy(), corrected_source_options=True)
        options['D'] = '14 : 13。' if key[1] == 74 else '7 : 15。'
    if key == (3, 6):
        answer = answer.split(r'\begin{tabular}', 1)[0].strip()
    if key in {(3, 7), (3, 8)}:
        end = r'\end{tabular}'
        answer = r'\begin{tabular}{ccccc}' + '\n' + re.sub(r'(?m)^\s*&\s*', '', answer.split(end, 1)[0]).strip() + '\n' + end
    if key == (3, 30):
        if zh:
            corrected = question.replace('若小孩的人數增加150', '若小孩的人數比最初增加150', 1)
        else:
            # Retain the percentage sign immediately after the rate.
            corrected = question.replace(r'by 150\%', r'by 150\% relative to the original 20 children', 1)
        item.update(original_question=question, corrected_source_question=True)
        question = corrected
    if key == (3, 32):
        condition = '設 x 及 y 均為正數。' if zh else 'Suppose x and y are positive.'
        item.update(original_question=question, added_source_condition=condition)
        question = condition + '\n' + question
    return question, answer


def rates_note(key, language):
    zh = language == 'zh-HK'
    if key == (2, 65):
        return r'28 粒糖果不能平均分給 3 人。' if zh else 'The 28 candies cannot be shared equally among 3 people.'
    if key == (2, 67):
        return (r'5 名新教師按原來比例需要 1.5 名文職人員，職員人數必須是整數。' if zh else
                'The original ratio would require 1.5 new general officers for 5 new teachers. The number of officers must be a whole number.')
    if key == (3, 6) or key == (3, 18):
        return '題目沒有給出固定的比例關係。' if zh else 'The quantities have no given fixed proportional relationship.'
    return ''
