"""Reconstruct small source diagrams as SVG paths with editable text labels."""

from math import atan2, ceil, cos, degrees, floor, pi, radians, sin
import re
from xml.etree import ElementTree as ET

import pymupdf

from .consolidation_latex import FORMULA_ERROR, symbol_text


def coordinates(point):
    return f'{point.x:.3f},{point.y:.3f}'


def path_commands(drawing, *, close_subpaths=False):
    commands, last = [], None
    for item in drawing['items']:
        if item[0] == 're':
            r = item[1]
            commands.append(f'M{r.x0:.3f},{r.y0:.3f}H{r.x1:.3f}V{r.y1:.3f}H{r.x0:.3f}Z')
            last = None
        elif item[0] == 'qu':
            quad = item[1]
            commands.append('M' + coordinates(quad.ul) + 'L' + ' '.join(
                coordinates(point) for point in (quad.ur, quad.lr, quad.ll)) + 'Z')
            last = None
        elif item[0] in {'l', 'c'}:
            start, *points = item[1:]
            if start != last:
                if close_subpaths and last is not None:
                    commands.append('Z')
                commands.append('M' + coordinates(start))
            commands.append(('L' if item[0] == 'l' else 'C') + ' '.join(map(coordinates, points)))
            last = points[-1]
        else:
            raise ValueError(f'unsupported path operator {item[0]}')
    if drawing['closePath'] or close_subpaths and last is not None:
        commands.append('Z')
    return ''.join(commands)


def rgb(color):
    return 'none' if color is None else '#' + ''.join(f'{round(v * 255):02x}' for v in color)


def redraw_workbook_diagram(page, clip, *, max_paths=120):
    """Retain native strokes and re-typeset labels in a reviewed diagram rectangle."""
    if any((pymupdf.Rect(item['bbox']) & clip).get_area() > 9 for item in page.get_image_info()):
        return None
    paths = [drawing for drawing in page.get_drawings() if clip.contains(drawing['rect'])
             and (drawing['rect'].width > .1 or drawing['rect'].height > .1)]
    if not paths or len(paths) > max_paths:
        return None
    bounds = pymupdf.Rect(paths[0]['rect'])
    for drawing in paths[1:]:
        bounds |= drawing['rect']
    spans = []
    for block in page.get_text('dict', clip=clip, flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                label = symbol_text(span['text']).strip()
                if not label or re.fullmatch(r'(?:\d+[.．]|[.．])', label):
                    continue
                if not re.fullmatch(r'[a-z0-9().²³+\-–−= ]{1,22}', label, re.I):
                    return None
                spans.append((label, span, line['dir']))
                bounds |= pymupdf.Rect(span['bbox'])
    bounds += (-4, -4, 4, 4)
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg',
                             'viewBox': f'{bounds.x0:.3f} {bounds.y0:.3f} {bounds.width:.3f} {bounds.height:.3f}',
                             'width': f'{bounds.width:.3f}', 'height': f'{bounds.height:.3f}',
                             'font-family': 'serif', 'role': 'img'})
    for drawing in paths:
        attributes = {'d': path_commands(drawing, close_subpaths=drawing['fill'] is not None),
                      'fill': rgb(drawing['fill']), 'stroke': rgb(drawing['color']),
                      'stroke-width': str(drawing['width'] or 0), 'stroke-linejoin': 'round',
                      'fill-rule': 'evenodd' if drawing['even_odd'] else 'nonzero',
                      'fill-opacity': str(drawing['fill_opacity'] if drawing['fill_opacity'] is not None else 1),
                      'stroke-opacity': str(drawing['stroke_opacity'] if drawing['stroke_opacity'] is not None else 1)}
        dashes = drawing.get('dashes') or '[] 0'
        if dashes != '[] 0':
            match = re.fullmatch(r'\[([0-9. ]+)\]\s+([-0-9.]+)', dashes)
            if match is None:
                return None
            attributes.update({'stroke-dasharray': ','.join(match[1].split()), 'stroke-dashoffset': match[2]})
        ET.SubElement(root, 'path', attributes)
    for label, span, direction in spans:
        x, y = span['origin']
        attributes = {'x': f'{x:.3f}', 'y': f'{y:.3f}', 'font-size': f"{span['size']:.3f}"}
        if direction != (1., 0.):
            attributes['transform'] = f'rotate({degrees(atan2(direction[1], direction[0])):.3f} {x:.3f} {y:.3f})'
        if 'Italic' in span['font']:
            attributes['font-style'] = 'italic'
        ET.SubElement(root, 'text', attributes).text = label
    return ET.tostring(root, encoding='utf-8'), max(175, min(510, round(bounds.width * 1.85))), [label for label, _, _ in spans]


