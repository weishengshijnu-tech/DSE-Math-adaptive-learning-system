"""Check rounding exercises with exact decimal steps and interval estimates."""

from dataclasses import dataclass
import re

import sympy as sp

from .consolidation_measurement_check import Amount, ChoicesOf, Interval, numbers
from .consolidation_percentage_check import Comparison, decimal_or_latex, evaluate, formula_latex, percentage_review

METHOD = 'rounding and estimate bounds'
DECORATIONS = ({34, 35, 36, 37, 38, 39}, {32, 33, 35, 37, 38, 39, 40, 41, 42})
PLACES = {'ten thousand': 10000, 'thousand': 1000, 'hundred': 100, 'ten': 10,
          'integer': 1, 'tenth': sp.Rational(1, 10), 'hundredth': sp.Rational(1, 100)}
NUMBER = r'\d+(?:\.\d+)?'


def compact(text):
    return re.sub(r'(?<=\d)[ \u00a0](?=\d)', '', text.strip()).translate(str.maketrans('−–', '--'))


def precision(text):
    text = text.lower().strip().rstrip('. ,').replace('the nearest ', '')
    if text in PLACES:
        return PLACES[text], 0
    match = re.match(r'(?:the )?(\d+)\s*(significant figure|sig\. fig|decimal place|d\.p|cm|kg|dollars?)', text)
    if match:
        n = int(match[1])
        name = match[2]
        if name.startswith('sig'):
            return None, n
        if name in {'decimal place', 'd.p'}:
            return sp.Rational(10)**-n, 0
        return n, 0
    if text in ('hundred dollars', 'ten dollars'):
        return PLACES[text.split()[0]], 0
    raise ValueError(f'unknown rounding precision: {text}')


def place_for(value, significant):
    if not value:
        return sp.Integer(1)
    scale = sp.Integer(1)
    while abs(value) < scale:
        scale /= 10
    while abs(value) >= scale * 10:
        scale *= 10
    return scale / 10**(significant - 1)


@dataclass(frozen=True)
class RoundValue:
    formula: str
    place: object = None
    significant: int = 0
    mode: str = 'off'

    def quantum(self, value):
        return place_for(value, self.significant) if self.significant else sp.Rational(self.place)

    def compute(self):
        value = evaluate(self.formula)
        step = self.quantum(value)
        scaled = value / step
        if self.mode == 'up':
            return sp.ceiling(scaled) * step
        if self.mode == 'down':
            return sp.floor(scaled) * step
        return sp.sign(scaled) * sp.floor(abs(scaled) + sp.Rational(1, 2)) * step

    def matches(self, answer):
        return numbers(answer) == [self.compute()]

    def displayed(self):
        result = self.compute()
        places = place_for(result, self.significant) if self.significant else self.quantum(result)
        if places >= 1:
            return decimal_or_latex(result)
        zeros = len(str(places.q)) - 1
        digits = str(int(abs(result) / places)).zfill(zeros + 1)
        return ('-' if result < 0 else '') + digits[:-zeros] + '.' + digits[-zeros:]

    def working(self):
        return rf'\({formula_latex(self.formula)}\longmapsto {self.displayed()}\)'


@dataclass(frozen=True)
class RoundedSum:
    terms: tuple
    place: object
    significant: int = 0
    mode: str = 'off'
    divide: int = 1

    def rounded_terms(self):
        return tuple((coefficient, RoundValue(value, self.place, self.significant, self.mode).compute())
                     for coefficient, value in self.terms)

    def compute(self):
        return sum(coefficient * value for coefficient, value in self.rounded_terms()) / self.divide

    def matches(self, answer):
        return numbers(answer) == [self.compute()]

    def working(self):
        terms = [(str(coefficient) + r'\times' if coefficient not in (-1, 1) else
                  '-' if coefficient == -1 else '') + decimal_or_latex(value)
                 for coefficient, value in self.rounded_terms()]
        formula = '+'.join(terms).replace('+-', '-')
        if self.divide > 1:
            formula = r'\frac{' + formula + '}{' + str(self.divide) + '}'
        return rf'\({formula}={decimal_or_latex(self.compute())}\)'


