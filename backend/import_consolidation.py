"""Import the local bilingual Math Smart Consolidation Exercise bank.

Requires LibreOffice (soffice), PyMuPDF and Pillow. Use --apply to write the configured database.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import tempfile
from uuid import NAMESPACE_URL, uuid5

import pymupdf

from consolidation_catalog import CHAPTERS, MODULE
from tools.consolidation_extract import choice_keys, question_clips, render_clips, solution_clips

LANGUAGES = {"c": "zh-HK", "e": "en"}
MAC_SOFFICE = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
MAC_DATALESS = 0x40000000
# Two chapter 9 level badges overlap the first line in the Word-to-PDF layout.
# Retain the original diagram and remaining lines, and transcribe the obscured text.
OVERLAPPED_STEMS = {
    (3, 19): r"19. In the figure, \(L_1 \parallel L_2\).",
    (3, 36): r"36. In the figure, \(C\) is a point lying on \(AB\) such that \(\angle AOC = \angle OBC\).",
}


def source_stem(chapter, lang):
    return f"MS{chapter['volume']}_conex{chapter['chapter']:02d}_{lang}"


def convert_sources(source_dir, work_dir, soffice):
    source_files = {file.stem: file for file in source_dir.rglob("*.doc")}
    files = []
    for chapter in CHAPTERS:
        for lang in LANGUAGES:
            stem = source_stem(chapter, lang)
            for name in (stem, stem + "_sol"):
                source = source_files.get(name)
                copy = source_files.get(name + " - Copy")
                # macOS File Provider advertises a file size for nondownloaded placeholders.
                readable = next((path for path in (source, copy) if path and path.stat().st_size
                                 and not getattr(path.stat(), "st_flags", 0) & MAC_DATALESS), None)
                if readable:
                    files.append((name, readable))
    for ext, folder in (("pdf", "localpdf"), ("docx", "docx")):
        output = work_dir / folder
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="consolidation-lo-") as tmp:
            profile = Path(tmp) / "profile"
            paths = []
            for stem, original in files:
                if (output / (stem + "." + ext)).exists():
                    continue
                if stem != original.stem:
                    target = Path(tmp) / (stem + ".doc")
                    copyfile(original, target)
                    paths.append(target)
                else:
                    paths.append(original)
            if paths:
                subprocess.run([soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless",
                                "--convert-to", ext, "--outdir", output, *paths], check=True)


def save_media(asset_dir, owner, payload):
    # Teacher image edits and deletions act on filenames, so each record owns its files.
    digest = sha256(owner.encode("utf-8"))
    digest.update(payload)
    name = f"consolidation-{digest.hexdigest()[:24]}.webp"
    dest = asset_dir / name
    if not dest.exists():
        with tempfile.NamedTemporaryFile(dir=asset_dir, delete=False) as tmp:
            tmp.write(payload)
        os.replace(tmp.name, dest)
    return name


def save_image(asset_dir, owner, rendered):
    payload, width = rendered
    name = save_media(asset_dir, owner, payload)
    return name, r"\includegraphics[width=" + f"{min(width / 1.35, 700):.0f}px" + "]{" + name + "}"


def extract_chapter(job):
    chapter, lang, work_dir, asset_dir = job
    chapter_code = chapter["code"]
    stem = source_stem(chapter, lang)
    pdf_path = work_dir / "localpdf" / (stem + ".pdf")
    docx_path = work_dir / "docx" / (stem + ".docx")
    detail_path = pdf_path.with_name(stem + "_sol.pdf")
    report = {"file": stem + ".doc", "chapter": chapter_code, "language": LANGUAGES[lang]}
    if not pdf_path.is_file() or not docx_path.is_file():
        return [], {**report, "status": "source_unavailable"}
    with ExitStack() as stack:
        question_doc = stack.enter_context(pymupdf.open(pdf_path))
        solution_doc = stack.enter_context(pymupdf.open(detail_path)) if detail_path.is_file() else None
        exercises, gaps = question_clips(question_doc, chapter["chapter"])
        summary = solution_clips(question_doc, exercises, summary=True)
        detailed = solution_clips(solution_doc, exercises) if solution_doc else {}
        correct_keys = choice_keys(docx_path)
        mc_sections = defaultdict(set)
        for q in exercises:
            if q.mcq:
                mc_sections[q.section].add(q.number)
        # Never align choice keys by position if a whole section was skipped in the source conversion.
        keys = {}
        if len(correct_keys) == len(mc_sections):
            for (section, numbers), official in zip(mc_sections.items(), correct_keys):
                if numbers == official.keys():
                    keys.update({(section, number): answer for number, answer in official.items()})
        skipped, records = [], []
        for q in exercises:
            correct = keys.get(q.key) if q.mcq else "✓"
            if not correct:
                skipped.append((q.label, q.number, "unmatched choice key"))
                continue
            prefix = OVERLAPPED_STEMS.get(q.key) if stem == "MS3B_conex09_e" else None
            mask = None
            if prefix:
                page, box = q.clips[0]
                # The coordinate diagram starts to the right of this text in both questions.
                mask = page, pymupdf.Rect(box.x0, box.y0, 369, box.y0 + 22)
            stem_image = render_clips(question_doc, q.clips, mask=mask)
            solution = render_clips(solution_doc, detailed[q.key]) if q.key in detailed else None
            if not solution and q.key in summary and not q.mcq:
                solution = render_clips(question_doc, summary[q.key])
            if not stem_image:
                skipped.append((q.label, q.number, "missing question image"))
                continue
            key = f"{chapter_code}-S{q.section}-Q{q.number}"
            owner = f"{key}/{LANGUAGES[lang]}"
            qname, question = save_image(asset_dir, f"{owner}/question", stem_image)
            if prefix:
                question = prefix + "\n\n" + question
            solution_name, explanation = (save_image(asset_dir, f"{owner}/solution", solution)
                                          if solution else (None, correct if q.mcq else ""))
            display_number = f"{q.label} Q{q.number}"
            record = {
                "question": question,
                "options": dict.fromkeys("ABCD", "") if q.mcq else {},
                "question_kind": "mcq" if q.mcq else "open",
                "correct_answer": correct,
                "source": f"{chapter['volume']} · {display_number}",
                "source_file": report["file"],
                "format": "latex",
                "question_number": display_number,
                "solution": explanation,
                "difficulty": q.difficulty,
            }
            records.append({
                "key": key,
                "language": LANGUAGES[lang],
                "chapter": chapter_code,
                "files": [name for name in (qname, solution_name) if name],
                "solution_file": solution_name,
                "data": record,
            })
        return records, {**report, "status": "parsed" if exercises else "empty", "questions": len(exercises),
                         "importable": len(records), "mcq": sum(r["data"]["question_kind"] == "mcq" for r in records),
                         "missing_detailed_solutions": solution_doc is None, "gaps": gaps, "skipped": skipped}


def resolve_references(records, reports, asset_dir):
    reports_by_file = {report["file"]: report for report in reports}
    references = {(record["key"], record["language"]): record for record in records if record["solution_file"]}
    result = []
    for record in records:
        data = record["data"]
        if not data["solution"]:
            other_lang = "en" if record["language"] == "zh-HK" else "zh-HK"
            twin = references.get((record["key"], other_lang))
            report = reports_by_file[data["source_file"]]
            if not twin or twin["data"]["question_kind"] != "open" or twin["data"]["question_number"] != data["question_number"]:
                report["skipped"].append([data["question_number"], "missing reference"])
                report["importable"] -= 1
                continue
            label = "以下為原書英文版題解。" if other_lang == "en" else "Worked solution from the Chinese edition."
            original = twin["solution_file"]
            copy = save_media(asset_dir, f"{record['key']}/{record['language']}/solution", (asset_dir / original).read_bytes())
            data["solution"] = label + "\n\n" + twin["data"]["solution"].replace(original, copy)
            record["files"].append(copy)
            report.setdefault("other_language_references", []).append(data["question_number"])
        result.append(record)
    return result


def apply_bank(records, asset_dir):
    from app import app, db, _pending_review_owner_id
    from config import Config
    from models import DIFFICULTY_TO_B, UserQuestion

    uploads = Path(Config.UPLOAD_FOLDER)
    for name in {name for record in records for name in record["files"]}:
        dest = uploads / name
        if not dest.exists():
            payload = (asset_dir / name).read_bytes()
            with tempfile.NamedTemporaryFile(dir=uploads, delete=False) as tmp:
                tmp.write(payload)
            os.replace(tmp.name, dest)
    created = updated = 0
    with app.app_context():
        owner = _pending_review_owner_id() or 1
        existing = {(q.pair_key, q.language): q for q in UserQuestion.query.filter_by(source_label=MODULE)}
        # Final answers of open questions (tools/final_answers.py), shown before the worked solution.
        answers_file = Path(__file__).resolve().parent / "data" / "final_answers_360.json"
        answers = json.loads(answers_file.read_text(encoding="utf-8")) if answers_file.exists() else {}
        for record in records:
            data = record["data"]
            key, lang = record["key"], record["language"]
            answer = answers.get(key, {}).get(lang)
            if answer and data.get("question_kind") == "open":
                data = {**data, "reference_answer": answer}
            fields = {
                "raw_ai_json": json.dumps(data, ensure_ascii=False),
                "image_filenames": json.dumps(record["files"]),
                "knowledge_code": record["chapter"],
                "question_number": data["question_number"],
                "difficulty_level": data["difficulty"],
                "difficulty_b": DIFFICULTY_TO_B[data["difficulty"]],
            }
            question = existing.get((key, lang))
            if question is None:
                identifier = uuid5(NAMESPACE_URL, f"dse-math/consolidation/{key}/{lang}")
                db.session.add(UserQuestion(id=identifier, student_id=owner, pair_key=key, language=lang,
                                            source_label=MODULE, is_parsed=True, is_approved=True,
                                            question_type="模擬題", **fields))
                created += 1
            else:
                old_data = json.loads(question.raw_ai_json)
                if old_data.get("consolidation_review"):
                    continue
                if all(old_data.get(k) == v for k, v in data.items()) and all(
                    getattr(question, k) == v for k, v in fields.items() if k != "raw_ai_json"
                ):
                    continue
                for key, value in fields.items():
                    setattr(question, key, value)
                updated += 1
        db.session.commit()
    return created, updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, help="Consolidation Exercise source folder containing the original Word files")
    parser.add_argument("--work-dir", required=True, type=Path, help="Local conversion cache and import report directory")
    parser.add_argument("--soffice", default=MAC_SOFFICE if MAC_SOFFICE.is_file() else "soffice")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--apply", action="store_true", help="Write the configured question bank")
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()
    assets = work_dir / "media"
    assets.mkdir(parents=True, exist_ok=True)
    if args.src:
        convert_sources(args.src.resolve(), work_dir, args.soffice)
    records, reports = [], []
    jobs = [(chapter, lang, work_dir, assets) for chapter in CHAPTERS for lang in LANGUAGES]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for imported, report in pool.map(extract_chapter, jobs):
            records.extend(imported)
            reports.append(report)
            print(report["file"], report["status"], report.get("importable", 0), flush=True)
    records = resolve_references(records, reports, assets)
    if not records:
        parser.error("no validated questions extracted")
    if args.apply:
        created, updated = apply_bank(records, assets)
        print(f"Created {created}; updated {updated}")
    report = {"counts": dict(Counter(record["language"] for record in records)), "sources": reports}
    (work_dir / "import-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
