"""
MathType（Equation.DSMT4/DSMT7 OLE）公式 → LaTeX。

Word 題冊裡的公式是 MathType 的 OLE 對象，OLE 的 `Equation Native` 流存的是 MTEF v5 二進制。
本模塊解析它並輸出 LaTeX；遇到未支持的結構會記入 `Result.warnings`，並以 `\\text{?}` 佔位，
由導入報告統一列出供人工 / DeepSeek 校正。

用法:
    from tools.mtef_to_latex import ole_to_latex
    res = ole_to_latex(ole_bytes)     # res.latex, res.warnings
"""
import io
import struct
from dataclasses import dataclass, field

import olefile

# ── MTEF 記錄標籤 ──────────────────────────────────────────────────────────
END, LINE, CHAR, TMPL, PILE, MATRIX, EMBELL, RULER = 0, 1, 2, 3, 4, 5, 6, 7
FONT_STYLE_DEF, SIZE, FULL, SUB, SUB2, SYM, SUBSYM, COLOR, COLOR_DEF = 8, 9, 10, 11, 12, 13, 14, 15, 16
FONT_DEF, EQN_PREFS, ENCODING_DEF = 17, 18, 19

OPT_NUDGE = 0x08

# 字體編號（typeface = 存儲值 - 128）
TF_TEXT, TF_FUNCTION, TF_VARIABLE, TF_LCGREEK, TF_UCGREEK, TF_SYMBOL, TF_VECTOR, TF_NUMBER = 1, 2, 3, 4, 5, 6, 7, 8
TF_USER1, TF_USER2, TF_MTEXTRA, TF_TEXT_FE = 9, 10, 11, 12

# Symbol 字體（Adobe Symbol）0x20–0xFF → Unicode，用於 0xF0xx 私有區字符
_SYMBOL_FONT = {
    0x61: "α", 0x62: "β", 0x63: "χ", 0x64: "δ", 0x65: "ε", 0x66: "φ", 0x67: "γ", 0x68: "η", 0x69: "ι",
    0x6A: "ϕ", 0x6B: "κ", 0x6C: "λ", 0x6D: "μ", 0x6E: "ν", 0x6F: "ο", 0x70: "π", 0x71: "θ", 0x72: "ρ",
    0x73: "σ", 0x74: "τ", 0x75: "υ", 0x77: "ω", 0x78: "ξ", 0x79: "ψ", 0x7A: "ζ",
    0x41: "Α", 0x42: "Β", 0x44: "Δ", 0x46: "Φ", 0x47: "Γ", 0x4C: "Λ", 0x50: "Π", 0x51: "Θ", 0x53: "Σ", 0x57: "Ω",
    0xB1: "±", 0xB2: "″", 0xB3: "≥", 0xB4: "×", 0xB0: "°", 0xB8: "÷", 0xB9: "≠", 0xBB: "≈", 0xA3: "≤", 0xA5: "∞",
    0xD0: "∠", 0xD6: "√", 0xD7: "·", 0xAE: "→", 0xDE: "⇒", 0xDB: "⇔", 0xB5: "∝", 0xB6: "∂", 0xD1: "∇",
    0xCE: "∈", 0xC8: "∪", 0xC7: "∩", 0xCC: "⊂", 0xC9: "⊃", 0xBA: "≡", 0x40: "≅", 0x5E: "⊥", 0x2D: "−", 0x3D: "=",
}