def redraw_simple_figure(page, clip, number):
    """Use only self-contained paths. Refuse bitmap, cut-off, or labelled prose regions."""
    if any((pymupdf.Rect(item['bbox']) & clip).get_area() > 9 for item in page.get_image_info()):
        return None
    paths = []
    for drawing in page.get_drawings():
        bounds = drawing['rect']
        padded = pymupdf.Rect(bounds.x0 - .15, bounds.y0 - .15, bounds.x1 + .15, bounds.y1 + .15)
        if not clip.intersects(padded):
            continue
        if not clip.contains(bounds) or drawing['dashes'] not in (None, '[] 0'):
            return None
        paths.append(drawing)
    if not paths or len(paths) > 18 or sum(len(d['items']) for d in paths) > 260:
        return None

    labels, seen_number = [], False
    for block in page.get_text('dict', clip=clip, flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']:
        for line in block.get('lines', []):
            text = symbol_text(''.join(s['text'] for s in line['spans']).strip())
            if text in {f'{number}.', f'{number}．'}:
                seen_number = True
                continue
            if (not text or FORMULA_ERROR in text or not re.fullmatch(r'[A-Za-z0-9°′″θφπαβ. +−–=(),]+', text)
                    or len(text) > 18 or line['dir'] != (1.0, 0.0)):
                return None
            labels.append((text, line['spans']))
    if not seen_number or not labels:
        return None
    bounds = pymupdf.Rect(paths[0]['rect'])
    for drawing in paths[1:]:
        bounds |= drawing['rect']
    for _, spans in labels:
        for span in spans:
            bounds |= pymupdf.Rect(span['bbox'])
    bounds = pymupdf.Rect(bounds.x0 - 4, bounds.y0 - 4, bounds.x1 + 4, bounds.y1 + 4)
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg',
                             'viewBox': f'{bounds.x0:.3f} {bounds.y0:.3f} {bounds.width:.3f} {bounds.height:.3f}',
                             'width': f'{bounds.width:.3f}', 'height': f'{bounds.height:.3f}',
                             'font-family': 'serif', 'role': 'img'})
    ET.SubElement(root, 'title').text = ', '.join(text for text, _ in labels)
    for drawing in paths:
        try:
            commands = path_commands(drawing)
        except ValueError:
            return None
        ET.SubElement(root, 'path', {'d': commands, 'fill': rgb(drawing['fill']), 'stroke': rgb(drawing['color']),
                                    'stroke-width': str(drawing['width'] or 0),
                                    'stroke-linejoin': 'round' if drawing['lineJoin'] == 1 else 'miter',
                                    'fill-rule': 'evenodd' if drawing['even_odd'] else 'nonzero',
                                    'stroke-opacity': str(drawing['stroke_opacity'] if drawing['stroke_opacity'] is not None else 1),
                                    'fill-opacity': str(drawing['fill_opacity'] if drawing['fill_opacity'] is not None else 1)})
    for _, spans in labels:
        for span in spans:
            x, y = span['origin']
            node = ET.SubElement(root, 'text', {'x': f'{x:.3f}', 'y': f'{y:.3f}', 'font-size': f"{span['size']:.3f}"})
            if 'Italic' in span['font']:
                node.set('font-style', 'italic')
            node.text = symbol_text(span['text'])
    return ET.tostring(root, encoding='utf-8'), min(550, max(160, round(bounds.width * 1.7))), [text for text, _ in labels]


