"""Redraw the checked charts in the measures of central tendency exercises."""

from fractions import Fraction
from xml.etree import ElementTree as ET

from .consolidation_figures import chart_root, chart_text

# Positions and heights checked against both printed editions.
HEIGHTS = ((140.5, 150.5, 160.5, 170.5, 180.5), (0, 15, 33, 39, 44))
MARKS = ((45.5, 55.5, 65.5, 75.5, 85.5, 95.5), (80, 130, 280, 200, 80, 30))
WAGES = ((40.5, 45.5, 50.5, 55.5, 60.5), (0, 9, 29, 40, 42))
SCREWS = ((30, 35, 40, 45), (6, 11, 4, 4))
WEIGHTS = ((35.5, 40.5, 45.5, 50.5), (10, 20, 20))
RAIN = ((85.5, 105.5, 125.5, 145.5), (0, 8, 19, 28))
ABSENCES = ((.5, 3.5, 6.5, 9.5, 12.5, 15.5), (0, 19, 64, 92, 97, 100))
QUIZ_LABELS = (20.5, 25.5, 30.5, 35.5, 40.5)
# Cubic paths in the English original. The Chinese original differs by a page translation.
QUIZ_BEZIERS = (
    ((518.30, 603.05), (518.30, 603.05), (499.35, 615.85), (489.90, 625.80)),
    ((489.90, 625.80), (483.55, 636.75), (478.55, 656.35), (461.60, 662.65)),
    ((461.60, 662.65), (444.65, 668.95), (442.00, 669.00), (433.20, 679.70)),
    ((433.20, 679.70), (424.40, 690.40), (410.70, 731.30), (404.80, 744.95)),
)


def quiz_coordinates(point):
    x, y = point
    return 20.5 + (x - 404.80) * 20 / 113.50, (744.95 - y) * 50 / 141.90


