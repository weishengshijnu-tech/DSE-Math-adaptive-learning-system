"""Recompute descriptive statistics from the original tables and graphs."""

from collections import Counter
from fractions import Fraction as F
from itertools import accumulate, combinations_with_replacement, product
import re
from statistics import median

from .consolidation_central_charts import (
    ABSENCES, CHARTS, HEIGHTS, MARKS, RAIN, SCREWS, WAGES, WEIGHTS,
    central_chart, grouped_median, quiz_median,
)
from .consolidation_latex import split_choices
from .consolidation_math_check import subparts
from .consolidation_probability_check import Result, answer_values, average as weighted_average, tabular, tex

RIBBONS = ((5, '27778'), (6, '114489'), (7, '6'))
PENCILS = ((6, '3aaa7'), (7, '1223b68'), (8, '0c5589'))
WOOD = ((0, '44a'), (1, '266a'), (2, '044'), (3, 'bc'))
BOYS = ((14, ''), (15, 'a8'), (16, '04468'), (17, '035'))
GIRLS = ((14, '5b'), (15, '466a'), (16, '035'), (17, 'a'))
BOTTLES = ((20, '5688'), (21, '2223578'), (22, '55579'))
GROUP_A = ((1, '4777'), (2, '249'), (3, '237'))
GROUP_B = ((1, '02'), (2, '1259'), (3, '0288'))
QUIZ_KEY = 'ADCBBBCCCA'
SCREW_DIAMETERS = (F('2.5'), F('3.5'), 4, F('4.5'), F('2.5'), F('3.5'), 4, 4, F('3.5'), F('2.5'),
                   F('4.5'), 4, F('4.5'), 4, F('4.5'), 3, 3, F('2.5'), 4, 4)


def stem_values(rows, **leaves):
    return tuple(10 * stem + (int(leaf) if leaf.isdecimal() else leaves[leaf]) for stem, digits in rows for leaf in digits)


