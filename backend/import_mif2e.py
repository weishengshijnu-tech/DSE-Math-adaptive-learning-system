"""Import 中學數學新思維（第二版）360° 強化練習 chapters the bank was missing.

2A ch. 1 相似三角形 → C2A-02 and 2B ch. 9 二元一次方程 → C2B-08, Chinese and English.

Questions are cropped from Word's own PDF export of each .doc (MathType equations only render
faithfully in Word), once at Letter size and once with 22-inch pages; tools.mif2e_pdf picks the
better crop per question. Solutions are the text of the Chinese _sol.doc, with MathType turned into
LaTeX; the English edition has no solutions file, so English rows carry the Chinese worked solution.
A solution that draws a graph is cropped instead from Word's PDF of the _sol.doc (<stem>c_sol.pdf in
--pdf-dir); without that PDF the question is skipped.

    python import_mif2e.py --pdf-dir <_word_pdf> --src <folder of the .doc files> --work-dir <cache>
    (add --apply to write the configured database)

--retypeset data/mif2e_retypeset.json swaps the cropped question for its LaTeX transcription where one
was made (tools/mif2e_retypeset.py); a "grid" question keeps its coordinate grid as a picture below the
text. The crop stays in the row's files, so importing again without the flag restores it.

Extraction needs olefile (MathType) and the database write needs the app's packages; when they live in
different environments, extract first, then run again with --from-records --apply in the app's one.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile

import pymupdf

from consolidation_catalog import MODULE
from import_consolidation import MAC_SOFFICE, apply_bank, save_image
from tools.consolidation_extract import render_clips
from tools.mif2e_pdf import locate_best
from tools.mif2e_retypeset import grid_crop
from tools.mif2e_solutions import rule_masks, solution_clips

# File prefix → (knowledge code, book, chapter, sections)
CHAPTERS = {"2A01": ("C2A-02", "2A", 1, 3), "2B09": ("C2B-08", "2B", 9, 4)}
LANGUAGES = {"c": "zh-HK", "e": "en"}
# Exercise block → (key part, zh label, en label, difficulty). The workbook grades blocks, not questions.
STAGES = {
    "easy": ("S1", "階段一", "Stage 1", "easy"),
    "moderate": ("S2", "階段二", "Stage 2", "moderate"),
    "demanding": ("TM", "延伸應用", "Try More", "demanding"),
    "mcq": ("MC", "多項選擇題", "Multiple Choice", "moderate"),
}
TABULAR = re.compile(r"\\begin\{tabular\}\{([a-z]+)\}\n(.*?)\n\\end\{tabular\}", re.S)
ENGLISH_LABEL = "Worked solution from the Chinese edition."


def files():
    for prefix, (code, book, chapter, sections) in CHAPTERS.items():
        for section in range(1, sections + 1):
            yield f"MIF2e_360_{prefix}_{section:02d}", code, book, f"{chapter}.{section}"


def convert_solutions(src, work_dir, soffice):
    """The _sol.doc files as .docx, which WordSource reads."""
    out = work_dir / "docx"
    out.mkdir(parents=True, exist_ok=True)
    missing = [src / f"{stem}c_sol.doc" for stem, *_ in files() if not (out / f"{stem}c_sol.docx").exists()]
    if missing:
        with tempfile.TemporaryDirectory(prefix="mif2e-lo-") as tmp:
            profile = Path(tmp) / "profile"
            subprocess.run([str(soffice), f"-env:UserInstallation={profile.as_uri()}", "--headless",
                            "--convert-to", "docx", "--outdir", str(out), *map(str, missing)], check=True)
    return out


def ruled(match):
    """Value tables get rules, as in the book."""
    columns, body = match[1], match[2]
    rows = [row.strip() for row in body.split("\\\\") if row.strip()]
    return ("\\begin{tabular}{|" + "|".join(columns) + "|}\\hline\n"
            + " \\\\ \\hline\n".join(rows) + " \\\\ \\hline\n\\end{tabular}")


def solution_text(item):
    text = TABULAR.sub(ruled, item.text)
    # An unescaped % starts a comment for the renderer and for MathJax, and ~ is a LaTeX space:
    # the similarity sign must be the ∼ character.
    return re.sub(r"(?<!\\)%", r"\\%", text).replace("~", "∼")


def extract(stem, code, book, section, pdf_dir, docx_dir, assets):
    from tools.mif2e_extract import split  # needs olefile, which --from-records does not

    solutions = split(docx_dir / f"{stem}c_sol.docx", solution=True)
    expected = [(s.difficulty, s.number) for s in solutions]
    sol_pdf = pdf_dir / f"{stem}c_sol.pdf"
    sol_doc = pymupdf.open(sol_pdf) if sol_pdf.is_file() else None
    sol_clips = solution_clips(sol_doc) if sol_doc else {}
    sol_masks = rule_masks(sol_doc) if sol_doc else []
    records, reports = [], []
    for lang, language in LANGUAGES.items():
        report = {"file": f"{stem}{lang}.doc", "chapter": code, "language": language, "skipped": []}
        reports.append(report)
        tall = pymupdf.open(pdf_dir / f"{stem}{lang}_tall.pdf")
        letter = pymupdf.open(pdf_dir / f"{stem}{lang}.pdf")
        located = locate_best(tall, letter)
        if [(item.level, item.number) for _, item in located] != expected:
            report["status"] = "question numbering does not match the solutions"
            continue
        for (doc, item), sol in zip(located, solutions):
            part, zh_stage, en_stage, difficulty = STAGES[item.level]
            stage = zh_stage if language == "zh-HK" else en_stage
            number = f"{section} {stage} Q{item.number}"
            drawn = None
            if sol.has_figure:
                # The worked solution draws a graph; its text alone would not be the book's answer.
                clips = sol_clips.get((item.level, item.number))
                drawn = render_clips(sol_doc, clips, mask=sol_masks) if clips else None
                if not drawn:
                    report["skipped"].append([number, "solution figure not available"])
                    continue
            correct = sol.answer_letter() if item.level == "mcq" else "✓"
            if not correct:
                report["skipped"].append([number, "no answer letter in the solution"])
                continue
            key = f"MIF2e-{book}-{section}-{part}-Q{item.number}"
            image = render_clips(doc, item.clips, mask=item.masks)
            if not image:
                report["skipped"].append([number, "empty question image"])
                continue
            name, question = save_image(assets, f"{key}/{language}/question", image)
            files = [name]
            grid, _ = grid_crop(doc, item)
            grid_file, grid_markup = save_image(assets, f"{key}/{language}/grid", grid) if grid else (None, None)
            if drawn:
                solution_name, solution = save_image(assets, f"{key}/{language}/solution", drawn)
                files.append(solution_name)
            else:
                solution_name, solution = None, solution_text(sol)
            if language == "en":
                solution = ENGLISH_LABEL + "\n\n" + solution
            records.append({
                "key": key,
                "language": language,
                "chapter": code,
                "files": files,
                "solution_file": solution_name,
                "grid_file": grid_file,
                "grid_markup": grid_markup,
                "data": {
                    "question": question,
                    "options": dict.fromkeys("ABCD", "") if item.level == "mcq" else {},
                    "question_kind": "mcq" if item.level == "mcq" else "open",
                    "correct_answer": correct,
                    "source": f"{book} · {number}",
                    "source_file": report["file"],
                    "format": "latex",
                    "question_number": number,
                    "solution": solution,
                    "difficulty": difficulty,
                },
            })
        report["status"] = "parsed"
        report["importable"] = sum(r["data"]["source_file"] == report["file"] for r in records)
    return records, reports


def use_retypeset(records, retypeset):
    """Question text from the transcriptions; returns how many rows changed."""
    used = 0
    for record in records:
        entry = retypeset.get(record["key"], {}).get(record["language"])
        if not entry:
            continue
        question = entry["question"]
        if entry["category"] == "grid":
            if not record.get("grid_markup"):
                raise SystemExit(f"{record['key']} {record['language']}: no grid crop; extract again")
            question += "\n\n" + record["grid_markup"]
            record["files"] = record["files"][:1] + [record["grid_file"]] + record["files"][1:]
        record["data"]["question"] = question
        if record["data"]["question_kind"] == "mcq":
            record["data"]["options"] = {letter: entry["options"][letter] for letter in "ABCD"}
        used += 1
    return used


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf-dir", type=Path,
                        help="Word PDF exports: <stem>.pdf (Letter) and <stem>_tall.pdf (22-inch pages)")
    parser.add_argument("--src", type=Path, help="Folder with the MIF2e_360_*_sol.doc files")
    parser.add_argument("--work-dir", required=True, type=Path, help="Conversion cache and import report")
    parser.add_argument("--soffice", default=MAC_SOFFICE if MAC_SOFFICE.is_file() else "soffice")
    parser.add_argument("--apply", action="store_true", help="Write the configured question bank")
    parser.add_argument("--from-records", action="store_true", help="Use the records of the last extraction")
    parser.add_argument("--retypeset", type=Path, help="Transcribed questions (data/mif2e_retypeset.json)")
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()
    assets = work_dir / "media"
    assets.mkdir(parents=True, exist_ok=True)
    saved = work_dir / "records.json"
    if args.from_records:
        records, reports = json.loads(saved.read_text(encoding="utf-8")), []
    else:
        if not (args.pdf_dir and args.src):
            parser.error("--pdf-dir and --src are needed to extract")
        docx_dir = convert_solutions(args.src.resolve(), work_dir, args.soffice)
        records, reports = [], []
        for stem, code, book, section in files():
            found, report = extract(stem, code, book, section, args.pdf_dir.resolve(), docx_dir, assets)
            records += found
            reports += report
            for r in report:
                print(r["file"], r["status"], r.get("importable", 0), f"skipped {len(r['skipped'])}", flush=True)
        saved.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    if not records:
        parser.error("no questions extracted")
    if args.retypeset:
        used = use_retypeset(records, json.loads(args.retypeset.read_text(encoding="utf-8")))
        print(f"Retypeset {used} questions from {args.retypeset}")
    if args.apply:
        created, updated = apply_bank(records, assets)
        print(f"Created {created}; updated {updated} ({MODULE})")
    counts = Counter((r["chapter"], r["language"]) for r in records)
    report = {"counts": {f"{c} {l}": n for (c, l), n in sorted(counts.items())}, "sources": reports}
    if reports:
        (work_dir / "import-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
