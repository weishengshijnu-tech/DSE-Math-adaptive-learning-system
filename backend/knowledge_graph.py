"""
DSE Math Knowledge Graph – Directed Acyclic Graph (DAG).

Provides the full topic hierarchy used by the adaptive engine.
"""

from consolidation_catalog import CHAPTERS

KNOWLEDGE_GRAPH = [
    {
        "code": "A-01",
        "name": "多項式與因式定理",
        "name_en": "Polynomials & Factor Theorem",
        "module": "Number & Algebra",
        "parent_codes": [],
        "core_points": ["因式定理", "餘數定理", "最高公因式(HCF)", "最低公倍式(LCM)"],
        "dse_weight": "4%-6%",
    },
    {
        "code": "A-02",
        "name": "一元二次方程",
        "name_en": "Quadratic Equations",
        "module": "Number & Algebra",
        "parent_codes": ["A-01"],
        "core_points": ["判別式Δ", "根與係數關係(韋達定理)", "配方法"],
        "dse_weight": "6%-8%",
    },
    {
        "code": "A-03",
        "name": "等差與等比數列",
        "name_en": "Arithmetic & Geometric Sequences",
        "module": "Number & Algebra",
        "parent_codes": ["A-02"],
        "core_points": ["通項公式", "前n項和", "無限項之和"],
        "dse_weight": "6%",
    },
    {
        "code": "A-04",
        "name": "指數與對數",
        "name_en": "Indices & Logarithms",
        "module": "Number & Algebra",
        "parent_codes": ["A-01"],
        "core_points": ["指數定律", "對數定律", "指數方程"],
        "dse_weight": "4%-6%",
    },
    {
        "code": "G-01",
        "name": "直線方程",
        "name_en": "Equations of Straight Lines",
        "module": "Shape & Space",
        "parent_codes": [],
        "core_points": ["斜率", "兩點式", "點斜式", "平行與垂直條件"],
        "dse_weight": "4%",
    },
    {
        "code": "G-02",
        "name": "圓的方程與性質",
        "name_en": "Equations of Circles",
        "module": "Shape & Space",
        "parent_codes": ["G-01", "A-02"],
        "core_points": ["圓心與半徑", "直線與圓交點", "切線方程"],
        "dse_weight": "6%-8%",
    },
    {
        "code": "G-03",
        "name": "三角恆等式、三角函數與三維三角",
        "name_en": "Trigonometric Identities, Functions & 3D Trigonometry",
        "module": "Shape & Space",
        "parent_codes": ["G-01"],
        "core_points": ["三角恆等式", "三角函數圖像與方程", "立體圖形中的三維三角", "正弦與餘弦公式的高階應用"],
        "dse_weight": "8%-10%",
    },
    {
        "code": "G-04",
        "name": "坐標幾何中的距離與中點",
        "name_en": "Distance & Midpoint in Coordinate Geometry",
        "module": "Shape & Space",
        "parent_codes": ["G-01"],
        "core_points": ["兩點距離公式", "中點公式", "分點公式"],
        "dse_weight": "4%",
    },
    {
        "code": "S-01",
        "name": "統計圖表與數據整理",
        "name_en": "Statistical Diagrams & Data Organization",
        "module": "Data Handling",
        "parent_codes": [],
        "core_points": ["頻數分佈表", "直方圖", "莖葉圖", "箱線圖"],
        "dse_weight": "6%",
    },
    {
        "code": "S-02",
        "name": "集中趨勢量數",
        "name_en": "Measures of Central Tendency",
        "module": "Data Handling",
        "parent_codes": ["S-01"],
        "core_points": ["平均數", "中位數", "眾數", "分組數據估計"],
        "dse_weight": "6%-8%",
    },
    {
        "code": "S-03",
        "name": "離差量數與標準差",
        "name_en": "Measures of Dispersion",
        "module": "Data Handling",
        "parent_codes": ["S-02"],
        "core_points": ["四分位距", "方差", "標準差"],
        "dse_weight": "4%-6%",
    },
    {
        "code": "P-01",
        "name": "概率基礎",
        "name_en": "Basic Probability",
        "module": "Data Handling",
        "parent_codes": ["S-01"],
        "core_points": ["古典概率", "互斥事件", "獨立事件", "條件概率"],
        "dse_weight": "6%-8%",
    },
    {
        "code": "M-01",
        "name": "進階求積法（四面體與複合圖形）",
        "name_en": "Advanced Mensuration",
        "module": "Shape & Space",
        "parent_codes": ["G-03"],
        "core_points": ["正四面體與稜錐", "組合立體", "與圓、坐標結合的求積", "弧長與扇形面積"],
        "dse_weight": "6%-8%",
    },
    # ── 2026-11 擴展：覆蓋 DSE 必修部分其餘課題（dse_weight = 2012–2024 卷二出題佔比）──
    {
        "code": "A-05",
        "name": "二進制與十六進制",
        "name_en": "Number Bases",
        "module": "Number & Algebra",
        "parent_codes": [],
        "core_points": ["二進制與十進制互換", "十六進制", "進制運算與位值"],
        "dse_weight": "約5%",
    },
    {
        "code": "A-06",
        "name": "一元一次不等式與複合不等式",
        "name_en": "Linear & Compound Inequalities",
        "module": "Number & Algebra",
        "parent_codes": [],
        "core_points": ["一元一次不等式", "複合不等式（「或」「及」）", "整數解與不等式性質"],
        "dse_weight": "約5%",
    },
    {
        "code": "A-07",
        "name": "線性規劃",
        "name_en": "Linear Programming",
        "module": "Number & Algebra",
        "parent_codes": ["A-06", "G-01"],
        "core_points": ["不等式的圖解", "可行區域", "目標函數的極值"],
        "dse_weight": "約2%",
    },
    {
        "code": "A-08",
        "name": "變分",
        "name_en": "Variations",
        "module": "Number & Algebra",
        "parent_codes": [],
        "core_points": ["正變與反變", "聯合變分與部分變分", "變量百分變化"],
        "dse_weight": "約6%",
    },
    {
        "code": "A-09",
        "name": "複數",
        "name_en": "Complex Numbers",
        "module": "Number & Algebra",
        "parent_codes": ["A-02"],
        "core_points": ["虛數單位 i", "複數四則運算", "共軛複數"],
        "dse_weight": "約2%",
    },
    {
        "code": "G-05",
        "name": "三角形的心與坐標應用",
        "name_en": "Triangle Centres & Coordinate Applications",
        "module": "Shape & Space",
        "parent_codes": [],
        "core_points": ["內心、外心、垂心與形心", "三角形與坐標結合", "高階幾何綜合"],
        "dse_weight": "約9%",
    },
    {
        "code": "G-06",
        "name": "圓的基本性質",
        "name_en": "Basic Properties of Circles",
        "module": "Shape & Space",
        "parent_codes": ["G-05"],
        "core_points": ["弦與弧", "圓周角", "切線性質", "圓內接四邊形與四點共圓"],
        "dse_weight": "約5%",
    },
    {
        "code": "G-07",
        "name": "軌跡與極坐標",
        "name_en": "Locus & Polar Coordinates",
        "module": "Shape & Space",
        "parent_codes": ["G-01"],
        "core_points": ["軌跡方程", "極坐標與直角坐標互換"],
        "dse_weight": "約3%",
    },
    {
        "code": "G-08",
        "name": "變換與對稱",
        "name_en": "Transformations & Symmetry",
        "module": "Shape & Space",
        "parent_codes": ["G-01"],
        "core_points": ["平移、反射與旋轉", "函數圖像的變換"],
        "dse_weight": "約2%",
    },
]