def sum_of(text, place, significant, mode):
    text = compact(text).replace(' ', '')
    if not re.fullmatch(r'[+-]?' + NUMBER + r'(?:[+-]' + NUMBER + r')+', text):
        raise ValueError('expected an addition or subtraction expression')
    parts = re.findall(r'[+-]?' + NUMBER, text)
    terms = tuple((-1 if part.startswith('-') else 1, part.lstrip('+-')) for part in parts)
    return RoundedSum(terms, place, significant, mode)


def roundings(word):
    parts = list(re.finditer(r'\(([a-d])\)\s*', word))
    if not parts:
        return None
    lead = word[:parts[0].start()].strip()
    bodies = [word[part.end():parts[i + 1].start() if i + 1 < len(parts) else len(word)].strip(' ,.\n\t')
              for i, part in enumerate(parts)]
    shared = re.fullmatch(r'Round (off|up|down) each of the following numbers to (.+)\.', lead, re.I)
    if shared:
        return tuple(RoundValue(compact(value), *precision(shared[2]), mode=shared[1]) for value in bodies)
    estimate = re.fullmatch(r'Estimate the value of the following expressions by rounding (up|down) each number to (.+)\.', lead, re.I)
    if estimate:
        return tuple(sum_of(value, *precision(estimate[2]), estimate[1]) for value in bodies)
    common = re.fullmatch(r'Round (off|up|down) (.+?)(?: to the nearest| to)', lead, re.I)
    if common:
        # "to the nearest" can be followed by just the unit name in each subpart.
        return tuple(RoundValue(compact(common[2]), *precision(unit), mode=common[1]) for unit in bodies)
    exact = re.fullmatch(r'Find the value of each of the following expressions\.\s*\(Give the answers correct to (.+)\.\)', lead, re.I)
    if exact:
        return tuple(RoundValue(compact(value), *precision(exact[1])) for value in bodies)
    estimate_each = re.fullmatch(r'Estimate the value of (.+?) by round(?:ing)? off each number to', lead, re.I)
    if estimate_each:
        return tuple(sum_of(estimate_each[1], *precision(unit), 'off') for unit in bodies)
    return None


def rs(values, place, mode='off', *, counts=None, significant=0, divide=1):
    return RoundedSum(tuple(zip(counts or (1,) * len(values), values)), place, significant, mode, divide)


def digit_examples(original, indices):
    digits = original.replace('.', '').lstrip('0')
    return tuple(digits[i] for i in indices)


def round_choice(value, options, interval=None):
    matches = []
    for letter, option in options.items():
        raw, specification = re.split(r',\s*cor\. to ', option, maxsplit=1, flags=re.I)
        candidate = compact(raw.split('=', 1)[-1])
        place, sig = precision(specification)
        check = RoundValue(value, place, sig)
        if candidate != check.displayed():
            continue
        if interval:
            lo, hi = map(evaluate, interval)
            center = check.compute()
            radius = check.quantum(evaluate(value))/2
            if lo < center - radius or hi > center + radius:
                continue
        matches.append(letter)
    return matches


def choice_round_check(key, source, answer, options):
    section, number = key
    explanation = []
    if section == 1 and 40 <= number <= 44:
        value = {40: '198526', 41: '20.999', 42: '.046759', 43: '.0065937', 44: 'π'}[number]
        candidates = round_choice(value, options)
    elif key == (1, 45):
        candidates = [letter for letter, text in options.items()
                      if RoundValue('57000', significant=int(numbers(text)[0])).compute() != 57000]
    elif key == (1, 46):
        candidates = round_choice('.0577', options, ('.05765', '.05773'))
        explanation = [r'\(0.05765<x<0.05773<0.05775\)']
    elif key == (1, 47):
        # Each of the three statements has a concrete counterexample.
        examples = (RoundValue('12345', significant=3).compute() == 12300,
                    digit_examples('0.12', (0,)) != ('0',),
                    len('1.20'.replace('.', '')) == 3)
        candidates = [letter for letter, text in options.items() if tuple(bool(re.search(rf'\b{roman}\b', text))
                      for roman in ('I','II','III')) == examples]
        explanation = [r'\(12345\longmapsto12300,\quad0.12,\quad1.20\)']
    elif key == (2, 51):
        # A rounded-up total bounds the amount above. The other two strategies
        # underestimate these very prices.
        exact = evaluate('2*43.2+3*8.9')
        candidate_modes = {letter: re.search(r'Round (off|up|down)', text, re.I) for letter, text in options.items()}
        candidates = [letter for letter, mode in candidate_modes.items() if mode and
                      rs(('43.2','8.9'),1,mode[1],counts=(2,3)).compute() >= exact]
        explanation = [r'\(2(43)+3(9)<2(43.2)+3(8.9)\le2(44)+3(9)\)']
    else:
        return None
    if len(candidates) == 1 and not explanation and key[0] == 1 and 40 <= number <= 44:
        specification = re.split(r',\s*cor\. to ', options[candidates[0]], maxsplit=1)[1]
        explanation = [RoundValue(value, *precision(specification)).working()]
    return (METHOD, ', '.join(candidates), candidates == [answer]), explanation


