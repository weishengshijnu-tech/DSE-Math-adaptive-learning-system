"""Give every 360° practice question both languages: translate the rows whose other-language twin is missing.

    prepare        list the unpaired rows, write batches of about 20 (whole sections kept together) to the work dir
    prompt N       print the instructions for the translating agent
    check N...     automated checks on the agent's output (figures, math, numbers, script, rendering)
    ingest N...    insert the passing rows as new rows (same pair_key, the other language); never updates a row
    status         one line per batch: waiting, translated, failing, ingested

The work dir (default backend/.work/translate, gitignored) can be rebuilt with prepare: rows already given a twin
drop out. What has been inserted is recorded in data/consolidation_translate/NNN.json.
"""
import argparse
import json
import re
import sqlite3
import sys
import uuid
from collections import Counter
from hashlib import sha256
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

WORK = BACKEND / ".work" / "translate"
RECORDS = BACKEND / "data" / "consolidation_translate"
UPLOADS = BACKEND / "uploads"
MODULE = "初中 360 強化練習"
METHOD = "translated from the other language by DeepSeek v4.1 flash; checked automatically and by eye"
IMAGE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{[^{}]+\}")
MATH = re.compile(r"\\\(.+?\\\)|\\\[.+?\\\]", re.S)
LABEL = {"en": "Worked solution from the Chinese edition.", "zh-HK": "以下為原書英文版題解。"}
SF = {"en": "(Give the answers correct to 3 significant figures if necessary.)",
      "zh-HK": "（如有需要，答案準確至三位有效數字。）"}
OTHER = {"en": "zh-HK", "zh-HK": "en"}
FIELDS = ("question", "solution", "reference_answer")
PER_BATCH = 20
# Simplified-only characters that a Traditional (Hong Kong) text must not contain
SIMPLIFIED = set("这题数图边积个们为发长门问间关们东车来时过还进远选结给经统约线组级红绝义乐书买乱亲们亿仅从众优会伞传伤体侧储儿党兰关兴养兽内册写军农冯冲决况冻净减凑凤处则刚创别删办务动励劳势区医华协单卖卢卫却厂厅历压厕县参双变叙叶号叹吗听启员呜响咏图圆圣场块坏坚坛垒备复够头夹夺奋奖妇妈学孙宁实宝宾对寻导层岁岛币师帐带帮广庄庆库应庙废开异弃张弹强归当录彻径徕忆忧怀态怜总恋恶悬惊惧惨惯戏战户扑执扩扫扬扰报担拟拢拣拥拦拨择挂挡挤挥损换据掷揽搁摄摆摇敌数断无旧显术机杀杂权条来杨极构枪柜标栈栏树样档桥梦检楼横欢欧歼毁毕气汇汉汤沟没沪泪泽洁洒浅测济浏浑浓涂涌润涨渊渐渔温湾湿满滚滞潜灭灯灵灾炉点炼烟热焕爱牵犹状独狭猎献环现琐电画畅疗疮皱盏盐监盖盘确码砖础碍礼祸离种积称稳穷窃竞笔笼筑签简粮紧纠红约级纪纯纲纳纵纷纸纹线练组细织终绍经绑结绕绘给络绝统继绩续维综绿缓编缘缩缺网罗罚罢胜胶脑脚脱脸腊舍舰艰艺节芦苏苹茎荐药莱获莹营萝萨蓝虑虽虾蚀补袭装触计订认讨让训议讯记讲讶许论设访证评识诉诊词译试诗诚话诞询该详语误说请诸诺读课谁调谈谊谋谓谢谱贝负贡财责贤败货质贩贪贫购贯贴贵贷贸费贺资赋赌赏赔赖赚赛赞赠赵赶趋跃践踪轨轮软轰轻载较辅辆辈辉辑输辖边辽达迁迈运还这进远违连迟适选递逻遗邓邮郑酱释针钉钓钟钢钥钱铁铃铜铭银铺链销锁锅错键镇镜长闪闭问闯闲间闹闻阀阁阅队阳阴阵阶际陆陈险随隐难雾静须顶项顺须顾顿颁领频颗题颜额风飞饥饭饮饰饱馆马驱驶驾骂验骑骗髅鱼鲁鲜鸟鸡鸣麦黄齐龙")


def connect(database, readonly=False):
    if readonly:
        return sqlite3.connect(Path(database).as_uri() + "?mode=ro", uri=True)
    return sqlite3.connect(database, timeout=30)