# 既有 23 個主題均屬高中（中四至中六）
for _t in KNOWLEDGE_GRAPH:
    _t["stage"] = "senior"

# ── 初中（中一至中三）16 個 HKDSE 類型題目課題（J-01…J-16） ─────────────────────
# note = 課題級標記（來自題冊：2023 新增 / 已參照 HKDSE 20xx 試卷更新題目）
_JUNIOR_TOPICS = [
    ("J-01", "近似值與數值估算", "Approximation & Estimation", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-02", "量度的誤差", "Errors in Measurement", "Number & Algebra", "已參照 HKDSE 2023 試卷更新題目"),
    ("J-03", "多項式、恆等式及因式分解", "Polynomials, Identities & Factorization", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-04", "代數分式與公式", "Algebraic Fractions & Formulae", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-05", "率及比", "Rates & Ratios", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-06", "二元一次方程", "Linear Equations in Two Unknowns", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-07", "整數指數律", "Laws of Integral Indices", "Number & Algebra", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-08", "百分法", "Percentages", "Number & Algebra", "此課題於 2023 年新增；已參照 HKDSE 2025 試卷更新題目"),
    ("J-09", "平面幾何（中一級）", "Plane Geometry (S1)", "Shape & Space", "已參照 HKDSE 2024 試卷更新題目"),
    ("J-10", "平面幾何（中二級）", "Plane Geometry (S2)", "Shape & Space", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-11", "平面幾何（中三級）", "Plane Geometry (S3)", "Shape & Space", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-12", "求積法（平面圖形）", "Mensuration (Plane Figures)", "Shape & Space", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-13", "求積法（立體圖形）", "Mensuration (Solids)", "Shape & Space", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-14", "坐標幾何", "Coordinate Geometry", "Shape & Space", "已參照 HKDSE 2025 試卷更新題目"),
    ("J-15", "三角學", "Trigonometry", "Shape & Space", "此課題於 2023 年新增；已參照 HKDSE 2025 試卷更新題目"),
    ("J-16", "統計學與簡易概率", "Statistics & Simple Probability", "Data Handling", "已參照 HKDSE 2025 試卷更新題目"),
]
for _code, _name, _en, _module, _note in _JUNIOR_TOPICS:
    KNOWLEDGE_GRAPH.append({
        "code": _code,
        "name": _name,
        "name_en": _en,
        "module": _module,
        "parent_codes": [],
        "core_points": [],  # 導入題冊「重點」後可補
        "dse_weight": "",
        "stage": "junior",
        "note": _note,
    })

KNOWLEDGE_GRAPH.extend(CHAPTERS)

# Retired topics: kept so old sessions and answers still resolve by code, but left out of
# KNOWLEDGE_GRAPH (the student map, AI classification prompts, unlock order).
# V-01: vectors belong to the M2 extension, not the DSE Compulsory Part, and the bank has none.
HIDDEN_TOPICS = [
    {
        "code": "V-01",
        "name": "向量",
        "name_en": "Vectors",
        "module": "Shape & Space",
        "parent_codes": [],
        "core_points": ["向量加減法", "標量乘法", "向量的模", "單位向量"],
        "dse_weight": "",
        "hidden": True,
    },
]

# ── lookup index ────────────────────────────────────────────────────────
_CODE_INDEX = {t["code"]: t for t in KNOWLEDGE_GRAPH + HIDDEN_TOPICS}


# ── public helpers ──────────────────────────────────────────────────────
def get_all_topics():
    """Return the full list of knowledge topics."""
    return list(KNOWLEDGE_GRAPH)


def get_topic_by_code(code):
    """Look up a single topic dict by its code (e.g. ``'A-02'``)."""
    return _CODE_INDEX.get(code)


def get_children(code):
    """Return all topics whose ``parent_codes`` include *code*."""
    return [t for t in KNOWLEDGE_GRAPH if code in t["parent_codes"]]


def get_unlock_order():
    """Return a topologically-sorted list of topic codes (roots first)."""
    indegree = {t["code"]: len(t["parent_codes"]) for t in KNOWLEDGE_GRAPH}
    adj = {t["code"]: [] for t in KNOWLEDGE_GRAPH}
    for t in KNOWLEDGE_GRAPH:
        for p in t["parent_codes"]:
            adj[p].append(t["code"])

    queue = [code for code, deg in indegree.items() if deg == 0]
    order = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for child in adj[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    return order


def can_unlock(code, unlocked_set):
    """Check whether all prerequisite topics for *code* are in *unlocked_set*."""
    topic = get_topic_by_code(code)
    if topic is None:
        return False
    return all(p in unlocked_set for p in topic["parent_codes"])