def cubic_point(t, controls):
    coefficients = ((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3)
    return tuple(sum(c * component for c, component in zip(coefficients, axis)) for axis in zip(*controls))


def quiz_median():
    half = 25
    curve = next(path for path in QUIZ_BEZIERS if quiz_coordinates(path[0])[1] >= half >= quiz_coordinates(path[-1])[1])
    left, right = 0, 1
    for _ in range(40):
        middle = (left + right) / 2
        if quiz_coordinates(cubic_point(middle, curve))[1] > half:
            left = middle
        else:
            right = middle
    return quiz_coordinates(cubic_point((left + right) / 2, curve))[0]


def grouped_median(data):
    classes, counts = data
    target = Fraction(counts[-1], 2)
    for low, high, before, through in zip(classes, classes[1:], counts, counts[1:]):
        if before <= target <= through:
            return Fraction(low) + (Fraction(high) - Fraction(low)) * (target - before) / (through - before)
    raise ValueError('Median outside the cumulative frequencies')


# title, horizontal axis, vertical maximum and tick step, English and Chinese.
CHARTS = {
    7: ('line', HEIGHTS, 50, 10, ('Heights of male members in a fitness centre', 'Height (cm)'), ('某健身中心男會員的身高', '身高（cm）')),
    11: ('midpoint', MARKS, 400, 100, ('Marks of candidates', 'Marks'), ('考生的分數', '分數')),
    13: ('line', ABSENCES, 100, 10, ('Cumulative frequency of sick leave', 'Days of sick leave'), ('病假日數的累積頻數', '病假日數')),
    15: ('line', WAGES, 50, 10, ('Hourly wages of a group of interviewees', 'Hourly wage ($)'), ('一組受訪者的時薪', '時薪（元）')),
    17: ('bar', SCREWS, 12, 2, ('Lengths of a box of screws', 'Length (mm)'), ('某盒螺絲的長度', '長度（mm）')),
    18: ('histogram', WEIGHTS, 20, 5, ('Weights of a group of S3 students', 'Weight (kg)'), ('一組中三學生的體重', '體重（kg）')),
    19: ('line', RAIN, 30, 10, ('Daily rainfall of a city last month', 'Rainfall (mm)'), ('某城市上月每日降雨量', '降雨量（mm）')),
    20: ('curve', (QUIZ_LABELS, ()), 60, 10, ('Scores in a Mathematics quiz', 'Score (marks)'), ('某數學測驗中學生的得分', '得分（分）')),
}


def central_chart(number, language):
    kind, (labels, frequency), maximum, tick, english, chinese = CHARTS[number]
    is_chinese = language == 'zh-HK'
    cumulative = kind in {'line', 'curve'}
    title, axis = chinese if is_chinese else english
    y_axis = ('累積頻數' if cumulative else '頻數') if is_chinese else ('Cumulative frequency' if cumulative else 'Frequency')
    root = chart_root(title, 420, 296)
    left, right, top, bottom = 66, 400, 43, 240
    step = labels[1] - labels[0]
    low, high = (labels[0] - step / 2, labels[-1] + step / 2) if kind in {'midpoint', 'bar'} else (labels[0], labels[-1])

    def x(value):
        return left + (value - low) * (right - left) / (high - low)

    def y(value):
        return bottom - value / maximum * (bottom - top)

    def path(d, stroke, **attributes):
        ET.SubElement(root, 'path', {'d': d, 'stroke': stroke, 'fill': 'none', **attributes})

    for n in range(0, maximum + 1, tick):
        path(f'M{left},{y(n):g}H{right}', '#b0b0b0')
        chart_text(root, left - 7, y(n) + 4, n, **{'text-anchor': 'end'})
    if cumulative:
        minor_x = step / (20 if number == 19 else 10)
        for i in range(round((high - low) / minor_x) + 1):
            xx = x(low + i * minor_x)
            path(f'M{xx:g},{top}V{bottom}', '#dedede')
    minor_y = 10 if number == 11 else 1
    for n in range(0, maximum + 1, minor_y):
        if n % tick:
            path(f'M{left},{y(n):g}H{right}', '#d5d5d5', **{'stroke-width': '.65'})
    for label in labels:
        xx = x(label)
        chart_text(root, xx, bottom + 18, f'{label:g}')
        path(f'M{xx:g},{top}V{bottom}', '#bbb')
    path(f'M{left},{top}V{bottom}H{right}', '#222')
    chart_text(root, (left + right) / 2, 280, axis)
    chart_text(root, 17, (top + bottom) / 2, y_axis, transform=f'rotate(-90 17 {(top + bottom) / 2})')
    if kind in {'histogram', 'midpoint', 'bar'}:
        starts = labels[:-1] if kind == 'histogram' else [v - step * (.22 if kind == 'bar' else .5) for v in labels]
        bar_size = x(low + step * (.44 if kind == 'bar' else 1)) - left
        for start, freq in zip(starts, frequency):
            ET.SubElement(root, 'rect', {'x': f'{x(start):g}', 'y': f'{y(freq):g}', 'width': f'{bar_size:g}',
                                         'height': f'{bottom - y(freq):g}', 'fill': '#d9d9d9', 'stroke': '#222'})
    elif kind == 'line':
        points = [(x(n), y(f)) for n, f in zip(labels, frequency)]
        path('M' + 'L'.join(f'{xx:g},{yy:g}' for xx, yy in points), '#222', **{'stroke-width': '1.5'})
        for xx, yy in points:
            ET.SubElement(root, 'circle', {'cx': f'{xx:g}', 'cy': f'{yy:g}', 'r': '2.6', 'fill': '#222'})
    else:
        def transformed(point):
            score, cumulative_frequency = quiz_coordinates(point)
            return f'{x(score):g},{y(cumulative_frequency):g}'
        d = 'M' + transformed(QUIZ_BEZIERS[0][0]) + ''.join('C' + ' '.join(map(transformed, path[1:])) for path in QUIZ_BEZIERS)
        path(d, '#222', **{'stroke-width': '1.5'})
    return ET.tostring(root, encoding='utf-8'), 420, []
