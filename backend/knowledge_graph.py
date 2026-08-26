"""
DSE Math Knowledge Graph – Directed Acyclic Graph (DAG).

Provides the full topic hierarchy used by the adaptive engine.
"""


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
        "name": "三角比與三角恆等式",
        "name_en": "Trigonometric Ratios & Identities",
        "module": "Shape & Space",
        "parent_codes": ["G-01"],
        "core_points": ["sin/cos/tan", "畢氏定理應用", "仰角與俯角"],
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
        "code": "V-01",
        "name": "向量",
        "name_en": "Vectors",
        "module": "Shape & Space",
        "parent_codes": [],
        "core_points": ["向量加減法", "標量乘法", "向量的模", "單位向量"],
        "dse_weight": "4%-6%",
    },
    {
        "code": "M-01",
        "name": "立體圖形的體積與表面面積",
        "name_en": "Mensuration",
        "module": "Shape & Space",
        "parent_codes": ["G-03"],
        "core_points": ["柱體與錐體", "球體", "組合立體", "弧長與扇形面積"],
        "dse_weight": "6%-8%",
    },
]

# ── lookup index ────────────────────────────────────────────────────────
_CODE_INDEX = {t["code"]: t for t in KNOWLEDGE_GRAPH}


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
