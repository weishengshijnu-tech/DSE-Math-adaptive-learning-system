"""
初中（中一至中三）HKDSE 類型題目導入 —— 流水線入口。

階段（逐步執行，每步可單獨重跑）:
  extract   docx → data/junior/Jxx.raw.json（公式 → LaTeX，圖片導出，題 / 解答切塊）
  (subagent) DeepSeek 子代理把 Jxx.raw.json 規範化為 data/junior/Jxx.questions.json（見 docs/初中題冊導入.md）
  validate  檢查規範化結果（選擇題 4 項 + A–D 答案、LaTeX 括號配對、題數對齊）
  import    把 Jxx.questions.json 寫入 user_questions（見本文件下方 import 部分）

用法:
    cd backend
    python import_junior_docs.py extract [--src DIR] [--only 1 10]
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT_SRC = ("/Users/wade/PC/2025-2026下学期/DSE-高中 copy/DSE高中CORE-Pearson(GIS)/"
               "03DSE資源/DSE 初中课题专项训练")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "junior")
MEDIA_DIR = os.path.join(DATA_DIR, "media")

QNUM_RE = re.compile(r"^\s*(\d+)\.(\s|$)")
MCQ_HEADER = "多項選擇題"


def _find(src, kind, n):
    """Junior_DSE_01c-2025.docx / Junior_DSE_Sol_01c-2025.docx"""
    pref = f"Junior_DSE_{'Sol_' if kind == 'sol' else ''}{n:02d}c-"
    for f in os.listdir(src):
        if f.startswith(pref) and f.endswith(".docx") and not f.startswith("~$"):
            return os.path.join(src, f)
    raise FileNotFoundError(pref)


def _clean_text(t):
    return re.sub(r"[ \t]+\n", "\n", t).rstrip()


_IMG_PREFIX = re.compile(r"^(\[\[IMG:[^\]]+\]\]\s*)+")


def _strip_img(t):
    return _IMG_PREFIX.sub("", t)


def split_questions(paras):
    """題冊段落 → (標題, 重點行, 題塊列表)。"""
    title, key_points, blocks = "", [], []
    section, cur, pending = "open", None, []   # pending = 空段落裡尚未歸屬的文本框備註
    seen_first_q = False
    for p in paras:
        text = p["text"].strip()
        if not title and text.startswith("課題"):
            title = text
            continue
        if text.startswith(MCQ_HEADER):
            section = "mcq"
            cur = None
            pending = list(p["notes"])
            continue
        m = QNUM_RE.match(_strip_img(p["text"]))
        if m and (seen_first_q or text):
            seen_first_q = True
            cur = {"num": int(m.group(1)), "section": section, "lines": [], "tables": [], "images": [],
                   "notes_inside": [], "notes_leading": list(pending), "notes_trailing": []}
            blocks.append(cur)
            pending = []
        if cur is None:
            if text and text != "重點" and not text.startswith("HKDSE"):
                key_points.append(_clean_text(p["text"]))
            if not text:
                pending.extend(p["notes"])
            continue
        if not text and not p["images"] and "table" not in p:
            # 空段落：備註既是上一題的 trailing，也是下一題的 leading
            if p["notes"]:
                cur["notes_trailing"].extend(p["notes"])
                pending = list(p["notes"])
            continue
        pending = []
        cur["lines"].append(_clean_text(p["text"]))
        if "table" in p:
            cur["tables"].append(p["table"])
        cur["images"].extend(p["images"])
        cur["notes_inside"].extend(p["notes"])
    ones = [i for i, b in enumerate(blocks) if b["num"] == 1]
    if len(ones) > 1:                 # 「重點」裡的編號例子（1. 2. 3.）不是題目：只保留最後一個「1.」起的序列
        dropped = blocks[:ones[-1]]
        key_points.extend("\n".join(b["lines"]) for b in dropped)
        blocks = blocks[ones[-1]:]
    for b in blocks:
        lead = [t for t in b["notes_leading"] if t.startswith("~")]
        inside = [t for t in b["notes_inside"] if t.startswith("~")]
        src = (lead[-1] if lead else (inside[0] if inside else "")).lstrip("~").strip()
        b["source"] = src or None
        b["is_new"] = any(t.strip() == "新題目" for t in b["notes_leading"] + b["notes_inside"])
        m = re.search(r"(\d{4})", src)
        b["exam_year"] = int(m.group(1)) if m else None
        m = re.search(r"卷([一二])", src)
        b["paper"] = m.group(1) if m else None
    return title, key_points, blocks


def split_solutions(paras):
    section, cur, blocks = "open", None, []
    for p in paras:
        text = p["text"].strip()
        if text.startswith("課題") or text.startswith("建議題解") or not (text or p["images"]):
            continue
        if text.startswith(MCQ_HEADER):
            section, cur = "mcq", None
            continue
        m = QNUM_RE.match(_strip_img(p["text"]))
        if m:
            cur = {"num": int(m.group(1)), "section": section, "lines": [], "images": []}
            blocks.append(cur)
        if cur is None:
            continue
        cur["lines"].append(_clean_text(p["text"]))
        cur["images"].extend(p["images"])
    return blocks


def cmd_extract(args):
    from tools.docx_extract import extract
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(MEDIA_DIR, exist_ok=True)
    for n in args.only or range(1, 17):
        code = f"J-{n:02d}"
        qpath, spath = _find(args.src, "q", n), _find(args.src, "sol", n)
        qparas, qwarn, qf = extract(qpath, MEDIA_DIR, f"j{n:02d}q")
        sparas, swarn, sf = extract(spath, MEDIA_DIR, f"j{n:02d}s")
        title, key_points, qblocks = split_questions(qparas)
        sblocks = split_solutions(sparas)
        out = {
            "topic": code,
            "title": title,
            "source_files": [os.path.basename(qpath), os.path.basename(spath)],
            "key_points": key_points,
            "questions": qblocks,
            "solutions": sblocks,
            "warnings": qwarn + swarn,
            "formula_count": qf + sf,
        }
        with open(os.path.join(DATA_DIR, f"J{n:02d}.raw.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        nopen = sum(1 for b in qblocks if b["section"] == "open")
        nmcq = len(qblocks) - nopen
        bad = sum(1 for w in out["warnings"] if "parse error" in w or "no Equation" in w)
        print(f"{code} {title!r}: 非選擇題 {nopen}、選擇題 {nmcq}、解答塊 {len(sblocks)}、"
              f"公式 {out['formula_count']}（未能解析 {bad}）、圖 {sum(len(b['images']) for b in qblocks)}")


SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
PDF_DIR = os.path.join(DATA_DIR, "pdf")


def _docx_to_pdf(docx, out_dir):
    import subprocess, shutil
    os.makedirs(out_dir, exist_ok=True)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(docx))[0] + ".pdf")
    if not os.path.exists(pdf):
        subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", out_dir, docx],
                       capture_output=True, check=True)
    return pdf


def _layout(pdf):
    """pdftotext -bbox-layout → 每頁 {w,h,lines:[(xMin,yMin,xMax,yMax,text)]}。"""
    import subprocess
    xml = subprocess.run(["pdftotext", "-bbox-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    pages, cur, line = [], None, None
    for ln in xml.splitlines():
        m = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', ln)
        if m:
            cur = {"w": float(m.group(1)), "h": float(m.group(2)), "lines": []}
            pages.append(cur)
            continue
        m = re.search(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)"', ln)
        if m:
            line = [float(g) for g in m.groups()] + [""]
            cur["lines"].append(line)
            continue
        m = re.search(r'<word [^>]*>(.*?)</word>', ln)
        if m and line is not None:
            line[4] += m.group(1) + " "
    return pages


def _question_anchors(pages):
    anchors = []
    for pi, pg in enumerate(pages, 1):
        for x0, y0, x1, y1, t in pg["lines"]:
            m = re.match(r"(\d+)\.\s", t + " ")
            if m and x0 < 0.2 * pg["w"] and y0 > 0.06 * pg["h"]:
                anchors.append((pi, int(m.group(1)), y0))
    return anchors


def _has_figure(blk):
    """圖形的文字框標籤（A、B、52°…）出現在本題之前／之內；來源行以「~」開頭、「新題目」不算。"""
    return any(not (n.startswith("~") or n.strip() == "新題目")
               for n in blk["notes_leading"] + blk["notes_inside"])


def _main_cluster(bw, gap=45):
    """墨跡二值圖 → 取墨量最大的連續塊（先按行、再按列以 gap 分割），剔除答題框、鄰題殘片。"""
    import numpy as np
    a = np.asarray(bw) > 0
    def best(profile):
        idx = np.flatnonzero(profile)
        if idx.size == 0:
            return None
        groups, st = [], idx[0]
        for p, q in zip(idx, idx[1:]):
            if q - p > gap:
                groups.append((st, p)); st = q
        groups.append((st, idx[-1]))
        return max(groups, key=lambda g: profile[g[0]:g[1] + 1].sum())
    r = best(a.sum(axis=1))
    if r is None:
        return None
    a2 = a[r[0]:r[1] + 1]
    c = best(a2.sum(axis=0))
    if c is None:
        return None
    return (int(c[0]), int(r[0]), int(c[1]) + 1, int(r[1]) + 1)


def cmd_figures(args):
    """把每題右欄的幾何圖從 PDF 渲染裁剪為 PNG（Word 圖形是向量形狀＋文字框標籤，無法直接導出）。
    正文行（起於左欄）整行塗白，剩下的墨跡即圖形（含圖內標籤）。"""
    import subprocess
    from PIL import Image, ImageDraw
    os.makedirs(MEDIA_DIR, exist_ok=True)
    for n in args.only or range(1, 17):
        raw_path = os.path.join(DATA_DIR, f"J{n:02d}.raw.json")
        raw = json.load(open(raw_path, encoding="utf-8"))
        pdf = _docx_to_pdf(_find(args.src, "q", n), PDF_DIR)
        pages = _layout(pdf)
        anchors = _question_anchors(pages)
        want = [b["num"] for b in raw["questions"]]
        seq, i = [], 0
        for a in anchors:
            if i < len(want) and a[1] == want[i]:
                seq.append(a); i += 1
        if len(seq) != len(want):
            print(f"J-{n:02d}: 題號對齊失敗 {len(seq)}/{len(want)}，跳過（待人工）")
            continue
        pages_dir = os.path.join(PDF_DIR, f"J{n:02d}_pages")
        os.makedirs(pages_dir, exist_ok=True)
        subprocess.run(["pdftoppm", "-r", "200", "-png", pdf, os.path.join(pages_dir, "p")], check=True)
        files = sorted(os.listdir(pages_dir))
        imgs = {}
        def page_img(pi):
            if pi not in imgs:
                f = [x for x in files if re.search(r"-0*%d\.png$" % pi, x)][0]
                im = Image.open(os.path.join(pages_dir, f)).convert("L")
                pg, sc = pages[pi - 1], im.width / pages[pi - 1]["w"]
                d = ImageDraw.Draw(im)
                for x0, y0, x1, y1, t in pg["lines"]:
                    if x0 < 0.35 * pg["w"]:            # 正文行
                        d.rectangle([int(x0 * sc) - 3, int(y0 * sc) - 2, int(x1 * sc) + 3, int(y1 * sc) + 2], fill=255)
                imgs[pi] = (im, sc)
            return imgs[pi]
        found = 0
        for k, (page, num, y) in enumerate(seq):
            blk = raw["questions"][k]
            blk.pop("figure", None)
            if not _has_figure(blk):
                if blk["images"]:                  # 題冊直接嵌入的位圖
                    blk["figure"] = blk["images"][0]
                continue
            im, sc = page_img(page)
            ph, pw = pages[page - 1]["h"], pages[page - 1]["w"]
            nxt = seq[k + 1] if k + 1 < len(seq) else None
            y1 = (nxt[2] - 4) if nxt and nxt[0] == page else ph * 0.90
            # 圖常在題幹行之上一點（錨點在上一段）：上界取 y-30
            box = (int(0.45 * pw * sc), int(max(0.09 * ph, y - 30) * sc), im.width - int(0.03 * pw * sc), int(min(y1, ph * 0.90) * sc))
            if box[3] <= box[1]:
                continue
            crop = im.crop(box)
            bw = crop.point(lambda v: 255 if v < 200 else 0)
            bbox = _main_cluster(bw)
            if not bbox or (bbox[2] - bbox[0]) < 60 or (bbox[3] - bbox[1]) < 60:
                continue
            pad = 12
            bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(crop.width, bbox[2] + pad), min(crop.height, bbox[3] + pad))
            name = f"j{n:02d}_q{num:02d}.png"
            crop.crop(bbox).save(os.path.join(MEDIA_DIR, name), optimize=True)
            raw["questions"][k]["figure"] = name
            found += 1
        json.dump(raw, open(raw_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"J-{n:02d}: {len(want)} 題，裁出 {found} 張圖")


DIFFICULTIES = {"easy", "moderate", "demanding", "very_demanding"}


def _latex_problems(t):
    probs = []
    if t.count("\\(") != t.count("\\)"):
        probs.append("\\( \\) 不配對")
    for seg in re.findall(r"\\\((.*?)\\\)", t, flags=re.S):
        d = 0
        for ch in re.sub(r"\\[{}]", "", seg):
            d += (ch == "{") - (ch == "}")
            if d < 0:
                break
        if d != 0:
            probs.append("大括號不配對: " + seg[:40])
            break
    if re.search(r"(?<!\\)\$", t):
        probs.append("未轉義的 $")
    return probs


def validate_topic(n):
    raw = json.load(open(os.path.join(DATA_DIR, f"J{n:02d}.raw.json"), encoding="utf-8"))
    path = os.path.join(DATA_DIR, f"J{n:02d}.questions.json")
    if not os.path.exists(path):
        return ["缺少 " + os.path.basename(path)], {}
    out = json.load(open(path, encoding="utf-8"))
    errs, stat = [], {"mcq": 0, "open": 0, "review": 0}
    want = [b["num"] for b in raw["questions"]]
    got = [q.get("num") for q in out.get("questions", [])]
    if want != got:
        errs.append(f"題號不一致: raw {len(want)} 題 vs 輸出 {len(got)} 題")
    for q in out.get("questions", []):
        tag = f"Q{q.get('num')}"
        k = q.get("kind")
        if k not in ("mcq", "open"):
            errs.append(f"{tag}: kind 非法"); continue
        stat[k] += 1
        review = q.get("needs_review") or []
        stat["review"] += bool(review)
        if not (q.get("stem") or "").strip():
            errs.append(f"{tag}: stem 為空")
        if k == "mcq":
            o = q.get("options") or {}
            if sorted(o) != list("ABCD") or not all(str(v).strip() for v in o.values()):
                errs.append(f"{tag}: 選項不是完整的 A–D")
            if q.get("answer") not in list("ABCD") and "answer" not in review:
                errs.append(f"{tag}: 缺答案且未標 needs_review")
        else:
            if not (q.get("reference_answer") or "").strip():
                errs.append(f"{tag}: open 題缺 reference_answer")
        if q.get("difficulty_level") not in DIFFICULTIES:
            errs.append(f"{tag}: difficulty_level 非法")
        text = " ".join(str(x) for x in [q.get("stem"), q.get("solution"), q.get("reference_answer"),
                                         *(q.get("options") or {}).values(),
                                         *(p.get("text", "") for p in q.get("parts") or [])] if x)
        for p in _latex_problems(text):
            errs.append(f"{tag}: {p}")
        if "[[FORMULA?]]" in text and "formula" not in review:
            errs.append(f"{tag}: 有 [[FORMULA?]] 但未標 needs_review:formula")
    return errs, stat


def cmd_validate(args):
    bad = 0
    for n in args.only or range(1, 17):
        errs, stat = validate_topic(n)
        print(f"J-{n:02d}: {'OK' if not errs else str(len(errs)) + ' 個問題'} {stat}")
        for e in errs[:30]:
            print("   -", e)
        bad += bool(errs)
    sys.exit(1 if bad else 0)


SOURCE_LABEL = "DSE初中專項"


def _topic_note(code):
    from knowledge_graph import KNOWLEDGE_GRAPH
    for t in KNOWLEDGE_GRAPH:
        if t["code"] == code:
            return t.get("note") or ""
    return ""


def convert_question(n, q, upload_dir, topic_note, copy_files=True):
    """規範化題 → {"fields", "data", "problems"}。"""
    import shutil
    code = f"J-{n:02d}"
    stem = (q.get("stem") or "").strip()
    parts = q.get("parts") or []
    files, problems = [], []
    question = stem
    for p in parts:
        question += f"\n{p.get('label', '')} {p.get('text', '')}".rstrip()
    fig = q.get("figure")
    if fig:
        src = os.path.join(MEDIA_DIR, fig)
        name = "jdse_" + fig
        if os.path.isfile(src):
            if copy_files:
                shutil.copyfile(src, os.path.join(upload_dir, name))
            files.append(name)
            question += f"\n\\includegraphics[width=0.6\\linewidth]{{{name}}}"
        else:
            problems.append(f"缺圖 {fig}")
    def _inline_img(m):
        name = "jdse_" + m.group(1)
        src = os.path.join(MEDIA_DIR, m.group(1))
        if not os.path.isfile(src):
            problems.append(f"缺圖 {m.group(1)}")
            return m.group(0)
        if copy_files:
            shutil.copyfile(src, os.path.join(upload_dir, name))
        files.append(name)
        return f"\\includegraphics[width=0.5\\linewidth]{{{name}}}"
    img_re = re.compile(r"\[\[IMG:([^\]]+)\]\]")
    question = img_re.sub(_inline_img, question)
    if q.get("options"):
        q = dict(q, options={k: img_re.sub(_inline_img, v) for k, v in q["options"].items()})
    review = list(q.get("needs_review") or [])
    level = q["difficulty_level"]
    data = {
        "format": "latex",
        "question_kind": q["kind"],
        "question": question,
        "solution": q.get("solution") or "",
        "knowledge_code": code,
        "difficulty": level,
        "difficulty_level": level,
        "question_number": f"Q{q['num']}",
        "exam_year": str(q["exam_year"]) if q.get("exam_year") else None,
        "source_exam": q.get("source_exam"),
        "source_id": f"JDSE-J{n:02d}-{q['num']:02d}",
        "is_new_2025": bool(q.get("is_new")),
        "topic_note": topic_note,
        "paper": q.get("paper"),
        "marks": q.get("marks"),
        "needs_review": review,
    }
    if parts:
        data["sub_parts"] = parts
    if q["kind"] == "mcq":
        data["options"] = q["options"]
        data["correct_answer"] = q["answer"]
        data["hkdse_trap"] = ""
    else:
        data["correct_answer"] = "\u2713"
        data["reference_answer"] = q["reference_answer"]
    bad = ({"formula", "answer", "answer_inferred"} if q["kind"] == "mcq" else {"formula"}) | {"figure_data", "figure_missing"}
    fields = {
        "knowledge_code": code,
        "exam_year": data["exam_year"],
        "question_number": f"Q{q['num']}",
        "source_label": SOURCE_LABEL,
        "question_type": "真題",
        "difficulty_level": level,
        "language": "zh-HK",
        "pair_key": f"JDSE-J{n:02d}-{q['num']:02d}",
        "image_filenames": json.dumps(files, ensure_ascii=False) if files else None,
        "is_parsed": True,
        "is_approved": not problems and not (bad & set(review)),
    }
    return {"fields": fields, "data": data, "problems": problems}


def cmd_import(args):
    import tempfile, shutil, datetime
    from config import Config
    topics = args.only or range(1, 17)
    converted, skipped = [], []
    upload_dir = tempfile.mkdtemp(prefix="jdse_dry_") if args.dry_run else Config.UPLOAD_FOLDER
    os.makedirs(upload_dir, exist_ok=True)
    for n in topics:
        errs, _ = validate_topic(n)
        if errs:
            skipped.append((n, f"驗證未通過（{len(errs)} 個問題），先跑 validate"))
            continue
        out = json.load(open(os.path.join(DATA_DIR, f"J{n:02d}.questions.json"), encoding="utf-8"))
        note = _topic_note(f"J-{n:02d}")
        for q in out["questions"]:
            converted.append(convert_question(n, q, upload_dir, note, copy_files=not args.dry_run))
    by = {}
    for c in converted:
        k = c["fields"]["knowledge_code"]
        d = by.setdefault(k, {"mcq": 0, "open": 0, "approved": 0, "pending": 0, "figs": 0})
        d[c["data"]["question_kind"]] += 1
        d["approved" if c["fields"]["is_approved"] else "pending"] += 1
        d["figs"] += bool(c["fields"]["image_filenames"])
    for k, d in sorted(by.items()):
        print(k, d)
    for n, why in skipped:
        print(f"J-{n:02d} 跳過：{why}")
    if args.dry_run:
        shutil.rmtree(upload_dir, ignore_errors=True)
        print(f"[dry-run] 共 {len(converted)} 題，未寫庫")
        return
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dse_math.db")
    bak = db_path + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M") + "-pre-junior"
    if os.path.exists(db_path) and not os.path.exists(bak):
        shutil.copyfile(db_path, bak)
        print("已備份 →", bak)
    from app import app, db, _pending_review_owner_id
    from models import UserQuestion
    created = updated = 0
    with app.app_context():
        owner_id = _pending_review_owner_id() or 1
        existing = {(uq.pair_key, uq.language): uq for uq in UserQuestion.query.filter_by(source_label=SOURCE_LABEL).all()}
        for c in converted:
            f, data = c["fields"], c["data"]
            raw = json.dumps(data, ensure_ascii=False)
            uq = existing.get((f["pair_key"], f["language"]))
            if uq is None:
                db.session.add(UserQuestion(student_id=owner_id, raw_ai_json=raw, **f))
                created += 1
            else:
                uq.raw_ai_json = raw
                for k, v in f.items():
                    setattr(uq, k, v)
                updated += 1
        db.session.commit()
    print(f"新增 {created}、更新 {updated}（owner={owner_id}）")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--src", default=DEFAULT_SRC)
    e.add_argument("--only", type=int, nargs="*")
    f = sub.add_parser("figures")
    f.add_argument("--src", default=DEFAULT_SRC)
    f.add_argument("--only", type=int, nargs="*")
    v = sub.add_parser("validate")
    v.add_argument("--only", type=int, nargs="*")
    i = sub.add_parser("import")
    i.add_argument("--only", type=int, nargs="*")
    i.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    {"extract": cmd_extract, "figures": cmd_figures, "validate": cmd_validate, "import": cmd_import}[args.cmd](args)


if __name__ == "__main__":
    main()