_UNICODE_TO_LATEX = {
    "×": r"\times ", "÷": r"\div ", "±": r"\pm ", "∓": r"\mp ", "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ", "≈": r"\approx ",
    "⩽": r"\le ", "⩾": r"\ge ", "≦": r"\le ", "≧": r"\ge ",
    "∠": r"\angle ", "°": r"^{\circ}", "∞": r"\infty ", "∴": r"\therefore ", "∵": r"\because ", "△": r"\triangle ",
    "⊥": r"\perp ", "∥": r"\parallel ", "≡": r"\equiv ", "→": r"\to ", "⇒": r"\Rightarrow ", "⇔": r"\Leftrightarrow ",
    "←": r"\leftarrow ", "↔": r"\leftrightarrow ", "⟹": r"\Rightarrow ", "∈": r"\in ", "∪": r"\cup ", "∩": r"\cap ",
    "⊂": r"\subset ", "⊃": r"\supset ", "⊆": r"\subseteq ", "≅": r"\cong ", "∼": r"\sim ", "~": r"\sim ", "∝": r"\propto ",
    "·": r"\cdot ", "⋅": r"\cdot ", "∙": r"\cdot ", "•": r"\cdot ", "−": "-", "–": "-", "—": "-", "‒": "-",
    "∂": r"\partial ", "∇": r"\nabla ", "′": "'", "″": "''", "‴": "'''", "…": r"\ldots ", "⋯": r"\cdots ",
    "∑": r"\sum ", "∏": r"\prod ", "∫": r"\int ", "√": r"\sqrt{}", "∅": r"\emptyset ", "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}",
    "ℤ": r"\mathbb{Z}", "ℚ": r"\mathbb{Q}", "ℂ": r"\mathbb{C}", "□": r"\square ", "◇": r"\diamond ", "○": r"\circ ",
    "∘": r"\circ ", "★": r"\star ", "↑": r"\uparrow ", "↓": r"\downarrow ", "⊗": r"\otimes ", "⊕": r"\oplus ",
    "⁡": "", " ": r"\,", " ": r"\;", " ": r"\quad ", " ": r"\ ", " ": r"\,", " ": r"\ ",
    "%": r"\%", "$": r"\$", "#": r"\#", "&": r"\&", "_": r"\_", "{": r"\{", "}": r"\}", "\\": r"\backslash ",
    "ˆ": r"\hat{}", "<": "<", ">": ">",
    "α": r"\alpha ", "β": r"\beta ", "γ": r"\gamma ", "δ": r"\delta ", "ε": r"\epsilon ", "ϵ": r"\epsilon ",
    "ζ": r"\zeta ", "η": r"\eta ", "θ": r"\theta ", "ϑ": r"\vartheta ", "ι": r"\iota ", "κ": r"\kappa ",
    "λ": r"\lambda ", "μ": r"\mu ", "ν": r"\nu ", "ξ": r"\xi ", "π": r"\pi ", "ρ": r"\rho ", "σ": r"\sigma ",
    "τ": r"\tau ", "υ": r"\upsilon ", "φ": r"\phi ", "ϕ": r"\phi ", "χ": r"\chi ", "ψ": r"\psi ", "ω": r"\omega ",
    "Γ": r"\Gamma ", "Δ": r"\Delta ", "Θ": r"\Theta ", "Λ": r"\Lambda ", "Ξ": r"\Xi ", "Π": r"\Pi ", "Σ": r"\Sigma ",
    "Φ": r"\Phi ", "Ψ": r"\Psi ", "Ω": r"\Omega ", "Α": "A", "Β": "B",
}

_FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf",
              "det", "gcd", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "mod"}

_EMBELL = {
    2: r"\dot{%s}", 3: r"\ddot{%s}", 4: r"\dddot{%s}", 5: "%s'", 6: "%s''", 7: "%s'''", 8: r"\tilde{%s}", 9: r"\hat{%s}",
    11: r"\overrightarrow{%s}", 12: r"\overleftarrow{%s}", 13: r"\overleftrightarrow{%s}", 14: r"\overrightarrow{%s}",
    15: r"\overleftarrow{%s}", 16: r"\bar{%s}", 17: r"\overline{%s}", 18: r"\widehat{%s}", 19: r"\overline{%s}",
}

_FENCE = {0: (r"\langle ", r"\rangle "), 1: ("(", ")"), 2: (r"\{", r"\}"), 3: ("[", "]"), 4: ("|", "|"),
          5: (r"\|", r"\|"), 6: (r"\lfloor ", r"\rfloor "), 7: (r"\lceil ", r"\rceil "), 8: ("[", "]")}


@dataclass
class Result:
    latex: str = ""
    warnings: list = field(default_factory=list)


class MTEFError(Exception):
    pass


class _Reader:
    def __init__(self, data, pos=0):
        self.d, self.p = data, pos

    def u8(self):
        if self.p >= len(self.d):
            raise MTEFError("unexpected end of stream")
        v = self.d[self.p]
        self.p += 1
        return v

    def peek(self):
        return self.d[self.p] if self.p < len(self.d) else None

    def u16(self):
        lo = self.u8()
        return lo | (self.u8() << 8)

    def i8(self):
        v = self.u8()
        return v - 256 if v > 127 else v

    def skip(self, n):
        self.p += n

    def cstr(self):
        start = self.p
        while self.u8() != 0:
            pass
        return self.d[start:self.p - 1].decode("latin-1", "replace")