def estimate_reasonableness(number, reference):
    # Bound the exact expression using the chosen coarse unit without evaluating it exactly.
    terms = {
        28: ('432+159+189', 10, 570), 29: ('7.52+3.48+16.05', 1, 26),
        30: ('180.41+253.04+72.96+49.63', 10, 640), 31: ('15.635-8.0471-1.942-3.793', 1, 5),
    }
    formula, unit, candidate = terms[number]
    rounded = sum_of(formula, unit, 0, 'off')
    midpoint = rounded.compute()
    tolerance = sp.Rational(unit, 2) * len(rounded.terms)
    yes = abs(midpoint - candidate) <= tolerance
    again = 'yes' if yes else 'no'
    return (METHOD, f'{midpoint} ± {tolerance}', reference.strip().lower() == again), [
        rounded.working(), rf'\(\left|{candidate}-{midpoint}\right|\le {decimal_or_latex(tolerance)}\)' if yes else
        rf'\(\left|{candidate}-{midpoint}\right|>{decimal_or_latex(tolerance)}\)']


def example_review(key, reference):
    first = re.split(r'\s+\(or ', reference, maxsplit=1)[0]
    values = numbers(first)
    if key == (1, 35) and len(values) == 2:
        rounded = [(RoundValue(str(value), significant=s) for s in (1, 2)) for value in values]
        pairs = [tuple(pair) for pair in rounded]
        valid = len(set(values)) == 2 and all(a.compute() == b.compute() for a,b in pairs)
        return (METHOD, str(values), valid), [rule.working() for pair in pairs for rule in pair]
    if key == (2, 39) and len(values) == 1:
        value, = values
        pair = [RoundValue(str(value),100,mode=mode) for mode in ('up','down')]
        return (METHOD, str(value), pair[0].compute() == pair[1].compute()), [rule.working() for rule in pair]
    if key in {(2, 40),(2, 42)} and len(values) == 1:
        value, = values
        interval = Interval('2450','2500') if key[1] == 40 else Interval('35','36',False,True)
        return (METHOD, str(value), interval.contains(value)), [interval.working()]
    return None


