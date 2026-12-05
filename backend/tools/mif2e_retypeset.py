"""Retypeset MIF2e 360° question crops as LaTeX (docs/360强化练习题目重排方案.md).

    python -m tools.mif2e_retypeset prepare --work-dir W --pdf-dir P --src S   # batches for the agents
    python -m tools.mif2e_retypeset prompt  --work-dir W 07                     # the agent prompt of batch 07
    python -m tools.mif2e_retypeset check   --work-dir W [07 ...]               # automatic checks of the outputs
    python -m tools.mif2e_retypeset review  --work-dir W [07 ...]               # crop | rendering, side by side
    python -m tools.mif2e_retypeset merge   --work-dir W --out data/mif2e_retypeset.json

W is import_mif2e.py's work dir (records.json, media/). Agents read work/retypeset/batches/batch-NN.json and
write work/retypeset/out/batch-NN.json; nothing here touches the database.
"""

import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import re

import pymupdf

GREY = (0.5, 0.9)          # grid lines of a blank answer grid are light grey
GRID_MIN_LINES = 10
GRID_PAD = 14               # axis labels sit just outside the grid lines
GRID_MIN_SIZE = 60          # pt; a strip of a neighbour's grid is smaller
# Grids that run under the next question's number: the crop of the question itself is cut, so keep it.
FORCE_FIGURE = {"MIF2e-2B-9.1-S2-Q7"}
# Rows whose check problems were false alarms, confirmed against the image: the text layer leaves out
# lines inside the grid's label margin.
CHECKED_BY_EYE = {"MIF2e-2B-9.1-MC-Q24 zh-HK", "MIF2e-2B-9.2-S2-Q6 zh-HK"}
KEYS_PER_BATCH = 13
PART_ORDER = {"S1": 0, "S2": 1, "TM": 2, "MC": 3}
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

