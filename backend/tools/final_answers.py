"""Final answers for the open (self-graded) questions of 初中 360 強化練習.

An open question is graded by the student against a reference answer. The bank had only the worked
solution, so the final answer is taken from it by subagents, batch by batch:

    python -m tools.final_answers export --work-dir <dir>      batches of questions to read
    python -m tools.final_answers prompt --work-dir <dir> NN   the instructions for batch NN
    python -m tools.final_answers check  --work-dir <dir>      format, rendering and number checks
    python -m tools.final_answers merge  --work-dir <dir>      → data/final_answers_360.json
    python -m tools.final_answers apply                        write them into the database

The data file is also read by import_consolidation.apply_bank, so importing again keeps the answers.
"""

import argparse
import json
from pathlib import Path
import re
import sqlite3

BACKEND = Path(__file__).resolve().parents[1]
DATA = BACKEND / "data" / "final_answers_360.json"
MODULE = "初中 360 強化練習"
TEXT_KEYS, IMAGE_KEYS = 50, 15
IMAGE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
NUMBER = re.compile(r"\d+(?:\.\d+)?")

PROMPT = """You are extracting FINAL ANSWERS from worked solutions of a Hong Kong junior-secondary maths
workbook (中學數學新思維 360° 強化練習) for a web question bank. Students answer an open question on
paper, then see the final answer first and the worked solution after it, and mark themselves right or
wrong. The final answer must let them check their result at a glance. Accuracy matters more than speed.

Input: {batch} — a JSON list of rows. Each row is one question in one language (zh-HK or en); the two
language versions of a question are adjacent and share a "key". For each row:
- "question": the question as LaTeX, or null when it is only a picture.
- "question_images": paths of question pictures (open them with the Read tool when "question" is null
  and you need to know what the sub-parts ask).
- "solution": the worked solution as LaTeX text, or null when it is only a picture.
- "solution_images": paths of solution pictures. When "solution" is null, OPEN EVERY ONE with the Read
  tool: the answer must come from what is printed there.

For each row write "answer":
1. Only the final result(s), copied from the solution, never recomputed or guessed: values, simplified
   expressions, coordinates, the conclusion of a yes/no question ("是，…" / "Yes, …"), the factorised
   form, the solved equation, and so on. Keep units. No working steps.
2. Sub-parts: one line per part, labelled as in the question: "(a) …", "(b)(i) …". Separate lines with
   a blank line.
3. Questions that only ask to show/prove something: zh-HK "（證明題，見解析）", en "(Proof: see the
   solution.)". Parts that ask to draw/plot/construct: "（見解析中的圖）" / "(See the figure in the
   solution.)". A part with both a drawing and a value gives the value.
4. Write in the row's language: Chinese words for zh-HK (和、及、或), English for en. Each row's answer
   comes ONLY from that row's own solution: the two language versions of a key often use DIFFERENT
   numbers (a cost of 54 dollars in one, 120 dollars in the other), so never copy an answer across languages.
5. Every mathematical expression, even a single number with a variable (x = 13), goes in \\( ... \\).
   Never use $...$. A dollar sign in text is \\$ ; a percent sign is \\% . The similarity sign is ∼.
   Degrees: \\(45^\\circ\\). Allowed text commands: \\textbf, \\underline, \\quad. Everything else in math.
6. If the solution is unclear, cut off at an edge of the picture, or does not reach a final result,
   set "confidence": "low" and explain in "notes". Never fill in a value you cannot see printed, even
   when you could work it out (a midpoint, a total): leave it out and mark the row low-confidence.
7. A multiple-part answer key such as "(a) 13 (b) 43" printed in the solution counts as the answer.

Write {out} (create the folder if needed) as a JSON list with one object per input row, same order:
{{"key": ..., "language": ..., "answer": "...", "confidence": "high" or "low", "notes": ""}}
Write ONLY that file. Do not create scripts or any other file, and do not touch the database.
When done, reply with one line: rows written, how many low-confidence, how many images you opened.
"""


def connect():
    return sqlite3.connect(BACKEND / "dse_math.db")


def open_rows():
    """Open questions of the module: (key, language, data)."""
    with connect() as db:
        rows = db.execute("SELECT pair_key, language, raw_ai_json FROM user_questions WHERE source_label = ?",
                          (MODULE,)).fetchall()
    out = []
    for key, language, raw in rows:
        data = json.loads(raw)
        if data.get("question_kind") == "open":
            out.append((key, language, data))
    return out


