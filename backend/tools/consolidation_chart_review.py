"""Recompute answers from statistical graphs read from the original exercises."""

from fractions import Fraction
import re

from .consolidation_figures import draw_cartesian_chart, draw_pie_chart
from .consolidation_math_check import subparts

# Grid values and axis labels checked against the Chinese and English source pages.
# The intervals used in the solution correspond to the original recording precision.
FREQUENCY_CHARTS = {
    19: ('histogram', ('39.5', '49.5', '59.5', '69.5', '79.5', '89.5', '99.5'),
         (3, 5, 6, 4, 8, 2), ('Score (marks)', 'Number of students'), ('分數（分）', '學生人數')),
    20: ('histogram', ('1.05', '1.55', '2.05', '2.55', '3.05', '3.55', '4.05'),
         (9, 7, 8, 5, 6, 5), ('Weight (tonne)', 'Number of cargos'), ('重量（噸）', '貨櫃數目')),
    21: ('histogram', ('16.5', '18.5', '20.5', '22.5', '24.5', '26.5', '28.5'),
         (2, 4, 9, 6, 8, 1), ('Temperature (°C)', 'Number of days'), ('氣溫（°C）', '日數')),
    22: ('polygon', ('42', '47', '52', '57', '62', '67', '72'),
         (0, 3, 4, 7, 6, 2, 0), ('Weight (kg)', 'Number of students'), ('體重（kg）', '學生人數')),
    23: ('polygon', ('23', '28', '33', '38', '43', '48', '53'),
         (0, 4, 9, 7, 3, 1, 0), ('Age', 'Number of teachers'), ('年齡（歲）', '教師人數')),
}


def numeric_key(text):
    return tuple(Fraction(token.replace(' ', '')) for token in re.findall(r'\d+(?: \d{3})*(?:\.\d+)?', text))


def frequency_review(number, language, question, reference):
    kind, labels, values, english_axes, chinese_axes = FREQUENCY_CHARTS[number]
    lines = [line.strip() for line in question.splitlines() if line.strip()]
    split = next((i for i, line in enumerate(lines) if line.startswith('(a)')), None)
    if split is None or split < 2:
        return None
    title = lines[split - 1]
    parts = subparts(reference)
    if parts.keys() != ({'a', 'b'} if number in {19, 23} else {'a', 'b', 'c'}):
        return None
    total = sum(values)
    calculated = [str(total)]
    consistent = numeric_key(parts['a']) == (total,)
    solution = [r'\(' + '+'.join(str(v) for v in values if v) + f'={total}' + r'\)']
    if number in {20, 21, 22}:
        mode = values.index(max(values))
        if kind == 'histogram':
            precision = Fraction(1, 10) if number == 20 else Fraction(1)
            interval = Fraction(labels[mode]) + precision / 2, Fraction(labels[mode + 1]) - precision / 2
        else:
            midpoint = int(labels[mode])
            interval = (midpoint - 2, midpoint + 2)
        calculated.append(f'{float(interval[0]):g}–{float(interval[1]):g}')
        consistent &= numeric_key(parts['b']) == interval
    if number == 23:
        selected = sum(values[:4])
        rounded = Fraction(round(Fraction(1000 * selected, total)), 10)
        consistent &= numeric_key(parts['b']) == (rounded,)
        calculated.append(f'{float(rounded):g}%')
    else:
        selected = sum(values[4:])
        rate = Fraction(selected, total)
        comparison, threshold = {19: ('>', 30), 20: ('>', 25), 21: ('=', 30), 22: ('>', 40)}[number]
        agree = rate * 100 == threshold if comparison == '=' else rate * 100 > threshold
        stated = parts['b' if number == 19 else 'c'].strip().lower()
        expected = ('同意' if agree else '不同意') if language == 'zh-HK' else ('agree' if agree else 'disagree')
        consistent &= stated == expected
        calculated.append(expected)
    relation = '=' if Fraction(100 * selected, total).denominator == 1 else r'\approx'
    rate_working = rf'\(\frac{{{selected}}}{{{total}}}\times100\%{relation}{100 * selected / total:.1f}\%\)'
    solution.append(rate_working)
    figure = draw_cartesian_chart(kind, labels, values, title, chinese_axes if language == 'zh-HK' else english_axes, 10, 1)
    return ('frequency graph and exact count', ', '.join(calculated), consistent), figure, lines[:split - 1], lines[split:], solution