PROMPT = """You are transcribing exercise questions from a Hong Kong junior-secondary maths workbook
(中學數學新思維 360° 強化練習) into LaTeX for a web question bank. Accuracy matters more than speed.

Input: {batch} — a JSON list of rows. Each row is one question in one language (zh-HK or en); the two
language versions of a question are adjacent and share a "key". For each row:
- "image": the original question as a cropped image. It is the source of truth: open EVERY row's image
  with the Read tool before writing that row, even when "docx_latex" looks complete, and never transcribe
  from "pdf_text" or "docx_latex" alone.
- "pdf_text": the PDF text layer of that crop (Chinese/English prose is reliable; formulas such as
  fractions are often MISSING from it because they were embedded as pictures).
- "docx_latex": LaTeX converted from the Word file when available (formulas are exact), else null.
  Use it, but if it disagrees with the image, follow the image and say so in "notes".
- "kind_hint": a rough guess from the drawing count (text / table/rules / geometry). Decide yourself.
- "grid_image": when not null, a separately cropped image of the coordinate grid in this question.
- "mcq": true for multiple-choice questions.

Decide "category" for every row:
- "text": only prose and formulas.
- "table": prose plus a value table or fill-in table.
- "grid": prose plus a coordinate grid — blank, or with straight lines / points already drawn on it. Only
  when "grid_image" is not null: READ it too, and use "grid" only if it shows the WHOLE grid with
  everything drawn on it (axes, labels, lines), with no cut-off part, blank patch, or leftover prose.
  Transcribe the prose only; the grid image is attached automatically below your text.
- "figure": the question relies on any other drawing (triangles, similar figures, shapes, diagrams), or on
  a grid whose "grid_image" is missing or incomplete. Do NOT transcribe; leave "question" empty.
When unsure between a transcription and "figure", choose "figure".

Transcription rules (the renderer is strict):
1. Copy the question exactly: no rewording, no solving, no added or dropped words, every number and letter
   unchanged. Keep the book's Traditional Chinese characters and full-width punctuation. Do not write the
   question number (e.g. "4.") — the system shows it. If the crop starts with a shared instruction for a
   range of questions (e.g. 「下列各題中……(1 – 6)」 / "In each of the following ... (1 – 6)"), keep it as
   the first paragraph, exactly as printed.
   Names of people and places underlined in the Chinese text (專名號) keep the line: \\underline{{穎心}}.
   In Chinese text, keep the book's spacing: one space between a Chinese character and an adjacent inline
   formula, number or unit (分別為 \\(x\\) 歲和 \\(y\\) 歲、相差 30 歲), but no space next to full-width
   punctuation (，。：（）).
2. Every mathematical expression, including single variables like x and y, goes inside \\( ... \\) (inline)
   or \\[ ... \\] (display). Never use $...$. A dollar sign in text is \\$ ; a percent sign is \\% .
   The similarity sign is the character ∼ (never ~). Degrees: \\(45^\\circ\\). Units stay outside the math
   unless the book sets them in the formula.
3. Sub-parts (a), (b), (i), (ii) each start a new paragraph (blank line between paragraphs). Write the
   label as printed, e.g. "(a) ...". A fill-in blank line is \\underline{{\\qquad}}. A line that only wraps
   in the image (the next line is indented under the text above, or the sentence goes on) is NOT a new
   paragraph: join it to the line before.
4. Tables: \\begin{{tabular}}{{|c|c|c|}}\\hline ... \\\\ \\hline\\end{{tabular}} with one column per printed column;
   math in cells goes in \\( \\). Empty answer cells stay empty.
5. Multiple choice: put the stem in "question" and the four options in "options" as
   {{"A": "...", "B": "...", "C": "...", "D": "..."}} (math in \\( \\) there too). Non-MC rows: "options": null.
6. Allowed text commands only: \\textbf, \\underline, \\textsuperscript, \\quad, \\qquad, tabular, and
   \\begin{{enumerate}}. Anything else must be inside math.
7. The two language versions of one key must have the same formulas, numbers and tables.
8. If anything is illegible or you had to guess, set "confidence": "low" and explain in "notes".

Write {out} (create the folder if needed) as a JSON list with one object per input row, same order:
{{"key": ..., "language": ..., "category": ..., "question": "...", "options": null or {{...}},
  "confidence": "high" or "low", "notes": ""}}
Write ONLY that file. Do not read or change anything else in the repository, and do not touch the database.
When done, reply with one line: rows written, how many per category, how many low-confidence, and how many
images (image + grid_image) you opened with Read.
"""


def retypeset_dir(work_dir):
    return Path(work_dir) / "retypeset"


def key_order(key):
    _, book, section, part, number = key.split("-")
    major, minor = section.split(".")
    return book, int(major), int(minor), PART_ORDER[part], int(number[1:])


def is_grey(drawing):
    color = drawing.get("color")
    return bool(color) and max(color) - min(color) < 0.02 and GREY[0] < color[0] < GREY[1]


def grid_rect(doc, clips, masks=()):
    """(page, rect, masks) of a coordinate grid inside the crop, or None.

    The crop is the grid lines plus a margin for axis labels; text lines of the question that reach into
    that margin (they extend past the grid) are masked.
    """
    best = None
    for page_index, clip in clips:
        page = doc[page_index]
        lines = [d["rect"] for d in page.get_drawings() if is_grey(d) and d["rect"].intersects(clip)
                 and not any(p == page_index and d["rect"] in m for p, m in masks)]
        if len(lines) < GRID_MIN_LINES:
            continue
        # One grid is one connected set of lines; a neighbour's grid may reach into the crop.
        from tools.mif2e_pdf import connected

        lines = max(connected(lines), key=len)
        if len(lines) < GRID_MIN_LINES:
            continue
        core = pymupdf.Rect(lines[0])
        for rect in lines[1:]:
            core |= rect
        seen = core & clip      # grid lines are whole lines: a neighbour's can run far past the crop
        if seen.width < GRID_MIN_SIZE or seen.height < GRID_MIN_SIZE:
            continue
        area = (core + (-GRID_PAD, -GRID_PAD, GRID_PAD, GRID_PAD)) & clip
        if best is None or area.get_area() > best[1].get_area():
            masks = []
            labels = core + (-GRID_PAD, -GRID_PAD, GRID_PAD, GRID_PAD)
            for block in page.get_text("dict")["blocks"]:      # whole lines, not just their part in the crop
                for line in block.get("lines", []):
                    box = pymupdf.Rect(line["bbox"])
                    # Labels belong to the grid; a line of prose sticks out past the grid lines.
                    if box.intersects(area) and box not in labels:
                        masks.append((page_index, box + (-1, -1, 1, 1)))
            # Column rules and a neighbouring grid's edge also reach in from outside.
            for drawing in page.get_drawings():
                box = drawing["rect"]
                if box.intersects(area) and box not in labels:
                    masks.append((page_index, box + (-1, -1, 1, 1)))
            best = (page_index, area, masks, core)
    return best


