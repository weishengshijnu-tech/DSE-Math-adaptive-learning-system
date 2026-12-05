"""Audit the measurement workbook using exact rounding bounds and error ratios."""

from dataclasses import dataclass
import re

import sympy as sp

from .consolidation_percentage_check import (
    Calculation, Comparison, decimal_or_latex, evaluate, percentage_review,
)

METHOD = 'measurement bounds and error calculation'
DECORATIONS = ({22, 25, 27, 28, 29, 30, 35}, {18, 19, 20, 21, 27, 28, 31, 32, 33, 34, 35})


def numbers(text):
    text = re.sub(r'\\textsuperscript\{[^{}]+\}', '', text)
    text = re.sub(r'\\text\{(\d+)\}', r'\1', text)
    text = text.translate(str.maketrans('−–—', '---')).replace(r'\(', '').replace(r'\)', '')
    text = re.sub(r'\d+\.\d+(?:[ \u00a0]+\d+)+', lambda m: ''.join(m[0].split()), text)
    text = re.sub(r'(?<=\d)\s+(?=\d{3}(?!\d))', '', text)
    pattern = r'[-+]?(?:\\frac\{[-+]?\d+\}\{\d+\}|\d+(?:\.\d+)?)'
    return [evaluate(value) for value in re.findall(pattern, text)]


@dataclass(frozen=True)
class Amount(Calculation):
    def matches(self, answer):
        values = numbers(answer)
        return len(values) == 1 and self.percent == ('%' in answer) and values[0] == self.compute()


@dataclass(frozen=True)
class Interval:
    low: str
    high: str
    left_closed: bool = True
    right_closed: bool = False

    def compute(self):
        return evaluate(self.low), evaluate(self.high)

    def matches(self, answer):
        answer = re.sub(r'\\(?:leq?|leqslant)\b', '≤', answer)
        answer = re.sub(r'\\lt\b', '<', answer)
        operators = re.findall('[<≤]', answer)
        return (tuple(numbers(answer)) == self.compute()
                and operators == ['≤' if self.left_closed else '<', '≤' if self.right_closed else '<'])

    def working(self):
        lo, hi = (decimal_or_latex(value) for value in self.compute())
        left = r'\le ' if self.left_closed else '<'
        right = r'\le ' if self.right_closed else '<'
        return rf'\({lo}{left}x{right}{hi}\)'

    def contains(self, value):
        low, high = self.compute()
        return (low < value or self.left_closed and low == value) and (value < high or self.right_closed and value == high)


@dataclass(frozen=True)
class Possibility:
    interval: Interval
    possible: bool = True

    def compute(self):
        return self.interval.compute()

    def matches(self, answer):
        values = numbers(answer)
        return len(values) == 1 and self.interval.contains(values[0]) == self.possible

    def working(self):
        return self.interval.working()


@dataclass(frozen=True)
class ChoicesOf:
    expressions: tuple[str, ...]

    def compute(self):
        return tuple(map(evaluate, self.expressions))

    def matches(self, answer):
        values = numbers(answer)
        if len(values) == 1:
            return values[0] in self.compute()
        return sorted(values) == sorted(self.compute())

    def working(self):
        return ', '.join(Amount(formula).working() for formula in self.expressions)


@dataclass(frozen=True)
class ContainerCounts:
    available: Interval
    capacity: Interval
    largest_only: bool = False

    def feasible(self, count):
        lower_total, upper_total = self.available.compute()
        lower_size, upper_size = self.capacity.compute()
        return lower_total < count * upper_size and count * lower_size < upper_total

    def compute(self):
        lower_total, upper_total = self.available.compute()
        lower_size, upper_size = self.capacity.compute()
        greatest = int(sp.ceiling(upper_total / lower_size)) - 1
        if self.largest_only:
            return greatest
        least = int(sp.floor(lower_total / upper_size)) + 1
        return tuple(range(least, greatest + 1))

    def matches(self, answer):
        result = self.compute()
        return numbers(answer) == ([result] if self.largest_only else list(result))

    def working(self):
        low, high = self.available.compute()
        smallest, largest = self.capacity.compute()
        result = self.compute()
        if self.largest_only:
            return rf'\(n < {high}/{smallest},\quad n_{{\max}}={result}\)'
        return rf'\({low}/{largest}<n<{high}/{smallest},\quad n\in\{{{", ".join(map(str, result))}\}}\)'


def half_bounds(value, interval):
    return Interval(f'{value}-{interval}/2', f'{value}+{interval}/2')