def key_order(key):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", key)]


def is_picture(text):
    return not IMAGE.sub("", (text or "").replace(LABEL["en"], "").replace(LABEL["zh-HK"], "")).strip()


# ── prepare ───────────────────────────────────────────────────────────────────────────────────────────

def examples_for(db, volume):
    """Six short paired rows of the same book, both languages, as a style and terminology guide."""
    rows = db.execute("SELECT pair_key, language, raw_ai_json FROM user_questions WHERE source_label=? "
                      "AND pair_key LIKE ?", (MODULE, volume + "-%")).fetchall()
    pairs = {}
    for key, language, raw in rows:
        pairs.setdefault(key, {})[language] = json.loads(raw)
    good = []
    for key, both in pairs.items():
        if len(both) != 2 or any(is_picture(d.get("solution")) or IMAGE.search(d.get("question", "")) for d in both.values()):
            continue
        size = sum(len(d.get("question", "")) + len(d.get("solution", "")) for d in both.values())
        if 200 < size < 1200:
            good.append((sha256(key.encode()).hexdigest(), key, both))
    good.sort()
    mcq = [g for g in good if g[2]["en"].get("question_kind") == "mcq"][:2]
    open_ = [g for g in good if g[2]["en"].get("question_kind") != "mcq"][:4]
    out = []
    for _, key, both in mcq + open_:
        out.append({lang: {f: both[lang].get(f) for f in ("question", "options", "solution", "reference_answer")
                           if both[lang].get(f)} for lang in ("en", "zh-HK")})
    return out


def prepare(args):
    work = Path(args.work_dir)
    (work / "batches").mkdir(parents=True, exist_ok=True)
    (work / "out").mkdir(exist_ok=True)
    with connect(args.database, readonly=True) as db:
        rows = db.execute("SELECT pair_key, language, raw_ai_json FROM user_questions WHERE source_label=? AND "
                          "pair_key IN (SELECT pair_key FROM user_questions WHERE source_label=? GROUP BY pair_key "
                          "HAVING COUNT(*)=1)", (MODULE, MODULE)).fetchall()
        rows.sort(key=lambda r: key_order(r[0]))
        sections = {}
        for key, language, raw in rows:
            sections.setdefault(key.rsplit("-", 1)[0], []).append((key, language, json.loads(raw)))
        batches, current = [], []
        for section, items in sections.items():
            if current and (len(current) + len(items) > PER_BATCH * 1.4
                            or current[0][0].split("-")[:2] != items[0][0].split("-")[:2]):
                batches.append(current)
                current = []
            for item in items:
                if len(current) >= PER_BATCH and current[-1][0].rsplit("-", 1)[0] != section:
                    batches.append(current)
                    current = []
                current.append(item)
                if len(current) >= PER_BATCH * 1.4:
                    batches.append(current)
                    current = []
        if current:
            batches.append(current)
        examples = {}
        for old in (work / "batches").glob("batch-*.json"):
            old.unlink()
        for n, batch in enumerate(batches, 1):
            volume = batch[0][0][:3]
            if volume not in examples:
                examples[volume] = examples_for(db, volume)
            source = batch[0][1]
            out = {"from": source, "to": OTHER[source], "examples": examples[volume], "rows": []}
            for key, language, data in batch:
                row = {"key": key, "question_kind": data.get("question_kind"), "question": data.get("question")}
                if data.get("options"):
                    row["options"] = data["options"]
                row["solution"] = None if is_picture(data.get("solution")) else data.get("solution")
                if data.get("reference_answer"):
                    row["reference_answer"] = data["reference_answer"]
                if language == "zh-HK" and IMAGE.search(data.get("question", "")):
                    row["figures"] = [str(UPLOADS / re.search(r"\{([^{}]+)\}", m).group(1))
                                      for m in IMAGE.findall(data["question"])]
                out["rows"].append(row)
            (work / "batches" / f"batch-{n:03d}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(rows)} unpaired rows in {len(batches)} batches in {work / 'batches'}")


# ── prompt ────────────────────────────────────────────────────────────────────────────────────────────