class _Parser:
    def __init__(self, data):
        self.r = _Reader(data)
        self.warnings = []

    # ── header + preferences ───────────────────────────────────────────
    def parse(self):
        r = self.r
        hdr_len = struct.unpack_from("<H", r.d, 0)[0]  # EQNOLEFILEHDR.cbHdr（28）
        r.p = hdr_len
        version = r.u8()
        self.version = version
        if version == 3:    # 舊版 Equation Editor 3.0：無字體 / 偏好定義，字符直接用字體自身編碼
            r.skip(4)
            return self._objects(top=True)
        if version != 5:
            raise MTEFError(f"unsupported MTEF version {version}")
        r.skip(4)           # platform, product, product version, subversion
        r.cstr()            # application key
        r.u8()              # equation options
        return self._objects(top=True)

    def _nudge(self):
        dx, dy = self.r.u8(), self.r.u8()
        if dx == 0x80 and dy == 0x80:
            self.r.skip(4)

    def _nibble_array_bytes(self):
        n = self.r.u8()
        self.r.skip((n + 1) // 2)

    def _objects(self, top=False):
        """讀取對象列表直到 END；top=True 時以流末尾結束。"""
        r = self.r
        out = []
        while True:
            tag = r.peek()
            if tag is None:
                if top:
                    return out
                raise MTEFError("missing END")
            r.u8()
            if tag == END:
                return out
            elif tag == LINE:
                out.append(self._line())
            elif tag == CHAR:
                out.append(self._char())
            elif tag == TMPL:
                out.append(self._tmpl())
            elif tag == PILE:
                out.append(self._pile())
            elif tag == MATRIX:
                out.append(self._matrix())
            elif tag == EMBELL:
                opts = r.u8()
                if opts & OPT_NUDGE:
                    self._nudge()
                r.u8()
            elif tag == RULER:
                n = r.u8()
                r.skip(3 * n)
            elif tag == FONT_STYLE_DEF:
                r.skip(2)
                if getattr(self, "version", 5) == 3:   # v3 的 FONT 記錄: tface, style, name
                    r.cstr()
            elif tag == SIZE:
                if r.u8() == 101:
                    r.skip(2)
                else:
                    r.skip(1)
            elif tag in (FULL, SUB, SUB2, SYM, SUBSYM):
                pass
            elif tag == COLOR:
                r.u8()
            elif tag == COLOR_DEF:
                opts = r.u8()
                r.skip(8 if opts & 1 else 6)
                if opts & 4:
                    r.cstr()
            elif tag == FONT_DEF:
                r.u8()
                r.cstr()
            elif tag == ENCODING_DEF:
                r.cstr()
            elif tag == EQN_PREFS:
                # 偏好設置含變長 nibble 數組，格式不易確定 → 向後掃描，找第一個能把餘下字節
                # 完整解析成對象樹的起點（成功時恰好消耗到流末尾）
                return self._scan_body(r.p)
            else:
                raise MTEFError(f"unknown record tag {tag} at {r.p - 1}")

    def _scan_body(self, start):
        """
        EQN_PREFS = sizes / spaces（nibble 變長數組）/ styles（count + 每項 [字體索引, 非 0 時再跟樣式字節]）。
        nibble 數組難以精確跳過 → 逐個候選位置 q 當作 styles 數組解析，其結束處當作公式主體起點，
        要求主體能完整解析到流末尾。
        """
        data = self.r.d
        for q in range(start + 2, min(len(data), start + 400)):
            c = data[q]
            if not 1 <= c <= 64:
                continue
            k, ok = q + 1, True
            for _ in range(c):
                if k >= len(data) or data[k] > 12:
                    ok = False
                    break
                if data[k] == 0:
                    k += 1
                else:
                    if k + 1 >= len(data) or data[k + 1] > 3:
                        ok = False
                        break
                    k += 2
            if not ok:
                continue
            sub = _Parser(data)
            sub.r.p = k
            try:
                nodes = sub._objects(top=True)
            except (MTEFError, IndexError):
                continue
            if sub.r.p == len(data):
                self.warnings.extend(sub.warnings)
                self.r.p = sub.r.p
                return nodes
        raise MTEFError("cannot locate equation body after EQN_PREFS")

    def _line(self):
        r = self.r
        opts = r.u8()
        if opts & OPT_NUDGE:
            self._nudge()
        if opts & 0x04:
            r.skip(2)
        if opts & 0x01:                     # null line：無子對象、無 END
            return ("line", [])
        return ("line", self._objects())

    def _char(self):
        r = self.r
        opts = r.u8()
        if opts & OPT_NUDGE:
            self._nudge()
        typeface = r.u8() - 128
        code = None
        if getattr(self, "version", 5) == 3:
            code = r.u8()
            if typeface in (TF_SYMBOL, TF_LCGREEK, TF_UCGREEK, TF_VECTOR, TF_MTEXTRA):
                code += 0xF000                  # 交給 Symbol 字體映射表
        else:
            if not (opts & 0x20):               # 有 MTCode
                code = r.u16()
            if opts & 0x04:                     # 8-bit 字符
                c8 = r.u8()
                if code is None:
                    code = c8
            if opts & 0x10:                     # 16-bit 字符
                c16 = r.u16()
                if code is None:
                    code = c16
        embells = []
        if opts & 0x01:
            while True:
                tag = r.u8()
                if tag == END:
                    break
                if tag != EMBELL:
                    raise MTEFError(f"bad embellishment list tag {tag}")
                eo = r.u8()
                if eo & OPT_NUDGE:
                    self._nudge()
                embells.append(r.u8())
        return ("char", code, typeface, embells)

    def _tmpl(self):
        r = self.r
        opts = r.u8()
        if opts & OPT_NUDGE:
            self._nudge()
        sel = r.u8()
        var = r.u8()
        if var & 0x80:
            var = (var & 0x7F) | (r.u8() << 8)
        r.u8()                              # template-specific options
        slots = self._objects()
        return ("tmpl", sel, var, slots)

    def _pile(self):
        r = self.r
        opts = r.u8()
        if opts & OPT_NUDGE:
            self._nudge()
        r.skip(2)                           # halign, valign
        return ("pile", self._objects())

    def _matrix(self):
        r = self.r
        opts = r.u8()
        if opts & OPT_NUDGE:
            self._nudge()
        r.skip(3)                           # valign, h_just, v_just
        rows, cols = r.u8(), r.u8()
        r.skip(((rows + 1) * 2 + 7) // 8)
        r.skip(((cols + 1) * 2 + 7) // 8)
        return ("matrix", rows, cols, self._objects())


# ── 渲染 ───────────────────────────────────────────────────────────────────
class _Renderer:
    def __init__(self, warnings):
        self.warnings = warnings

    def _char_str(self, code, typeface):
        if code is None:
            return ""
        if 0xF000 <= code <= 0xF0FF:
            code = ord(_SYMBOL_FONT.get(code - 0xF000, chr(code - 0xF000)))
        ch = chr(code)
        if ch in _UNICODE_TO_LATEX:
            return _UNICODE_TO_LATEX[ch]
        if ch in ("\u200b", "\ufeff") or 0xEF00 <= code <= 0xEF0F:   # 零寬 / MathType 間距字符
            return ""
        if 0xE000 <= code <= 0xF8FF:
            self.warnings.append(f"unmapped private char U+{code:04X} typeface {typeface}")
            return r"\text{?}"
        return ch

    def nodes(self, nodes):
        """渲染節點列表；連續的文本 / 函數字體字符合併成 \\text / \\mathrm。"""
        out, i = [], 0
        while i < len(nodes):
            n = nodes[i]
            if n[0] == "char" and n[2] in (TF_TEXT, TF_TEXT_FE, TF_FUNCTION, TF_USER1, TF_USER2) and not n[3]:
                j, run = i, ""
                while j < len(nodes) and nodes[j][0] == "char" and nodes[j][2] == n[2] and not nodes[j][3]:
                    ch = chr(nodes[j][1]) if nodes[j][1] is not None else ""
                    run += ch
                    j += 1
                out.append(self._run(run, n[2]))
                i = j
                continue
            out.append(self.node(n))
            i += 1
        return "".join(out)

    def _run(self, run, typeface):
        if not any(c.isalnum() for c in run):   # 純標點（括號、小數點、逗號）直接輸出
            return "".join(self._char_str(ord(c), typeface) for c in run)
        if typeface == TF_FUNCTION or run.strip() in _FUNCTIONS:
            name = run.strip()
            return ("\\" + name + " ") if name in _FUNCTIONS else r"\mathrm{%s}" % self._esc_text(run)
        return r"\text{%s}" % self._esc_text(run)

    @staticmethod
    def _esc_text(s):
        for a, b in (("\\", r"\textbackslash "), ("{", r"\{"), ("}", r"\}"), ("%", r"\%"), ("$", r"\$"), ("&", r"\&"),
                     ("#", r"\#"), ("_", r"\_")):
            s = s.replace(a, b)
        return s

    def node(self, n):
        kind = n[0]
        if kind == "char":
            _, code, tf, embells = n
            s = self._char_str(code, tf)
            if tf == TF_VECTOR and s.strip():
                s = r"\mathbf{%s}" % s.strip()
            for e in embells:
                tpl = _EMBELL.get(e)
                if tpl is None:
                    self.warnings.append(f"unknown embellishment {e}")
                    continue
                s = tpl % s
            return s
        if kind == "line":
            return self.nodes(n[1])
        if kind == "pile":
            lines = [self.node(x) for x in n[1] if x[0] == "line"]
            return r"\begin{array}{l}" + r"\\ ".join(lines) + r"\end{array}"
        if kind == "matrix":
            _, rows, cols, objs = n
            cells = [self.node(x) for x in objs if x[0] == "line"]
            body = r"\\ ".join(" & ".join(cells[r * cols:(r + 1) * cols]) for r in range(rows))
            return r"\begin{array}{%s}%s\end{array}" % ("c" * cols, body)
        if kind == "tmpl":
            return self.tmpl(n)
        return ""

    def tmpl(self, n):
        _, sel, var, slots = n
        lines = [x for x in slots if x[0] in ("line", "pile")]
        s = [self.node(x) for x in lines]
        g = lambda i: s[i] if i < len(s) else ""
        if sel in _FENCE:
            left, right = _FENCE[sel]
            has_l, has_r = bool(var & 1), bool(var & 2)
            body = g(0)
            if sel == 8:                      # 開區間 ]a, b[
                left, right = "]", "["
            if not has_l and not has_r:
                return body
            return r"\left%s %s \right%s" % (left if has_l else ".", body, right if has_r else ".")
        if sel == 11:                         # 分數
            if var & 1:
                return r"{%s}/{%s}" % (g(0), g(1))
            return r"\frac{%s}{%s}" % (g(0), g(1))
        if sel == 10:                         # 根號
            if var == 1 or len(s) >= 2 and g(1).strip():
                return r"\sqrt[%s]{%s}" % (g(1), g(0))
            return r"\sqrt{%s}" % g(0)
        if sel == 27:
            return "_{%s}" % g(0)
        if sel == 28:
            return "^{%s}" % (g(1) or g(0))
        if sel == 29:
            return "_{%s}^{%s}" % (g(0), g(1))
        if sel == 12:                         # var 1 = 底線（題解最終答案），var 0 = 上線
            return (r"\underline{%s}" if var & 1 else r"\overline{%s}") % g(0)
        if sel == 13:
            return r"\underline{%s}" % g(0)
        if sel == 31:
            return r"\overrightarrow{%s}" % g(0) if var != 1 else r"\overleftarrow{%s}" % g(0)
        if sel == 32:
            return r"\widetilde{%s}" % g(0)
        if sel == 33:
            return r"\widehat{%s}" % g(0)
        if sel == 34:
            return r"\overset{\frown}{%s}" % g(0)
        if sel == 36:
            return r"\cancel{%s}" % g(0)
        if sel == 37:
            return r"\boxed{%s}" % g(0)
        if sel == 23 and var == 32:           # 弧 AB
            return r"\overset{\frown}{%s}" % (s[-1] if s else "")
        if sel in (15, 16, 17, 23, 14, 24, 25, 26, 30, 35):
            # 積分 / 求和 / 極限等：高中內容，初中題冊基本不用 → 盡力輸出並告警
            names = {15: r"\int", 16: r"\sum", 17: r"\prod", 23: r"\lim"}
            self.warnings.append(f"template selector {sel} var {var} rendered approximately")
            if sel in names:
                op = names[sel]
                rest = [x for x in s if x]
                return op + "".join(("_{%s}" if k == 0 else "^{%s}") % x for k, x in enumerate(rest[1:3])) + " " + (rest[0] if rest else "")
            return " ".join(s)
        self.warnings.append(f"unknown template selector {sel} var {var}")
        return " ".join(s)


def _post(latex):
    """清理：合併多餘空白、`^{\\circ}` 保持原樣。"""
    return " ".join(latex.split())


def ole_to_latex(ole_bytes):
    """OLE 對象字節 → LaTeX（失敗時 latex 為空並寫 warnings）。"""
    res = Result()
    try:
        ole = olefile.OleFileIO(io.BytesIO(ole_bytes))
        if not ole.exists("Equation Native"):
            res.warnings.append("no Equation Native stream")
            return res
        data = ole.openstream("Equation Native").read()
        tree = _Parser(data)
        nodes = tree.parse()
        res.warnings.extend(tree.warnings)
        res.latex = _post(_Renderer(res.warnings).nodes(nodes))
    except Exception as e:  # noqa: BLE001 — 單個公式失敗不應中斷整個題冊
        res.warnings.append(f"parse error: {e}")
    return res