def error_percent(error, base, rounded=False):
    return Amount(f'({error})/({base})', percent=True, significant=3 if rounded else 0)


def relative(error, base, rounded=False):
    return Amount(f'({error})/({base})', significant=3 if rounded else 0)


def table(width, half, midpoint):
    return Amount(width), Amount(f'{midpoint}-{half}'), Amount(f'{midpoint}+{half}')


ABSOLUTE = {
    1: '62-60', 2: '110-105', 3: '433-400', 4: '24000-23633',
    5: table('1/2', '1/2', '63'), 6: table('.5/2', '.5/2', '36.5'), 7: table('.1/2', '.1/2', '1.7'),
    8: table('2*.1', '.1', '72'), 9: table('2*2.5', '2.5', '145'), 10: table('2*5', '5', '90'),
    11: (Amount('.1/2'), Amount('13.5-.1/2'), Amount('13.5+.1/2')),
    12: (Amount('5/2'), Amount('330-5/2'), Amount('330+5/2')),
    13: (Amount('167.5-165'), Amount('2*165-167.5')),
    14: (Amount('2*.5'), half_bounds('30', '1')), 15: half_bounds('26', '2'),
    16: (Amount('67.5-65'), Interval('2*65-67.5', '67.5')),
    17: (Amount('7496000', nearest='10000'), Amount('7500000-7496000')),
    18: (Amount('40.8/12', nearest='1'), Amount('40.8/12-3')),
    19: ChoicesOf(('90000-208', '90000+208')),
    20: (Amount('(73-71)/2'), Amount('(73+71)/2')),
    21: (Amount('(27.5-22.5)/2'), Amount('(27.5+22.5)/2')),
    22: (Amount('1/2'), Comparison('42.5', '=', '43-1/2')),
    23: Interval('12*(.3-.1/2)', '12*(.3+.1/2)'),
    24: (Amount('(20-1/2)^2'), Interval('(20-1/2)^2', '(20+1/2)^2')),
    25: (Interval('53.5*31.5', '54.5*32.5'),
         Comparison('2.4*10000/14', '>', '53.5*31.5', additional=(('2.4*10000/14', '<', '54.5*32.5'),))),
    26: Interval('623.5/10000*80', '624.5/10000*100'),
    27: (Amount('36.3+.1/2'), Comparison('36.3+.1/2', '>', '37-1/2')),
    28: (Comparison('1/2', '>', '(16.75-16.25)/2', 'Ada’s ruler|Ada\'s ruler|詩澄', 'Elsa’s ruler|佩詩'),
         Comparison('16.25', '>', '16+1/2')),
    29: (half_bounds('1400', '100'), Comparison('10*(150-10/2)', '<', '1400+100/2')),
    30: Comparison('42*(400-10/2)', '<', '(16+1/2)*1000'),
    31: Comparison('2*(5.1-.1/2)', '<', '10+.5/2'),
    32: Comparison('(37.5+21.5)*23.5/2', '>', '690', additional=(('(38.5+22.5)*24.5/2', '<', '750'),)),
    33: (Amount('3.5*6.5/2'), Amount('2.5*5.5/2'),
         Comparison('3.75*4.75/2', '<', '3.5*6.5/2', additional=(('2.5*5.5/2', '<', '4.25*5.25/2'),))),
    34: ContainerCounts(half_bounds('45000','1000'),half_bounds('500','10'),largest_only=True),
    35: (Interval('1.95/3.6', '2.05/3.6'), half_bounds('.4', '.1'),
         Comparison('40/(1.95/3.6)', '>', '35/.45')),
    36: ChoicesOf(('160-2', '160+2')), 37: '10/2', 38: Amount('14.2', nearest='1'),
    39: Possibility(half_bounds('34', '.5'), possible=False), 40: half_bounds('6', '.1'),
    42: Possibility(Interval('3*(15-.5)', '3*(15+.5)'), possible=False),
    43: Possibility(Interval('(4-.5)^3', '(4+.5)^3')),
    44: ContainerCounts(half_bounds('200000','1000'),half_bounds('255','5'),largest_only=True),
}