def is_picture(text):
    """Text that is nothing but pictures (and the English 'from the Chinese edition' label)."""
    rest = IMAGE.sub("", text or "").replace("Worked solution from the Chinese edition.", "")
    return not rest.strip()


def key_order(key):
    parts = re.split(r"(\d+)", key)
    return [int(p) if p.isdigit() else p for p in parts]


def export(args):
    work = Path(args.work_dir)
    (work / "batches").mkdir(parents=True, exist_ok=True)
    uploads = BACKEND / "uploads"
    by_key = {}
    for key, language, data in open_rows():
        question, solution = data.get("question", ""), data.get("solution", "")
        by_key.setdefault(key, []).append({
            "key": key,
            "language": language,
            "question": None if is_picture(question) else question,
            "question_images": [str(uploads / n) for n in IMAGE.findall(question)],
            "solution": None if is_picture(solution) else solution,
            "solution_images": [str(uploads / n) for n in IMAGE.findall(solution)],
        })
    text_keys, image_keys = [], []
    for key in sorted(by_key, key=key_order):
        rows = sorted(by_key[key], key=lambda r: r["language"] != "zh-HK")
        (image_keys if any(r["solution"] is None for r in rows) else text_keys).append(rows)
    batches = ([sum(text_keys[i:i + TEXT_KEYS], []) for i in range(0, len(text_keys), TEXT_KEYS)]
               + [sum(image_keys[i:i + IMAGE_KEYS], []) for i in range(0, len(image_keys), IMAGE_KEYS)])
    for old in (work / "batches").glob("batch-*.json"):
        old.unlink()
    for n, batch in enumerate(batches, 1):
        (work / "batches" / f"batch-{n:03d}.json").write_text(json.dumps(batch, ensure_ascii=False, indent=1), "utf-8")
    rows = sum(len(b) for b in batches)
    print(f"{rows} rows, {len(by_key)} questions: {len(text_keys)} with text solutions "
          f"({-(-len(text_keys) // TEXT_KEYS)} batches), {len(image_keys)} with picture solutions "
          f"({-(-len(image_keys) // IMAGE_KEYS)} batches)")


def batch_names(work, wanted):
    names = sorted(p.stem.split("-")[1] for p in (work / "batches").glob("batch-*.json"))
    return [n for n in names if not wanted or n in {f"{int(w):03d}" for w in wanted}]


def prompt(args):
    work = Path(args.work_dir).resolve()
    n = f"{int(args.batch):03d}"
    print(PROMPT.format(batch=work / "batches" / f"batch-{n}.json", out=work / "out" / f"batch-{n}.json"))


def numbers(text):
    # Digit groups are often spaced (89 919, 0.009 12) or thin-spaced in LaTeX (89\,919).
    joined = re.sub(r"(?<=\d)(?:\s|\\,|\\ |~)+(?=\d{3}\b|\d{2}\b)", "", text or "")
    return set(NUMBER.findall(joined))