def draw_inequality(variable, relation, endpoint, title):
    """Draw a one-variable half-line with the verified boundary and endpoint type."""
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': '0 0 300 58',
                           'width': '300', 'height': '58', 'role': 'img'})
    ET.SubElement(root, 'title').text = title
    ET.SubElement(root, 'path', {'d': 'M13,24H287 M20,20L13,24L20,28 M280,20L287,24L280,28',
                                  'stroke': '#555', 'stroke-width': '1.2', 'fill': 'none'})
    left = relation in {'<', '≤'}
    arrow = 'M150,24H16 M25,18L16,24L25,30' if left else 'M150,24H284 M275,18L284,24L275,30'
    ET.SubElement(root, 'path', {'d': arrow, 'fill': 'none', 'stroke': '#111', 'stroke-width': '2.1'})
    ET.SubElement(root, 'circle', {'cx': '150', 'cy': '24', 'r': '4.3', 'stroke': '#111',
                                    'stroke-width': '1.6', 'fill': '#111' if relation in {'≤', '≥'} else 'white'})
    ET.SubElement(root, 'text', {'x': '150', 'y': '46', 'text-anchor': 'middle', 'font-size': '13'}).text = str(endpoint)
    ET.SubElement(root, 'text', {'x': '288', 'y': '43', 'text-anchor': 'middle', 'font-size': '13',
                                  'font-style': 'italic'}).text = variable
    return ET.tostring(root, encoding='utf-8'), 300, []


def chart_text(root, x, y, text, **attributes):
    ET.SubElement(root, 'text', {'x': str(x), 'y': str(y), 'text-anchor': 'middle', **attributes}).text = str(text)


def chart_root(title, width, height):
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img',
                             'font-family': 'sans-serif', 'font-size': '13'})
    ET.SubElement(root, 'title').text = title
    chart_text(root, width / 2, 23, title, **{'font-weight': 'bold'})
    return root


def draw_cartesian_chart(kind, labels, values, title, axes, grid, tick):
    """Redraw a labelled statistical chart from values checked against both axes."""
    width, height = 500, 302
    left, top, right, bottom = 66, 42, 483, 247
    root = chart_root(title, width, height)
    x_axis, y_axis = axes
    chart_text(root, (left + right) / 2, 287, x_axis)
    chart_text(root, 20, (top + bottom) / 2, y_axis, transform=f'rotate(-90 20 {(top + bottom) / 2})')
    maximum = grid * tick
    step = (right - left) / (len(labels) - 1 if kind == 'histogram' else len(labels))
    # Histograms use class boundaries. Bars and line graphs use class centres.
    x = [left + (index + (.0 if kind == 'histogram' else .5)) * step for index in range(len(labels))]
    for index in range(grid + 1):
        yy = bottom - (bottom - top) * index / grid
        ET.SubElement(root, 'line', {'x1': str(left), 'x2': str(right), 'y1': str(yy), 'y2': str(yy), 'stroke': '#c6c6c6'})
        chart_text(root, left - 9, yy + 4, f'{index * tick:g}', **{'text-anchor': 'end'})
    for xx, label in zip(x, labels):
        ET.SubElement(root, 'line', {'x1': str(xx), 'x2': str(xx), 'y1': str(top), 'y2': str(bottom), 'stroke': '#e3e3e3'})
        chart_text(root, xx, bottom + 17, label)
    ET.SubElement(root, 'path', {'d': f'M{left},{top}V{bottom}H{right}', 'stroke': '#111', 'fill': 'none'})
    positions = [bottom - (bottom - top) * value / maximum for value in values]
    if kind in {'histogram', 'bar'}:
        bar_width = step if kind == 'histogram' else step * .55
        for xx, yy in zip(x, positions):
            xx = xx if kind == 'histogram' else xx - bar_width / 2
            ET.SubElement(root, 'rect', {'x': str(xx), 'y': str(yy), 'width': str(bar_width),
                                         'height': str(bottom - yy), 'fill': '#d0d0d0', 'stroke': '#111'})
    else:
        points = list(zip(x, positions))
        ET.SubElement(root, 'polyline', {'points': ' '.join(f'{xx},{yy}' for xx, yy in points),
                                         'fill': 'none', 'stroke': '#111', 'stroke-width': '1.5'})
        for xx, yy in points:
            ET.SubElement(root, 'circle', {'cx': str(xx), 'cy': str(yy), 'r': '3', 'fill': '#111'})
    return ET.tostring(root, encoding='utf-8'), width, []