RELATIVE = {
    1: (Amount('32-30'), relative('32-30', '32')), 2: (Amount('400-380'), relative('400-380', '380')),
    3: (Amount('7200-7120'), error_percent('7200-7120','7120',True)),
    4: (Amount('327-300'), error_percent('327-300','327',True)),
    5: (Amount('158',nearest='10'), error_percent('160-158','158',True)),
    6: (Amount('28320',significant=3), relative('28320-28300','28320')),
    7: (Amount('.5'), relative('.5','54')), 8: (Amount('.1/2'), relative('.1/2','36.5',True)),
    9: (Amount('50/2'), error_percent('50/2','400')), 10: (Amount('.1/2'), error_percent('.1/2','40')),
    11: (Amount('10/2'), error_percent('10/2','210',True)),
    12: error_percent('52-50','52',True), 13: error_percent('10/2','200'),
    14: relative('100/2','3500'), 15: relative('50/2','4000'),
    16: (Amount('2.35-2.3'), relative('2.35-2.3','2.3')),
    17: (Amount('(1.6-1.4)/2'), error_percent('(1.6-1.4)/2','(1.6+1.4)/2',True)),
    18: (Amount('225-200'), relative('225-200','225'), Comparison('(225-200)/225', '=', '(250-225)/225')),
    19: Comparison('.1/2/20', '<', '.5/2/30', 'the shorter part|較短部分', 'the longer part|較長部分'),
    20: Comparison('.1/2/18.5', '=', '.5/2/18.5'),
    21: Comparison('.1/2/23.5', '<', '1/2/48'),
    22: '6/(1/111)', 23: '12/(1/26)', 24: (Amount('40*.0125'), Amount('40*(1-.0125)')),
    25: Interval('800*(1-.03125)', '800*(1+.03125)'), 26: '15*(1+1/6)',
    27: Interval('100/(25/9)-1','100/(25/9)+1'),
    28: Comparison('147.05', '<', '2.5*58+2.5', additional=(('147.05','>','2.5*58-2.5'),)),
    29: Comparison('285', '<', '280+280*(25/28)/100',
                   additional=(('285','>','280-280*(25/28)/100'),)),
    30: ContainerCounts(Interval('200*(1-.025)','200*(1+.025)'),half_bounds('12','2')),
    31: (Interval('12-12*(5/12)/100', '12+12*(5/12)/100'),
         Interval('100/12.05','100/11.95', False, True), Comparison('200/23', '<', '100/11.95')),
    32: error_percent('1/330*1.05','1'),
    33: Comparison('25/(2M)', '=', '25/M/2'),
    34: Comparison('20.5^3', '<', '3*15.5^3', additional=(('3*14.5^3','<','21.5^3'),)),
    35: (Comparison('30', '>', '(50-.5)*(50*(1-.05))/60'),
         Interval('(50-.5)*(50*(1-.05))/30', '(50+.5)*(50*(1+.05))/30')),
    36: relative('.1/2','1.6'), 37: error_percent('.5/2','10'), 38: '250*.02',
    39: error_percent('.5','50'),
    40: Amount('300/(1-.085)',nearest='.01'),
    42: error_percent('1/26','1'),
}


def error_review(key, reference, options):
    cases = ABSOLUTE if key[0] == 1 else RELATIVE
    model = cases.get(key[1])
    if model is None:
        return alternate_choices(key, reference, options)
    if not isinstance(model, tuple):
        model = (model,)
    model = tuple(Amount(value) if isinstance(value, str) else value for value in model)
    return percentage_review(model, reference.replace('，', ', '), options, method=METHOD)


def alternate_choices(key, reference, options):
    calculations = []
    flags = {}
    if key == (1, 41):
        interval = half_bounds('135','5')
        for letter, text in options.items():
            if re.search('[≤<]', text):
                flags[letter] = interval.matches(text)
            elif re.search(r'maximum|最大', text, flags=re.I):
                flags[letter] = Amount('5/2').matches(text)
            elif re.search(r'absolute error|絕對誤差', text, flags=re.I):
                values = numbers(text)
                flags[letter] = len(values) == 1 and 0 <= values[0] <= evaluate('5/2')
            else:
                flags[letter] = Possibility(interval).matches(text)
        candidates = [letter for letter, correct in flags.items() if not correct]
        calculations = [interval.working(), Amount('5/2').working()]
    elif key == (2, 41):
        actual = evaluate('12.8')
        for letter, text in options.items():
            values = numbers(text)
            if len(values) != 2:
                return None
            measured, reported = values
            relative_error = abs(measured - actual) / actual
            flags[letter] = relative_error * (100 if '%' in text else 1) == reported
            calculations.append(Amount(f'({abs(measured-actual)})/12.8',percent='%' in text).working())
        candidates = [letter for letter, correct in flags.items() if correct]
    elif key == (2, 44):
        measured = ('330','32.5','3000','83')
        errors = ('5/2','.5/2','25','1/2')
        if len(options) != 4:
            return None
        ratios = {letter: relative(error, value) for letter, error, value in zip(options, errors, measured)}
        minimum = min(rule.compute() for rule in ratios.values())
        candidates = [letter for letter, rule in ratios.items() if rule.compute() == minimum]
        calculations = [rule.working() for rule in ratios.values()]
    elif key == (2, 43):
        error, height, difference = sp.symbols('e h d', positive=True)
        gap = sp.cancel(error / height - error / (height + difference))
        if gap.is_positive is not True:
            return None
        candidates = [letter for letter, text in options.items() if text.strip(' 。.') in ('Duncan', '卓峰')]
        calculations = [r'\(\frac{e}{h}-\frac{e}{h+d}=\frac{ed}{h(h+d)}>0\quad(e,h,d>0)\)']
    else:
        return None
    return (METHOD, ', '.join(candidates), candidates == [reference]), calculations