def outside(rect, core):
    """The parts of rect that lie outside core."""
    if not rect.intersects(core):
        return [rect]
    parts = [pymupdf.Rect(rect.x0, rect.y0, rect.x1, core.y0), pymupdf.Rect(rect.x0, core.y1, rect.x1, rect.y1),
             pymupdf.Rect(rect.x0, max(rect.y0, core.y0), core.x0, min(rect.y1, core.y1)),
             pymupdf.Rect(core.x1, max(rect.y0, core.y0), rect.x1, min(rect.y1, core.y1))]
    return [r for r in parts if r.width > 0.3 and r.height > 0.3]


def grid_crop(doc, item):
    """(rendered image, (page, rect)) of the question's coordinate grid, or (None, None)."""
    from tools.consolidation_extract import render_clips

    grid = grid_rect(doc, item.clips, item.masks)
    if not grid:
        return None, None
    page_index, area, extra, core = grid
    # Masks for neighbouring text can graze the grid's last row; never blank the grid itself.
    keep = core + (-0.5, -0.5, 0.5, 0.5)
    masks = [(p, r) for p, m in item.masks + extra for r in (outside(m, keep) if p == page_index else [m])]
    return render_clips(doc, [(page_index, area)], mask=masks) or None, (page_index, area)


def crop_text(doc, clips, skip):
    """Text layer of the crop in reading order, leaving out words inside the `skip` (page, rect) areas."""
    lines = []
    for page_index, clip in clips:
        current, words = None, []
        for x0, y0, x1, y1, word, block, line, _ in doc[page_index].get_text("words", clip=clip, sort=True):
            centre = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
            if any(page_index == p and centre in rect for p, rect in skip):
                continue
            if (block, line) != current and words:
                lines.append(" ".join(words))
                words = []
            current = (block, line)
            words.append(word)
        if words:
            lines.append(" ".join(words))
    return "\n".join(lines)