def draw_pie_chart(title, labels, angles, labelled_slices):
    root = chart_root(title, 330, 290)
    cx, cy, radius = 165, 155, 112
    start = -90
    for index, (angle, label, fill) in enumerate(zip(angles, labels, ('#ededed', '#a6a6a6', '#c1c1c1', '#d7d7d7'))):
        x1, y1 = cx + radius * cos(radians(start)), cy + radius * sin(radians(start))
        start += angle
        x2, y2 = cx + radius * cos(radians(start)), cy + radius * sin(radians(start))
        path = f'M{cx},{cy}L{x1},{y1}A{radius},{radius} 0 {int(angle > 180)},1 {x2},{y2}Z'
        ET.SubElement(root, 'path', {'d': path, 'fill': fill, 'stroke': '#111'})
        ux, uy = cos(radians(start - angle / 2)), sin(radians(start - angle / 2))
        chart_text(root, cx + 74 * ux, cy + 74 * uy + 4, label)
        if index in labelled_slices:
            chart_text(root, cx + 36 * ux, cy + 36 * uy + 4, f'{angle}°')
    return ET.tostring(root, encoding='utf-8'), 330, []


def draw_measurement_figure(number):
    trapezoid = number == 32
    width, height = (280, 170) if trapezoid else (360, 139)
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img',
                             'font-family': 'serif', 'font-size': '15'})
    if trapezoid:
        ET.SubElement(root, 'path', {'d': 'M35,47H245L202,132H80Z', 'fill': 'none', 'stroke': '#111'})
        ET.SubElement(root, 'path', {'d': 'M35,22V42 M245,22V42 M35,31H245',
                                    'fill': 'none', 'stroke': '#555'})
        ET.SubElement(root, 'path', {'d': 'M202,47V132', 'stroke': '#555', 'stroke-dasharray': '4 3'})
        ET.SubElement(root, 'path', {'d': 'M192,47V57H202', 'fill': 'none', 'stroke': '#111'})
        chart_text(root, 140, 20, '38 cm')
        chart_text(root, 140, 154, '22 cm')
        chart_text(root, 164, 92, '24 cm')
    else:
        for shift, labels in ((0, 'ABC'), (180, 'EFG')):
            x0, x1 = 31 + shift, 152 + shift
            ET.SubElement(root, 'path', {'d': f'M{x0},27V108H{x1}Z M{x0},97h11v11',
                                        'fill': 'none', 'stroke': '#111'})
            for x, y, label in ((x0, 19, labels[0]), (x0 - 10, 126, labels[1]), (x1 + 11, 112, labels[2])):
                chart_text(root, x, y, label)
    return ET.tostring(root, encoding='utf-8'), width, []


def foundation_cells(n):
    """A horizontal chain with n additional cells at each end."""
    return ([(x, 0) for x in range(n + 2)]
            + [(0, -y) for y in range(1, n + 1)]
            + [(n + 1, y) for y in range(1, n + 1)])