SOURCE_MODELS = {
    (1, 10): tuple(RoundValue('310875',significant=n) for n in (1,2,3)),
    (1, 11): tuple(RoundValue('.030912',significant=n) for n in (1,2,3)),
    (1, 12): tuple(RoundValue('500.0836',significant=n) for n in (3,4,5)),
    (1, 13): tuple(RoundValue('199.9999',significant=n) for n in (3,4,6)),
    (1, 14): tuple(RoundValue('852091',significant=n) for n in (4,3)),
    (1, 15): tuple(RoundValue('16905427',significant=n) for n in (4,3)),
    (1, 16): tuple(RoundValue('.00000062503',significant=n) for n in (4,2)),
    (1, 17): tuple(RoundValue('.00947614',significant=n) for n in (5,3)),
    (1, 26): (RoundValue('368732/3',1000),RoundValue('368732/3',significant=2),RoundValue('368732/3',significant=3)),
    (1, 27): (RoundValue('2.536/5','.01'),RoundValue('2.536/5',significant=1),RoundValue('2.536/5',significant=3)),
    (1, 28): (RoundValue('975*5/(8*1000)','.001'),RoundValue('975*5/(8*1000)',significant=2),
              RoundValue('975*5/(8*1000)',significant=4)),
    (1, 29): (RoundValue('(148+185+236+153)/4',10),RoundValue('(148+185+236+153)/4',significant=1),
              RoundValue('(148+185+236+153)/4',significant=3)),
    (1, 30): (RoundValue('(6*3.5+4*5.8)/10','.1'),RoundValue('(6*3.5+4*5.8)/10',significant=1),
              RoundValue('(6*3.5+4*5.8)/10',significant=2)),
    (1, 32): rs(('68.5','70.5','65','62.5'),None,counts=(2,3,1,2),significant=2),
    (1, 33): rs(('2.25','1.5','3','2.75','1.25','3.25','2.5'),None,significant=1),
    (1, 34): (RoundValue('60/3.6',significant=4),RoundValue('200/16.67',significant=2)),
    (1, 38): Comparison('48+46+59+52+38','>','245'),
    (1, 39): (RoundValue('128.6+237.5+440.7+519.3+352.9',significant=3),
              rs(('128.6','237.5','440.7','519.3','352.9'),None,significant=3),
              Comparison('2.47','=','2*1.23')),
    (2, 13): tuple(rs(('380.5','265.8','537.5'),unit,'up') for unit in (100,10)),
    (2, 14): tuple(rs(('132','109','172','184'),unit,'down') for unit in (100,10)),
    (2, 15): (rs(('12.8','9.5','20.2','5.4'),10,'up'),rs(('12.8','9.5','20.2','5.4'),1,'down')),
    (2, 16): Comparison('500+700+800','>=','2000'),
    (2, 17): Comparison('120+160+100+110','<','500'),
    (2, 26): (sum_of('100.871-54.906-28.324+17.047',10,0,'up'),
              sum_of('100.871-54.906-28.324+17.047','.01',0,'down')),
    (2, 27): (sum_of('63.472+16.938-20.591-9.908',1,0,'down'),
              sum_of('63.472+16.938-20.591-9.908','.01',0,'up')),
    (2, 32): (*[rs(('32.4','40.3','38.6','29.7','45.1','34.8'),1,mode) for mode in ('off','up','down')],
              ChoicesOf(('218','224'))),
    (2, 33): (*[rs(('17.5','60.2','35.4','12.3','29.5','8.4'),10,mode) for mode in ('off','up','down')],
              ChoicesOf(('130','190')), Amount('3')),
    (2, 34): Comparison('35+40+35+30','<','3*50'),
    (2, 35): (Comparison('230+80+130+70+40','<','500'),
              Comparison('230+80+130+70+40','>=','11*50')),
    (2, 36): (Comparison('3*37+2*25','<','200'),Comparison('3*36+2*24','>','150')),
    (2, 38): Comparison('135*8','>','10^3'),
    (2, 41): (*[rs(values,10,mode) for values in (('78','69','81','79'),('74','71','83','72')) for mode in ('up','down')],
              Comparison('74+71+83+72','>','78+69+81+79')),
    (2, 43): RoundValue('10830',100,mode='down'), (2, 44): RoundValue('72.08726','.1',mode='up'),
    (2, 45): RoundValue('53146',significant=3,mode='up'), (2, 46): RoundValue('.047953',significant=2,mode='down'),
    (2, 47): sum_of('52.06+43.81-17.24+19.53',1,0,'down'),
    (2, 48): sum_of('12.64-3.77+2.41-0.98','.1',0,'up'),
    (2, 49): rs(('22.5','19.4','14.6','25.2'),10,'up',divide=4),
    (2, 50): rs(('1.41','1.53','1.38','1.46','1.52'),'.1','down',divide=5),
}


def counterexample_review(key, reference):
    if key == (1, 36):
        substitutes = [RoundValue('.083947', significant=n) for n in (2, 4, 3)]
        valid = [case.displayed() for case in substitutes] == ['0.084', '0.08395', '0.0839']
    else:
        substitutes = [RoundValue('1.23', significant=n) for n in (3, 5)]
        valid = substitutes[0].compute() == substitutes[1].compute()
    consistent = valid and reference.strip().lower() == 'disagree'
    return (METHOD, 'disagree', consistent), [rule.working() for rule in substitutes]