PROMPT = """You are translating maths practice questions for Hong Kong junior secondary students (S1–S3).

Read {batch} with the Read tool. It has "from" and "to" languages, "examples" (rows of the same book in both
languages — copy their wording, terms and style) and "rows" to translate from "from" into "to".
"zh-HK" means Traditional Chinese as written in Hong Kong maths textbooks (e.g. 求、試、下圖所示、準確至、
平方單位). Never use Simplified characters.

For each row translate question, the four options (if any), solution (if not null) and reference_answer (if any).
Keep exactly as they are, character for character:
- everything inside \\( \\) and \\[ \\]. The only exception: a real word inside \\text{{}} (e.g. \\text{{ cm}} stays,
  \\text{{ apples}} becomes \\text{{ 個蘋果}}).
- every \\includegraphics[...]{{...}} command, on its own line where it was.
- line breaks and blank lines, part labels (a) (b) (i), Roman numerals I. II. III., option content that is pure maths,
  range notes such as "(1 − 24)", and every number.
- plain maths lines in solutions such as "2x + 5 = 13" or "x = 4": copy them unchanged, translate only words.
- units written as symbols (cm, km/h, m², kg, $).
Fixed sentences (translate exactly this way in both directions):
- "{sf_en}" <-> "{sf_zh}"
- "sq. units" <-> "平方單位"
People's names: the book gives each person a native name in each edition (曉樂 = Gary, 佩詩 = Elsa, 俊軒 = Jason).
Chinese -> English: replace a Chinese name with a common English first name (Gary, Elsa, Jason, Mary, Ken ...),
never pinyin such as "Xiaole". English -> Chinese: replace an English name with a common Hong Kong Chinese given
name (志明, 嘉欣, 俊軒 ...). Use the same name for the same person everywhere in the row.
Rows of one section often share an instruction such as "Solve each of the following equations." — translate the
same source sentence the same way every time.
{figures}
Write {out} with the Write tool: a JSON list, one object per row, same order as "rows":
{{"key": ..., "question": "...", "options": {{"A": ..., "B": ..., "C": ..., "D": ...}} or {{}}, "solution": "..." or null,
 "reference_answer": "..." (only if the row has one){figure_field}}}
Write ONLY that file — no scripts, no other files, do not touch the database. When done, reply with one line:
rows written.
"""

FIGURES = """Some rows have "figures": image files of the question's drawing. Open each with the Read tool and set
"figure_text" to the Chinese words printed in the drawing (other than single-letter labels), translated to English,
as "中文 = English; ...", or "" if there are none."""


def render_prompt(work, n):
    batch = json.loads((work / "batches" / f"batch-{n}.json").read_text("utf-8"))
    has_figures = any(r.get("figures") for r in batch["rows"])
    return PROMPT.format(batch=work / "batches" / f"batch-{n}.json", out=work / "out" / f"batch-{n}.json",
                         sf_en=SF["en"], sf_zh=SF["zh-HK"], figures=FIGURES if has_figures else "",
                         figure_field=', "figure_text": "..." (rows with figures)' if has_figures else "")


def prompt(args):
    print(render_prompt(Path(args.work_dir).resolve(), args.batch.zfill(3)))


# ── check ─────────────────────────────────────────────────────────────────────────────────────────────

def math_blocks(text):
    """Math segments with the words inside \\text{} / \\mathrm{} removed (those may be translated)."""
    return [re.sub(r"\\(?:text|mathrm)\{[^{}]*\}", "", m).replace(" ", "") for m in MATH.findall(text or "")]


def numbers(text, language):
    text = MATH.sub(" ", IMAGE.sub(" ", (text or "").replace(SF[language], "")))
    text = re.sub(r"\b\d+-digit", " ", text)          # 四位數 -> 4-digit
    # precision phrases: Chinese editions write the count in words (三位有效數字, 一位小數)
    text = re.sub(r"\b\d+\s*(?:sig\. ?fig\.?|significant figures?|decimal places?|d\.p\.)", " ", text)
    text = re.sub(r"\d+\s*(?:位|個)(?:有效數字|小數)", " ", text)
    return re.findall(r"\d+(?:\.\d+)?", text)