def foundation_dots(number, n):
    if number == 36:
        sides = n + 2
        start = -pi / 4 if sides == 4 else -pi / 2
        vertices = [(cos(start + i * 2 * pi / sides), sin(start + i * 2 * pi / sides)) for i in range(sides)]
        return vertices + [((x + a) / 2, (y + b) / 2)
                           for (x, y), (a, b) in zip(vertices, vertices[1:] + vertices[:1])]
    if number == 37:
        return [(x, 0) for x in range(-n, n + 1)] + [(0, y) for y in range(1, n + 2)]
    if number in (38, 56):
        last = 2 * n + (2 if number == 56 else 0)
        is_leg = number == 56
        return ([(x, 0) for x in range(last + 1)]
                + [(x, y) for x in range(int(is_leg), last + 1, 2)
                   for y in ((1, 2) if is_leg else (-1, 1))])
    return ([(x, y) for x in range(n + 1) for y in range(n + 1)]
            + [(0, -i) for i in range(1, n + 1)] + [(n + i, 0) for i in range(1, n + 1)]
            + [(-i, n) for i in range(1, n + 1)] + [(n, n + i) for i in range(1, n + 1)])


def draw_foundation_figure(key):
    section, number = key
    if key not in {(1, 29), (1, 52), (3, 36), (3, 37), (3, 38), (3, 47), (3, 48), (3, 56), (3, 57)}:
        return None
    width, height = (235, 128) if key == (1, 29) else (390, 155)
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img',
                             'font-family': 'serif', 'font-size': '15'})

    def path(commands, **attributes):
        ET.SubElement(root, 'path', {'d': commands, 'fill': 'none', 'stroke': '#111', **attributes})

    if key == (1, 29):
        path('M69,31H167L196,103H40Z M69,93h10v10')
        path('M69,31V103', **{'stroke-dasharray': '4 3'})
        for x, y, label in ((116, 21, '2b cm'), (116, 122, '3b cm'), (24, 71, 'a cm'),
                            (210, 71, 'a cm'), (94, 71, 'h cm')):
            chart_text(root, x, y, label)
    elif section == 1:
        path('M54,59H159L128,120H23Z M54,110h10v10 M254,18L273,120H378Z M254,110h10v10')
        path('M54,59V120 M254,18V120H273', **{'stroke-dasharray': '4 3'})
        path('M23,127v11m0,-5h105m0,-6v11 M273,127v11m0,-5h105m0,-6v11')
        path('M23,133l7,-3v6z M128,133l-7,-3v6z M273,133l7,-3v6z M378,133l-7,-3v6z', fill='#111')
        for x, y, label in ((75, 94, 'h cm'), (225, 75, '2h cm'), (76, 151, 'x cm'), (326, 151, 'x cm')):
            chart_text(root, x, y, label)
    else:
        centers = (56, 180, 321)
        for x in (116, 248):
            path(f'M{x-12},75H{x+6}V70L{x+13},78L{x+6},86V81H{x-12}Z', fill='#aaa')
        for n, center in enumerate(centers, 1):
            if number == 47:
                size = 10 * (2 * n + 1)
                path(f'M{center-size/2},{78-size/2}h{size}v{size}h{-size}Z')
                continue
            if number == 48:
                for x, y in foundation_cells(n):
                    path(f'M{center+13*(x-(n+2)/2)},{78+13*(y-.5)}h13v13h-13Z')
                chart_text(root, center, 137, 'F' + '₁₂₃'[n - 1])
                continue
            dots = foundation_dots(number, n)
            left, right = min(x for x, _ in dots), max(x for x, _ in dots)
            top, bottom = min(y for _, y in dots), max(y for _, y in dots)
            step = 25 if number == 36 else 11
            for x, y in dots:
                ET.SubElement(root, 'circle', {'cx': str(center + step * (x - (left + right) / 2)),
                                               'cy': str(78 + step * (y - (top + bottom) / 2)),
                                               'r': '3.3', 'fill': '#111'})
    return ET.tostring(root, encoding='utf-8'), width, []