def shipment_review(reference):
    units = ('2.5','3.6','4.2')
    total = sum(n*evaluate(weight) for n, weight in zip((3,4,2),units))
    first = 3*evaluate(units[0])+2*evaluate(units[1])
    second = total-first
    reference = re.sub(r'\s+', ' ', reference.strip())
    valid = total > 30 and max(first,second) <= 20 and 2*250 < min(250+400,2*400)
    return (METHOD, 'two boxes of type I', valid and reference == '(a) disagree (b) use 2 box I'), [
        r'\(3(2.5)+4(3.6)+2(4.2)=30.3>30\)',
        r'\(3(2.5)+2(3.6)=14.7\le20,\quad 2(3.6)+2(4.2)=15.6\le20\)',
        r'\(2(250)=500<250+400<2(400)\)',
    ]


def rounding_review(key, body, reference, options):
    if key == (2, 37):
        return shipment_review(reference)
    if key in {(1,36),(1,37)}:
        return counterexample_review(key, reference)
    examples = example_review(key, reference)
    if examples:
        return examples
    if options:
        choice = choice_round_check(key, body, reference, options)
        if choice:
            return choice
    if key[0] == 2 and 28 <= key[1] <= 31:
        return estimate_reasonableness(key[1], reference)
    if key in {(1,8),(1,9),(1,31)}:
        cases = {
            (1,8): tuple(str(len(value.replace('.', '').lstrip('0'))) for value in ('103257','9801.48','20.010','.08763')),
            (1,9): tuple(digit for value in ('425031','10.436','.53029','.07280') for digit in digit_examples(value,(0,1,2))),
            (1,31): tuple(str(len(value.replace('.', '').lstrip('0'))) for value in ('208','10520','.4758','.0396')),
        }
        expected = list(map(int,cases[key]))
        observed = numbers(re.sub(r'\([a-z]+\)', '', reference))
        return (METHOD, str(expected), observed == expected), []
    model = SOURCE_MODELS.get(key) or roundings(body)
    if not model:
        return None
    return percentage_review(model, re.split(r'\s+\(or ', reference, maxsplit=1)[0], options, method=METHOD)


def rounding_source(key, question, answer, item):
    if key == (2, 33) and r'\$130 or \$190' in answer:
        item.update(original_answer=answer, corrected_source_answer=True)
        answer = answer[:answer.rfind('(ii)')] + '(ii) 3 stamps from the actual total.'
    if key == (2, 37):
        question = question.replace('−\n(a)', '(a)')
    if key == (2, 40) and question.count('(ii)') == 2:
        item.update(original_question=question, corrected_source_question=True)
        start, ending = question.rsplit('(ii)', 1)
        question = start + '(iii)' + ending
    if key == (2, 41):
        question = question.replace('& Scores (marks) in four rounds', '& Round 1 & Round 2 & Round 3 & Round 4')
    if key == (2, 42) and 'excluding 35 and 36' in answer:
        item.update(original_answer=answer, corrected_source_answer=True)
        answer = '35.1 (or any value greater than 35 and at most 36).'
    return question, answer


def rounding_notes(key):
    return {
        (1,38): 'Rounding each weight up to the nearest kilogram gives an upper bound of 243 kg.',
        (2,32): ('Use the upper estimate of 224 kg to certify that the lift can carry the students if its limit is at least '
                 '224 kg. If the limit is below the lower estimate of 218 kg, the lift will overload. Between those bounds use the actual weights.'),
        (2,33): ('The upper estimate of \\$190 is enough to show he can pay if he has at least that much. If he has less '
                 'than the lower estimate of \\$130, he cannot pay. The estimates span the \\$150 threshold for 3 stamps, '
                 'so use the actual total of \\$163.30.'),
        (2,37): ('Pack the three A boxes and two B boxes in one type I box. Pack the other two B boxes and the two C '
                 'boxes in a second type I box. A single box of either type cannot carry all the items.'),
        (2,42): ('The first four weights round up to a total of 120 kg to the nearest ten and 106 kg to the nearest '
                 'integer. Thus x rounds up to 40 kg and 36 kg respectively.'),
    }.get(key, '')