def descriptive_chart_review(number, question, reference):
    lines = [line.strip() for line in question.splitlines() if line.strip()]
    split = next((i for i, line in enumerate(lines) if line.startswith('(a)')), None)
    if split is None:
        return None
    parts = subparts(reference)
    solution = []
    if number == 4 and parts.keys() == {'a', 'b'}:
        candidates = tuple('ABCDEF')
        votes = (400, 700, 500, 800, 600, 500)
        highest, total = max(votes), sum(votes)
        leader = candidates[votes.index(highest)]
        audit = ('bar chart maximum and sum', f'{leader}, {highest}, {total}',
                 f'候選人{leader}' in parts['a'] and numeric_key(parts['a']) == (highest,) and numeric_key(parts['b']) == (total,))
        figure = draw_cartesian_chart('bar', candidates, votes, '候選人的得票數目', ('候選人', '得票數目（張）'), 10, 100)
        solution = [r'\(' + '+'.join(map(str, votes)) + f'={total}' + r'\)']
    elif number == 5 and parts.keys() == {'a', 'b', 'c'}:
        materials, wages, rent = 60, 100, 120
        repair = 360 - materials - wages - rent
        angles = (materials, wages, rent, repair)
        given = re.search(r'租金是\s*\\\$(\d+(?: \d{3})*)', lines[0])
        if given is None:
            return None
        total = Fraction(given[1].replace(' ', '')) * 360 / rent
        repairs = total * repair / 360
        agree = rent == 2 * materials
        audit = ('pie chart proportional angles', f'{total}, {repairs}, {agree}',
                 numeric_key(parts['a']) == (total,) and numeric_key(parts['b']) == (repairs,)
                 and parts['c'].strip() == ('同意' if agree else '不同意'))
        figure = draw_pie_chart('某咖啡店上月的開支分佈', ('材料支出', '薪金', '租金', '維修支出'), angles, {0, 1, 2})
        solution = [rf'\(\frac{{360}}{{{rent}}}\times{given[1].replace(" ", "")}={total}\)',
                    rf'\(\frac{{{repair}}}{{360}}\times{total}={repairs}\)',
                    rf'\(\frac{{{rent}}}{{{materials}}}=2\)']
    elif number == 6 and parts.keys() == {'a', 'b'}:
        years = tuple(range(2016, 2022))
        rates = (1.5, 2.5, 1, 1.5, 4.5, 4)
        highest, lowest = max(rates), min(rates)
        high, low = years[rates.index(highest)], years[rates.index(lowest)]
        audit = ('line chart extrema', f'{high}: {highest}%, {low}: {lowest}%',
                 numeric_key(parts['a']) == (high, highest) and numeric_key(parts['b']) == (low, lowest))
        figure = draw_cartesian_chart('line', years, rates, '某國家從 2016 至 2021 年期間的出生率', ('年份', '出生率（%）'), 10, .5)
    else:
        return None
    return audit, figure, lines[:split], lines[split:], solution


def chart_review(stem, key, language, question, reference):
    if stem.startswith('MS2A_conex07_') and key[0] == 1 and key[1] in FREQUENCY_CHARTS:
        return frequency_review(key[1], language, question, reference)
    if stem == 'MS1B_conex12_c' and key in {(2, 4), (2, 5), (2, 6)}:
        return descriptive_chart_review(key[1], question, reference)
    return None
