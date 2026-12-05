"""Verify the probability chapter using counts of physical outcomes and exact means."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, permutations, product
from math import comb, isqrt
import re
from statistics import median
from xml.etree import ElementTree as ET

from .consolidation_figures import chart_text, draw_pie_chart
from .consolidation_math_check import subparts

DIE = range(1, 7)
DICE = tuple(product(DIE, repeat=2))
COIN = 'HT'
DECISIONS = {
    'agree': '同意', 'disagree': '不同意', 'yes': '是', 'no': '否', 'hint B': '提示B',
}
STEMS = {
    13: ((16, '788'), (17, '01336'), (18, '122578'), (19, '36')),
    14: ((2, '39'), (3, '0237'), (4, '0113458'), (5, '599'), (6, '46')),
    28: ((3, '146'), (4, '3567889'), (5, '03467'), (6, '799'), (7, '13688'), (8, '12')),
}
VOTING_ANGLES = (162, 360 - 162 - 54, 54)
FIGURE_ANGLES = (126, 108, 72, 360 - 126 - 108 - 72)
MAIN_PRICES = (86, 75, 78, 83)
DESSERT_PRICES = (18, 28, 15)


@dataclass(frozen=True)
class Result:
    value: object
    working: str = ''


def tex(value):
    value = Fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    sign = '-' if value < 0 else ''
    return rf'{sign}\frac{{{abs(value.numerator)}}}{{{value.denominator}}}'


def ratio(numerator, denominator):
    value = Fraction(numerator, denominator)
    working = rf'\frac{{{numerator}}}{{{denominator}}}'
    if numerator != value.numerator or denominator != value.denominator:
        working += '=' + tex(value)
    return Result(value, working)


def chance(outcomes, predicate):
    return ratio(sum(bool(predicate(outcome)) for outcome in outcomes), len(outcomes))


def average(values, frequencies=None):
    values = tuple(values)
    frequencies = tuple(frequencies) if frequencies is not None else (1,) * len(values)
    total = sum(value * count for value, count in zip(values, frequencies))
    numerator = '+'.join(rf'{count}\cdot\left({tex(value)}\right)' for value, count in zip(values, frequencies))
    mean = Fraction(total, sum(frequencies))
    return Result(mean, rf'\frac{{{numerator}}}{{{sum(frequencies)}}}={tex(mean)}')


def repeat(count, event):
    return Result(count * event.value, rf'{count}\cdot {tex(event.value)}={tex(count * event.value)}')


def decision(yes, working, labels=('agree', 'disagree')):
    return Result(labels[0] if yes else labels[1], working)


def prime(n):
    return n > 1 and all(n % divisor for divisor in range(2, isqrt(n) + 1))


def stem_values(number):
    return tuple(10 * stem + int(leaf) for stem, leaves in STEMS[number] for leaf in leaves)


def single_draw(number):
    if number == 1:
        coins = (10, 20, 50, 100, 500, 1000)
        return chance(coins, lambda c: c == 100), chance(coins, lambda c: c < 100)
    if number == 2:
        return ratio(2, 3 + 2 + 1)
    if number == 3:
        return chance(DIE, prime)
    if number == 4:
        balls = range(1, 11)
        return chance(balls, lambda n: n % 2), chance(balls, lambda n: n % 3 == 0), chance(balls, prime)
    if number == 5:
        return chance('COMMITTEE', lambda x: x == 'M'), chance('COMMITTEE', lambda x: x in 'AEIOU')
    if number == 6:
        return chance(range(1, 21), lambda x: '1' in str(x))
    if number == 7:
        return chance(DIE, lambda x: x % 2 == 0), chance(DIE, lambda x: x < 1), chance(DIE, lambda x: x > 4)
    if number == 8:
        odds = chance(range(1, 101), lambda x: x % 2)
        evens = chance(range(1, 101), lambda x: x % 2 == 0)
        return decision(odds.value == evens.value, r'P(\mathrm{odd})=P(\mathrm{even})=\frac{50}{100}=\frac12')
    if number == 9:
        total = sum((8, 15, 7, 2))
        return ratio(8, total), ratio(2, total)
    if number == 10:
        return ratio(35 - 21, 35), ratio(1, 35)
    if number == 11:
        return ratio(20 - 5 - 2 - 10, 20), ratio(20 - 5, 20)
    if number == 12:
        classes = '1A 1C 1D 2B 2C 2D 2E 3A 3B 3C 3D 3E'.split()
        return chance(classes, lambda x: int(x[0]) % 2), chance(classes, lambda x: x[1] not in 'AEIOU')
    if number == 13:
        heights = stem_values(number)
        return chance(heights, lambda x: x > 185), chance(heights, lambda x: x < 180)
    if number == 14:
        ages = stem_values(number)
        return chance(ages, lambda x: x >= 40), chance(ages, lambda x: x <= 30)
    if number == 15:
        democrat, republican, abstain = VOTING_ANGLES
        total = sum(VOTING_ANGLES)
        return ratio(republican, total), ratio(democrat + republican, total)
    if number == 16:
        evens = range(2, 17, 2)
        return chance(evens, lambda x: x % 3 == 0), chance(evens, lambda x: x % 5 == 0)
    if number == 17:
        deck = tuple(product('SHCD', range(1, 14)))
        return (chance(deck, lambda c: c[0] == 'S'), chance(deck, lambda c: c[0] == 'S' and c[0] in 'HD'),
                chance(deck, lambda c: c == ('S', 1) or c == ('C', 1)),
                chance(deck, lambda c: c[0] in 'SC' or c[1] == 1))
    if number == 18:
        grades = (4, 12, 14, 6, 3, 1)
        return ratio(sum(grades[:2]), sum(grades)), ratio(sum(grades[:4]), sum(grades))
    if number == 19:
        total = sum((18, 3, 4, 5))
        return ratio(18 + 4, total), ratio(4 + 5, total)
    if number == 20:
        values = range(18, 30)
        return (chance(values, lambda x: x % 3 == x % 4 == 0),
                chance(values, lambda x: x % 3 == 0 or x % 4 == 0),
                chance(values, lambda x: x % 3 and x % 4))
    if number == 21:
        values = range(1, 41)
        return (chance(values, lambda x: x % 2), chance(values, prime),
                chance(values, lambda x: x % 2 or prime(x)), chance(values, lambda x: x % 2 and prime(x)))
    if number == 22:
        values = range(21, 61)
        a = {x for x in values if x % 2 == x % 3 == 0}
        b = {x for x in values if x % 6 == 0}
        return decision(a == b, r'A=B=\{' + ','.join(map(str, sorted(b))) + r'\},\quad P(A)=P(B)=' + ratio(len(b), len(values)).working)
    if number == 23:
        incomes = ((8, 13, 2), (9, 7, 11), (3, 0, 7))
        total = sum(map(sum, incomes))
        return ratio(sum(row[0] for row in incomes), total), ratio(sum(incomes[2]), total), ratio(incomes[2][0], total)
    if number == 24:
        games = ((11, 27, 22), (13, 11, 26), (19, 14, 17))
        total = sum(map(sum, games))
        return ratio(sum(games[0]), total), ratio(sum(row[1] for row in games), total), ratio(sum(games[2]) + games[0][0] + games[1][0], total)
    if number == 25:
        black = Fraction(1, 3)
        return Result(10 * black / (1 - black), r'\frac{k}{k+10}=\frac13\quad\Rightarrow\quad k=5')
    if number == 26:
        red = Fraction(1, 4)
        return Result((red.numerator, red.denominator - red.numerator), r'x:y=\frac14:\frac34=1:3')
    if number == 27:
        return repeat(16, Result(1 / Fraction(4, 7)))
    if number == 28:
        scores = stem_values(number)
        middle = median(scores)
        above = chance(scores, lambda x: x > middle)
        return (chance(scores, lambda x: x < 40 or x > 75), chance(scores, lambda x: 40 <= x <= 75),
                Result(above.value, rf'x_{{13}}={middle},\quad P(X>{middle})=' + above.working))
    if number == 29:
        counts = (7, 11, 14, 25, 33, 10)
        points = tuple(n for n, count in enumerate(counts) for _ in range(count))
        mean = average(range(len(counts)), counts)
        mode = counts.index(max(counts))
        above, below = chance(points, lambda x: x > mean.value), chance(points, lambda x: x < mode)
        return Result((mean.value, mode), mean.working + rf',\quad f({mode})={max(counts)}=\max f'), Result((above.value, below.value), above.working + r',\quad ' + below.working)
    if number == 30:
        angles = range(1, 90)
        return chance(angles, lambda x: x <= 45), chance(angles, lambda x: x >= 45)
    if number == 31:
        hands = tuple(combinations(range(1, 5), 3))
        return chance(hands, lambda x: sum(x) >= 7), chance(hands, lambda x: sum(x) % 2)
    if number == 32:
        copper = Fraction(6, 10)
        return Result(1 - copper, r'1-0.6=0.4')
    if number == 33:
        # Overlap is unreported and may be positive. A one-student overlap is feasible.
        science, maths, total, overlap = 14, 16, 30, 1
        return decision(science + maths - overlap == total, r'\underbrace{\frac{14+16-1}{30}}_{|S\cap M|=1}=\frac{29}{30}<1')
    if number == 34:
        before, after = Fraction(3, 4), Fraction(3, 5)
        total = 4 * after / (before - after)
        yellow = before * total
        return Result((total - yellow, yellow), r'n=\tfrac34(m+n)=\tfrac35(m+n+4)\quad\Rightarrow\quad m=4,\ n=12')
    if number == 36:
        return Result(len('TOMATO'), r'|\Omega|=6')
    if number == 37:
        tail = chance(COIN, lambda x: x == 'T').value
        return Result((tail == 1, tail == 1, tail == 1 - tail), r'P(H_6)=P(T_6)=\frac12')
    if number == 38:
        return ratio(8, 8 + 4)
    if number == 39:
        return ratio(10 + 4, 10 + 4 + 6)
    if number == 40:
        return chance('KANGAROO', lambda x: x in 'AEIOU')
    if number == 41:
        return chance(range(1, 21), lambda x: x % 4 == 0)
    if number == 42:
        black = Fraction(2, 3)
        return Result(6 * black / (1 - black), r'\frac{n}{n+6}=\frac23\quad\Rightarrow\quad n=12')
    if number == 43:
        red = Fraction(3, 8)
        return Result((red.denominator - red.numerator, red.numerator), r'x:y=\frac58:\frac38=5:3')
    raise ValueError(f'No single-draw model for {number}')


def multiple_draw(number):
    if number == 1:
        coins = tuple(product(COIN, repeat=3))
        return chance(coins, lambda x: x.count('H') == 3), chance(coins, lambda x: x.count('H') == 2)
    if number == 2:
        lifts = tuple(product('ABC', repeat=2))
        return chance(lifts, lambda x: x[0] == x[1]), chance(lifts, lambda x: x[0] != x[1])
    if number == 3:
        letters = tuple(product('CAKE', 'TOKEN'))
        return chance(letters, lambda x: 'E' in x), chance(letters, lambda x: x[0] == x[1])
    if number == 4:
        return chance(tuple(product('MEME', 'EEL')), lambda x: x[0] != x[1])
    if number == 5:
        trains = tuple(product((800, 830, 900), (730, 800, 830, 900)))
        return chance(trains, lambda x: x[0] == x[1])
    if number == 6:
        children = tuple(product('BG', repeat=4))
        return chance(children, lambda x: x.count('B') == 2), chance(children, lambda x: 'B' in x)
    if number == 7:
        return chance(tuple(product(range(4), repeat=2)), lambda x: 0 in x)
    if number in {8, 9}:
        pairs = tuple(combinations('AAOOO' if number == 8 else 'WWBBBB', 2))
        different = chance(pairs, lambda x: x[0] != x[1])
        return (chance(pairs, lambda x: x == ('A', 'A')), different) if number == 8 else different
    if number == 10:
        both_heads = chance(tuple(product(COIN, repeat=2)), lambda x: x == ('H', 'H'))
        return (both_heads,) * 3
    if number == 11:
        return tuple(chance(pairs, lambda x: x[0] != x[1]) for pairs in (
            tuple(combinations('POTATO', 2)), tuple(product('POTATO', repeat=2))))
    if number == 12:
        return chance(DICE, lambda x: all(n % 2 for n in x)), chance(DICE, lambda x: max(x) > 3)
    if number == 13:
        return chance(DICE, lambda x: sum(x) > 9), chance(DICE, lambda x: 7 <= sum(x) <= 10)
    if number == 14:
        letters = tuple(product('PHOTO', 'MOTOR'))
        return chance(letters, lambda x: not any(c in 'OT' for c in x)), chance(letters, lambda x: any(c in 'OT' for c in x))
    if number == 15:
        reward = chance('SSSGSGGG', lambda x: x == 'G')
        return decision(reward.value == Fraction(1, 2), r'\frac12\cdot\frac14+\frac12\cdot\frac34=' + tex(reward.value))
    if number in {16, 17, 18}:
        cards = {16: (2, 3, 5, 8), 17: (3, 4, 7, 8, 9), 18: (1, 3, 4, 6, 7)}[number]
        predicate = {16: lambda x: sum(x) % 5 == 0, 17: lambda x: sum(x) % 6 == 0,
                     18: lambda x: abs(x[0] - x[1]) != 1}[number]
        return chance(tuple(combinations(cards, 2)), predicate)
    if number == 19:
        rolls = tuple(product((1, 2, 2, 2, 3, 3), repeat=2))
        even, odd = (chance(rolls, lambda x: sum(x) % 2 == parity) for parity in (0, 1))
        return decision(even.value > odd.value, r'P(\mathrm{even})=P(\mathrm{odd})=' + even.working)
    if number == 20:
        balls = tuple(product(range(1, 6), range(3, 8)))
        return (chance(balls, lambda x: x[0] == x[1]), chance(balls, lambda x: all(n % 2 for n in x)),
                chance(balls, lambda x: any(n % 2 == 0 for n in x)))
    if number == 21:
        return chance(tuple(product(MAIN_PRICES, DESSERT_PRICES)), lambda x: sum(x) > 100)
    if number == 22:
        outcomes = [(a, b) for a in (1, 2, 3) for b in (1, 2, 3, a)]
        return Result(len(outcomes), r'3\times4=12'), chance(outcomes, lambda x: x[1] == 2)
    if number == 23:
        return chance(tuple(product(range(10), repeat=2)), lambda x: (4 + sum(x) + 2) % 3 == 0)
    if number == 24:
        coins = tuple(product(COIN, repeat=10))
        return chance(coins, lambda x: 'H' in x), chance(coins, lambda x: 'T' in x)
    if number == 25:
        pairs = tuple(product(range(1, 6), repeat=2))
        tests = (lambda x: x[0] != x[1], lambda x: sum(x) % 2, lambda x: x[1] % 2)
        counts = [sum(bool(test(pair)) for pair in pairs) for test in tests]
        all_hints = [pair for pair in pairs if all(test(pair) for test in tests)]
        best = 'ABC'[counts.index(min(counts))]
        return Result('hint ' + best, r',\quad '.join(f'N_{label}={count}' for label, count in zip('ABC', counts))), ratio(1, len(all_hints))
    if number == 26:
        reward = lambda x: abs(x[0] - x[1]) <= 1
        before = chance(tuple(product(range(1, 7), repeat=2)), reward)
        after = chance(tuple(product((1, 2, 4, 5, 6), repeat=2)), reward)
        return before, decision(after.value > before.value, after.working + '<' + tex(before.value))
    if number == 27:
        return Result(len(tuple(product(COIN, DIE))), r'2\times6=12')
    if number == 28:
        return Result(len(tuple(combinations(DIE, 2))), r'\binom{6}{2}=\frac{6\times5}{2}=15')
    if number == 29:
        return chance(tuple(product(COIN, repeat=3)), lambda x: 'H' in x)
    if number == 30:
        faces = tuple(product('HD', 'JQK'))
        return chance(tuple(combinations(faces, 2)), lambda x: x[0][0] == x[1][0])
    if number == 31:
        return chance(tuple(permutations('GRRRR', 2)), lambda x: x[0] != x[1])
    if number == 32:
        return chance(DICE, lambda x: sum(x) >= 6)
    raise ValueError(f'No multiple-draw model for {number}')


def expectation(number):
    if number == 1:
        return repeat(400, ratio(1, 2))
    if number == 2:
        return repeat(72, chance(DIE, lambda x: x == 3))
    if number == 3:
        return repeat(90, chance((1, 1, 2, 3, 4, 4), lambda x: x == 1))
    if number == 4:
        return repeat(80, ratio(4 - 1, 4))
    if number == 5:
        return average((80, 90), (7, 3))
    if number == 6:
        return average((1, 2, 5), (4, 6, 10))
    if number == 7:
        return average((5, 0), (20, 80)), repeat(8, average((5, 0), (20, 80)))
    if number == 8:
        return average((-1, 2, -3, 4, -5, 6))
    if number == 9:
        return average((10, 50, 500), (20, 4, 1))
    if number == 10:
        return average(tuple(Fraction(p, 100) for p in (50, 20, 10)), (1, 19, 30))
    if number == 11:
        return average(range(4), (27, 36, 22, 15))
    if number == 12:
        return average((6, 8, 10, 15), FIGURE_ANGLES)
    if number == 13:
        return repeat(300, chance(DICE, lambda x: all(n % 2 for n in x)))
    if number == 14:
        wins = sum(sum(pair) == 9 for pair in DICE)
        return average((45, -9), (wins, len(DICE) - wins))
    if number == 15:
        counts = [sum(pair.count(6) == n for pair in DICE) for n in (2, 1, 0)]
        return average((9000, 180, 0), counts)
    if number == 16:
        tf, mc = average((5, -2), (1, 1)), average((5, -2), (1, 3))
        return Result(2 * tf.value + 4 * mc.value, rf'2\cdot\left({tex(tf.value)}\right)+4\cdot\left({tex(mc.value)}\right)=2')
    if number == 17:
        return average((-100, -50, 60, 90), tuple(comb(3, n) for n in range(4)))
    if number in {18, 19, 20}:
        prizes, counts, fee = {
            18: ((5, 10, 20, 30), (3, 1, 1, 1), 15),
            19: ((20, 50, 100, 500), (60, 25, 10, 5), 50),
            20: ((10, 50, 200, 1000, 5000, 50000), (920, 50, 20, 6, 3, 1), 90),
        }[number]
        mean = average(prizes, counts)
        fair = mean.value == fee if number == 18 else mean.value > fee
        relation = '=' if mean.value == fee else '>' if mean.value > fee else '<'
        return decision(fair, mean.working + relation + str(fee), ('yes', 'no'))
    if number == 21:
        return average((40, 30, 50), (12, 20, 8))
    if number == 22:
        total_prizes = 10 * 100 + 2 * 1000
        return Result(total_prizes // 50 - (10 + 2), rf'\frac{{{total_prizes}}}{{x+12}}=50\quad\Rightarrow\quad x=48')
    if number == 23:
        denominations = (1,) * 5 + (2,) * 3 + (5,) * 2
        outcomes = (tuple(combinations(denominations, 2)), tuple(product(denominations, repeat=2)))
        means = [ratio(sum(map(sum, pairs)), len(pairs)) for pairs in outcomes]
        return tuple(means)
    if number == 24:
        tf, mc = average((10, -5), (1, 1)), average((10, -5), (1, 3))
        guessed = 4 * tf.value + 6 * mc.value
        skipped = 4 * tf.value + 6 * -1
        first = Result(guessed, rf'4\cdot {tex(tf.value)}+6\cdot\left({tex(mc.value)}\right)={tex(guessed)}')
        return first, decision(skipped > guessed, rf'4\cdot {tex(tf.value)}-6={tex(skipped)}>{tex(guessed)}', ('yes', 'no'))
    if number == 25:
        fee, refund_faces = 36, 2
        refund = average((10, fee, 90), (3, refund_faces, 1))
        eligible_prizes = 3 * 10 + 90
        fair_fee = Fraction(eligible_prizes, 6 - refund_faces)
        return decision(refund.value > fee, refund.working + '<36', ('yes', 'no')), Result(fair_fee, r'\frac{30+2x+90}{6}=x\quad\Rightarrow\quad x=30')
    if number == 26:
        prizes = (10, 20, 30, 40)
        models = (tuple(product(prizes, repeat=2)), tuple(permutations(prizes, 2)))
        return tuple(ratio(sum(sum(pair) for pair in pairs if pair[0] != pair[1]), len(pairs)) for pairs in models)
    if number == 27:
        die_mean = average(DIE)
        negative_mean = average((-2, -1))
        return Result((False, die_mean.value == 3, negative_mean.value < 0),
                      r'\mathrm{I}:\ P(0\ \text{heads})=2^{-50}>0;\quad \mathrm{II}:\ '
                      + die_mean.working + r';\quad\mathrm{III}:\ ' + negative_mean.working + '<0')
    if number == 28:
        return repeat(10000, ratio(1, 1000))
    if number == 29:
        return repeat(600, chance(DIE, prime))
    if number == 30:
        return average(range(20, 25), (3, 6, 8, 2, 1))
    if number == 31:
        draws = tuple(combinations((1, 1, 1, 3, 5), 2))
        return ratio(sum(map(sum, draws)), len(draws))
    if number == 32:
        mean = average((60, 30, 12), (1, 2, 3))
        return Result(tuple(fee > mean.value for fee in (23, 26, 29)), mean.working + '<29')
    raise ValueError(f'No expected-value model for {number}')


NUMBER = re.compile(r'(?P<frac>\\frac\{(\d+)\}\{(\d+)\})|(?P<num>[+−–-]?\d+(?: \d{3})*(?:\.\d+)?)(?P<pct>\\?%)?')


def answer_values(text):
    values = []
    text = re.sub(r'\((?:i|ii)\)', '', text, flags=re.I)
    for match in NUMBER.finditer(text):
        if match['frac']:
            values.append(Fraction(int(match[2]), int(match[3])))
        else:
            value = Fraction(match['num'].replace(' ', '').replace('−', '-').replace('–', '-'))
            values.append(value / 100 if match['pct'] else value)
    return tuple(values)


def matches(value, text):
    if isinstance(value, str):
        return re.sub(r'\s+', '', text.lower()) in {value.replace(' ', '').lower(), DECISIONS[value].lower()}
    values = answer_values(text)
    if re.match(r'^(?:lose|損失)', text):
        values = tuple(-x for x in values)
    return values == (value if isinstance(value, tuple) else (value,))


CLAIMS = {(1, 37), (3, 27), (3, 32)}


def probability_review(key, reference, options, language):
    section, number = key
    if key == (1, 35):
        results = [letter for letter, value in options.items() if not 0 <= answer_values(value)[0] <= 1]
        return ('unit interval for probabilities', ', '.join(results), results == [reference]), [r'\(\frac{17}{16}>1\)']
    raw_result = (single_draw, multiple_draw, expectation)[section - 1](number)
    results = (raw_result,) if isinstance(raw_result, Result) else raw_result
    if options:
        if key in CLAIMS:
            true_claims = {label for label, truth in zip(('I', 'II', 'III'), results[0].value) if truth}
            correct = [letter for letter, value in options.items() if set(re.findall(r'III|II|I', value)) == true_claims]
        else:
            correct = [letter for letter, value in options.items() if matches(results[0].value, value)]
        consistent = correct == [reference]
        parts = ['']
    else:
        parts = ['b'] if key == (2, 21) else list('abcd'[:len(results)]) if len(results) > 1 else ['']
        stated = subparts(reference)
        consistent = set(parts) == set(stated) and all(matches(result.value, stated[part]) for part, result in zip(parts, results))
    evidence = [f'{f"({part}) " if part else ""}\\({result.working}\\)' for part, result in zip(parts, results) if result.working]
    if key == (1, 30):
        note = (r'當 \(1\le x\le89\) 時，\(\tan x^\circ\) 隨 \(x\) 增大，而 \(\tan45^\circ=1\)。' if language == 'zh-HK'
                else r'The value of \(\tan x^\circ\) increases as \(x\) increases from 1 to 89, and \(\tan45^\circ=1\).')
        evidence.insert(0, note)
    if key == (2, 21):
        evidence.insert(0, '(a)\n' + dinner_combinations(language))
    return ('probability by outcome enumeration and exact expectation', ', '.join(str(r.value) for r in results), consistent), evidence


def dinner_combinations(language):
    header = '主菜／甜品' if language == 'zh-HK' else 'Main / Dessert'
    return tabular(((header, '1', '2', '3'), *(tuple([main, *(main + d for d in '123')]) for main in 'ABCD')))


def tabular(rows):
    return r'\begin{tabular}{' + 'c' * len(rows[0]) + '}\n' + ' \\\\\n'.join(' & '.join(row) for row in rows) + '\n' + r'\end{tabular}'


def probability_source(key, question, options, language, item):
    zh = language == 'zh-HK'
    original = question
    if key[0] == 1 and key[1] in STEMS:
        number = key[1]
        lines = [line.strip() for line in question.splitlines()]
        start = next(i for i, line in enumerate(lines) if line.startswith(('Stem', '幹')))
        end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith(('A student', 'A visitor', '從')))
        units = {13: ('10 cm', '1 cm'), 14: ('10歲', '1歲') if zh else ('10', '1'),
                 28: ('10分', '1分') if zh else ('10 marks', '1 mark')}[number]
        heading = tuple(f'{label} ({unit})' for label, unit in zip(('幹', '葉') if zh else ('Stem', 'Leaf'), units))
        table = tabular((heading, *((str(stem), r'\(' + r'\quad '.join(leaves) + r'\)') for stem, leaves in STEMS[number])))
        question = '\n'.join([*lines[:start], table, *lines[end:]]).replace('年鹷', '年齡')
        if zh and number == 28:
            question = question.replace('在中位數以上', '高於中位數')
    elif key == (1, 30):
        question = question.replace('tan x° = n', r'\(\tan x^\circ=n\)').replace('n的最大值是1', 'n 不大於 1').replace('n的最小值是1', 'n 不小於 1')
    elif key == (1, 36):
        question = ('把「TOMATO」的六個字母位置各寫在一張卡上。隨機抽出一張卡，以抽中的卡為結果。可能結果的總數是多少？' if zh
                    else 'Write each of the six letter positions in TOMATO on a separate card. Select one card at random and record which card was drawn. How many outcomes are possible?')
    elif key in {(2, 16), (2, 17)}:
        cards = '2, 3, 5, 8' if key[1] == 16 else '3, 4, 7, 8, 9'
        lines = question.splitlines()
        question = '\n'.join([lines[0], r'\(' + r'\quad '.join(r'\boxed{' + n + '}' for n in cards.split(', ')) + r'\)', lines[-1]])
    elif key == (2, 21):
        lines = question.splitlines()
        split = next(i for i, line in enumerate(lines) if line.startswith('(a)'))
        mains = ('烤牛排', '燒三文魚', '傳統墨西哥夾餅', '夏威夷薄餅') if zh else ('Grilled steak', 'Roasted salmon', 'Traditional taco', 'Hawaiian pizza')
        desserts = ('雲呢拿雪糕', '朱古力蛋糕', '芒果布丁', '') if zh else ('Vanilla ice cream', 'Chocolate cake', 'Mango pudding', '')
        rows = [(f'{label}. {name}', rf'\${price}', f'{i}. {dessert}' if dessert else '', rf'\${DESSERT_PRICES[i-1]}' if dessert else '')
                for i, (label, name, price, dessert) in enumerate(zip('ABCD', mains, MAIN_PRICES, desserts), 1)]
        menu_start = next(i for i, line in enumerate(lines) if line.startswith(('Main courses', '主菜')))
        question = '\n'.join([*lines[:menu_start], tabular((('主菜', '價格', '甜品', '價格') if zh else ('Main course', 'Price', 'Dessert', 'Price'), *rows)), *lines[split:]])
    elif key == (2, 22):
        question = re.sub(r'^\s*(?:箱A\s+箱B|Box A\s+Box B)\s*$', '', question, flags=re.M)
        replacement = ('(a) 若以抽中的兩個實體球來區分結果，求可能結果的總數。' if zh
                       else '(a) Find the total number of outcomes, distinguishing the individual balls drawn.')
        question = re.sub(r'^\s*\(a\)[^\n]+', replacement, question, flags=re.M)
    elif key == (2, 25):
        condition = ('假設各數字獨立且等概率地選出，所揭示的提示均為真。' if zh
                     else 'Assume the digits are independent and equally likely, and each revealed hint is true.')
        question = condition + '\n' + question
    elif key == (2, 26):
        question = re.sub(r'^\s*(?:槽|Column)[\s\d]+$', '', question, flags=re.M)
        condition = ('每次投球相互獨立，每個開放的槽等概率，並以原來的位置判斷相鄰。' if zh
                     else 'The balls land independently and every open column is equally likely. Adjacency is determined by the original positions.')
        question = condition + '\n' + question
    elif key == (2, 28):
        original_options = dict(options)
        options['A'] = options['A'].replace('30', '15')
        item.update(original_options=original_options, corrected_source_options=True)
    elif key == (3, 15):
        question = question.replace('If one of the dice', 'If exactly one of the dice').replace('若其中一枚骰子的點數是', '若恰好一枚骰子的點數是')
    if question != original:
        item.update(original_question=original, corrected_source_question=True)
    return question


def insert_probability_figure(key, question, figure):
    lines = question.splitlines()
    if key in {(1, 15), (3, 12)}:
        return '\n\n'.join((lines[0], figure, '\n'.join(lines[2:])))
    split = next(i for i, line in enumerate(lines) if line.startswith('(a)'))
    return '\n\n'.join(('\n'.join(lines[:split]), figure, '\n'.join(lines[split:])))


def probability_figure(key, language):
    zh = language == 'zh-HK'
    if key == (1, 15):
        labels = ('民主黨', '共和黨', '不投票') if zh else ('Democrats', 'Republicans', 'Abstain')
        title = '選民的投票取向' if zh else 'Voting preferences in a presidential election'
        return draw_pie_chart(title, labels, VOTING_ANGLES, {0, 2})
    if key == (3, 12):
        labels = ('獅子', '大象', '老虎', '鯨魚') if zh else ('Lion', 'Elephant', 'Tiger', 'Whale')
        title = '扭蛋機中的動物模型' if zh else 'Animal figures in a gashapon machine'
        return draw_pie_chart(title, labels, FIGURE_ANGLES, {0, 1, 2})
    if key not in {(2, 22), (2, 26)}:
        return None
    width, height = 300, 133
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img', 'font-family': 'sans-serif'})
    if key == (2, 22):
        ET.SubElement(root, 'title').text = '箱 A 和箱 B 各有三個球' if zh else 'Boxes A and B with three balls each'
        for x, label in [(26, 'A'), (169, 'B')]:
            group = ET.SubElement(root, 'g', {'transform': f'translate({x} 11)'})
            ET.SubElement(group, 'path', {'d': 'M0 16L16 0H102V66L86 82H0ZM0 16H86L102 0M86 16V82', 'stroke': '#222', 'fill': 'none'})
            ET.SubElement(group, 'ellipse', {'cx': '51', 'cy': '8', 'rx': '12', 'ry': '3', 'stroke': '#222', 'fill': 'none'})
            for ball, (cx, cy) in enumerate(((20, 63), (43, 40), (66, 63)), 1):
                ET.SubElement(group, 'circle', {'cx': str(cx), 'cy': str(cy), 'r': '12', 'stroke': '#333', 'fill': 'none'})
                chart_text(group, cx, cy + 5, ball)
            chart_text(group, 43, 106, ('箱 ' if zh else 'Box ') + label)
    else:
        ET.SubElement(root, 'title').text = '六個相鄰槽' if zh else 'Six adjacent columns'
        verticals = ' '.join(f'M{30 + 40*i} 14V97' for i in range(7))
        ET.SubElement(root, 'path', {'d': verticals + ' M30 97H270', 'stroke': '#222', 'fill': 'none'})
        for i in range(6):
            chart_text(root, 50 + 40*i, 119, i + 1)
    return ET.tostring(root, encoding='utf-8'), width, []