def prepare(args):
    import import_mif2e as importer
    from import_consolidation import save_image
    from tools.mif2e_extract import split
    from tools.mif2e_pdf import locate_best

    work_dir = Path(args.work_dir).resolve()
    out_dir = retypeset_dir(work_dir)
    (out_dir / "batches").mkdir(parents=True, exist_ok=True)
    assets = work_dir / "media"
    records = {(r["key"], r["language"]): r for r in json.loads((work_dir / "records.json").read_text("utf-8"))}
    docx_dir = convert_questions(Path(args.src).resolve(), work_dir, args.soffice)
    rows = []
    for stem, code, book, section in importer.files():
        for lang, language in importer.LANGUAGES.items():
            hints = {(i.difficulty, i.number): i for i in split(docx_dir / f"{stem}{lang}.docx")}
            pdf_dir = Path(args.pdf_dir)
            located = locate_best(pymupdf.open(pdf_dir / f"{stem}{lang}_tall.pdf"),
                                  pymupdf.open(pdf_dir / f"{stem}{lang}.pdf"))
            for doc, item in located:
                part = importer.STAGES[item.level][0]
                key = f"MIF2e-{book}-{section}-{part}-Q{item.number}"
                record = records[(key, language)]
                rendered, grid = grid_crop(doc, item)
                grid_image = save_image(assets, f"{key}/{language}/grid", rendered)[0] if rendered else None
                hint = hints.get((item.level, item.number))
                docx_latex = None
                if hint is not None and not hint.has_formula_error and hint.text.strip():
                    docx_latex = "\n".join(filter(None, [hint.directive, hint.text]))
                rows.append({
                    "key": key,
                    "language": language,
                    "question_number": record["data"]["question_number"],
                    "kind_hint": survey_kind(doc, item.clips),
                    "image": str(assets / record["files"][0]),
                    "pdf_text": crop_text(doc, item.clips, item.masks + ([grid[:2]] if grid else [])),
                    "docx_latex": docx_latex,
                    "grid_image": str(assets / grid_image) if grid_image else None,
                    "mcq": item.level == "mcq",
                })
    keys = sorted({row["key"] for row in rows}, key=key_order)
    by_key = {}
    for row in rows:
        by_key.setdefault(row["key"], []).append(row)
    batches = [keys[i:i + KEYS_PER_BATCH] for i in range(0, len(keys), KEYS_PER_BATCH)]
    for n, batch in enumerate(batches, 1):
        content = [row for key in batch for row in sorted(by_key[key], key=lambda r: r["language"] != "zh-HK")]
        (out_dir / "batches" / f"batch-{n:02d}.json").write_text(
            json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} rows, {len(keys)} questions, {len(batches)} batches;",
          sum(1 for r in rows if r["grid_image"]), "with a grid crop")


def convert_questions(src, work_dir, soffice):
    import subprocess
    import tempfile
    import import_mif2e as importer

    out = work_dir / "docx"
    out.mkdir(parents=True, exist_ok=True)
    missing = [src / f"{stem}{lang}.doc" for stem, *_ in importer.files() for lang in importer.LANGUAGES
               if not (out / f"{stem}{lang}.docx").exists()]
    if missing:
        with tempfile.TemporaryDirectory(prefix="mif2e-lo-") as tmp:
            profile = Path(tmp) / "profile"
            subprocess.run([str(soffice), f"-env:UserInstallation={profile.as_uri()}", "--headless",
                            "--convert-to", "docx", "--outdir", str(out), *map(str, missing)], check=True)
    return out


def survey_kind(doc, clips):
    diagonal = rules = images = 0
    for page_index, clip in clips:
        page = doc[page_index]
        for drawing in page.get_drawings():
            if not drawing["rect"].intersects(clip) or is_grey(drawing):
                continue
            for entry in drawing["items"]:
                if entry[0] == "l" and abs(entry[1].x - entry[2].x) > 1 and abs(entry[1].y - entry[2].y) > 1:
                    diagonal += 1
                elif entry[0] in ("c", "qu"):
                    diagonal += 1
                else:
                    rules += 1
        # Word exports MathType equations and italic letters as small pictures: those are not figures.
        images += sum(1 for info in page.get_image_info()
                      if pymupdf.Rect(info["bbox"]).intersects(clip)
                      and pymupdf.Rect(info["bbox"]).width > 40 and pymupdf.Rect(info["bbox"]).height > 40)
    if diagonal >= 4 or images:
        return "geometry"
    return "table/rules" if rules > 2 else "text"


def batch_numbers(work_dir, wanted):
    found = sorted(p.stem.split("-")[1] for p in (retypeset_dir(work_dir) / "batches").glob("batch-*.json"))
    return [n for n in found if not wanted or n in {w.zfill(2) for w in wanted}]


def prompt(args):
    base = retypeset_dir(Path(args.work_dir).resolve())
    n = args.batch.zfill(2)
    print(PROMPT.format(batch=base / "batches" / f"batch-{n}.json", out=base / "out" / f"batch-{n}.json"))


# ── checks ────────────────────────────────────────────────────────────────────────────────────────────

MATH = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
CJK = re.compile(r"[㐀-鿿]")


