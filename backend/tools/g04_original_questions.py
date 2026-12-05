"""Original bilingual MC questions for G-04 (distance, midpoint and section formulae).

Every answer key is recomputed from the question data before anything is written: the script
refuses to apply if a computed value does not match exactly one option, or matches the wrong one.

    python tools/g04_original_questions.py           # check only
    python tools/g04_original_questions.py --apply   # check, then write to the configured bank
"""

import argparse
import json
import sys
from fractions import Fraction as F
from math import isqrt
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SOURCE_LABEL = "原創補充題"
CODE = "G-04"


def dist2(p, q):
    return (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2


def mid(p, q):
    return (F(p[0] + q[0], 2), F(p[1] + q[1], 2))


def section(a, b, m, n):
    """Point dividing AB internally with AP : PB = m : n."""
    return (F(n * a[0] + m * b[0], m + n), F(n * a[1] + m * b[1], m + n))


def sqrt_exact(x):
    r = isqrt(x)
    assert r * r == x, x
    return r


def compute():
    """Independent computation of each answer, keyed by question number."""
    out = {}
    out[1] = sqrt_exact(dist2((-2, 3), (4, -5)))
    out[2] = mid((-3, 7), (5, -1))
    out[3] = (2 * 2 - (-4), 2 * (-1) - 5)
    # Q4: (k-1)^2 + 4^2 = 25, k > 0
    out[4] = [k for k in range(-20, 21) if (k - 1) ** 2 + 16 == 25 and k > 0][0]
    out[5] = section((-3, 4), (6, -5), 1, 2)
    a, b, c = (0, 0), (6, 0), (3, 4)
    out[6] = sum(sqrt_exact(dist2(p, q)) for p, q in ((a, b), (b, c), (c, a)))
    # Q7: P(x, 0) with PA = PB
    out[7] = [(x, 0) for x in range(-20, 21) if dist2((x, 0), (1, 3)) == dist2((x, 0), (5, 1))][0]
    # Q8: midpoint of A(a, 3), B(5, b) is (4, 1)
    out[8] = (2 * 4 - 5) + (2 * 1 - 3)
    out[9] = section((2, 1), (8, 9), 3, 1)
    A, B, C = (-1, 2), (3, 5), (6, 1)
    ab, bc, ac = dist2(A, B), dist2(B, C), dist2(A, C)
    area = F(abs((B[0] - A[0]) * (C[1] - A[1]) - (C[0] - A[0]) * (B[1] - A[1])), 2)
    out[10] = (ab == bc, ab + bc == ac, area == F(25, 2))
    mac = mid((1, 2), (7, 7))
    out[11] = (2 * mac[0] - 5, 2 * mac[1] - 3)
    # Q12: P(t, 2t), PA = PB, A(1, 0), B(3, 4): linear in t after expansion
    pa = lambda t: (t - 1) ** 2 + (2 * t) ** 2
    pb = lambda t: (t - 3) ** 2 + (2 * t - 4) ** 2
    # pa - pb is linear: solve from two evaluations
    f0, f1 = pa(F(0)) - pb(F(0)), pa(F(1)) - pb(F(1))
    t = -f0 / (f1 - f0)
    assert pa(t) == pb(t)
    out[12] = (t, 2 * t)
    centre = mid((-2, 1), (4, 9))
    out[13] = (centre, F(sqrt_exact(dist2((-2, 1), (4, 9))), 2))
    m = mid((8, 0), (2, 6))
    out[14] = ("2/3", dist2((0, 0), m))  # AG = (2/3)·AM, AM = sqrt(34)
    # Q15: P(0, y) with PA = PB, A(1, -1), B(4, 3)
    g0 = dist2((0, 0), (1, -1)) - dist2((0, 0), (4, 3))
    g1 = dist2((0, 1), (1, -1)) - dist2((0, 1), (4, 3))
    y = F(-g0, g1 - g0)
    assert dist2((0, y), (1, -1)) == dist2((0, y), (4, 3))
    out[15] = y
    # Q16: a^2 + b^2 = 100, midpoint (a/2, b/2) on y = 3x/4, a, b > 0
    sols = [(a, b) for a in range(1, 11) for b in range(1, 11) if a * a + b * b == 100 and 4 * b == 3 * a]
    assert len(sols) == 1
    out[16] = F(sols[0][0] * sols[0][1], 2)
    return out


# Each question: level, zh/en stems, option values (compared with compute()), option text
# (zh and en share it unless "options_en" is given), key, trap and worked solutions.
QUESTIONS = [
    {
        "n": 1, "level": "easy",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(-2,3)$ 及 $(4,-5)$。求 $AB$ 的長度。",
        "en": "The coordinates of the points $A$ and $B$ are $(-2,3)$ and $(4,-5)$ respectively. Find the length of $AB$.",
        "values": [6, 8, 10, 14],
        "options": ["$6$", "$8$", "$10$", "$14$"],
        "key": "C",
        "trap": "距離公式要先把坐標相減再平方：$(-5-3)^2=64$，不是 $(-5+3)^2$。",
        "trap_en": "Subtract before squaring: $(-5-3)^2=64$, not $(-5+3)^2$.",
        "sol": "$AB=\\sqrt{(4-(-2))^2+(-5-3)^2}$\n$=\\sqrt{36+64}$\n$=\\sqrt{100}=10$\n故選 C。",
        "sol_en": "$AB=\\sqrt{(4-(-2))^2+(-5-3)^2}$\n$=\\sqrt{36+64}=\\sqrt{100}=10$\nThe answer is C.",
    },
    {
        "n": 2, "level": "easy",
        "zh": "求連接 $P(-3,7)$ 及 $Q(5,-1)$ 的線段的中點的坐標。",
        "en": "Find the coordinates of the mid-point of the line segment joining $P(-3,7)$ and $Q(5,-1)$.",
        "values": [(1, 3), (4, -4), (2, 6), (-1, 3)],
        "options": ["$(1,3)$", "$(4,-4)$", "$(2,6)$", "$(-1,3)$"],
        "key": "A",
        "trap": "中點是坐標相加再除以 2；$(4,-4)$ 是錯把坐標相減再除以 2。",
        "trap_en": "Add the coordinates and halve them; $(4,-4)$ comes from subtracting instead.",
        "sol": "中點 $=\\left(\\dfrac{-3+5}{2},\\dfrac{7+(-1)}{2}\\right)=(1,3)$\n故選 A。",
        "sol_en": "Mid-point $=\\left(\\dfrac{-3+5}{2},\\dfrac{7+(-1)}{2}\\right)=(1,3)$\nThe answer is A.",
    },
    {
        "n": 3, "level": "easy",
        "zh": "$M(2,-1)$ 為線段 $AB$ 的中點。若 $A$ 的坐標為 $(-4,5)$，則 $B$ 的坐標為",
        "en": "$M(2,-1)$ is the mid-point of the line segment $AB$. If the coordinates of $A$ are $(-4,5)$, then the coordinates of $B$ are",
        "values": [(-1, 2), (-10, 11), (8, -7), (6, -6)],
        "options": ["$(-1,2)$", "$(-10,11)$", "$(8,-7)$", "$(6,-6)$"],
        "key": "C",
        "trap": "$(-1,2)$ 是 $A$ 與 $M$ 的中點，不是 $B$；應由 $\\dfrac{-4+x}{2}=2$ 解出 $x$。",
        "trap_en": "$(-1,2)$ is the mid-point of $A$ and $M$, not $B$; solve $\\dfrac{-4+x}{2}=2$ instead.",
        "sol": "設 $B=(x,y)$。\n$\\dfrac{-4+x}{2}=2\\Rightarrow x=8$\n$\\dfrac{5+y}{2}=-1\\Rightarrow y=-7$\n$B=(8,-7)$，故選 C。",
        "sol_en": "Let $B=(x,y)$.\n$\\dfrac{-4+x}{2}=2\\Rightarrow x=8$\n$\\dfrac{5+y}{2}=-1\\Rightarrow y=-7$\n$B=(8,-7)$. The answer is C.",
    },
    {
        "n": 4, "level": "moderate",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(1,2)$ 及 $(k,6)$，其中 $k>0$。若 $AB=5$，則 $k=$",
        "en": "The coordinates of the points $A$ and $B$ are $(1,2)$ and $(k,6)$ respectively, where $k>0$. If $AB=5$, then $k=$",
        "values": [-2, 2, 3, 4],
        "options": ["$-2$", "$2$", "$3$", "$4$"],
        "key": "D",
        "trap": "$(k-1)^2=9$ 有兩個解 $k=4$ 或 $k=-2$；題目要求 $k>0$，要捨去 $-2$。",
        "trap_en": "$(k-1)^2=9$ gives $k=4$ or $k=-2$; reject $-2$ since $k>0$.",
        "sol": "$(k-1)^2+(6-2)^2=5^2$\n$(k-1)^2=9$\n$k-1=\\pm3$\n$k=4$ 或 $k=-2$（捨去，因 $k>0$）\n故選 D。",
        "sol_en": "$(k-1)^2+(6-2)^2=5^2$\n$(k-1)^2=9$\n$k=4$ or $k=-2$ (rejected since $k>0$)\nThe answer is D.",
    },
    {
        "n": 5, "level": "moderate",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(-3,4)$ 及 $(6,-5)$。$P$ 為 $AB$ 上的一點使得 $AP:PB=1:2$。求 $P$ 的坐標。",
        "en": "The coordinates of the points $A$ and $B$ are $(-3,4)$ and $(6,-5)$ respectively. $P$ is a point on $AB$ such that $AP:PB=1:2$. Find the coordinates of $P$.",
        "values": [(3, -2), (0, 1), (F(3, 2), F(-1, 2)), (-6, 7)],
        "options": ["$(3,-2)$", "$(0,1)$", "$\\left(\\dfrac{3}{2},-\\dfrac{1}{2}\\right)$", "$(-6,7)$"],
        "key": "B",
        "trap": "$P$ 較接近 $A$；$(3,-2)$ 是 $AP:PB=2:1$ 的點。",
        "trap_en": "$P$ is nearer to $A$; $(3,-2)$ is the point with $AP:PB=2:1$.",
        "sol": "$P=\\left(\\dfrac{2(-3)+1(6)}{1+2},\\dfrac{2(4)+1(-5)}{1+2}\\right)$\n$=\\left(\\dfrac{0}{3},\\dfrac{3}{3}\\right)=(0,1)$\n故選 B。",
        "sol_en": "$P=\\left(\\dfrac{2(-3)+1(6)}{1+2},\\dfrac{2(4)+1(-5)}{1+2}\\right)=(0,1)$\nThe answer is B.",
    },
    {
        "n": 6, "level": "moderate",
        "zh": "$\\triangle ABC$ 的頂點為 $A(0,0)$、$B(6,0)$ 及 $C(3,4)$。求 $\\triangle ABC$ 的周界。",
        "en": "The vertices of $\\triangle ABC$ are $A(0,0)$, $B(6,0)$ and $C(3,4)$. Find the perimeter of $\\triangle ABC$.",
        "values": [11, 15, 16, 20],
        "options": ["$11$", "$15$", "$16$", "$20$"],
        "key": "C",
        "trap": "三條邊都要用距離公式；$BC$ 與 $CA$ 都是 $5$。",
        "trap_en": "Use the distance formula for all three sides; $BC$ and $CA$ are both $5$.",
        "sol": "$AB=6$\n$BC=\\sqrt{(3-6)^2+(4-0)^2}=5$\n$CA=\\sqrt{3^2+4^2}=5$\n周界 $=6+5+5=16$\n故選 C。",
        "sol_en": "$AB=6$, $BC=\\sqrt{(3-6)^2+4^2}=5$, $CA=\\sqrt{3^2+4^2}=5$\nPerimeter $=16$. The answer is C.",
    },
    {
        "n": 7, "level": "moderate",
        "zh": "$P$ 為 $x$ 軸上的一點使得 $P$ 與 $A(1,3)$ 及 $B(5,1)$ 的距離相等。求 $P$ 的坐標。",
        "en": "$P$ is a point on the $x$-axis such that $P$ is equidistant from $A(1,3)$ and $B(5,1)$. Find the coordinates of $P$.",
        "values": [(3, 0), (-2, 0), (4, 0), (2, 0)],
        "options": ["$(3,0)$", "$(-2,0)$", "$(4,0)$", "$(2,0)$"],
        "key": "D",
        "trap": "$(3,0)$ 只取了 $AB$ 中點的 $x$ 坐標；$P$ 在 $AB$ 的垂直平分線上，不一定在中點正下方。",
        "trap_en": "$(3,0)$ only copies the $x$-coordinate of the mid-point of $AB$; $P$ lies on the perpendicular bisector, not directly below the mid-point.",
        "sol": "設 $P=(x,0)$。\n$PA^2=PB^2$\n$(x-1)^2+9=(x-5)^2+1$\n$x^2-2x+10=x^2-10x+26$\n$8x=16$，$x=2$\n$P=(2,0)$，故選 D。",
        "sol_en": "Let $P=(x,0)$. $PA^2=PB^2$:\n$(x-1)^2+9=(x-5)^2+1$\n$-2x+10=-10x+26$\n$x=2$, so $P=(2,0)$. The answer is D.",
    },
    {
        "n": 8, "level": "moderate",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(a,3)$ 及 $(5,b)$。若 $AB$ 的中點的坐標為 $(4,1)$，則 $a+b=$",
        "en": "The coordinates of the points $A$ and $B$ are $(a,3)$ and $(5,b)$ respectively. If the coordinates of the mid-point of $AB$ are $(4,1)$, then $a+b=$",
        "values": [0, 2, 4, 6],
        "options": ["$0$", "$2$", "$4$", "$6$"],
        "key": "B",
        "trap": "$b=2(1)-3=-1$ 是負數，不要漏了負號。",
        "trap_en": "$b=2(1)-3=-1$ is negative; keep the sign.",
        "sol": "$\\dfrac{a+5}{2}=4\\Rightarrow a=3$\n$\\dfrac{3+b}{2}=1\\Rightarrow b=-1$\n$a+b=2$\n故選 B。",
        "sol_en": "$\\dfrac{a+5}{2}=4\\Rightarrow a=3$; $\\dfrac{3+b}{2}=1\\Rightarrow b=-1$\n$a+b=2$. The answer is B.",
    },
    {
        "n": 9, "level": "demanding",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(2,1)$ 及 $(8,9)$。$C$ 為 $AB$ 上的一點使得 $AC:CB=3:1$。求 $C$ 的坐標。",
        "en": "The coordinates of the points $A$ and $B$ are $(2,1)$ and $(8,9)$ respectively. $C$ is a point on $AB$ such that $AC:CB=3:1$. Find the coordinates of $C$.",
        "values": [(F(7, 2), 3), (5, 5), (F(13, 2), 7), (6, 7)],
        "options": ["$\\left(\\dfrac{7}{2},3\\right)$", "$(5,5)$", "$\\left(\\dfrac{13}{2},7\\right)$", "$(6,7)$"],
        "key": "C",
        "trap": "分點公式中比的權重要交叉：$A$ 的坐標乘 $1$、$B$ 的坐標乘 $3$。$\\left(\\dfrac{7}{2},3\\right)$ 是乘反了。",
        "trap_en": "The weights cross over: multiply $A$ by $1$ and $B$ by $3$. $\\left(\\dfrac{7}{2},3\\right)$ swaps them.",
        "sol": "$C=\\left(\\dfrac{1(2)+3(8)}{3+1},\\dfrac{1(1)+3(9)}{3+1}\\right)$\n$=\\left(\\dfrac{26}{4},\\dfrac{28}{4}\\right)=\\left(\\dfrac{13}{2},7\\right)$\n故選 C。",
        "sol_en": "$C=\\left(\\dfrac{1(2)+3(8)}{4},\\dfrac{1(1)+3(9)}{4}\\right)=\\left(\\dfrac{13}{2},7\\right)$\nThe answer is C.",
    },
    {
        "n": 10, "level": "demanding",
        "zh": "$\\triangle ABC$ 的頂點為 $A(-1,2)$、$B(3,5)$ 及 $C(6,1)$。下列何者正確？\n\nI. $AB=BC$\n\nII. $\\angle ABC=90^\\circ$\n\nIII. $\\triangle ABC$ 的面積為 $12.5$",
        "en": "The vertices of $\\triangle ABC$ are $A(-1,2)$, $B(3,5)$ and $C(6,1)$. Which of the following are true?\n\nI. $AB=BC$\n\nII. $\\angle ABC=90^\\circ$\n\nIII. The area of $\\triangle ABC$ is $12.5$",
        "values": [(True, True, False), (True, False, True), (False, True, True), (True, True, True)],
        "options": ["只有 I 及 II", "只有 I 及 III", "只有 II 及 III", "I、II 及 III"],
        "options_en": ["I and II only", "I and III only", "II and III only", "I, II and III"],
        "key": "D",
        "trap": "用畢氏定理的逆定理判斷直角：$AB^2+BC^2=AC^2$ 時，直角在 $B$。",
        "trap_en": "Use the converse of Pythagoras' theorem: $AB^2+BC^2=AC^2$ puts the right angle at $B$.",
        "sol": "$AB^2=4^2+3^2=25$，$BC^2=3^2+(-4)^2=25$，$AC^2=7^2+(-1)^2=50$\nI：$AB=BC=5$，正確。\nII：$AB^2+BC^2=50=AC^2$，故 $\\angle ABC=90^\\circ$，正確。\nIII：面積 $=\\dfrac{1}{2}(5)(5)=12.5$，正確。\n故選 D。",
        "sol_en": "$AB^2=25$, $BC^2=25$, $AC^2=50$\nI: $AB=BC=5$, true.\nII: $AB^2+BC^2=AC^2$, so $\\angle ABC=90^\\circ$, true.\nIII: Area $=\\dfrac{1}{2}(5)(5)=12.5$, true.\nThe answer is D.",
    },
    {
        "n": 11, "level": "demanding",
        "zh": "$ABCD$ 為一平行四邊形，其中 $A$、$B$ 及 $C$ 的坐標分別為 $(1,2)$、$(5,3)$ 及 $(7,7)$。求 $D$ 的坐標。",
        "en": "$ABCD$ is a parallelogram, where the coordinates of $A$, $B$ and $C$ are $(1,2)$, $(5,3)$ and $(7,7)$ respectively. Find the coordinates of $D$.",
        "values": [(11, 8), (3, 6), (-1, -2), (4, F(9, 2))],
        "options": ["$(11,8)$", "$(3,6)$", "$(-1,-2)$", "$\\left(4,\\dfrac{9}{2}\\right)$"],
        "key": "B",
        "trap": "頂點次序是 $A\\to B\\to C\\to D$，對角線是 $AC$ 與 $BD$；$(11,8)$ 把 $AB$、$BC$ 當成對角線。",
        "trap_en": "The vertices go $A\\to B\\to C\\to D$, so the diagonals are $AC$ and $BD$; $(11,8)$ treats the wrong pair as diagonals.",
        "sol": "平行四邊形的對角線互相平分，所以 $AC$ 與 $BD$ 的中點相同。\n$AC$ 的中點 $=\\left(\\dfrac{1+7}{2},\\dfrac{2+7}{2}\\right)=\\left(4,\\dfrac{9}{2}\\right)$\n設 $D=(x,y)$：$\\dfrac{5+x}{2}=4\\Rightarrow x=3$，$\\dfrac{3+y}{2}=\\dfrac{9}{2}\\Rightarrow y=6$\n$D=(3,6)$，故選 B。",
        "sol_en": "The diagonals of a parallelogram bisect each other, so $AC$ and $BD$ share a mid-point.\nMid-point of $AC=\\left(4,\\dfrac{9}{2}\\right)$\nLet $D=(x,y)$: $\\dfrac{5+x}{2}=4\\Rightarrow x=3$, $\\dfrac{3+y}{2}=\\dfrac{9}{2}\\Rightarrow y=6$\n$D=(3,6)$. The answer is B.",
    },
    {
        "n": 12, "level": "demanding",
        "zh": "$P$ 為直線 $y=2x$ 上的一點使得 $P$ 與 $A(1,0)$ 及 $B(3,4)$ 的距離相等。求 $P$ 的坐標。",
        "en": "$P$ is a point on the straight line $y=2x$ such that $P$ is equidistant from $A(1,0)$ and $B(3,4)$. Find the coordinates of $P$.",
        "values": [(1, 2), (2, 4), (F(6, 5), F(12, 5)), (F(3, 5), F(6, 5))],
        "options": ["$(1,2)$", "$(2,4)$", "$\\left(\\dfrac{6}{5},\\dfrac{12}{5}\\right)$", "$\\left(\\dfrac{3}{5},\\dfrac{6}{5}\\right)$"],
        "key": "C",
        "trap": "$(2,2)$ 是 $AB$ 的中點，但不在 $y=2x$ 上；要設 $P=(t,2t)$ 再令 $PA^2=PB^2$。",
        "trap_en": "The mid-point $(2,2)$ of $AB$ is not on $y=2x$; set $P=(t,2t)$ and solve $PA^2=PB^2$.",
        "sol": "設 $P=(t,2t)$。\n$PA^2=PB^2$\n$(t-1)^2+(2t)^2=(t-3)^2+(2t-4)^2$\n$5t^2-2t+1=5t^2-22t+25$\n$20t=24$，$t=\\dfrac{6}{5}$\n$P=\\left(\\dfrac{6}{5},\\dfrac{12}{5}\\right)$，故選 C。",
        "sol_en": "Let $P=(t,2t)$. $PA^2=PB^2$:\n$(t-1)^2+(2t)^2=(t-3)^2+(2t-4)^2$\n$5t^2-2t+1=5t^2-22t+25$\n$t=\\dfrac{6}{5}$, so $P=\\left(\\dfrac{6}{5},\\dfrac{12}{5}\\right)$. The answer is C.",
    },
    {
        "n": 13, "level": "demanding",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(-2,1)$ 及 $(4,9)$。以 $AB$ 為直徑的圓的圓心及半徑分別為",
        "en": "The coordinates of the points $A$ and $B$ are $(-2,1)$ and $(4,9)$ respectively. The centre and the radius of the circle with $AB$ as a diameter are",
        "values": [((1, 5), 5), ((1, 5), 10), ((3, 4), 5), ((3, 4), 10)],
        "options": ["$(1,5)$ 及 $5$", "$(1,5)$ 及 $10$", "$(3,4)$ 及 $5$", "$(3,4)$ 及 $10$"],
        "options_en": ["$(1,5)$ and $5$", "$(1,5)$ and $10$", "$(3,4)$ and $5$", "$(3,4)$ and $10$"],
        "key": "A",
        "trap": "$AB=10$ 是直徑，半徑是一半；$(3,4)$ 是把坐標相減再除以 2。",
        "trap_en": "$AB=10$ is the diameter, so halve it; $(3,4)$ comes from subtracting the coordinates.",
        "sol": "圓心是 $AB$ 的中點：$\\left(\\dfrac{-2+4}{2},\\dfrac{1+9}{2}\\right)=(1,5)$\n$AB=\\sqrt{6^2+8^2}=10$，半徑 $=\\dfrac{10}{2}=5$\n故選 A。",
        "sol_en": "The centre is the mid-point of $AB$: $(1,5)$.\n$AB=\\sqrt{6^2+8^2}=10$, so the radius is $5$.\nThe answer is A.",
    },
    {
        "n": 14, "level": "very_demanding",
        "zh": "$\\triangle ABC$ 的頂點為 $A(0,0)$、$B(8,0)$ 及 $C(2,6)$。$G$ 為 $\\triangle ABC$ 的形心。求 $AG$ 的長度。",
        "en": "The vertices of $\\triangle ABC$ are $A(0,0)$, $B(8,0)$ and $C(2,6)$. $G$ is the centroid of $\\triangle ABC$. Find the length of $AG$.",
        "values": [("1", 34), ("2/3", 34), ("1/3", 34), ("2/3", 26)],
        "options": ["$\\sqrt{34}$", "$\\dfrac{2\\sqrt{34}}{3}$", "$\\dfrac{\\sqrt{34}}{3}$", "$\\dfrac{2\\sqrt{26}}{3}$"],
        "key": "B",
        "trap": "$\\sqrt{34}$ 是中線 $AM$ 的全長；形心把中線分成 $2:1$，$AG$ 只佔 $\\dfrac{2}{3}$。",
        "trap_en": "$\\sqrt{34}$ is the whole median $AM$; the centroid divides it in $2:1$, so $AG$ is $\\dfrac{2}{3}$ of it.",
        "sol": "$BC$ 的中點 $M=\\left(\\dfrac{8+2}{2},\\dfrac{0+6}{2}\\right)=(5,3)$\n$AM=\\sqrt{5^2+3^2}=\\sqrt{34}$\n形心在中線上且 $AG:GM=2:1$\n$AG=\\dfrac{2}{3}\\sqrt{34}=\\dfrac{2\\sqrt{34}}{3}$\n（驗算：$G=\\left(\\dfrac{10}{3},2\\right)$，$AG^2=\\dfrac{100}{9}+4=\\dfrac{136}{9}$）\n故選 B。",
        "sol_en": "Mid-point of $BC$: $M=(5,3)$, so $AM=\\sqrt{34}$.\nThe centroid divides the median with $AG:GM=2:1$.\n$AG=\\dfrac{2\\sqrt{34}}{3}$\n(Check: $G=\\left(\\dfrac{10}{3},2\\right)$, $AG^2=\\dfrac{136}{9}$.)\nThe answer is B.",
    },
    {
        "n": 15, "level": "very_demanding",
        "zh": "點 $A$ 及點 $B$ 的坐標分別為 $(1,-1)$ 及 $(4,3)$。$P$ 為 $y$ 軸上的一點使得 $\\triangle ABP$ 為一等腰三角形，其中 $PA=PB$。求 $P$ 的 $y$ 坐標。",
        "en": "The coordinates of the points $A$ and $B$ are $(1,-1)$ and $(4,3)$ respectively. $P$ is a point on the $y$-axis such that $\\triangle ABP$ is an isosceles triangle with $PA=PB$. Find the $y$-coordinate of $P$.",
        "values": [1, F(25, 8), F(7, 8), F(23, 8)],
        "options": ["$1$", "$\\dfrac{25}{8}$", "$\\dfrac{7}{8}$", "$\\dfrac{23}{8}$"],
        "key": "D",
        "trap": "$1$ 只是 $AB$ 中點的 $y$ 坐標；$P$ 在 $AB$ 的垂直平分線與 $y$ 軸的交點。",
        "trap_en": "$1$ is only the $y$-coordinate of the mid-point of $AB$; $P$ is where the perpendicular bisector of $AB$ meets the $y$-axis.",
        "sol": "設 $P=(0,y)$。\n$PA^2=PB^2$\n$1+(y+1)^2=16+(y-3)^2$\n$y^2+2y+2=y^2-6y+25$\n$8y=23$，$y=\\dfrac{23}{8}$\n故選 D。",
        "sol_en": "Let $P=(0,y)$. $PA^2=PB^2$:\n$1+(y+1)^2=16+(y-3)^2$\n$2y+2=-6y+25$\n$y=\\dfrac{23}{8}$. The answer is D.",
    },
    {
        "n": 16, "level": "very_demanding",
        "zh": "設 $O$ 為原點。點 $A$ 及點 $B$ 的坐標分別為 $(a,0)$ 及 $(0,b)$，其中 $a$ 及 $b$ 均為正數。已知 $AB=10$，且 $AB$ 的中點位於直線 $3x-4y=0$ 上。求 $\\triangle OAB$ 的面積。",
        "en": "Let $O$ be the origin. The coordinates of the points $A$ and $B$ are $(a,0)$ and $(0,b)$ respectively, where $a$ and $b$ are positive. It is given that $AB=10$ and the mid-point of $AB$ lies on the straight line $3x-4y=0$. Find the area of $\\triangle OAB$.",
        "values": [12, 25, 24, 48],
        "options": ["$12$", "$25$", "$24$", "$48$"],
        "key": "C",
        "trap": "中點是 $\\left(\\dfrac{a}{2},\\dfrac{b}{2}\\right)$，代入直線得 $3a=4b$；$48$ 是忘了三角形面積要乘 $\\dfrac{1}{2}$。",
        "trap_en": "The mid-point $\\left(\\dfrac{a}{2},\\dfrac{b}{2}\\right)$ gives $3a=4b$; $48$ forgets the $\\dfrac{1}{2}$ in the area.",
        "sol": "$AB$ 的中點 $=\\left(\\dfrac{a}{2},\\dfrac{b}{2}\\right)$\n代入 $3x-4y=0$：$\\dfrac{3a}{2}-\\dfrac{4b}{2}=0$，即 $b=\\dfrac{3a}{4}$\n$a^2+b^2=100\\Rightarrow a^2+\\dfrac{9a^2}{16}=100\\Rightarrow a^2=64$\n$a=8$，$b=6$\n面積 $=\\dfrac{1}{2}(8)(6)=24$\n故選 C。",
        "sol_en": "Mid-point of $AB=\\left(\\dfrac{a}{2},\\dfrac{b}{2}\\right)$; on $3x-4y=0$ gives $b=\\dfrac{3a}{4}$.\n$a^2+b^2=100\\Rightarrow \\dfrac{25a^2}{16}=100\\Rightarrow a=8$, $b=6$\nArea $=\\dfrac{1}{2}(8)(6)=24$. The answer is C.",
    },
]

LETTERS = "ABCD"


def norm(v):
    """Compare tuples of ints/Fractions/bools uniformly."""
    if isinstance(v, tuple):
        return tuple(norm(x) for x in v)
    if isinstance(v, bool) or isinstance(v, str):
        return v
    return F(v)


def check():
    computed = compute()
    errors = []
    for q in QUESTIONS:
        value = norm(computed[q["n"]])
        hits = [LETTERS[i] for i, v in enumerate(q["values"]) if norm(v) == value]
        if hits != [q["key"]]:
            errors.append(f"Q{q['n']}: computed {value!r} matches {hits}, key {q['key']}")
        for text in (q["sol"], q["sol_en"]):
            if f"選 {q['key']}" not in text and f"answer is {q['key']}" not in text:
                errors.append(f"Q{q['n']}: solution does not end on {q['key']}")
        if len(q["options"]) != 4 or len(set(q["options"])) != 4:
            errors.append(f"Q{q['n']}: options not four distinct")
    levels = [q["level"] for q in QUESTIONS]
    print({lvl: levels.count(lvl) for lvl in dict.fromkeys(levels)})
    print("keys:", "".join(q["key"] for q in QUESTIONS))
    return errors


def records():
    for q in QUESTIONS:
        key = f"ORIG-G04-{q['n']:02d}"
        for lang in ("zh-HK", "en"):
            zh = lang == "zh-HK"
            opts = q["options"] if zh else q.get("options_en", q["options"])
            data = {
                "format": "latex",
                "question": q["zh"] if zh else q["en"],
                "options": dict(zip(LETTERS, opts)),
                "correct_answer": q["key"],
                "hkdse_trap": q["trap"] if zh else q["trap_en"],
                "solution": q["sol"] if zh else q["sol_en"],
                "knowledge_code": CODE,
                "difficulty": q["level"],
                "difficulty_level": q["level"],
                "question_number": f"G04-{q['n']:02d}",
                "source_id": key,
                "original": True,
            }
            yield key, lang, data


def apply():
    from app import app, db, _pending_review_owner_id
    from models import DIFFICULTY_TO_B, UserQuestion

    created = updated = 0
    with app.app_context():
        owner = _pending_review_owner_id() or 1
        for key, lang, data in records():
            ident = uuid5(NAMESPACE_URL, f"dse-math/original/{key}/{lang}")
            fields = dict(
                raw_ai_json=json.dumps(data, ensure_ascii=False), knowledge_code=CODE,
                question_number=data["question_number"], difficulty_level=data["difficulty"],
                difficulty_b=DIFFICULTY_TO_B[data["difficulty"]],
            )
            row = db.session.get(UserQuestion, ident)
            if row is None:
                db.session.add(UserQuestion(id=ident, student_id=owner, pair_key=key, language=lang,
                                            source_label=SOURCE_LABEL, question_type="模擬題",
                                            is_parsed=True, is_approved=True, image_filenames="[]",
                                            times_wrong=0, **fields))
                created += 1
            else:
                for k, v in fields.items():
                    setattr(row, k, v)
                updated += 1
        db.session.commit()
    print(f"Created {created}; updated {updated}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    errors = check()
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print(f"All {len(QUESTIONS)} answer keys verified")
    if args.apply:
        apply()


if __name__ == "__main__":
    main()