def problems_of(source, result, target):
    """(fatal problems, warnings) for one translated row."""
    fatal, warn = [], []
    src_lang = OTHER[target]
    for field in FIELDS + ("options",):
        s, r = source.get(field), result.get(field)
        if field == "solution" and is_picture(s):
            continue
        if field == "options":
            s, r = s or {}, r or {}
            if sorted(k for k in s if str(s[k]).strip()) != sorted(k for k in r if str(r[k]).strip()):
                fatal.append("option keys differ")
                continue
            s, r = "\n".join(str(s[k]) for k in sorted(s)), "\n".join(str(r[k]) for k in sorted(r))
        if not s:
            continue
        if not (r or "").strip():
            fatal.append(f"{field} missing")
            continue
        if IMAGE.findall(s) != IMAGE.findall(r):
            fatal.append(f"{field}: figures differ")
        if r.count(r"\(") != r.count(r"\)") or r.count(r"\[") != r.count(r"\]"):
            fatal.append(f"{field}: unbalanced math delimiters")
        if Counter(math_blocks(s)) != Counter(math_blocks(r)):
            warn.append(f"{field}: math differs")
        if set(numbers(s, src_lang)) != set(numbers(r, target)):
            warn.append(f"{field}: numbers differ")
        plain = MATH.sub(" ", IMAGE.sub(" ", r))
        if target == "zh-HK":
            simp = sorted(set(plain) & SIMPLIFIED)
            if simp:
                fatal.append(f"{field}: simplified characters {''.join(simp)}")
            words = re.findall(r"[A-Za-z]{4,}(?:\s+[A-Za-z]{2,})+", plain)
            if words:
                warn.append(f"{field}: English left: {words[:3]}")
        elif re.search(r"[\u3400-\u9fff]", plain):
            fatal.append(f"{field}: Chinese left in English")
    if source.get("figures") and "figure_text" not in result:
        warn.append("figure_text missing")
    return fatal, warn


def load(work, n):
    batch = json.loads((work / "batches" / f"batch-{n}.json").read_text("utf-8"))
    out = work / "out" / f"batch-{n}.json"
    results = json.loads(out.read_text("utf-8")) if out.exists() else None
    return batch, results


def checked(work, n):
    """Per row: (source, result, fatal, warn); None when the output is missing or misaligned."""
    batch, results = load(work, n)
    if results is None:
        return None, "no output"
    if [r.get("key") for r in results] != [r["key"] for r in batch["rows"]]:
        return None, "keys or order differ from the batch"
    rows = []
    for source, result in zip(batch["rows"], results):
        fatal, warn = problems_of(source, result, batch["to"])
        rows.append((source, result, fatal, warn))
    items = []
    for i, (source, result, fatal, _) in enumerate(rows):
        if not fatal:
            latex = (result.get("question") or "") + "".join(
                f"\n\n({k}) {v}" for k, v in sorted((result.get("options") or {}).items()))
            items.append({"id": i, "latex": latex, "media": UPLOADS.as_uri() + "/"})
    if items:
        from tools.mif2e_retypeset import render_html, run_page
        html = work / "render" / f"batch-{n}.html"
        html.parent.mkdir(exist_ok=True)
        html.write_text(render_html(items), "utf-8")
        for i, r in (run_page(html) or {}).items():
            if r and (r.get("merror") or r.get("unknown")):
                rows[int(i)][2].append(f"render: {r.get('errors') or r.get('unknown')}")
    return rows, batch


def check(args):
    work = Path(args.work_dir).resolve()
    for b in args.batches:
        n = b.zfill(3)
        rows, batch = checked(work, n)
        if rows is None:
            print(f"batch-{n}: {batch}")
            continue
        for source, result, fatal, warn in rows:
            if fatal or warn:
                print(f"  {source['key']}: " + "; ".join([f"FAIL {p}" for p in fatal] + warn))
        print(f"batch-{n}: {sum(1 for r in rows if not r[2])}/{len(rows)} pass, "
              f"{sum(1 for r in rows if r[3])} with warnings")


# ── ingest ────────────────────────────────────────────────────────────────────────────────────────────

def new_row(found, source_data, result, target, figure_text):
    from review_consolidation_latex import content_digest

    data = dict(source_data)
    data.pop("retypeset", None)
    data["question"] = result["question"].strip()
    if figure_text:
        data["question"] += "\n\n" + f"(Words in the figure: {figure_text})"
    if source_data.get("options"):
        stop = "。" if target == "zh-HK" else "."
        data["options"] = {k: re.sub(r"[.。]$", stop, str(v).strip()) for k, v in result["options"].items()}
    if source_data.get("reference_answer"):
        data["reference_answer"] = result["reference_answer"].strip()
    solution = source_data.get("solution") or ""
    if is_picture(solution):
        pictures = "\n\n".join(IMAGE.findall(solution))
        from_target = LABEL[OTHER[target]] in solution     # the picture is already the target edition's
        data["solution"] = pictures if from_target else (LABEL[target] + "\n\n" + pictures if pictures else "")
    else:
        data["solution"] = result["solution"].strip()
    data["source_file"] = re.sub(r"_[ec]\.doc$", "_e.doc" if target == "en" else "_c.doc", data.get("source_file", ""))
    data["translated_from"] = {"language": OTHER[target], "method": METHOD}
    data["consolidation_review"] = {"fields_sha256": content_digest(data), "method": METHOD}
    return data