def draw_ratio_figure(number):
    if number not in (39, 52, 64):
        return None
    width, height = {39: (240, 240), 52: (265, 130), 64: (300, 190)}[number]
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img',
                             'font-family': 'serif', 'font-size': '15'})

    def path(commands, **attributes):
        ET.SubElement(root, 'path', {'d': commands, 'fill': 'none', 'stroke': '#111', **attributes})

    if number == 39:
        path('M57,50H219V230H57Z M57,176H219 M170,176V230')
        path('M57,55h18a18,18 0 0 1 -18,18 M165,176v17a17,17 0 0 1 -17,-17 M175,176v17a17,17 0 0 0 17,-17')
        path('M57,29V45 M219,29V45 M57,37H219 M36,50H52 M36,230H52 M44,50V230')
        path('M57,37l7,-3v6z M219,37l-7,-3v6z M44,50l-3,7h6z M44,230l-3,-7h6z', fill='#111')
        chart_text(root, 138, 25, '3.6 cm')
        chart_text(root, 22, 144, '4 cm')
    elif number == 52:
        path('M25,16V108H241Z M25,98H35V108')
        for x, y, label in ((23, 13, 'A'), (21, 124, 'B'), (250, 113, 'C')):
            chart_text(root, x, y, label)
    else:
        path('M30,47H228V179H30Z M30,155h20a20,20 0 0 1 -20,20')
        path('M30,26V42 M228,26V42 M30,34H228 M234,47H250 M234,179H250 M242,47V179')
        path('M30,34l7,-3v6z M228,34l-7,-3v6z M242,47l-3,7h6z M242,179l-3,-7h6z', fill='#111')
        chart_text(root, 129, 23, '9 cm')
        chart_text(root, 268, 118, '6 cm')
        chart_text(root, 176, 166, '1 : 150')
    return ET.tostring(root, encoding='utf-8'), width, []