def measurement_table(body, chinese):
    row = body.splitlines()[0].split(r'\\', 1)[0]
    cells = [cell.strip() for cell in row.split('&')]
    if len(cells) != 6 or cells[0]:
        raise ValueError('expected one row of the source measurement table')
    labels = ('量度值', '刻度間距', '最大絕對誤差', '真確值的下限', '真確值的上限') if chinese else (
        'Measured value', 'Scale interval', 'Maximum absolute error', 'Lower limit', 'Upper limit')
    heading = '完成下表。' if chinese else 'Complete the table.'
    return '\n'.join((heading, r'\begin{tabular}{|l|c|}', r'\hline',
                      *[f'{label} & {value} \\\\ \\hline' for label, value in zip(labels, cells[1:])],
                      r'\end{tabular}'))


def measurement_source(key, question, body, answer, options, language, item):
    """Restore shared context and document changes where the printings disagree."""
    chinese = language == 'zh-HK'
    conditions = {
        (1, 26): ('The range for the mass per square metre includes 80 g and excludes 100 g.',
                  '每平方米紙張的重量範圍包括 80 g，並不包括 100 g。'),
        (2, 31): ('For (c), assume he maintains the same average speed over 200 m.',
                  '(c) 假設他跑 200 m 時保持相同的平均速率。'),
        (2, 30): ('Use all the sauce to fill the bottles.', '把碗內的豉油全部用來注滿小瓶。'),
        (2, 40): ('Give the amount to the nearest cent.', '金額須準確至最接近的仙。'),
        (2, 43): ('Assume their measured heights are different.', '假設兩人的身高量度值不同。'),
    }
    if key in conditions:
        condition = conditions[key][chinese]
        item.update(original_question=question, added_source_condition=condition)
        question = question + '\n' + condition
    if key[0] == 1 and 5 <= key[1] <= 10:
        question = measurement_table(body, chinese)
    if key == (2, 31) and '8.30' in answer:
        item.update(original_answer=answer, corrected_source_answer=True)
        speed = (r'\(\frac{2000}{241} < v \le \frac{2000}{239}\)' +
                 (r'。\(v\) 是以 m/s 表示的實際平均速率。' if chinese
                  else r'. Here \(v\) is the actual average speed in m/s.'))
        answer = re.sub(r'(\(b\)\s*)[^()]+(?=\s*\(c\))', lambda m: m[1] + speed + '\n', answer)
    if key == (2, 30) and numbers(answer) == [15, 16, 17, 18]:
        item.update(original_answer=answer, corrected_source_answer=True)
        answer = '16，17，18' if chinese else '16, 17, 18'
    if key == (2, 40) and '$325.5' in options.get('C', ''):
        item.update(original_options=options.copy(), corrected_source_answer=True)
        options['C'] = r'\$327.87'
    if key == (2, 42) and '135 g' in options.get('C', ''):
        item.update(original_options=options.copy())
        options['C'] = ('若兩本練習本各自量得 65 g，兩本練習本的實際總重量可以是 135 g。' if chinese else
                        'If two exercise books each measure 65 g, their actual total weight can be 135 g.')
    if key in {(2, 3), (2, 4), (2, 5), (2, 8), (2, 11), (2, 12), (2, 17)}:
        question += '\n' + ('如有需要，取答案準確至三位有效數字。' if chinese else
                            'Give answers to three significant figures where necessary.')
    return question, answer