def median_result(values):
    values = sorted(values)
    a, b = values[(len(values)-1)//2], values[len(values)//2]
    value = F(a+b, 2)
    working = rf'\frac{{{tex(a)}+{tex(b)}}}{{2}}={tex(value)}' if len(values) % 2 == 0 else rf'x_{{{len(values)//2+1}}}={tex(value)}'
    return Result(value, working)


def modes(values):
    counts = Counter(values)
    highest = max(counts.values())
    # The workbook describes a list of distinct observations as having no mode.
    return tuple(sorted(v for v, n in counts.items() if n == highest)) if highest > 1 else ()


def mode_result(values):
    result = modes(values)
    if not result:
        return Result('no mode')
    displayed = ','.join(map(tex, result))
    return Result(result, rf'\mathrm{{Mode}}:\ {displayed}\quad(f={values.count(result[0])})')


def expanded(values, counts):
    return [value for value, count in zip(values, counts) for _ in range(count)]


def statistics(values):
    return merge(average(values), median_result(values), mode_result(values))


def average(values, weights=None):
    values = tuple(map(F, values))
    if weights is None:
        counts = Counter(values)
        return weighted_average(counts.keys(), counts.values())
    return weighted_average(values, weights)


def merge(*results):
    values = tuple(value for r in results for value in (r.value if isinstance(r.value, tuple) else (r.value,)))
    return Result(values, r',\quad '.join(r.working for r in results if r.working))


def exact(value, working=''):
    return Result(value, working)


def change(initial, ending, places):
    increase = (F(ending) / F(initial) - 1) * 100
    rounded = F(round(increase, places)) / 100
    relation = '=' if increase == rounded * 100 else r'\approx '
    return Result(rounded, rf'\left(\frac{{{tex(ending)}}}{{{tex(initial)}}}-1\right)\times100\%{relation}{float(rounded*100):g}\%')


def class_marks(boundaries):
    return [(F(a) + F(b)) / 2 for a, b in zip(boundaries, boundaries[1:])]


def ungrouped(number):
    if number == 1:
        return average((11, 8, 9, 3, 19)), average((3, 5, 7, 4, 6, 5))
    if number == 2:
        return average((23, 55, 68, 37, 27)), average((10, 52, 16, 72, 72, 60))
    if number == 3:
        return average((700, 600, 700, 500, 1200, 1400))
    if number == 4:
        return median_result((45, 79, 55, 31, 13, 25, 36)), median_result((-35, -2, 5, 23, 2, 0, 5, 4, -10))
    if number == 5:
        return median_result((16, 13, 3, 29, 16, 38, 18, 21)), median_result((10, -11, 46, -38, 22, 32, -37, 45))
    if number == 6:
        return median_result((2800, 7700, 4000, 3500, 9500, 4800, 3800))
    if number == 7:
        return mode_result((7, 1, 1, 3, 7, 5, 1)), mode_result((6, 3, -4, 6, 2, -8, 4, 6, -4))
    if number == 8:
        return mode_result((4, 20, 14, 18, 18, 4, 4, 18)), mode_result((-7, 3, -4, 6, 2, -8, 4, 10, 1))
    if number == 9:
        frequency = Counter(QUIZ_KEY)
        return exact(max(frequency, key=frequency.get), r',\quad '.join(f'f({k})={frequency[k]}' for k in 'ABCD'))
    if number == 10:
        values = stem_values(RIBBONS)
        return average(values), median_result(values), mode_result(values)
    if number == 11:
        total = 5*310 - sum((250, 350, 370, 260))
        return exact(total, rf'x=5\cdot310-(250+350+370+260)={total}')
    if number == 12:
        y = 7*63 - sum((56, 80, 72, 63, 74, 50))
        return exact(y, rf'y=7\cdot63-(56+80+72+63+74+50)={y}')
    if number == 13:
        candidates = [(x, y) for x, y in product((0, 19, 26), repeat=2) if modes((19, 26, x, y, 26)) == (19,)]
        return exact(candidates[0], r'f(19)>f(26)\ge2\Rightarrow x=y=19')
    if number == 14:
        candidates = [(x, y) for x, y in product(range(10), repeat=2) if modes((5, 6, 8, 2*x, y+4, 2, 2)) == (6,)]
        return exact(candidates[0], r'f(6)>f(2)\ge2\Rightarrow 2x=y+4=6')
    if number == 15:
        slopes, constants = (5, 2, -6, -1, 0), (-3, 1, 9, 2, 6)
        assert sum(slopes) == 0
        return exact(F(sum(constants), 5), r'\frac{(5+2-6-1)x+(-3+1+9+2+6)}5=3')
    if number == 16:
        shifts = (1, 4, -3, -5, -2)
        x = 16 - median(shifts)
        return exact(x, r'x-2=16\Rightarrow x=18'), average(x + shift for shift in shifts)
    if number == 17:
        shifts = (-5, -6, 3, -3, 1, -5)
        x = (8 - F(median(shifts))) / 2
        return exact(x, r'2x-4=8\Rightarrow x=6'), average(2*x + shift for shift in shifts)
    if number in {18, 19}:
        slopes, intercepts, mean = ((3, 1, -2, 1, 2), (2, -1, 5, 6, 6), 3) if number == 18 else ((1, 1, 1, -1, 1, 2), (3, -9, 5, 14, 7, -10), F('2.5'))
        x = F(mean*len(slopes)-sum(intercepts), sum(slopes))
        return exact(x, rf'{sum(slopes)}x+{sum(intercepts)}={tex(mean)}\cdot {len(slopes)}\Rightarrow x={tex(x)}'), median_result([x*m+b for m,b in zip(slopes, intercepts)])
    if number == 20:
        minimum = F(sum((56, 64, 82, 80, 40)), 6)
        return exact('agree' if minimum >= 50 else 'disagree', r'\frac{56+64+82+80+40+x}{6}\ge\frac{322}{6}>50\quad(x\ge0)')
    if number == 21:
        return average((F('3.5'), F('3.2')), (8, 12))
    if number == 22:
        return exact(20*F('165.5')-19*165, r'20\cdot165.5-19\cdot165=175')
    if number == 23:
        return exact(5*F('26.2')-4*F('25.9'), r'5\cdot26.2-4\cdot25.9=27.4')
    if number == 24:
        solutions = []
        for a,b,c in product(range(3,8), range(3,7), range(6)):
            values = stem_values(PENCILS, a=a, b=b, c=c)
            if statistics(values).value == (75, F('73.5'), 65):
                solutions.append((a,b,c))
        return exact(solutions[0], r'60+a=65,\quad (73+70+b)/2=73.5,\quad \sum x_i=18\cdot75')
    if number == 25:
        solutions = []
        for a in range(6,10):
            for b,c in combinations_with_replacement(range(10), 2):
                values = stem_values(WOOD, a=a, b=b, c=c)
                if (max(values)-min(values), median(values), average(values).value) == (28, 17, F('17.5')):
                    solutions.append((a,b,c))
        return exact(solutions[0], r'(30+c)-4=28,\quad(16+10+a)/2=17,\quad208+b=12\cdot17.5')
    if number == 26:
        samples = [stem_values(BOYS, a=a) + stem_values(GIRLS, a=a,b=b) for a,b in product(range(6,9), range(5,10))]
        unique_medians = set(map(median, samples))
        middle, = unique_medians
        largest = max((average(sample) for sample in samples), key=lambda value:value.value)
        return exact(middle, r'(160+163)/2=161.5'), exact(largest.value, r'a=8,\ b=9,\quad\overline{x}=3240/20=162')
    if number == 27:
        example = (2, 3, 4, 3, 1)
        return exact('yes' if median(example) > average(example).value else 'no', r'(p,q)=(3,1):\quad 3>13/5'), exact('no', r'q=3,\ p\ge4:\quad \overline{x}\ge16/5>3')
    if number == 28:
        b = 14
        solutions = []
        for a in range(10, 15):
            c = 5*F('12.6')-2*b-(2*a+2)
            values = (a,a+2,b,b,c)
            if len({a,b,c}) == 3 and median(values) == 13 and modes(values) == (14,):
                solutions.append((a,b,c))
        return exact(solutions[0], r'b=14,\quad 2a+c=33,\quad c=13\Rightarrow a=10')
    if number == 29:
        data = [v for v in combinations_with_replacement(range(1,19),6) if sum(v) == 18 and median(v) == 3.5 and modes(v) == (4,)]
        return exact(data[0], r'1+2+3+4+4+4=18,\quad(3+4)/2=3.5,\quad f(4)=3')
    if number == 30:
        return median_result(stem_values(BOTTLES))
    if number == 31:
        originals = (3, 2, 2, 4, 5, 9, 7)
        values = originals + (3,3)
        assert modes(values) == (3,)
        return median_result(values)
    if number == 32:
        originals = (25,14,27,24,10)
        return median_result((*originals, average(originals).value))
    if number == 33:
        originals = (45,68,50,25,60,70,50)
        other = 10*57-sum(originals)-2*70
        return median_result((*originals,70,70,other))
    if number == 34:
        original = (16,18,18,22,24,25,28,30)
        pair_sum = 210-sum(original)
        # A median of 20 requires both unknown values at most 18, since 22
        # is at most the sixth ordered observation when exactly one exceeds 18.
        return exact((True, pair_sum-18 >= 11, pair_sum == 29), r'p+q=210-181=29,\quad p,q\le18\Rightarrow q\ge11')
    if number == 35:
        originals = (2,8,12,6,10,8,6,10,7,4,6,6,12)
        low, high = statistics((*originals,6)).value, statistics((*originals,8)).value
        return exact((high[0] > high[1], low[0] > 6, low[1] > 6), rf'a\ge{tex(low[0])}>6,\ b\ge{tex(low[1])}>6,\ c=6;\quad k=8:\ a={tex(high[0])}<{tex(high[1])}=b')
    raise ValueError(number)


def grouped(number):
    if number == 1:
        return average(range(4),(2,5,11,2))
    if number == 2:
        return median_result(expanded(range(4),(3,11,10,7)))
    if number == 3:
        return mode_result(expanded(range(5),(5,8,1,7,4)))
    if number == 4:
        return statistics(expanded(range(5),(28,46,20,5,1)))
    if number == 5:
        counts = (34,41,26,48)
        start = 20+10*counts.index(max(counts))
        return exact((start,start+9), r'48=\max\{34,41,26,48\}')
    if number == 6:
        frequencies = (15,28,7)
        centres = class_marks((-.5,9.5,19.5,29.5))
        return exact(tuple(v for start, mid, count in zip((0,10,20), centres, frequencies) for v in (start,start+9,mid,count))), average(centres,frequencies)
    if number == 7:
        med = grouped_median(HEIGHTS)
        return exact(HEIGHTS[1][-1]), exact(F(round(med*2),2), rf'150.5+10\frac{{22-15}}{{33-15}}={float(med):.3f}\ldots\approx154.5')
    if number == 8:
        data = (14,15,15,14,13,16,15,14,14,14,15,17,14,14,15,14,14,13,16,14)
        return exact(tuple(v for key in sorted(set(data)) for v in (key,data.count(key)))), statistics(data)
    if number == 9:
        x = (20*F('16.5') - (2*12 + 8*15 + 3*20))/7
        return exact(x,r'2(12)+8(15)+7x+3(20)=20(16.5)'), median_result(expanded((12,15,x,20),(2,8,7,3)))
    if number == 10:
        target, fixed_count, fixed_total = F('2.25'), 9, 18
        y = (target*fixed_count-fixed_total)/(3-target)
        return exact(y,r'(18+3y)/(9+y)=2.25\Rightarrow y=3'), median_result(expanded(range(6),(2,3,1,int(y),2,1)))
    if number == 11:
        return average(*MARKS)
    if number == 12:
        data = (106,291,207,157,336,175,140,220,118,327,156,189,175,146,370,150,257,296,50,212)
        classes = tuple((n,n+99) for n in (1,101,201,301))
        counts = tuple(sum(lo <= x <= hi for x in data) for lo,hi in classes)
        marks = tuple(F(lo+hi,2) for lo,hi in classes)
        return exact(tuple(v for entry, mark, count in zip(classes,marks,counts) for v in (*entry,mark,count))), exact(classes[counts.index(max(counts))]), average(marks,counts)
    if number == 13:
        boundaries, _ = ABSENCES
        counts = (0,*accumulate((19,45,28,5,3)))
        med = grouped_median((boundaries,counts))
        return exact(tuple(v for pair in zip(boundaries,counts) for v in pair)), exact(round(med,1), rf'3.5+3\frac{{50-19}}{{45}}={float(med):.3f}\ldots\approx5.6')
    if number == 14:
        values = range(1,7)
        eligible = [x for x in range(25) if median(expanded(values,(2,1,6,3,x,7))) == 4]
        return exact(len(eligible), r'x\in\{' + ','.join(map(str,eligible)) + r'\}')
    if number == 15:
        boundaries, cumul = WAGES
        counts = tuple(b-a for a,b in zip(cumul,cumul[1:]))
        intervals = tuple((int(lo+.5),int(hi-.5)) for lo,hi in zip(boundaries,boundaries[1:]))
        marks = class_marks(boundaries)
        table = tuple(v for interval,lo,hi,mark,count in zip(intervals,boundaries,boundaries[1:],marks,counts) for v in (*interval,lo,hi,mark,count))
        mode = intervals[counts.index(max(counts))]
        mean = average(marks,counts)
        return exact(grouped_median(WAGES),r'45.5+5\frac{21-9}{29-9}=48.5'), exact(table), exact((*mode,round(mean.value,1)), mean.working + r'\approx48.7')
    if number == 16:
        return statistics(expanded(range(30,36),(5,7,15,11,6,1)))
    if number == 17:
        return median_result(expanded(*SCREWS))
    if number == 18:
        return average(class_marks(WEIGHTS[0]), WEIGHTS[1])
    if number == 19:
        med = grouped_median(RAIN)
        return exact(F(round(med*2),2), rf'105.5+20\frac{{14-8}}{{19-8}}={float(med):.3f}\ldots\approx116.5')
    if number == 20:
        med = quiz_median()
        return exact(F(round(med*2),2), rf'F(x)=50/2=25\quad\Rightarrow\quad x\approx{float(F(round(med*2),2)):g}')
    raise ValueError(number)


def weighted(number):
    if number == 1:
        return average((830,950),(3,5))
    if number == 2:
        return average((72,55,68),(1,3,6))
    if number == 3:
        score = average((29,46,39,33),(30,25,20,25))
        return score, exact('yes' if score.value < 35 else 'no', rf'{float(score.value):g}>35')
    if number == 4:
        a,b = (average(values,(3,2)).value for values in ((78,81),(75,86)))
        return exact('Brenda' if b>a else 'Ann', rf'{float(b):g}>{float(a):g}')
    if number == 5:
        return exact((F('74.3')*100-67*30-74*40)/30,r'30x+30(67)+40(74)=100(74.3)')
    if number == 6:
        return exact(F(12*70-3*72-6*65,3),r'3y+3(72)+6(65)=12(70)')
    if number == 7:
        return exact((6*F('72.7')-(70+2*85+3*65))/(73-F('72.7')),r'\frac{70+2(85)+3(65)+73z}{6+z}=72.7')
    if number == 8:
        return exact(F(47*4+93*5+71*2-69*11,69-63),r'\frac{4(47)+5(93)+63x+2(71)}{11+x}=69')
    if number == 9:
        before,after = (average((80,battery,85),(1,3,4)) for battery in (70,70*F('1.2')))
        return before, change(before.value,after.value,2)
    if number == 10:
        x = (F('67.5')*8-75-5*65)/2
        after = average((75,x,65),(1,4,5)).value
        return exact(x,r'75+2x+5(65)=8(67.5)'), change(F('67.5'),after,3)
    if number == 11:
        old, new, weights = (47,20,81,88,26),(66,7,95,94,25),(3,7,1,5)
        before = F('51.36')
        x = (sum(weights)*before-sum(v*w for v,w in zip((*old[:3],old[-1]),weights)))/(old[3]-before)
        after = average(new,(*weights[:3],x,weights[-1]))
        return exact(x,r'(492+88x)/(16+x)=51.36\Rightarrow x=9'), after, change(before,after.value,2)
    if number == 12:
        # Cross-multiply A's and B's weighted means. The equations reduce to
        # -5m+7n=-4 and m-3n=-4, respectively.
        n = F(24,8)
        m = 3*n-4
        scores = [average(row,(m,4,n)).value for row in ((3,6,9),(8,8,2),(5,8,6))]
        winner = 'ABC'[scores.index(max(scores))]
        return exact((m,n),r'-5m+7n=-4,\quad m-3n=-4\quad\Rightarrow\quad m=5,\ n=3'), exact('computer '+winner, r'\max\{5.5,6.5,6.25\}=6.5')
    if number == 13:
        first_weight = F(63-54,69-54)
        return average((70,90),(first_weight,1-first_weight))
    if number == 14:
        return average((44,93,61,70),(2,3,1,2))
    if number == 15:
        return exact(F(8*79-(60+92+6*70),86+92-2*79),r'\frac{60+86x+92(x+1)+6(70)}{8+2x}=79')
    if number == 16:
        return exact(F(2*60*25,5*50),r'2(60)(25\%)=5(50)(x\%)\Rightarrow x=12')
    raise ValueError(number)


def compare_measures(number):
    if number in {1,2,4}:
        values = {1:(88,10,82,96,90),2:(28,34,31,40,40,40),4:(20,30,20,30,30,80,20,80,20,20)}[number]
        measures = statistics(values) if number == 2 else merge(average(values),median_result(values))
        return measures, exact('median')
    if number == 3:
        a,b = (49,54,52),(F('53.5'),56,59)
        return exact('team B' if all(x<y for x,y in zip(a,b)) else 'undetermined', r'49<53.5,\quad54<56,\quad52<59')
    if number == 5:
        a,b = (0,27,38,69,34,0,0),(85,87,43,18,25,43,0)
        return merge(average(a),median_result(a),average(b),median_result(b)), exact('city B',r'43>24,\quad43>27')
    if number == 6:
        values = (3,5,21,2,8,4,18,4,5,2)
        count = sum(x>6 for x in values)
        return exact('yes' if count<5 else 'no',rf'\frac{{{count}}}{{{len(values)}}}<{tex(F(1,2))}')
    if number == 7:
        a,b = (statistics(stem_values(group)) for group in (GROUP_A,GROUP_B))
        return merge(a,b), exact('agree' if all(x<y for x,y in zip(a.value,b.value)) else 'disagree')
    if number == 8:
        values = (53,56,53,55,9,52,66,72)
        return statistics(values), exact(('mean','no'))
    if number == 9:
        may,june = (15,17,12,16),(16,18,13,19,9)
        a,b = average(may),average(june)
        same_brands = change(a.value,average(june[:-1]).value,1)
        return merge(a,b), exact((same_brands.value,'yes'),same_brands.working)
    if number == 10:
        before = tuple(map(F,('4.5','10.4','16.8','8.3')))
        after = tuple(map(F,('4.6','10.8','18.5','8.6')))
        weights = (1000,3000,8000,5000)
        unweighted = change(average(before).value,average(after).value,2)
        weighted_change = change(average(before,weights).value,average(after,weights).value,2)
        return unweighted, exact('yes' if weighted_change.value>=F('.065') else 'no',weighted_change.working)
    if number == 11:
        counts = Counter(SCREW_DIAMETERS)
        values = tuple(v for k in sorted(counts) for v in (k,counts[k]))
        return exact(values), merge(average(SCREW_DIAMETERS),mode_result(SCREW_DIAMETERS)), exact('mean')
    if number == 12:
        return exact('mode')
    if number == 13:
        return exact((True, median((1,3)) in (1,3), average((1,2,3)).value != median((1,2,3))),r'\operatorname{med}(1,3)=2\notin\{1,3\},\quad \operatorname{mean}(1,2,3)=\operatorname{med}(1,2,3)')
    if number == 14:
        data = (39,37,35,37,32,34,38,42,94,38)
        return exact('extreme', rf'\overline{{x}}={float(average(data).value):g},\quad \operatorname{{med}}={tex(median(data))}')
    if number == 15:
        data = (50,50,80,1000,300,200,100,150,50,100)
        return exact('extreme',rf'\overline{{x}}={float(average(data).value):g},\quad \frac{{{sum(x>200 for x in data)}}}{{10}}=20\%')
    raise ValueError(number)


def transformed(number):
    if number in {1,2,3,4}:
        values, changes = {
            1: ((4,8,5),((1,3),(1,-5))), 2: ((12,10,6),((4,0),(F(1,2),0))),
            3: ((40,41,39),((1,-3),)), 4: ((350,380,290),((F('1.1'),0),(F('.9'),0))),
        }[number]
        answers = tuple(exact(tuple(a*x+b for x in values), rf'T(x)={tex(a)}x{b:+d}' if b else rf'T(x)={tex(a)}x') for a,b in changes)
        return answers[0] if len(answers)==1 else answers
    if number == 5:
        data = (18,6,0,-3,6,3,4,6)
        return statistics(data), statistics(tuple(-2*x+5 for x in data))
    if number in {6,7,8,9}:
        data = {
            6: tuple(map(F,('8.04','8.1','7.84','8.12','7.9'))),
            7: (15000,16500,15000,17500,15000,18000,15000,28000),
            8: (3300,4000,7500,7200,14000,4000),
            9: (5000,7000,5500,3200,9000),
        }[number]
        measure = statistics if number in {7,8} else lambda xs: merge(average(xs),median_result(xs))
        original = measure(data)
        adjusted = {6:lambda x:x+F('1.9'),7:lambda x:x*F('1.05'),8:lambda x:x*F('.8'),9:lambda x:x*F(3850,median(data))}[number]
        updated = measure(tuple(map(adjusted,data)))
        if number == 8:
            return tuple(exact((round(r.value[0],1),*r.value[1:]),r.working) for r in (original,updated))
        if number == 9:
            return original, exact(updated.value[0],r'5940\cdot3850/5500=4158')
        return original,updated
    if number == 10:
        total = 5*18
        return exact(F(2*total-5*3,5),r'(2(90)-15)/5=33'), exact(F(3*total+6,8),r'(3(90)+6)/8=34.5')
    if number == 11:
        first = statistics((21,30,30,30,32,35,44,54))
        given = (19,28,28,28,30)
        guess = (30,31,8*F('32.5')-sum(given)-61)
        assert statistics((*given,*guess)).value == (F('32.5'),29,28)
        return first, exact(guess,r'260-(19+28+28+28+30)-30-31=66')
    if number == 12:
        return exact(33+4+3,r'33+4+3=40')
    if number == 13:
        return exact(3*14-1,r'3(14)-1=41')
    if number == 14:
        return exact(F(23+7,2),r'(23+7)/2=15')
    if number == 15:
        return exact(tuple(f'5{x}+3' for x in 'pqr'),r'(p,q,r)\longmapsto(5p+3,5q+3,5r+3)')
    raise ValueError(number)


CHOICE_CLAIMS = {(1,34),(1,35),(4,13)}
TEXT_ANSWERS = {
    'C': ('C',), 'agree': ('agree','同意'), 'disagree': ('disagree','不同意'), 'yes': ('yes','是'), 'no': ('no','否'),
    'no mode': ('no mode','沒有眾數'), 'median': ('median','中位數'), 'mean': ('mean','平均數'), 'mode': ('mode','眾數'),
    'Brenda': ('Brenda','恩瑜'), 'computer B': ('notebook computer B','筆記型電腦B'),
    'team B': ('team B','B隊'), 'city B': ('city B','城市B'),
}


def answer_matches(key, value, text):
    if key == (5,15):
        expressions = text.removeprefix(r'\(').removesuffix(r'\)').replace(r'\quad', ' ')
        return tuple(re.sub(r'\s*\+\s*', '+', expressions).split()) == value
    if key in {(4,14),(4,15)}:
        return bool(re.search(r'extreme value|極端值', text, re.I))
    if key == (3,3) and value == 'no' and text.strip() == '不需要':
        return True
    if key == (4,8) and isinstance(value,tuple) and isinstance(value[0],str):
        parts = re.split(r'\(ii\)', text)
        return len(parts)==2 and answer_matches(key, 'mean', parts[0].replace('(i)','')) and answer_matches(key, 'no', parts[1])
    if key == (4,9) and isinstance(value,tuple) and isinstance(value[-1],str):
        parts = re.split(r'\(ii\)', text)
        return len(parts)==2 and answer_values(parts[0]) == (value[0],) and answer_matches(key, 'yes', parts[1])
    if isinstance(value, str):
        compact = lambda word: re.sub(r'\s+', '', word.casefold().strip('。.'))
        return compact(text) in {compact(word) for word in TEXT_ANSWERS.get(value,(value,))}
    return answer_values(text) == (value if isinstance(value, tuple) else (value,))


EXPLANATIONS = {
    (1,34): ('若其中一個未知數大於 18，第五個與第六個數據的平均數便大於 20。',
             'If either unknown exceeds 18, the mean of the fifth and sixth ordered observations exceeds 20.'),
    (4,1): ('10 遠低於其餘數據，中位數較能反映這組數據的典型水平。',
            'The value 10 lies well below the other observations. The median better represents a typical observation.'),
    (4,2): ('中位數 37 位於排序後的中央，受最低值 28 的影響較小。若清楚說明用途，其他合理選擇也可接受。',
            'The median of 37 is the middle of the ordered data and is less sensitive to the lowest value, 28. Other choices can be justified by stating the intended use.'),
    (4,4): ('兩個 80 mm 的數據拉高了平均數，中位數較能反映這包螺絲的典型長度。',
            'The two 80 mm screws raise the mean. The median is closer to the lengths of most screws in the pack.'),
    (4,7): ('B 組的平均數、中位數和眾數都較高。', 'Group B has a higher mean, median and mode.'),
    (4,8): ('9 日這個較低的數值拉低了平均數。', 'The unusually low value of 9 days pulls the mean down.'),
    (4,9): ('六月新增有售的 E 牌價格較低，掩蓋了兩個月都有出售的牌子的平均價格升幅。',
            'Brand E was available only in June and its lower price masked the average increase among the four shared brands.'),
    (4,11): ('此例可選平均數，因為它考慮每個觀測值，而數據沒有明顯的極端值。若想描述最常見的直徑，也可選眾數。',
             'One reasonable choice is the mean because it uses every observation and there are no conspicuous outliers. The mode is appropriate if the aim is to identify the most common diameter.'),
    (4,12): ('眾數指出最常售出的尺碼，本組數據的眾數為 7 和 8。', 'The modes are 7 and 8. They identify the most frequently sold sizes.'),
}


def central_review(key, reference, options, language):
    section, number = key
    raw = (ungrouped,grouped,weighted,compare_measures,transformed)[section-1](number)
    results = (raw,) if isinstance(raw,Result) else raw
    if options:
        if key in CHOICE_CLAIMS:
            truth = {label for label,yes in zip(('I','II','III'),results[0].value) if yes}
            correct = {letter for letter,option in options.items() if truth == set(re.findall(r'III|II|I',option))}
        else:
            correct = {letter for letter,option in options.items() if answer_matches(key,results[0].value,option)}
        consistent = {reference} == correct
        parts = ['']
    else:
        parts = ('a','c') if key == (2,13) else tuple('abc'[:len(results)]) if len(results)>1 else ('',)
        stated = subparts(reference)
        consistent = set(parts)==set(stated) and all(answer_matches(key,r.value,stated[p]) for p,r in zip(parts,results))
    evidence = [f'{f"({part}) " if part else ""}\\({r.working}\\)' for part,r in zip(parts,results) if r.working]
    if key in EXPLANATIONS:
        evidence.append(EXPLANATIONS[key][language!='zh-HK'])
    if key == (2,13):
        evidence.append('(b) 累積頻數多邊形如下。' if language == 'zh-HK' else '(b) The cumulative frequency polygon is shown below.')
    return ('recomputed measures of central tendency', ', '.join(str(r.value) for r in results), consistent), evidence


TABLE_SOLUTIONS = {(2,6),(2,8),(2,12),(2,13),(2,15),(4,11)}


def formatted_solution_table(key, language):
    zh = language == 'zh-HK'
    if key == (4,11):
        values = compare_measures(11)[0].value
        header = ('直徑（mm）','頻數') if zh else ('Diameter (mm)','Frequency')
    else:
        index = 1 if key == (2,15) else 0
        values = grouped(key[1])[index].value
        header = {
            6: ('候車時間（分鐘）','組中點（分鐘）','頻數') if zh else ('Waiting time (min)','Class mark (min)','Frequency'),
            8: ('年齡（歲）','頻數') if zh else ('Age','Frequency'),
            12: ('金額（元）','組中點（元）','頻數') if zh else ('Amount ($)','Class mark ($)','Frequency'),
            13: ('少於（日）','累積頻數') if zh else ('Days less than','Cumulative frequency'),
            15: ('時薪（元）','組界（元）','組中點（元）','頻數') if zh else ('Hourly wage ($)','Class boundaries ($)','Class mark ($)','Frequency'),
        }[key[1]]
    stride = { (2,6):4,(2,12):4,(2,15):6 }.get(key,2)
    rows = []
    for offset in range(0,len(values),stride):
        row = [f'{float(v):g}' for v in values[offset:offset+stride]]
        if stride>2:
            row[:2] = [' – '.join(row[:2])]
        if stride==6:
            row[1:3] = [' – '.join(row[1:3])]
        rows.append(tuple(row))
    return tabular((tuple(word.replace('$',r'\$') for word in header),*rows))


def central_reference(key, reference, language, item):
    zh = language == 'zh-HK'
    original = reference
    if key == (1,18):
        reference = r'(a) \(-0.6\) (b) 4.8'
    elif key == (1,26):
        reference = reference.replace('161 cm','161.5 cm')
    elif key == (2,6):
        reference = re.sub(r'(4\.5\s*&\s*)13\b',r'\g<1>15',reference, count=1)
    elif key == (2,14):
        reference = '5個' if zh else '5'
    elif key in {(2,16),(2,20)}:
        reference = 'B' if key == (2,16) else 'A'
    elif key == (4,2):
        reference = reference.replace('42.6','35.5').replace('34','37')
    elif key == (4,11):
        reference += '\n(c) ' + ('平均數' if zh else 'mean')
    elif key == (5,11):
        reference = reference.replace('y = 30','y = 31').replace('z = 52','z = 66')
    if reference != original:
        item.update(original_answer=original,corrected_source_answer=True)
    # A blank starter table from the next solution was attached to these short keys.
    if key in {(2,5),(2,7),(2,11),(2,12),(4,10)}:
        reference = reference.split(r'\begin{tabular}',1)[0].rstrip()
    if key in TABLE_SOLUTIONS:
        parts = subparts(reference)
        target = 'b' if key == (2,15) else 'a'
        table = formatted_solution_table(key, language)
        if answer_values(parts[target]) != answer_values(table):
            raise ValueError(f'Printed table disagrees with recalculated table for {key}')
        if key == (2,15):
            parts['a'] = parts['a'].split(r'\begin{tabular}', 1)[0].rstrip()
        parts[target] = '\n' + table
        reference = '\n'.join(f'({part}) {value}' for part,value in parts.items())
    return reference


def central_options(key, workbook, language, item):
    question, options = split_choices(workbook)
    options = options or {}
    raw = (question,dict(options))
    if key == (2,16):
        # The key points to A and the worked answer points to C, but B is the
        # only option already giving the correct mean and mode.
        options['B'] = options['B'].replace('32.5','32')
        question = question.split('\nMean\t',1)[0].split('\n平均數\t',1)[0].rstrip()
        question += ('\n選項依次列出平均數、中位數和眾數。' if language=='zh-HK' else '\nEach option lists the mean, median and mode in that order.')
    elif language == 'en' and key == (5,13):
        question = r'The median of \(a,b,c,d,e\) is 14. Find the median of \(3a-1,3b-1,3c-1,3d-1,3e-1\).'
        options = dict(zip('ABCD',('5','14','41','43')))
    elif language == 'en' and key == (5,14):
        question = (r'The mode of \(a,b,c,d,e\) is 23. Find the mode of \(\frac{a+7}{2},\frac{b+7}{2},'
                    r'\frac{c+7}{2},\frac{d+7}{2},\frac{e+7}{2}\).')
        options = dict(zip('ABCD',('8','15','18.5','32')))
    elif key == (5,15):
        if language == 'en':
            question = (r'The mean, median and mode of a data set are \(p,q,r\), respectively. Each value is '
                        r'multiplied by 5 and then increased by 3. Find the new mean, median and mode in that order.')
            options = dict(zip('ABCD',('p q r','p + 3 q + 3 r + 3','5p 5q 5r','5p + 3 5q + 3 5r + 3')))
        else:
            question = question.split('\n新的平均數',1)[0].rstrip() + '\n選項依次列出新的平均數、中位數和眾數。'
    if (question,options) != raw:
        item.update(original_options=raw[1],corrected_source_options=True)
    return question,options


def leaf_cells(chars):
    return r'\(' + r'\quad '.join(chars) + r'\)' if chars else ''


def replace_stem_table(key, question, language):
    zh = language=='zh-HK'
    if key in {(1,26),(4,7)}:
        if key==(1,26):
            left,right,unit,labels = BOYS,GIRLS,'cm',('男生','女生') if zh else ('Boys','Girls')
        else:
            left,right,unit,labels = GROUP_A,GROUP_B,('分' if zh else 'mark'),('A組','B組') if zh else ('Group A','Group B')
        leaf,stem = ('葉','幹') if zh else ('Leaf','Stem')
        title = (labels[0],'',labels[1])
        stem_unit = 'marks' if unit=='mark' else unit
        headers = (f'{leaf} (1 {unit})',f'{stem} (10 {stem_unit})',f'{leaf} (1 {unit})')
        rows = [(leaf_cells(a[::-1]),str(stem_num),leaf_cells(b)) for (stem_num,a),(_,b) in zip(left,right)]
        table = tabular((title,headers,*rows))
        group_headings = r'^\s*' + re.escape(labels[0]) + r'\s+' + re.escape(labels[1]) + r'\s*$'
        question = re.sub(group_headings, '', question, flags=re.M)
    else:
        original_rows,units = {10:(RIBBONS,('10 cm','1 cm')),24:(PENCILS,('1 g','0.1 g')),
                                25:(WOOD,('10 cm³','1 cm³')),30:(BOTTLES,('10 g','1 g'))}[key[1]]
        stem,leaf = ('幹','葉') if zh else ('Stem','Leaf')
        table = tabular(((f'{stem} ({units[0]})', f'{leaf} ({units[1]})'),*((str(n),leaf_cells(chars)) for n,chars in original_rows)))
    return re.sub(r'\\begin\{tabular\}[\s\S]*?\\end\{tabular\}',lambda match: table,question,count=1)


def central_source(key, question, options, language, item):
    original = question
    zh = language=='zh-HK'
    if key == (1,9):
        table = tabular((tuple(f'{i}. {answer}' for i,answer in enumerate(QUIZ_KEY[:5],1)),
                         tuple(f'{i}. {answer}' for i,answer in enumerate(QUIZ_KEY[5:],6))))
        intro = '以下是某個多項選擇題練習的答案。' if zh else 'The answers to a multiple choice exercise are shown below.'
        task = '求答案的眾數。' if zh else 'Find the mode of the answers.'
        question = '\n'.join((intro,table,task))
    elif key == (1,10):
        question = re.split(r'\b10[.．]\s*',question,maxsplit=1)[-1]
    elif key == (1,25):
        question = question.replace('24 cm','28 cm')
    elif key == (1,34):
        question = question.replace('q ≥ 11',r'\(q\ge11\)').replace('p ≤ 18',r'\(p\le18\)')
    elif key in {(2,7),(2,11),(2,15),(2,17),(2,18),(2,19),(2,20)}:
        question = question.replace('on the right', 'below').replace('右方的','下方的')
    elif key == (4,10):
        note = ('假設調整前後各路線的每日乘客人數相同。在 (a) 部，各路線的車資權重相同。' if zh
                else 'Assume that the daily passenger counts stay the same after the adjustment. In part (a), give each route equal weight.')
        question += '\n' + note
    if key in {(1,10),(1,24),(1,25),(1,26),(1,30),(4,7)}:
        question = replace_stem_table(key,question,language)
    if key in {(2,16),(5,15)}:
        for letter, value in options.items():
            pattern = r'\d+(?:\.\d+)?' if key == (2,16) else r'5?[pqr](?:\s*\+\s*3)?'
            entries = re.findall(pattern,value)
            if len(entries)==3:
                options[letter] = '   |   '.join(entries) if key == (2,16) else r'\(' + r'\quad '.join(entries) + r'\)'
    if question != original:
        item.update(original_question=original,corrected_source_question=True)
    return question


def central_figures(key, language):
    if key[0]!=2 or key[1] not in CHARTS:
        return None,None
    if key==(2,13):
        return None,central_chart(key[1],language)
    return central_chart(key[1],language),None
