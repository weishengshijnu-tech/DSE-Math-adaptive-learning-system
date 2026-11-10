"""
Import DSE Paper 2 (MCQ) past-paper questions from the "DSE 統一題庫" macOS app.

Source (read-only): <custom-bank>/questions.json + <custom-bank>/attachments/
  default: ~/Library/Application Support/DSEUnifiedBank/custom-bank

Usage:
    cd backend
    python import_unified_bank.py --dry-run [--report report.md]   # parse + check, writes nothing
    python import_unified_bank.py [--report report.md]               # import into DATABASE_URL

The questions keep their LaTeX source (raw_ai_json.format = "latex"); the frontend renders
them with MathJax. Figures are copied into UPLOAD_FOLDER; TikZ pictures are compiled once to
SVG (xelatex -no-pdf → dvisvgm). Re-running updates existing rows instead of duplicating them.

--dry-run never imports app (importing app runs the startup migrations against the database);
duplicate detection then reads the database through a read-only sqlite connection.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SOURCE_LABEL = "DSE統一題庫"
DEFAULT_SOURCE = os.path.expanduser("~/Library/Application Support/DSEUnifiedBank/custom-bank")

# 外部題庫 69 項受控知識點（簡體）→ 本系統知識點編碼；按主考點（首項）定 knowledge_code
SOURCE_KP_TO_CODE = {
    # A-01 多項式與因式定理
    "多项式运算与展开": "A-01", "余式定理与因式定理": "A-01", "因式分解": "A-01", "代数分式与恒等式": "A-01",
    # A-02 一元二次方程
    "二次方程与判别式": "A-02", "韦达定理": "A-02", "配方法": "A-02", "二次函数与图像": "A-02", "二次不等式": "A-02",
    # A-03 數列
    "等差数列": "A-03", "等比数列": "A-03", "数列求和": "A-03", "递推数列": "A-03",
    # A-04 指數與對數
    "指数定律": "A-04", "指数函数与对数": "A-04", "对数方程": "A-04", "根式与无理数": "A-04",
    # A-05 數與近似
    "近似值与误差": "A-05", "进制与位值": "A-05",
    # A-06 一次方程與不等式
    "一元一次方程": "A-06", "一元一次不等式": "A-06", "联立二元一次方程": "A-06", "主项变换": "A-06",
    # A-07 線性規劃
    "线性规划": "A-07",
    # A-08 百分法、率與比及變分
    "百分法": "A-08", "率与比": "A-08", "正变与反变": "A-08", "利息与折旧": "A-08",
    # A-09 複數
    "复数运算": "A-09",
    # G-01 / G-02 坐標幾何
    "坐标几何：直线": "G-01", "坐标几何：圆": "G-02", "坐标几何：直线与圆": "G-02",
    # G-03 三角
    "三角比": "G-03", "三角恒等式与化简": "G-03", "勾股定理": "G-03", "方位角": "G-03", "余弦公式": "G-03",
    "正弦公式": "G-03", "三角方程": "G-03", "三角形面积与Heron公式": "G-03", "二面角": "G-03",
    "平面与直线的夹角": "G-03",
    # G-05 三角形與多邊形
    "三角形基本性质": "G-05", "全等三角形": "G-05", "相似三角形": "G-05", "多边形内角和外角和": "G-05",
    "内心与外心": "G-05", "垂心与中线": "G-05",
    # G-06 圓的基本性質
    "圆的基本性质": "G-06", "圆的切线": "G-06", "圆内接四边形": "G-06", "四点共圆": "G-06",
    # G-07 軌跡與極坐標
    "轨迹": "G-07", "极坐标": "G-07",
    # G-08 變換與對稱
    "变换与对称": "G-08", "函数图像变换": "G-08",
    # S / P 統計與概率
    "统计图表": "S-01", "集中趋势": "S-02", "离差度量": "S-03", "数据变换对统计量的影响": "S-03",
    "古典概率": "P-01", "条件概率与独立事件": "P-01", "排列与组合": "P-01", "期望值": "P-01",
    # M-01 度量
    "立体图形面积与体积": "M-01", "弧长与扇形面积": "M-01", "相似立体与缩放": "M-01",
    "相似图形面积体积比": "M-01", "平面图形面积与周长": "M-01",
}

LEVEL_MAP = {"1": "easy", "2a": "moderate", "2b": "demanding", "3": "very_demanding"}
LANG_MAP = {"chi": "zh-HK", "eng": "en"}

TIKZ_PREAMBLE = r"""\documentclass[border=4pt]{standalone}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\def\pgfsysdriver{pgfsys-dvisvgm.def}
\usepackage{tikz}
\usetikzlibrary{calc,shapes,arrows,arrows.meta,positioning,patterns}
\usepackage{color,xcolor}
\usepackage{xeCJK}
\setCJKmainfont{PingFang SC}
\begin{document}
"""

OPTIONS_RE = re.compile(r"\\begin\{enumerate\}\[label=\\Alph\*\.\]([\s\S]*?)\\end\{enumerate\}")
TIKZ_RE = re.compile(r"\\begin\{tikzpicture\}[\s\S]*?\\end\{tikzpicture\}")
GRAPHICS_RE = re.compile(r"\\includegraphics(\[[^\]]*\])?\{([^{}]+)\}")
NUMBER_PREFIX_RE = re.compile(r"^\s*\d+\.\s*\\quad\s*")
SVG_WIDTH_RE = re.compile(r"<svg[^>]*\swidth='([\d.]+)pt'")


class ImportSkip(Exception):
    """A source question that cannot be imported (reason goes into the report)."""


def is_paper2_dse(q):
    return q.get("paperType") == "卷二" and str(q.get("difficultyBasis") or "").startswith("答对率")


def split_options(text):
    """Stem + A–D from the last \\begin{enumerate}[label=\\Alph*.] block; the question-number prefix is dropped."""
    blocks = list(OPTIONS_RE.finditer(text))
    if not blocks:
        raise ImportSkip("找不到 A–D 選項列表")
    last = blocks[-1]
    items = [x.strip() for x in re.split(r"\\item\b", last.group(1))[1:]]
    if len(items) != 4 or not all(items):
        raise ImportSkip(f"選項數量為 {len(items)}，不是 4 個非空選項")
    stem = NUMBER_PREFIX_RE.sub("", text[:last.start()]).rstrip()
    tail = text[last.end():].strip()
    if tail:
        stem += "\n\n" + tail
    return stem, dict(zip("ABCD", items))


def compile_tikz(source, svg_path):
    """TikZ picture → SVG (xelatex -no-pdf + dvisvgm --no-fonts). Returns an error string or None."""
    env = dict(os.environ)
    env["PATH"] = "/Library/TeX/texbin:" + env.get("PATH", "")
    with tempfile.TemporaryDirectory(prefix="dseu_tikz_") as tmp:
        with open(os.path.join(tmp, "fig.tex"), "w", encoding="utf-8") as f:
            f.write(TIKZ_PREAMBLE + source + "\n\\end{document}\n")
        try:
            r = subprocess.run(["xelatex", "-no-pdf", "-interaction=nonstopmode", "-halt-on-error", "fig.tex"],
                               cwd=tmp, env=env, capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not os.path.exists(os.path.join(tmp, "fig.xdv")):
                errors = [ln for ln in (r.stdout or "").splitlines() if ln.startswith("!")]
                return "xelatex 失敗：" + (errors[0] if errors else "見編譯日誌")
            r = subprocess.run(["dvisvgm", "--no-fonts", "-o", svg_path, "fig.xdv"],
                               cwd=tmp, env=env, capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not os.path.exists(svg_path):
                return "dvisvgm 失敗：" + (r.stderr or "").strip()[-300:]
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"{type(e).__name__}: {e}"
    return None


def _svg_width_fraction(svg_path):
    """Display width relative to a ~400pt line, so small figures are not blown up."""
    try:
        with open(svg_path, encoding="utf-8") as f:
            m = SVG_WIDTH_RE.search(f.read(2000))
        return max(0.25, min(0.9, float(m.group(1)) / 400.0)) if m else 0.5
    except OSError:
        return 0.5


def _safe_name(src_id, rel):
    return "dseu_" + re.sub(r"[^A-Za-z0-9._-]", "_", f"{src_id}_{rel.replace('/', '_')}")


def localize_figures(text, src_id, attachments_dir, upload_dir, compile_fn, files, problems):
    """Copy \\includegraphics files into upload_dir and compile TikZ to SVG; rewrite the references."""
    def graphics(m):
        rel = m.group(2).strip()
        src = os.path.join(attachments_dir, rel)
        if not os.path.isfile(src):
            problems.append(f"缺圖片 {rel}")
            return m.group(0)
        name = _safe_name(src_id, rel)
        dest = os.path.join(upload_dir, name)
        if not os.path.exists(dest):
            shutil.copyfile(src, dest)
        files.append(name)
        return f"\\includegraphics{m.group(1) or ''}{{{name}}}"

    text = GRAPHICS_RE.sub(graphics, text)

    def tikz(m):
        n = sum(1 for f in files if "_tikz" in f) + 1
        digest = hashlib.md5(m.group(0).encode("utf-8")).hexdigest()[:8]
        name = _safe_name(src_id, f"tikz{n}_{digest}.svg")
        dest = os.path.join(upload_dir, name)
        if not os.path.exists(dest):
            err = compile_fn(m.group(0), dest)
            if err:
                problems.append(f"TikZ 編譯失敗：{err}")
                return m.group(0)
        files.append(name)
        return f"\\includegraphics[width={_svg_width_fraction(dest):.2f}\\linewidth]{{{name}}}"

    return TIKZ_RE.sub(tikz, text)


def _correct_rate(tags):
    for t in tags or []:
        m = re.match(r"答对率[:：]\s*(\d+)%", str(t))
        if m:
            return int(m.group(1))
    return None


def convert(q, attachments_dir, upload_dir, compile_fn=compile_tikz):
    """
    One source record → importable dict. Raises ImportSkip when the question cannot be used.
    Result keys: fields (UserQuestion columns), data (raw_ai_json), problems (non-fatal issues).
    """
    src_id = q["id"]
    lang = LANG_MAP.get(q.get("language"))
    if lang is None:
        raise ImportSkip(f"未知語言 {q.get('language')!r}")
    if q.get("correctAnswer") not in ("A", "B", "C", "D"):
        raise ImportSkip(f"答案不是 A–D：{q.get('correctAnswer')!r}")
    kps = list(q.get("knowledgePoints") or [])
    code = next((SOURCE_KP_TO_CODE[k] for k in kps if k in SOURCE_KP_TO_CODE), None)
    if code is None:
        raise ImportSkip(f"知識點無法映射：{kps}")
    m = re.match(r"DSE-(\d{4})-P2-Q(\d+)", src_id)
    if not m:
        raise ImportSkip("題號格式不是 DSE-年份-P2-Q題號")
    year, num = m.group(1), int(m.group(2))

    stem, options = split_options(q.get("questionText") or "")
    files, problems = [], []
    stem = localize_figures(stem, src_id, attachments_dir, upload_dir, compile_fn, files, problems)
    options = {k: localize_figures(v, src_id, attachments_dir, upload_dir, compile_fn, files, problems)
               for k, v in options.items()}
    solution = localize_figures(q.get("solutionText") or "", src_id, attachments_dir, upload_dir,
                                compile_fn, files, problems)
    level = LEVEL_MAP.get(str(q.get("difficulty") or ""), "moderate")

    data = {
        "format": "latex",
        "question": stem,
        "options": options,
        "correct_answer": q["correctAnswer"],
        "hkdse_trap": "",
        "solution": solution,
        "knowledge_code": code,
        "difficulty": level,
        "difficulty_level": level,
        "question_number": f"Q{num}",
        "exam_year": year,
        "hk_correct_rate": _correct_rate(q.get("tags")),
        "source_id": src_id,
        "source_knowledge_points": kps,
    }
    fields = {
        "knowledge_code": code,
        "exam_year": year,
        "question_number": f"Q{num}",
        "source_label": SOURCE_LABEL,
        "question_type": "真題",
        "difficulty_level": level,
        "language": lang,
        "pair_key": f"DSE-{year}-P2-Q{num:02d}",
        "image_filenames": json.dumps(files, ensure_ascii=False) if files else None,
        "is_parsed": True,
        # 有 TikZ 編不出來或缺圖的題先不上架，老師補圖後再審
        "is_approved": not problems,
    }
    return {"fields": fields, "data": data, "problems": problems}


def _question_int(qn):
    m = re.search(r"\d+", str(qn or ""))
    return int(m.group(0)) if m else None


def find_existing_duplicates(rows, imported_keys):
    """Language-neutral 真題 already in the bank with the same year + question number as an imported one."""
    out = []
    for row in rows:
        key = (str(row["exam_year"] or ""), _question_int(row["question_number"]))
        if key in imported_keys:
            out.append(row)
    return out


def _readonly_existing_rows(db_uri):
    """Existing language-neutral 真題 via a read-only sqlite connection (dry-run must not touch the DB)."""
    if not db_uri.startswith("sqlite:///"):
        return None
    path = db_uri[len("sqlite:///"):]
    if not os.path.exists(path):
        return []
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(user_questions)")}
        lang_filter = "AND language IS NULL" if "language" in cols else ""
        return [dict(r) for r in con.execute(
            "SELECT id, exam_year, question_number, source_label, is_approved FROM user_questions "
            f"WHERE question_type = '真題' {lang_filter}"
        )]
    finally:
        con.close()


def load_source(source_dir):
    with open(os.path.join(source_dir, "questions.json"), encoding="utf-8") as f:
        records = json.load(f)
    return [q for q in records if is_paper2_dse(q)]


def write_report(path, converted, skipped, problems, duplicates, dry_run, created=0, updated=0):
    by_code = Counter(c["fields"]["knowledge_code"] for c in converted if c["fields"]["language"] == "zh-HK")
    lines = [
        f"# DSE 統一題庫導入報告（{'預演，未寫入' if dry_run else '已導入'}）",
        "",
        f"- 卷二來源記錄：{len(converted) + len(skipped)}；可導入：{len(converted)}；跳過：{len(skipped)}",
        f"- 有問題（先不上架）：{len(problems)}",
    ]
    if not dry_run:
        lines.append(f"- 新增：{created}；更新：{updated}")
    lines += ["", "## 各知識點題數（中文版）", "", "| 知識點 | 題數 |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_code.items())]
    if skipped:
        lines += ["", "## 跳過", ""] + [f"- `{sid}`：{why}" for sid, why in skipped]
    if problems:
        lines += ["", "## 有問題（is_approved=False）", ""] + [f"- `{sid}`：{'；'.join(p)}" for sid, p in problems]
    lines += ["", "## 題庫中已有的疑似重複真題", ""]
    if duplicates is None:
        lines.append("（非 SQLite 數據庫，未檢查）")
    elif not duplicates:
        lines.append("無。")
    else:
        lines += [
            "以下題目沒有語言標記，年份與題號和導入題相同（未區分卷一／卷二，請人工確認）。",
            "確認重複後可下架，避免與導入版在同一會話裡同時被選中：",
            "",
            "| id | 年份 | 題號 | 來源 | 已審核 |",
            "|---|---|---|---|---|",
        ]
        lines += [f"| `{d['id']}` | {d['exam_year']} | {d['question_number']} | {d['source_label'] or ''} | "
                  f"{'是' if d['is_approved'] else '否'} |" for d in duplicates]
        ids = ", ".join(f"'{d['id']}'" for d in duplicates)
        lines += ["", "一鍵下架（SQLite）：", "", "```sql",
                  f"UPDATE user_questions SET is_approved = 0 WHERE id IN ({ids});", "```"]
    text = "\n".join(lines) + "\n"
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return text


def run(source_dir=DEFAULT_SOURCE, dry_run=False, report_path=None, compile_fn=compile_tikz):
    from config import Config  # safe: reads env only, no database access

    attachments = os.path.join(source_dir, "attachments")
    records = load_source(source_dir)
    upload_dir = tempfile.mkdtemp(prefix="dseu_dryrun_") if dry_run else Config.UPLOAD_FOLDER
    os.makedirs(upload_dir, exist_ok=True)

    converted, skipped, problems = [], [], []
    for q in records:
        try:
            c = convert(q, attachments, upload_dir, compile_fn)
        except ImportSkip as e:
            skipped.append((q.get("id"), str(e)))
            continue
        converted.append(c)
        if c["problems"]:
            problems.append((q["id"], c["problems"]))

    imported_keys = {(c["fields"]["exam_year"], _question_int(c["fields"]["question_number"])) for c in converted}

    if dry_run:
        rows = _readonly_existing_rows(Config.SQLALCHEMY_DATABASE_URI)
        duplicates = None if rows is None else find_existing_duplicates(rows, imported_keys)
        shutil.rmtree(upload_dir, ignore_errors=True)
        return write_report(report_path, converted, skipped, problems, duplicates, dry_run=True)

    from app import app, db, _pending_review_owner_id, rescale_b_from_correct_rate  # runs startup migrations on the target DB
    from models import UserQuestion

    created = updated = 0
    with app.app_context():
        owner_id = _pending_review_owner_id() or 1
        existing = {
            (uq.pair_key, uq.language): uq
            for uq in UserQuestion.query.filter_by(source_label=SOURCE_LABEL).all()
        }
        for c in converted:
            f, data = c["fields"], c["data"]
            uq = existing.get((f["pair_key"], f["language"]))
            raw = json.dumps(data, ensure_ascii=False)
            if uq is None:
                uq = UserQuestion(student_id=owner_id, raw_ai_json=raw, **f)
                db.session.add(uq)
                created += 1
            else:
                uq.raw_ai_json = raw
                for k, v in f.items():
                    setattr(uq, k, v)
                updated += 1
        db.session.commit()
        # each question's own anchor b from its territory-wide correct rate (level labels unchanged)
        rescale_b_from_correct_rate()
        rows = [
            {"id": str(uq.id), "exam_year": uq.exam_year, "question_number": uq.question_number,
             "source_label": uq.source_label, "is_approved": uq.is_approved}
            for uq in UserQuestion.query.filter(UserQuestion.question_type == "真題",
                                                UserQuestion.language.is_(None)).all()
        ]
    duplicates = find_existing_duplicates(rows, imported_keys)
    return write_report(report_path, converted, skipped, problems, duplicates, dry_run=False,
                        created=created, updated=updated)


def main():
    ap = argparse.ArgumentParser(description="Import DSE Paper 2 MCQs from the DSE 統一題庫 app")
    ap.add_argument("--source", default=DEFAULT_SOURCE, help="custom-bank directory (questions.json + attachments/)")
    ap.add_argument("--dry-run", action="store_true", help="parse and check only; write nothing")
    ap.add_argument("--report", help="write the markdown report to this file")
    args = ap.parse_args()
    print(run(args.source, dry_run=args.dry_run, report_path=args.report))


if __name__ == "__main__":
    main()
