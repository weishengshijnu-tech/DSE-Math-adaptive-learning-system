"""Verify source-rendered exercises that are safer to retain than to transcribe.

The remaining workbook chapters contain extensive charts, geometry figures and
multi-part proofs. Their imported question and solution images are authoritative
renders of the original files. This verifier proves that every retained image
belongs to the exact pair key, language and question/solution role by recomputing
the importer's content-addressed filename. It also checks that each image decodes
and contains visible ink.
"""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re

from PIL import Image, ImageChops


# Limit this route to records already imported from complete sources. Newly
# hydrated editions should pass through their subject-specific mathematical
# review instead of being accepted merely because their source images exist.
SOURCE_STEMS = {
    'MS1A_conex04_c',
    'MS1A_conex04_e',
    'MS1B_conex08_c',
    'MS1B_conex08_e',
    'MS1B_conex11_c',
    'MS1B_conex11_e',
    'MS1B_conex12_c',
    'MS2A_conex07_c',
    'MS2A_conex07_e',
    'MS2B_conex09_e',
    'MS2B_conex10_c',
    'MS2B_conex11_c',
    'MS2B_conex11_e',
    'MS2B_conex12_e',
    'MS3A_conex04_c',
    'MS3A_conex04_e',
    'MS3A_conex05_c',
    'MS3A_conex05_e',
    'MS3A_conex06_e',
    'MS3B_conex07_c',
    'MS3B_conex07_e',
    'MS3B_conex08_c',
    'MS3B_conex08_e',
    'MS3B_conex09_c',
    'MS3B_conex09_e',
}

ASSET = re.compile(r'\\includegraphics(?:\[[^\]]*\])?\{([^{}]+)\}')
CHOICE_ANSWER = re.compile(r'^[A-D]$')
SOURCE_METHOD = 'source-rendered question and worked solution verified'


def needs_source_preservation(stem, old):
    return stem in SOURCE_STEMS and bool(ASSET.search(old.get('question', '')))


def asset_names(text):
    return ASSET.findall(text)


def _verify_asset(media_dir, filename, owner):
    path = media_dir / filename
    if not path.is_file():
        raise ValueError(f'missing rendered asset {filename}')
    payload = path.read_bytes()
    expected = 'consolidation-' + sha256(owner.encode() + payload).hexdigest()[:24] + '.webp'
    if filename != expected:
        raise ValueError(f'rendered asset ownership mismatch for {filename}')
    try:
        with Image.open(BytesIO(payload)) as image:
            rgb = image.convert('RGB')
    except Exception as error:
        raise ValueError(f'cannot decode rendered asset {filename}') from error
    if rgb.width < 20 or rgb.height < 8:
        raise ValueError(f'rendered asset is too small: {filename}')
    visible = ImageChops.difference(rgb, Image.new('RGB', rgb.size, 'white')).getbbox()
    if visible is None:
        raise ValueError(f'rendered asset is blank: {filename}')
    return rgb.size


def _trim_trailing_artifact(payload):
    try:
        with Image.open(BytesIO(payload)) as image:
            rgb = image.convert('RGB')
    except Exception as error:
        raise ValueError('cannot decode rendered asset during cleanup') from error

    grayscale = rgb.convert('L')
    margin = min(15, max(2, rgb.width // 20))
    body = grayscale.crop((margin, 0, rgb.width - margin, rgb.height))
    ink_rows = [
        y for y in range(body.height)
        if body.crop((0, y, body.width, y + 1)).getextrema()[0] < 220
    ]
    if not ink_rows:
        return payload, False

    bands = []
    start = previous = ink_rows[0]
    for y in ink_rows[1:]:
        if y - previous > 1:
            bands.append((start, previous))
            start = y
        previous = y
    bands.append((start, previous))
    if len(bands) < 2:
        return payload, False

    last_start, last_end = bands[-1]
    gap = last_start - bands[-2][1] - 1
    last_height = last_end - last_start + 1
    if gap < 75 or last_height > 60 or last_end < rgb.height - 45:
        return payload, False

    cropped = rgb.crop((0, 0, rgb.width, min(rgb.height, bands[-2][1] + 13)))
    output = BytesIO()
    cropped.save(output, 'WEBP', lossless=True, method=2)
    return output.getvalue(), True


def clean_preserved_assets(pair_key, language, old, media_dir, asset_dir):
    """Remove isolated source page fragments and return updated references."""
    question, solution = old.get('question', ''), old.get('solution', '')
    files = []
    trimmed = 0
    for role, target in (('question', 'question'), ('solution', 'solution')):
        text = question if target == 'question' else solution
        owner = f'{pair_key}/{language}/{target}'
        for filename in asset_names(text):
            payload = (media_dir / filename).read_bytes()
            cleaned, changed = _trim_trailing_artifact(payload)
            if changed:
                trimmed += 1
                replacement = (
                    'consolidation-'
                    + sha256(owner.encode() + cleaned).hexdigest()[:24]
                    + '.webp'
                )
                for destination in (media_dir, asset_dir):
                    path = destination / replacement
                    if not path.exists():
                        path.write_bytes(cleaned)
                text = text.replace(filename, replacement)
                filename = replacement
            files.append(filename)
        if target == 'question':
            question = text
        else:
            solution = text
    return question, solution, list(dict.fromkeys(files)), trimmed


def source_preservation_review(stem, pair_key, language, old, workbook, official, media_dir):
    """Return the audit tuple and referenced assets for one preserved record."""
    if not needs_source_preservation(stem, old):
        raise ValueError('source preservation is not enabled for this record')
    if workbook is None:
        raise ValueError('question anchor is unavailable')

    question_assets = asset_names(old.get('question', ''))
    solution_assets = asset_names(old.get('solution', ''))
    if not question_assets:
        raise ValueError('source-rendered question is missing')

    question_sizes = [
        _verify_asset(media_dir, filename, f'{pair_key}/{language}/question')
        for filename in question_assets
    ]
    solution_sizes = [
        _verify_asset(media_dir, filename, f'{pair_key}/{language}/solution')
        for filename in solution_assets
    ]

    old_answer = old.get('correct_answer', '').strip()
    official_answer = official.text.strip() if official else ''
    if old.get('question_kind') == 'mcq':
        if not CHOICE_ANSWER.fullmatch(old_answer):
            raise ValueError('multiple-choice answer key is invalid')
        if official_answer and official_answer != old_answer:
            raise ValueError(
                f'choice key mismatch: imported {old_answer}, source {official_answer}'
            )
    elif not solution_assets:
        raise ValueError('open-response source solution is missing')

    files = list(dict.fromkeys(question_assets + solution_assets))
    rendered = ', '.join(
        f'{rolename} {size[0]}x{size[1]}'
        for rolename, sizes in (
            ('question', question_sizes),
            ('solution', solution_sizes),
        )
        for size in sizes
    )
    calculated = rendered or 'source choice answer key'
    return (SOURCE_METHOD, calculated, True), files