def normalise(text):
    return text.replace("–", "-").replace("−", "-").replace(" ", " ")


def math_parts(text):
    return sorted(re.sub(r"\s+", "", a or b) for a, b in MATH.findall(text or ""))


def full_text(result):
    options = result.get("options") or {}
    return "\n".join([result.get("question") or ""] + [options.get(k, "") for k in "ABCD"])


def render_html(items, with_images=None):
    """Write a page that renders each (id, latex) with LatexDraft + MathJax as on the site."""
    lib = FRONTEND / "js"
    body = json.dumps(items, ensure_ascii=False)
    images = json.dumps(with_images or {}, ensure_ascii=False)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{(FRONTEND / 'css' / 'style.css').as_uri()}">
<style>body{{background:#fff;font-family:-apple-system,'PingFang HK',sans-serif}}
.row{{display:flex;gap:16px;border-bottom:2px solid #999;padding:8px;width:1400px}}
.row>div{{width:680px}} .src img{{max-width:680px}} .tag{{font:12px monospace;color:#c00}}</style>
<script>window.MathJax={{tex:{{inlineMath:[['\\\\(','\\\\)']],displayMath:[['\\\\[','\\\\]']],processEscapes:false,
mtextFontInherit:true,packages:{{'[-]':['noundefined'],'[+]':['textmacros','text']}},
macros:{{boldsymbol:['\\\\mathbf{{#1}}',1],bm:['\\\\mathbf{{#1}}',1],cis:'\\\\operatorname{{cis}}',shaded:['{{#1}}',1]}}}},
svg:{{fontCache:'global'}},startup:{{typeset:false}}}};</script>
<script src="{(lib / 'lib' / 'mathjax' / 'tex-svg.js').as_uri()}"></script>
<script src="{(lib / 'utils' / 'latex-draft.js').as_uri()}"></script></head><body><div id="root"></div>
<script>
window.ITEMS={body}; window.SOURCES={images};
window.renderAll=async()=>{{
  const out={{}}; const root=document.getElementById('root');
  for (const it of window.ITEMS) {{
    const row=document.createElement('div'); row.className='row'; row.id='r'+it.id;
    const r=LatexDraft.render(it.latex);
    const src=window.SOURCES[it.id];
    row.innerHTML=(src?'<div class="src"><div class="tag">'+it.id+'</div><img src="'+src+'"></div>':'')+
      '<div class="out">'+r.html.split('/api/images/').join(it.media)+'</div>';
    root.appendChild(row); out[it.id]={{unknown:r.unknown}};
  }}
  await MathJax.typesetPromise([root]);
  for (const it of window.ITEMS) {{
    const row=document.getElementById('r'+it.id);
    out[it.id].merror=row.querySelectorAll('[data-mml-node="merror"]').length;
    out[it.id].errors=[...row.querySelectorAll('[data-mml-node="merror"]')].map(e=>e.getAttribute('data-mjx-error')||'');
  }}
  return out;
}};
</script></body></html>"""


def run_page(html_path, screenshots=None):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            # The installed Playwright package may expect another browser build than the one downloaded.
            shells = sorted(Path.home().glob("Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell"))
            if not shells:
                raise
            browser = p.chromium.launch(executable_path=str(shells[-1]))
        page = browser.new_page(viewport={"width": 1450, "height": 900})
        page.goto(html_path.as_uri())
        page.wait_for_function("window.MathJax && MathJax.typesetPromise")
        result = page.evaluate("window.renderAll()")
        if screenshots:
            page.wait_for_load_state("networkidle")
            for item_id, path in screenshots.items():
                page.locator(f"#r{item_id}").screenshot(path=str(path))
        browser.close()
    return result


def load_batch(base, n):
    rows = json.loads((base / "batches" / f"batch-{n}.json").read_text("utf-8"))
    out_path = base / "out" / f"batch-{n}.json"
    results = json.loads(out_path.read_text("utf-8")) if out_path.exists() else None
    return rows, results


def compose(row, result):
    """The LaTeX the site will show for this row (grid rows get their grid image appended)."""
    text = full_text(result)
    if result.get("category") == "grid" and row.get("grid_image"):
        text += "\n\n\\includegraphics[width=0.6\\linewidth]{" + Path(row["grid_image"]).name + "}"
    return text


def check(args):
    base = retypeset_dir(Path(args.work_dir).resolve())
    report = {}
    for n in batch_numbers(args.work_dir, args.batches):
        rows, results = load_batch(base, n)
        if results is None:
            print(f"batch-{n}: no output yet")
            continue
        problems, flags = {}, {}
        if [(r["key"], r["language"]) for r in rows] != [(r.get("key"), r.get("language")) for r in results]:
            report[n] = {"fatal": "rows do not match the batch (order, keys or languages)"}
            print(f"batch-{n}: FATAL rows do not match the batch")
            continue
        typeset = []
        for i, (row, result) in enumerate(zip(rows, results)):
            rid = f"{i:02d}"
            p, f = problems.setdefault(rid, []), flags.setdefault(rid, [])
            category = result.get("category")
            if category not in ("text", "table", "grid", "figure"):
                p.append(f"bad category {category!r}")
                continue
            if category == "grid" and not row.get("grid_image"):
                p.append("grid without a grid crop")
            if result.get("confidence") == "low":
                f.append("low confidence: " + (result.get("notes") or ""))
            if category == "figure":
                if row["kind_hint"] != "geometry":
                    f.append(f"figure but hint {row['kind_hint']}")
                continue
            if row["kind_hint"] == "geometry" and category != "grid":
                f.append(f"{category} but hint geometry")
            question = result.get("question") or ""
            if not question.strip():
                p.append("empty question")
            if re.search(r"(?<!\\)\$", full_text(result)):
                p.append("bare $ (use \\( \\) for math, \\$ for dollars)")
            if re.search(r"(?<!\\)%", full_text(result)):
                p.append("unescaped %")
            if "~" in full_text(result):
                p.append("~ (use the ∼ character)")
            options = result.get("options")
            if row["mcq"]:
                if not isinstance(options, dict) or any(not (options.get(k) or "").strip() for k in "ABCD"):
                    p.append("multiple choice needs four options")
            elif options:
                p.append("options on a non-MC row")
            source = normalise(row["pdf_text"])
            # The question number: glyphs of pictured formulas can come before it in the text layer.
            source = re.sub(r"(?m)^\s*\d{1,2}\s*[.．](?=\s|$)", "", source, count=1)
            produced = normalise(full_text(result))
            missing = [num for num in set(NUMBER.findall(source)) if num not in produced]
            if missing:
                p.append("numbers missing: " + " ".join(sorted(missing)))
            src_cjk, out_cjk = "".join(CJK.findall(source)), "".join(CJK.findall(produced))
            if src_cjk:
                ratio = SequenceMatcher(None, src_cjk, out_cjk, autojunk=False).ratio()
                if ratio < 0.9:
                    p.append(f"Chinese text differs from the PDF (similarity {ratio:.2f})")
                elif ratio < 0.97:
                    f.append(f"Chinese similarity {ratio:.2f}")
            if row.get("docx_latex"):
                want = set(math_parts(row["docx_latex"]))
                got = set(math_parts(full_text(result)))
                if want - got:
                    f.append("formulas differ from Word: " + " | ".join(sorted(want - got))[:200])
            typeset.append({"id": rid, "latex": compose(row, result), "media": Path(row["image"]).parent.as_uri() + "/"})
        # The two language versions of a question must carry the same mathematics.
        by_key = {}
        for i, (row, result) in enumerate(zip(rows, results)):
            if result.get("category") != "figure":
                by_key.setdefault(row["key"], []).append((f"{i:02d}", math_parts(full_text(result))))
        for key, versions in by_key.items():
            if len(versions) == 2 and versions[0][1] != versions[1][1]:
                for rid, _ in versions:
                    flags[rid].append("formulas differ between zh-HK and en")
        if typeset:
            page = base / "check" / f"batch-{n}.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(render_html(typeset), encoding="utf-8")
            for rid, outcome in run_page(page).items():
                if outcome["merror"]:
                    problems[rid].append("MathJax error: " + "; ".join(outcome["errors"]))
                if outcome["unknown"]:
                    problems[rid].append("unknown commands: " + " ".join(outcome["unknown"]))
        entries = {}
        for i, (row, result) in enumerate(zip(rows, results)):
            rid = f"{i:02d}"
            entries[f"{row['key']} {row['language']}"] = {
                "category": result.get("category"), "problems": problems.get(rid, []), "flags": flags.get(rid, [])}
        report[n] = entries
        bad = sum(1 for e in entries.values() if e["problems"])
        flagged = sum(1 for e in entries.values() if e["flags"] and not e["problems"])
        print(f"batch-{n}: {len(entries)} rows, {bad} failing, {flagged} flagged")
    path = base / "check-report.json"
    old = json.loads(path.read_text("utf-8")) if path.exists() else {}
    old.update(report)
    path.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")


def review(args):
    base = retypeset_dir(Path(args.work_dir).resolve())
    for n in batch_numbers(args.work_dir, args.batches):
        rows, results = load_batch(base, n)
        if results is None:
            continue
        items, sources, shots = [], {}, {}
        folder = base / "review" / f"batch-{n}"
        folder.mkdir(parents=True, exist_ok=True)
        for i, (row, result) in enumerate(zip(rows, results)):
            if result.get("category") == "figure":
                continue
            rid = f"{i:02d}"
            items.append({"id": rid, "latex": compose(row, result), "media": Path(row["image"]).parent.as_uri() + "/"})
            sources[rid] = Path(row["image"]).as_uri()
            shots[rid] = folder / f"{rid}-{row['key']}-{row['language']}.png"
        if items:
            page = folder / "review.html"
            page.write_text(render_html(items, sources), encoding="utf-8")
            run_page(page, shots)
        print(f"batch-{n}: {len(items)} comparisons in {folder}")


def merge(args):
    base = retypeset_dir(Path(args.work_dir).resolve())
    report = json.loads((base / "check-report.json").read_text("utf-8"))
    merged = {}
    for n in batch_numbers(args.work_dir, []):
        rows, results = load_batch(base, n)
        if results is None or n not in report or "fatal" in report[n]:
            continue
        passed = {}
        for row, result in zip(rows, results):
            entry = report[n].get(f"{row['key']} {row['language']}", {})
            problems = entry.get("problems") and f"{row['key']} {row['language']}" not in CHECKED_BY_EYE
            if problems or result.get("category") == "figure" or row["key"] in FORCE_FIGURE:
                passed[row["key"]] = None
                continue
            if passed.get(row["key"], {}) is not None:
                passed.setdefault(row["key"], {})[row["language"]] = {
                    "category": result["category"],
                    "question": result["question"],
                    "options": result.get("options"),
                }
        # Both languages of a question are retypeset together, or neither is.
        merged.update({key: value for key, value in passed.items() if value and len(value) == 2})
    Path(args.out).write_text(json.dumps(merged, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{sum(len(v) for v in merged.values())} rows retypeset in {args.out}")


def main():
    from import_consolidation import MAC_SOFFICE

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "prompt", "check", "review", "merge"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--work-dir", required=True)
        if name == "prepare":
            cmd.add_argument("--pdf-dir", required=True)
            cmd.add_argument("--src", required=True)
            cmd.add_argument("--soffice", default=MAC_SOFFICE if MAC_SOFFICE.is_file() else "soffice")
        elif name == "prompt":
            cmd.add_argument("batch")
        elif name in ("check", "review"):
            cmd.add_argument("batches", nargs="*")
        else:
            cmd.add_argument("--out", required=True)
    args = parser.parse_args()
    {"prepare": prepare, "prompt": prompt, "check": check, "review": review, "merge": merge}[args.command](args)


if __name__ == "__main__":
    main()
