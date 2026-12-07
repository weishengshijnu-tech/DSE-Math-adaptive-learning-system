"""Retype the 360° practice questions that are still whole screenshots, from the screenshots alone.

Each batch goes through two independent agents and is written to the database as soon as it passes:

    prepare   list the screenshot rows in the database and write batches + gridded copies of the images
    crop N    cut the figure boxes an agent chose out of the screenshots and list the crops to look at
    prompt N transcribe|review   print the instructions for one agent
    ingest N  structural + MathJax checks, then write the passing rows of batch N to the database

The work folder (default backend/.work/retypeset, gitignored) can be rebuilt with prepare at any time:
rows already written to the database are no longer screenshots, so they drop out. What has been written
is also recorded in data/consolidation_retypeset/ with its figures in data/consolidation_review/media.
"""
import argparse
import json
import re
import shutil
import sqlite3
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

WORK = BACKEND / ".work" / "retypeset"
RECORDS = BACKEND / "data" / "consolidation_retypeset"
MEDIA = BACKEND / "data" / "consolidation_review" / "media"
UPLOADS = BACKEND / "uploads"
MODULE = "初中 360 強化練習"
METHOD = "question transcribed from its screenshot and reviewed; drawings cropped from the screenshot"
ASSET = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}]+)\}")
MARKER = re.compile(r"\[\[FIG(\d+)\]\]")
KEYS_PER_BATCH = 12
GRID = 50                 # px between grid lines on the helper images
CSS_PER_PX = 0.70         # consolidation screenshots: 1.9 px per pt, 4/3 css px per pt
MAX_WIDTH = 700


def media_name(owner, payload):
    return "consolidation-" + sha256(owner.encode() + payload).hexdigest()[:24] + ".webp"


def connect(database, readonly=False):
    if readonly:
        return sqlite3.connect(Path(database).as_uri() + "?mode=ro", uri=True)
    return sqlite3.connect(database, timeout=30)


# ── prepare ───────────────────────────────────────────────────────────────────────────────────────────

def text_of(data):
    q = (data.get("question") or "").strip()
    return None if ASSET.search(q) else q


def gridded(source, target):
    with Image.open(source) as im:
        im = im.convert("RGB")
        draw = ImageDraw.Draw(im, "RGBA")
        font = ImageFont.load_default()
        for x in range(GRID, im.width, GRID):
            draw.line([(x, 0), (x, im.height)], fill=(255, 0, 0, 70 if x % (GRID * 2) else 130))
            if x % (GRID * 2) == 0:
                draw.text((x + 2, 1), str(x), fill=(220, 0, 0, 255), font=font)
        for y in range(GRID, im.height, GRID):
            draw.line([(0, y), (im.width, y)], fill=(0, 0, 255, 70 if y % (GRID * 2) else 130))
            if y % (GRID * 2) == 0:
                draw.text((1, y + 1), str(y), fill=(0, 0, 220, 255), font=font)
        im.save(target)