def check(args):
    from tools.mif2e_retypeset import render_html, run_page

    work = Path(args.work_dir).resolve()
    report, items = {}, []
    for n in batch_names(work, args.batches):
        rows = json.loads((work / "batches" / f"batch-{n}.json").read_text("utf-8"))
        out = work / "out" / f"batch-{n}.json"
        if not out.exists():
            continue
        try:
            results = json.loads(out.read_text("utf-8"))
        except json.JSONDecodeError as error:
            report[n] = {"fatal": f"not JSON: {error}"}
            continue
        if [(r["key"], r["language"]) for r in rows] != [(r.get("key"), r.get("language")) for r in results]:
            report[n] = {"fatal": "rows do not match the batch"}
            continue
        entries = {}
        for row, result in zip(rows, results):
            answer = result.get("answer") or ""
            problems, flags = [], []
            if not answer.strip():
                problems.append("empty answer")
            if re.search(r"(?<!\\)\$", answer):
                problems.append("bare $")
            if re.search(r"(?<!\\)%", answer):
                problems.append("unescaped %")
            if "~" in answer:
                problems.append("~ is a space; use ∼")
            if row["solution"]:
                # A value in the answer that is nowhere in the text solution was not copied from it.
                stray = numbers(answer) - numbers(row["solution"]) - numbers(row["question"]) - {"1", "2", "3"}
                if stray:
                    problems.append("numbers not in the solution: " + " ".join(sorted(stray)))
            if result.get("confidence") == "low":
                flags.append("low confidence: " + (result.get("notes") or ""))
            entries[f"{row['key']} {row['language']}"] = {"problems": problems, "flags": flags}
            items.append({"id": f"{n}|{row['key']}|{row['language']}", "latex": answer, "media": ""})
        # The two languages of a question must give the same mathematics.
        pairs = {}
        for row, result in zip(rows, results):
            pairs.setdefault(row["key"], []).append(numbers(result.get("answer")))
        for key, sets in pairs.items():
            if len(sets) == 2 and sets[0] != sets[1]:
                for lang in ("zh-HK", "en"):
                    entry = entries.get(f"{key} {lang}")
                    if entry is not None:
                        entry["flags"].append("numbers differ between zh-HK and en")
        report[n] = entries
    if items:
        page = work / "render-check.html"
        page.write_text(render_html(items), "utf-8")
        rendered = run_page(page)
        for item in items:
            n, key, lang = item["id"].split("|")
            got = rendered.get(item["id"], {})
            if got.get("unknown"):
                report[n][f"{key} {lang}"]["problems"].append("unknown commands: " + ", ".join(got["unknown"]))
            if got.get("merror"):
                report[n][f"{key} {lang}"]["problems"].append("MathJax error: " + "; ".join(got.get("errors", [])))
    (work / "check-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    for n, entries in sorted(report.items()):
        if "fatal" in entries:
            print(f"batch-{n}: FATAL {entries['fatal']}")
            continue
        failing = sum(1 for e in entries.values() if e["problems"])
        flagged = sum(1 for e in entries.values() if e["flags"])
        print(f"batch-{n}: {len(entries)} rows, {failing} failing, {flagged} flagged")


def merge(args):
    work = Path(args.work_dir).resolve()
    report = json.loads((work / "check-report.json").read_text("utf-8"))
    accepted = set(args.accept or [])
    merged = json.loads(DATA.read_text("utf-8")) if DATA.exists() else {}
    added = 0
    for n in batch_names(work, []):
        entries = report.get(n)
        out = work / "out" / f"batch-{n}.json"
        if not entries or "fatal" in entries or not out.exists():
            continue
        for result in json.loads(out.read_text("utf-8")):
            name = f"{result['key']} {result['language']}"
            if entries[name]["problems"] and name not in accepted:
                continue
            merged.setdefault(result["key"], {})[result["language"]] = result["answer"].strip()
            added += 1
    DATA.write_text(json.dumps(merged, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
    print(f"{added} answers merged; {sum(len(v) for v in merged.values())} in {DATA}")


def apply(args):
    answers = json.loads(DATA.read_text("utf-8"))
    database = Path(args.database) if args.database else BACKEND / "dse_math.db"
    changed = 0
    with sqlite3.connect(database) as db:
        rows = db.execute("SELECT id, pair_key, language, raw_ai_json FROM user_questions WHERE source_label = ?",
                          (MODULE,)).fetchall()
        for identifier, key, language, raw in rows:
            answer = answers.get(key, {}).get(language)
            data = json.loads(raw)
            if not answer or data.get("question_kind") != "open" or data.get("reference_answer") == answer:
                continue
            data["reference_answer"] = answer
            db.execute("UPDATE user_questions SET raw_ai_json = ? WHERE id = ?",
                       (json.dumps(data, ensure_ascii=False), identifier))
            changed += 1
    print(f"{changed} rows given their final answer in {database}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("export", "prompt", "check", "merge"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--work-dir", required=True)
        if name == "prompt":
            cmd.add_argument("batch")
        if name == "check":
            cmd.add_argument("batches", nargs="*")
        if name == "merge":
            cmd.add_argument("--accept", nargs="*", help="'KEY LANG' rows whose problems were checked by eye")
    cmd = sub.add_parser("apply")
    cmd.add_argument("--database", help="Default: dse_math.db")
    args = parser.parse_args()
    {"export": export, "prompt": prompt, "check": check, "merge": merge, "apply": apply}[args.command](args)


if __name__ == "__main__":
    main()