def draw_coordinate_polygon(names, vertices, labels, *, grid=False, shaded=True, dashed=(), right_angles=(),
                            connections=None, reference_lines=(), grid_bounds=()):
    """Draw Cartesian axes with a single scale and legible vertex labels."""
    bounds = (*vertices, *grid_bounds, *(point for _, line in reference_lines for point in line))
    xmin = floor(min(0, *(x for x, _ in bounds)))
    xmax = ceil(max(0, *(x for x, _ in bounds)))
    ymin = floor(min(0, *(y for _, y in bounds)))
    ymax = ceil(max(0, *(y for _, y in bounds)))
    scale = min(31, 235 / (xmax - xmin + 2), 215 / (ymax - ymin + 2))
    padding = 82 if labels else 32
    width = round((xmax - xmin + 2) * scale + 2 * padding)
    height = round((ymax - ymin + 2) * scale + 45)
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'viewBox': f'0 0 {width} {height}',
                             'width': str(width), 'height': str(height), 'role': 'img',
                             'font-family': 'serif', 'font-size': '14'})

    def screen(point):
        return padding + (point[0] - xmin + 1) * scale, 22 + (ymax + 1 - point[1]) * scale

    def path(points, **attributes):
        command = 'M' + 'L'.join(f'{x:.2f},{y:.2f}' for x, y in map(screen, points))
        ET.SubElement(root, 'path', {'d': command, 'stroke': '#20242b', 'fill': 'none', **attributes})

    if grid:
        for x in range(xmin - 1, xmax + 2):
            path(((x, ymin - 1), (x, ymax + 1)), stroke='#b8c2ce', **{'stroke-width': '.65'})
        for y in range(ymin - 1, ymax + 2):
            path(((xmin - 1, y), (xmax + 1, y)), stroke='#b8c2ce', **{'stroke-width': '.65'})
    if connections is None:
        path(vertices + vertices[:1], fill='#b9c5d2' if shaded else 'none', **{'fill-opacity': '.5'})
    else:
        for first, second in connections:
            path((vertices[names.index(first)], vertices[names.index(second)]))
        for xx, yy in map(screen, vertices):
            ET.SubElement(root, 'path', {'d': f'M{xx-3:.2f},{yy-3:.2f}l6,6m-6,0l6,-6',
                                        'fill': 'none', 'stroke': '#20242b'})
    if dashed:
        if isinstance(dashed[0][0], tuple):
            for segment in dashed:
                path(segment, **{'stroke-dasharray': '4 3'})
        else:
            path(dashed, **{'stroke-dasharray': '4 3'})
    for label, line in reference_lines:
        path(line)
        xx, yy = screen(line[-1])
        chart_text(root, xx + 7, yy - 4, label, **{'text-anchor': 'start'})
    for name, horizontal, vertical in right_angles:
        x, y = vertices[names.index(name)]
        dx, dy = horizontal * 9 / scale, vertical * 9 / scale
        path(((x + dx, y), (x + dx, y + dy), (x, y + dy)))
    path(((xmin - 1.35, 0), (xmax + 1.35, 0)))
    path(((0, ymin - 1.35), (0, ymax + 1.35)))
    xend, xrow = screen((xmax + 1.35, 0))
    ycol, yend = screen((0, ymax + 1.35))
    ET.SubElement(root, 'path', {'d': f'M{xend:.2f},{xrow:.2f}l-6,-3v6z M{ycol:.2f},{yend:.2f}l-3,6h6z',
                                'fill': '#20242b'})
    chart_text(root, xend + 11, xrow + 5, 'x', **{'font-style': 'italic'})
    chart_text(root, ycol, yend - 5, 'y', **{'font-style': 'italic'})
    chart_text(root, ycol - 7, xrow + 14, 'O', **{'font-style': 'italic', 'text-anchor': 'end'})
    if grid:
        for x in range(xmin, xmax + 1):
            if x:
                xx, yy = screen((x, 0))
                chart_text(root, xx, yy + 13, x, **{'font-size': '11'})
        for y in range(ymin, ymax + 1):
            if y:
                xx, yy = screen((0, y))
                chart_text(root, xx - 5, yy + 4, y, **{'font-size': '11', 'text-anchor': 'end'})
    center_x = (xmin + xmax) / 2
    center_y = (ymin + ymax) / 2
    for name, point in zip(names, vertices):
        if name == 'O' and point == (0, 0):
            continue
        xx, yy = screen(point)
        anchor = 'end' if point[0] <= center_x else 'start'
        dx = -5 if anchor == 'end' else 5
        dy = -7 if point[1] >= center_y else 15
        label = labels.get(name, name)
        chart_text(root, xx + dx, yy + dy, label, **{'text-anchor': anchor, 'stroke': 'white', 'stroke-width': '2.5'})
        chart_text(root, xx + dx, yy + dy, label, **{'text-anchor': anchor, 'fill': '#151515'})
    return ET.tostring(root, encoding='utf-8'), width, []


def crop_contour_map(page, exercise_clip):
    """Keep the original terrain and labels within the map's printed border."""
    frames = []
    for drawing in page.get_drawings():
        bounds = drawing['rect']
        items = drawing['items']
        if (drawing['type'] == 's' and bounds.x0 > 350 and 110 < bounds.width < 185 and 95 < bounds.height < 160
                and exercise_clip.contains(bounds) and len(items) == 5
                and all(item[0] == 'l' and (item[1].x == item[2].x or item[1].y == item[2].y) for item in items)):
            frames.append(bounds)
    if len(frames) != 1:
        return None
    bounds, = frames
    clip = pymupdf.Rect(bounds.x0 - 2, bounds.y0 - 2, bounds.x1 + 2, bounds.y1 + .25)
    labels = page.get_text(clip=bounds)
    pixmap = page.get_pixmap(clip=clip, matrix=pymupdf.Matrix(3, 3), alpha=False)
    return pixmap.tobytes('png'), round(clip.width * 2), labels
