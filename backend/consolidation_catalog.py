"""Math Smart Consolidation Exercise chapter overview, in textbook order."""

MODULE = "初中 360 強化練習"

# Chapter numbering continues across the A/B volumes of each form.
VOLUMES = {
    "1A": (1, [
        ("基礎計算", "Basic Computation"),
        ("有向數", "Directed Numbers"),
        ("代數簡介", "Introduction to Algebra"),
        ("一元一次方程", "Linear Equations in One Unknown"),
        ("近似值與數值估算", "Approximation and Numerical Estimation"),
        ("多項式的運算", "Manipulations of Polynomials"),
    ]),
    "1B": (7, [
        ("百分法（一）", "Percentages (I)"),
        ("與直線和三角形相關的角", "Angles Related to Straight Lines and Triangles"),
        ("面積和體積（一）", "Areas and Volumes (I)"),
        ("坐標簡介", "Introduction to Coordinates"),
        ("全等三角形", "Congruent Triangles"),
        ("統計學與統計圖簡介", "Introduction to Statistics and Statistical Charts"),
    ]),
    "2A": (1, [
        ("率、比及比例", "Rates, Ratios and Proportions"),
        ("相似三角形", "Similar Triangles"),
        ("恆等式", "Identities"),
        ("多項式的因式分解", "Factorization of Polynomials"),
        ("代數分式和公式", "Algebraic Fractions and Formulae"),
        ("量度的誤差", "Errors in Measurement"),
        ("續統計圖", "More about Statistical Charts"),
    ]),
    "2B": (8, [
        ("二元一次方程", "Linear Equations in Two Unknowns"),
        ("畢氏定理和無理數", "Pythagoras' Theorem and Irrational Numbers"),
        ("與特殊三角形和多邊形相關的角", "Angles Related to Special Triangles and Polygons"),
        ("三角學簡介", "Introduction to Trigonometry"),
        ("面積和體積（二）", "Areas and Volumes (II)"),
    ]),
    "3A": (1, [
        ("一元一次不等式", "Linear Inequalities in One Unknown"),
        ("整數指數律", "Laws of Integral Indices"),
        ("百分法（二）", "Percentages (II)"),
        ("四邊形", "Quadrilaterals"),
        ("續幾何證明", "More about Geometric Proofs"),
        ("三角形的心", "Centres of Triangles"),
    ]),
    "3B": (7, [
        ("面積和體積（三）", "Areas and Volumes (III)"),
        ("三角學的應用", "Applications of Trigonometry"),
        ("直線的坐標幾何", "Coordinate Geometry of Straight Lines"),
        ("集中趨勢的度量", "Measures of Central Tendency"),
        ("概率簡介", "Introduction to Probability"),
    ]),
}

CHAPTERS = [
    {
        "code": f"C{volume}-{number:02d}",
        "name": name,
        "name_en": name_en,
        "module": MODULE,
        "volume": volume,
        "chapter": number,
        "stage": "consolidation",
        "parent_codes": [],
        "core_points": [],
        "dse_weight": "",
    }
    for volume, (start, titles) in VOLUMES.items()
    for number, (name, name_en) in enumerate(titles, start)
]
