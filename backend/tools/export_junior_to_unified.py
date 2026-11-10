"""
把初中题册（JDSE-*，已上架）导出到「DSE 题库统一版」的 DSE 真题库（custom-bank/questions.json）。

- 幂等：先删掉库里所有 id 以 JDSE- 开头的题，再整批写入。
- 写之前备份 questions.json；图片复制到 custom-bank/attachments/<id>/。
- 用法：  ../.venv/bin/python tools/export_junior_to_unified.py [--dry-run]
- 运行前请先退出「DSE数学题库统一版」App（App 内存里有旧副本，保存时会覆盖）。
"""
import json
import os
import re
import shutil
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
DB = os.path.join(BACKEND, "dse_math.db")
UPLOADS = os.path.join(BACKEND, "uploads")
BANK = os.path.expanduser("~/Library/Application Support/DSEUnifiedBank/custom-bank")

sys.path.insert(0, BACKEND)
from knowledge_graph import KNOWLEDGE_GRAPH  # noqa: E402

TOPIC = {t["code"]: t["name"] for t in KNOWLEDGE_GRAPH if t.get("stage") == "junior"}
LEVEL = {"easy": ("简单", "1"), "moderate": ("中等", "2a"), "demanding": ("困难", "2b"), "very_demanding": ("极难", "3")}


def paras(s):
    """LaTeX 忽略裸换行：非空行之间改成空行（分段）。"""
    return "\n\n".join(l for l in (s or "").replace("\t", " ").split("\n") if l.strip())


def build(pk, j, image_files):
    code = j["knowledge_code"]
    kind = "选择题" if j["question_kind"] == "mcq" else "非选择题"
    year = j.get("exam_year") or "SP"          # 样本试卷没有年份
    diff_cn, diff_no = LEVEL.get(j.get("difficulty_level") or j.get("difficulty"), ("中等", "2a"))
    qnum = int(re.search(r"Q(\d+)", j["question_number"]).group(1))
    q = paras(j["question"])
    # 题图：\includegraphics{x.png} → {<id>/x.png}（统一版把附件放在 attachments/<id>/ 下）
    q = re.sub(r"(\\includegraphics(?:\[[^\]]*\])?\{)([^}/]+)(\})", lambda m: f"{m.group(1)}{pk}/{m.group(2)}{m.group(3)}", q)
    if j["question_kind"] == "mcq":
        opts = j["options"]
        q += "\n\n\\begin{enumerate}[label=\\Alph*.]\n" + "\n".join(f"  \\item {opts[k]}" for k in "ABCD" if k in opts) + "\n\\end{enumerate}"
        ans = j["correct_answer"]
        sol = f"答案：\\textbf{{{ans}}}"
        if j.get("solution"):
            sol += "\n\n" + paras(j["solution"])
    else:
        ans = None
        sol = ""
        if j.get("reference_answer"):
            sol += "參考答案：" + paras(j["reference_answer"]) + "\n\n"
        sol += paras(j.get("solution"))
    src = (j.get("source_exam") or "").replace("香港中學文憑", "HKDSE")
    tags = [year, "Junior", f"Section {code}", kind, TOPIC[code], "真题", "DSE", "初中课题", f"难度:{diff_cn}"]
    if j.get("is_new_2025"):
        tags.append("新題目")
    rec = {
        "id": pk, "grade": "CUSTOM", "chapter": "C00", "type": "T5" if kind == "选择题" else "T4",
        "language": "chi", "questionNum": f"Q{qnum:03d}", "format": "latex",
        "questionText": q, "solutionText": sol, "score": int(j["marks"]) if isinstance(j.get("marks"), (int, float)) else (1 if kind == "选择题" else 0),
        "tags": tags, "docxFileName": "", "imageFileName": "",
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "usageCount": 0,
        "difficulty": diff_no, "difficultyLabel": diff_cn, "knowledgePoints": [TOPIC[code]],
        "questionKind": kind, "paperType": "初中", "paperSection": f"{code} {TOPIC[code]}",
        "paperLabel": f"初中·{code}·{kind}" + (f"（{src}）" if src else ""),
        "difficultyReason": "初中題冊自評難度（easy/moderate/demanding/very_demanding）",
        "difficultyBasis": "初中題冊分檔",
    }
    if ans:
        rec["correctAnswer"] = ans
    return rec


def main(dry):
    db = sqlite3.connect(DB)
    rows = db.execute("select pair_key,image_filenames,raw_ai_json from user_questions "
                      "where pair_key like 'JDSE-%' and is_approved=1 order by pair_key").fetchall()
    recs, copies = [], []
    for pk, im, raw in rows:
        files = json.loads(im) if im else []
        recs.append(build(pk, json.loads(raw), files))
        for f in files:
            copies.append((pk, f))
    print(f"待导出 {len(recs)} 题，图片 {len(copies)} 张")
    if dry:
        print(json.dumps(recs[0], ensure_ascii=False, indent=1)[:1500])
        return
    path = os.path.join(BANK, "questions.json")
    bak = path + time.strftime(".bak-junior-%Y%m%d-%H%M%S")
    shutil.copy2(path, bak)
    data = json.load(open(path, encoding="utf-8"))
    keep = [q for q in data if not q["id"].startswith("JDSE-")]
    print(f"库内原 {len(data)} 题，移除旧 JDSE {len(data) - len(keep)} 题，备份 {bak}")
    for pk, f in copies:
        d = os.path.join(BANK, "attachments", pk)
        os.makedirs(d, exist_ok=True)
        shutil.copy2(os.path.join(UPLOADS, f), os.path.join(d, f))
    out = keep + recs
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, path)
    print(f"写入完成：共 {len(out)} 题")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