def ingest(args):
    work = Path(args.work_dir).resolve()
    database = Path(args.database)
    if not list(database.parent.glob(database.name + ".bak-*translate*")):
        sys.exit("no backup named *.bak-*translate* next to the database; make one first")
    accept = {tuple(a.split()) for a in args.accept or []}
    for b in args.batches:
        n = b.zfill(3)
        rows, batch = checked(work, n)
        if rows is None:
            print(f"batch-{n}: {batch}")
            continue
        target = batch["to"]
        record_path = RECORDS / f"{n}.json"
        record = json.loads(record_path.read_text("utf-8")) if record_path.exists() else {}
        written = already = failing = 0
        with connect(database) as db:
            db.execute("BEGIN IMMEDIATE")
            for source, result, fatal, warn in rows:
                key = source["key"]
                if fatal and (key, "force") not in accept:
                    failing += 1
                    print(f"  FAIL {key}: {'; '.join(fatal)}")
                    continue
                if db.execute("SELECT 1 FROM user_questions WHERE pair_key=? AND language=? AND source_label=?",
                              (key, target, MODULE)).fetchone():
                    already += 1
                    continue
                found = db.execute(
                    "SELECT student_id, raw_ai_json, knowledge_code, exam_year, question_number, image_filenames, "
                    "is_parsed, is_approved, question_type, difficulty_level, difficulty_b FROM user_questions "
                    "WHERE pair_key=? AND language=? AND source_label=?", (key, OTHER[target], MODULE)).fetchone()
                if found is None:
                    failing += 1
                    print(f"  FAIL {key}: source row gone")
                    continue
                data = new_row(found, json.loads(found[1]), result, target, (result.get("figure_text") or "").strip())
                db.execute(
                    "INSERT INTO user_questions (id, student_id, raw_ai_json, knowledge_code, exam_year, "
                    "question_number, source_label, image_filenames, is_parsed, is_approved, question_type, "
                    "difficulty_level, difficulty_b, times_wrong, created_at, updated_at, difficulty_b_calibrated, "
                    "calibration_n, calibration_se, language, pair_key) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,NULL,0,NULL,?,?)",
                    (uuid.uuid4().hex, found[0], json.dumps(data, ensure_ascii=False), found[2], found[3], found[4],
                     MODULE, found[5], found[6], found[7], found[8], found[9], found[10], target, key))
                record[key] = {"language": target, **{f: data.get(f) for f in ("question", "options", "solution",
                                                                                 "reference_answer")}}
                written += 1
        RECORDS.mkdir(parents=True, exist_ok=True)
        if record:
            record_path.write_text(json.dumps(dict(sorted(record.items(), key=lambda kv: key_order(kv[0]))),
                                              ensure_ascii=False, indent=1) + "\n", "utf-8")
        print(f"batch-{n}: {written} inserted, {already} already there, {failing} failing")


def status(args):
    work = Path(args.work_dir).resolve()
    for path in sorted((work / "batches").glob("batch-*.json")):
        n = path.stem.split("-")[1]
        rows = len(json.loads(path.read_text("utf-8"))["rows"])
        state = ("ingested" if (RECORDS / f"{n}.json").exists() else
                 "translated" if (work / "out" / f"batch-{n}.json").exists() else "waiting")
        print(f"batch-{n}: {rows} rows, {state}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work-dir", default=str(WORK))
    parser.add_argument("--database", default=str(BACKEND / "dse_math.db"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    sub.add_parser("status")
    cmd = sub.add_parser("prompt")
    cmd.add_argument("batch")
    for name in ("check", "ingest"):
        cmd = sub.add_parser(name)
        cmd.add_argument("batches", nargs="+")
        if name == "ingest":
            cmd.add_argument("--accept", nargs="*", help="'KEY force' rows whose fatal problems were checked by eye")
    args = parser.parse_args()
    {"prepare": prepare, "prompt": prompt, "check": check, "ingest": ingest, "status": status}[args.command](args)


if __name__ == "__main__":
    main()