def prepare(args):
    work = Path(args.work_dir).resolve()
    uploads = Path(args.uploads).resolve()
    for sub in ("batches", "grid", "out", "crops", "prompts"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    with connect(args.database, readonly=True) as db:
        rows = [(pk, lang, json.loads(raw)) for pk, lang, raw in db.execute(
            "SELECT pair_key, language, raw_ai_json FROM user_questions WHERE source_label=? ORDER BY pair_key, language",
            (MODULE,))]
    texts = {(pk, lang): text_of(d) for pk, lang, d in rows}
    by_key = {(pk, lang): d for pk, lang, d in rows}
    order = {}
    for pk, lang, data in rows:
        match = ASSET.fullmatch((data.get("question") or "").strip())
        if not match or not (uploads / match[1]).exists():
            continue
        image = uploads / match[1]
        with Image.open(image) as im:
            size = list(im.size)
        grid = work / "grid" / (image.stem + ".png")
        if not grid.exists():
            gridded(image, grid)
        other = "en" if lang == "zh-HK" else "zh-HK"
        counterpart = by_key.get((pk, other)) or {}
        # Figures the other language already has as reviewed crops: a row whose own screenshot cuts its
        # drawing off can reuse them ("reuse" in a figure entry).
        other_crops = [{"name": name, "width": int(width)} for width, name in re.findall(
            r"\\includegraphics\[width=(\d+)px\]\{([^}]+)\}", counterpart.get("question") or "")
            ] if counterpart.get("retypeset") else []
        still = ASSET.fullmatch((counterpart.get("question") or "").strip())
        options = data.get("options")
        if isinstance(options, str):
            options = json.loads(options or "{}")
        order.setdefault(pk, []).append({
            "key": pk, "language": lang, "mcq": data.get("question_kind") == "mcq",
            "question_number": data.get("question_number"),
            "image": str(image), "size": size, "grid": str(grid),
            "options_now": options or None,
            "answer": data.get("reference_answer") or data.get("correct_answer"),
            "solution": (data.get("solution") or "")[:2500],
            "other_language_text": texts.get((pk, other)),
            "other_crops": other_crops,
            "other_image": str(uploads / still[1]) if still and (uploads / still[1]).exists() else None,
        })
    # Numbering continues after the batches already recorded, so a rebuilt work folder never reuses one.
    done = [int(p.stem) for p in RECORDS.glob("[0-9]*.json")]
    start = max(done, default=0) + 1
    for old in (work / "batches").glob("batch-*.json"):
        if not (RECORDS / f"{old.stem.split('-')[1]}.json").exists():
            old.unlink()
    keys = list(order)
    batches = [keys[i:i + KEYS_PER_BATCH] for i in range(0, len(keys), KEYS_PER_BATCH)]
    for n, batch in enumerate(batches, start):
        content = [r for key in batch for r in sorted(order[key], key=lambda r: r["language"] != "zh-HK")]
        (work / "batches" / f"batch-{n:03d}.json").write_text(json.dumps(content, ensure_ascii=False, indent=1), "utf-8")
        for stage in ("transcribe", "review"):
            (work / "prompts" / f"{stage}-{n:03d}.txt").write_text(render_prompt(work, f"{n:03d}", stage), "utf-8")
    print(f"{sum(map(len, order.values()))} screenshot rows, {len(keys)} questions, "
          f"batches {start:03d}-{start + len(batches) - 1:03d}")


# ── crop ──────────────────────────────────────────────────────────────────────────────────────────────

def figure_crops(row, result):
    """[(id, name, webp bytes, css width)] for the boxes a row's result names."""
    crops, images = [], {}
    for figure in result.get("figures") or []:
        if figure.get("reuse"):             # a reviewed crop of the other language version, used as it is
            known = {c["name"]: c["width"] for c in row.get("other_crops") or []}
            if figure["reuse"] not in known:
                raise ValueError(f"{figure['id']}: {figure['reuse']} is not one of other_crops")
            source = next(p for p in (MEDIA / figure["reuse"], UPLOADS / figure["reuse"]) if p.exists())
            crops.append((figure["id"], figure["reuse"], source.read_bytes(), known[figure["reuse"]]))
            continue
        # "from": "other" boxes the other language's screenshot (when both versions were kept).
        path = row.get("other_image") if figure.get("from") == "other" else row["image"]
        if not path:
            raise ValueError(f"{figure['id']}: this row has no other_image")
        if path not in images:
            with Image.open(path) as opened:
                images[path] = opened.convert("RGB")
        im = images[path]
        factor = CSS_PER_PX if row["key"].startswith("C") else MAX_WIDTH / im.width
        a, b, c, d = (int(round(float(v))) for v in figure["box"])
        x0, x1 = max(0, min(a, c)), min(im.width, max(a, c))
        y0, y1 = max(0, min(b, d)), min(im.height, max(b, d))
        if x1 - x0 < 8 or y1 - y0 < 8:
            raise ValueError(f"{figure['id']}: box {figure['box']} is empty")
        piece = im.crop((x0, y0, x1, y1))
        if figure.get("erase"):
            draw = ImageDraw.Draw(piece)
            for e in figure["erase"]:           # stray prose inside the box, in screenshot pixels
                ex0, ey0, ex1, ey1 = (float(v) for v in e)
                draw.rectangle([min(ex0, ex1) - x0, min(ey0, ey1) - y0, max(ex0, ex1) - x0, max(ey0, ey1) - y0],
                               fill="white")
        buffer = BytesIO()
        piece.save(buffer, "WEBP", quality=92)
        payload = buffer.getvalue()
        name = media_name(f"{row['key']}/{row['language']}/{figure['id']}", payload)
        crops.append((figure["id"], name, payload, min(round((x1 - x0) * factor), MAX_WIDTH)))
    return crops


def load(work, n):
    rows = json.loads((work / "batches" / f"batch-{n}.json").read_text("utf-8"))
    path = work / "out" / f"batch-{n}.json"
    return rows, (json.loads(path.read_text("utf-8")) if path.exists() else None)


def crop(args):
    work = Path(args.work_dir).resolve()
    n = args.batch.zfill(3)
    rows, results = load(work, n)
    for row, result in zip(rows, results or []):
        try:
            for fid, name, payload, width in figure_crops(row, result):
                path = work / "crops" / name
                path.write_bytes(payload)
                print(f"{row['key']} {row['language']} {fid}: {path}")
        except (ValueError, KeyError, TypeError) as error:
            print(f"{row['key']} {row['language']}: ERROR {error}")


# ── prompts ───────────────────────────────────────────────────────────────────────────────────────────

RULES = """LaTeX rules (the site renderer is strict):
- Every mathematical expression, even a single letter such as A, x or AB, goes inside \\( ... \\) or
  \\[ ... \\]. Never $...$. A dollar sign in text is \\$ ; a percent sign is \\% . The similarity sign is ∼
  (never ~). Degrees \\(45^\\circ\\), angles \\(\\angle ABC\\), triangles \\(\\triangle ABC\\).
- Sub-parts (a), (b), (i), (ii) each start a new paragraph (blank line between paragraphs), labelled as
  printed. A fill-in blank is \\underline{\\qquad}. A line that only wraps in the image is not a new paragraph.
- Tables: \\begin{tabular}{|c|c|}\\hline ... \\\\ \\hline\\end{tabular}; math in cells inside \\( \\).
- Allowed text commands only: \\textbf, \\underline, \\textsuperscript, \\quad, \\qquad, tabular,
  enumerate. Anything else must be inside math.
- Chinese rows keep Traditional Chinese and full-width punctuation; one space between a Chinese character
  and an adjacent inline formula or number, none next to full-width punctuation. Do not write the question
  number (e.g. "4.") — the site shows it. Leave out QR codes and their 提示/Hint caption, level badges
  (NF, ☆, Level 1), video icons, 解釋題/Explain and 多項選擇題 labels, page footers and logos.
- Figures: a drawing (geometric figure, graph, chart, number line, solid, diagram, picture option) is not
  redrawn. Give it a box in screenshot pixels and put the marker [[FIG1]] ([[FIG2]] ...) on its own
  paragraph where it belongs (in "question", or inside an option when the option itself is a picture).
  Read coordinates off the "grid" copy of the image (red numbers = x, blue numbers = y, a line every 50 px).
  The box must hold the whole drawing with all its labels (letters, angles, lengths, axis titles, legend)
  and as little surrounding prose as possible. Labels inside a drawing are not typed again in the text.
  If a stray word or character of prose sits inside the box and cannot be avoided without cutting a
  label, add "erase": [[x0, y0, x1, y1], ...] to that figure (screenshot pixels) to blank it out.
  A value table is typed as tabular, not boxed.
- If a row's own screenshot cuts off or garbles a drawing, but the row lists "other_crops" (reviewed crops
  of the same drawing from the other language version; open them with Read in the uploads folder), use one
  instead of a box: {"id": "FIG1", "reuse": "<name from other_crops>"}. Use it only when that crop shows
  the same drawing with the labels this row's text refers to. If instead the row has "other_image" (the
  other language's screenshot, also not yet retyped) and the drawing is whole there, box it on that image
  and add "from": "other" to the figure (coordinates in that image's pixels)."""

TRANSCRIBE = """You are retyping practice questions from a Hong Kong junior-secondary maths workbook
(360° 強化練習) into LaTeX for a web question bank. The only source is each question's screenshot.

Input: {batch} — a JSON list of rows. Each row is one question in one language (zh-HK or en); the two
language versions of a key are adjacent and may use DIFFERENT numbers and names, so transcribe each row
from ITS OWN screenshot. Fields: "image" (the screenshot), "grid" (the same image with a pixel grid),
"size" [width, height], "mcq", "options_now" (MC options already stored as text, if any), "answer" and
"solution" (the stored answer and worked solution — use them to understand the question and to make sure
nothing needed to solve it is lost), "other_language_text" (a layout hint only).

For every row: open "image" with the Read tool (and "grid" whenever it has a drawing), then write the
question. These are practice questions, not exam papers: the result must be complete, correct and
consistent with the stored solution. Small wording or layout differences from the book are fine; numbers,
letters, units and all given conditions must match the screenshot exactly.

{rules}

category: "text" (prose and formulas), "table", "figure" (has at least one [[FIGn]]) or "keep" (leave the
screenshot: only if the question cannot be retyped reliably, e.g. text written inside a large drawing that
cannot be boxed apart, or an unreadable image).
Multiple choice: the stem in "question"; "options" {{"A": ..., "B": ..., "C": ..., "D": ...}} — copy
"options_now" when it is given and matches the screenshot, otherwise transcribe the printed options.
Non-MC rows: "options": null.

Write {out} as a JSON list, one object per input row in the same order:
{{"key": ..., "language": ..., "category": ..., "question": "...", "options": null or {{...}},
 "figures": [{{"id": "FIG1", "box": [x0, y0, x1, y1]}}] (optional "erase" per figure), "notes": ""}}
Then run exactly this command and open every crop it lists with Read:
  cd "{backend}" && python3 -m tools.consolidation_retypeset crop {n}
If a crop cuts off part of a drawing or a label, or carries prose, fix that box in {out} and run the
command again until every crop is right. Do not create other files, scripts, or touch the database.
Reply with one line: rows written, how many per category, how many crops.
"""

REVIEW = """You are the independent checker for retyped practice questions from a Hong Kong junior-secondary
maths workbook (360° 強化練習). Another agent turned each screenshot into LaTeX; you make sure every row is
right before it goes into the question bank.

Input rows: {batch} (fields: "image" screenshot, "grid" with a pixel grid, "mcq", "answer", "solution").
The retyped results: {out} (same order; "question", "options", "figures" boxes, [[FIGn]] markers).
First run this command, which cuts the figure boxes out of the screenshots and lists the crops:
  cd "{backend}" && python3 -m tools.consolidation_retypeset crop {n}

For EVERY row open the screenshot with Read and every crop of that row, then check:
1. Nothing needed to solve the question is lost or changed: every number, letter, unit, condition and
   sub-part matches the screenshot, and the question still fits the stored answer and solution. Small
   wording differences are fine as long as the question is logically the same and makes sense.
2. MC rows have all four options, matching the screenshot.
3. Each crop shows its whole drawing with every label, no stray prose, and sits at the right place.
   Labels already in a drawing are not repeated in the text; no QR codes, badges or logos.
4. The LaTeX follows these rules:
{rules}
Fix every problem directly in {out} (adjust boxes and rerun the crop command until the crops are right).
Use category "keep" only when the row cannot be made right. Add "review": "ok" (unchanged) or "fixed"
(say what in "notes") to every row.

Finally run:
  cd "{backend}" && python3 -m tools.consolidation_retypeset ingest {n}
It checks the LaTeX, renders it, and writes the passing rows to the question bank. If it reports failing
rows, fix them in {out} and run it again (rows already written are skipped). Do not create other files or
scripts, and do not touch the database in any other way.
Reply with one line: rows ok / fixed / keep, and the last line ingest printed.
"""


def render_prompt(work, n, stage):
    template = TRANSCRIBE if stage == "transcribe" else REVIEW
    return template.format(batch=work / "batches" / f"batch-{n}.json", out=work / "out" / f"batch-{n}.json",
                           rules=RULES, backend=BACKEND, n=n)


def prompt(args):
    print(render_prompt(Path(args.work_dir).resolve(), args.batch.zfill(3), args.stage))


# ── ingest ────────────────────────────────────────────────────────────────────────────────────────────

CATEGORIES = {"text", "table", "figure", "keep"}
ALLOWED = {"textbf", "underline", "textsuperscript", "quad", "qquad", "begin", "end", "hline", "includegraphics"}


def outside_math(text):
    return re.sub(r"\\\(.+?\\\)|\\\[.+?\\\]", " ", text, flags=re.S)


def check_row(row, result):
    if (result.get("key"), result.get("language")) != (row["key"], row["language"]):
        return ["row order differs from the batch"]
    category = result.get("category")
    if category not in CATEGORIES:
        return [f"unknown category {category!r}"]
    if category == "keep":
        return []
    problems = []
    if result.get("review") not in ("ok", "fixed"):
        problems.append("not reviewed")
    question = result.get("question") or ""
    options = result.get("options") or {}
    every = "\n".join([question] + [str(options.get(k, "")) for k in "ABCD"])
    if not question.strip():
        problems.append("empty question")
    if "$" in every.replace(r"\$", ""):
        problems.append("bare $")
    if re.search(r"(?<!\\)%", every):
        problems.append("unescaped %")
    if "~" in every:
        problems.append("~ is a space; use ∼")
    if every.count(r"\(") != every.count(r"\)") or every.count(r"\[") != every.count(r"\]"):
        problems.append("unbalanced math delimiters")
    unknown = {c for c in re.findall(r"\\([A-Za-z]+)", outside_math(MARKER.sub(" ", every))) if c not in ALLOWED}
    if unknown:
        problems.append("text commands outside math: " + ", ".join(sorted(unknown)))
    if row["mcq"] and not all(str(options.get(k) or "").strip() for k in "ABCD"):
        problems.append("MC options missing")
    if not row["mcq"] and options:
        problems.append("options on an open question")
    markers = {f"FIG{m}" for m in MARKER.findall(every)}
    ids = {f.get("id") for f in result.get("figures") or []}
    if markers != ids:
        problems.append(f"markers {sorted(markers)} differ from figures {sorted(ids)}")
    if category == "figure" and not markers:
        problems.append("figure row without a figure")
    return problems


def compose(text, crops):
    widths = {fid: (name, width) for fid, name, _, width in crops}
    return MARKER.sub(lambda m: r"\includegraphics[width=" + f"{widths['FIG' + m[1]][1]}px" + "]{"
                      + widths["FIG" + m[1]][0] + "}", text)


def rendered_problems(work, n, items):
    from tools.mif2e_retypeset import render_html, run_page

    html = work / "render" / f"batch-{n}.html"
    html.parent.mkdir(exist_ok=True)
    html.write_text(render_html(items), "utf-8")
    found = {}
    for i, r in (run_page(html) or {}).items():
        if r and (r.get("merror") or r.get("unknown")):
            found[int(i)] = f"render: {r.get('errors') or r.get('unknown')}"
    return found


def ingest(args):
    from review_consolidation_latex import content_digest

    work = Path(args.work_dir).resolve()
    n = args.batch.zfill(3)
    database = Path(args.database)
    if not args.no_backup_check and not list(database.parent.glob(database.name + ".bak-*retypeset*")):
        sys.exit("no backup named *.bak-*retypeset* next to the database; make one first")
    rows, results = load(work, n)
    if results is None or len(results) != len(rows):
        sys.exit(f"batch-{n}: output missing or has {len(results or [])} rows for {len(rows)}")
    failing, ready, items = {}, [], []
    for i, (row, result) in enumerate(zip(rows, results)):
        label = f"{row['key']} {row['language']}"
        problems = check_row(row, result)
        if result.get("category") == "keep" or problems:
            if problems:
                failing[label] = problems
            continue
        try:
            crops = figure_crops(row, result)
        except (ValueError, KeyError, TypeError) as error:
            failing[label] = [f"crop: {error}"]
            continue
        question = compose(result["question"], crops)
        options = {k: compose(str(v), crops) for k, v in (result.get("options") or {}).items()} if row["mcq"] else None
        (work / "crops").mkdir(exist_ok=True)
        media = (work / "crops").as_uri() + "/"
        for _, name, payload, _ in crops:
            (work / "crops" / name).write_bytes(payload)
        latex = question + "".join(f"\n\n({k}) {options[k]}" for k in "ABCD" if options and options.get(k))
        items.append({"id": i, "latex": latex, "media": media})
        ready.append((i, row, question, options, crops))
    render = rendered_problems(work, n, items) if items else {}
    uploads = Path(args.uploads)
    record_path = RECORDS / f"{n}.json"
    record = json.loads(record_path.read_text("utf-8")) if record_path.exists() else {}
    written = already = moved = 0
    with connect(database) as db:
        db.execute("BEGIN IMMEDIATE")
        for i, row, question, options, crops in ready:
            label = f"{row['key']} {row['language']}"
            if i in render:
                failing[label] = [render[i]]
                continue
            found = db.execute("SELECT id, raw_ai_json, image_filenames FROM user_questions WHERE pair_key=? "
                               "AND language=? AND source_label=?", (row["key"], row["language"], MODULE)).fetchone()
            if found is None:
                moved += 1
                continue
            data = json.loads(found[1])
            replaces = Path(row["image"]).name
            if data.get("question") == question:
                already += 1
                continue
            match = ASSET.fullmatch((data.get("question") or "").strip())
            earlier = record.get(row["key"], {}).get(row["language"], {})
            ours = args.update and earlier.get("question") == data.get("question")
            if not ours and (not match or match[1] != replaces):
                moved += 1          # changed since the batch was prepared: leave it alone
                continue
            names = [name for _, name, _, _ in crops]
            MEDIA.mkdir(parents=True, exist_ok=True)
            for name in names:
                for target in (MEDIA / name, uploads / name):
                    if not target.exists():
                        shutil.copyfile(work / "crops" / name, target)
            data["question"] = question
            if options:
                data["options"] = options
            data["retypeset"] = {"method": METHOD, "replaces": replaces}
            if row["key"].startswith("C"):
                data["consolidation_review"] = {"fields_sha256": content_digest(data), "method": METHOD}
            files = [f for f in json.loads(found[2] or "[]") if f != replaces]
            files = names + [f for f in files if f not in names]
            db.execute("UPDATE user_questions SET raw_ai_json=?, image_filenames=?, updated_at=CURRENT_TIMESTAMP "
                       "WHERE id=?", (json.dumps(data, ensure_ascii=False), json.dumps(files), found[0]))
            record.setdefault(row["key"], {})[row["language"]] = {
                "replaces": replaces, "question": question, "options": options, "figures": names}
            written += 1
    RECORDS.mkdir(parents=True, exist_ok=True)
    if record:
        record_path.write_text(json.dumps(dict(sorted(record.items())), ensure_ascii=False, indent=1) + "\n", "utf-8")
    for label, problems in failing.items():
        print(f"FAIL {label}: {'; '.join(problems)}")
    keep = sum(1 for r in results if r.get("category") == "keep")
    print(f"batch-{n}: {written} written, {already} already in the bank, {keep} kept as screenshots, "
          f"{len(failing)} failing, {moved} changed since prepare")


def status(args):
    """One line per stage: which batches still need transcribing, reviewing or ingesting."""
    work = Path(args.work_dir).resolve()
    todo = {"transcribe": [], "review": [], "ingest": [], "done": []}
    for path in sorted((work / "batches").glob("batch-*.json")):
        n = path.stem.split("-")[1]
        rows, results = load(work, n)
        if not results or len(results) != len(rows):
            todo["transcribe"].append(n)
        elif not all(r.get("review") or r.get("category") == "keep" for r in results):
            todo["review"].append(n)
        elif not (RECORDS / f"{n}.json").exists() and any(r.get("category") != "keep" for r in results):
            todo["ingest"].append(n)
        else:
            todo["done"].append(n)
    for stage, batches in todo.items():
        print(f"{stage:10s} {len(batches):3d}  {' '.join(batches)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work-dir", default=str(WORK))
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--database", default=str(BACKEND / "dse_math.db"))
    p.add_argument("--uploads", default=str(BACKEND / "uploads"))
    p.set_defaults(func=prepare)
    p = sub.add_parser("crop")
    p.add_argument("batch")
    p.set_defaults(func=crop)
    p = sub.add_parser("prompt")
    p.add_argument("batch")
    p.add_argument("stage", choices=["transcribe", "review"])
    p.set_defaults(func=prompt)
    p = sub.add_parser("ingest")
    p.add_argument("batch")
    p.add_argument("--database", default=str(BACKEND / "dse_math.db"))
    p.add_argument("--uploads", default=str(BACKEND / "uploads"))
    p.add_argument("--no-backup-check", action="store_true")
    p.add_argument("--update", action="store_true",
                   help="also replace rows this tool wrote earlier and nobody has changed since")
    p.set_defaults(func=ingest)
    p = sub.add_parser("status")
    p.set_defaults(func=status)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
