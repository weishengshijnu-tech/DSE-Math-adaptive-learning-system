"""
把含 MathType OLE 公式的 .docx 抽成段落序列。

每個段落輸出 {"text", "notes", "images"}:
  text   : 正文，公式內聯為 $LaTeX$（段內的 [[IMG:xxx]] 為圖片佔位符）
  notes  : 浮動文本框裡的文字（題冊把「~香港中學文憑 2020 卷一 第3題」「新題目」放在文本框中）
  images : 本段引用的圖片文件名（已導出到 out_dir）
公式轉換失敗時以 `[[FORMULA?]]` 佔位並記入 warnings。
WMF 圖片經 wmf2svg 轉 SVG（無轉換器時保留原文件）。
"""
import os
import re
import shutil
import subprocess
import zipfile

from lxml import etree

from .mtef_to_latex import ole_to_latex

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "v": "urn:schemas-microsoft-com:vml",
    "o": "urn:schemas-microsoft-com:office:office",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}


# w:sym（Symbol / Wingdings 字體裡的特殊字符）→ Unicode
SYM_MAP = {
    ("Symbol", 0xD0): "∠", ("Symbol", 0xB0): "°", ("Symbol", 0x2D): "−", ("Symbol", 0x70): "π",
    ("Symbol", 0x7E): "∼", ("Symbol", 0x40): "≅", ("Symbol", 0xA3): "≤", ("Symbol", 0xB3): "≥",
    ("Symbol", 0x5E): "⊥", ("Symbol", 0xB4): "×", ("Symbol", 0x71): "θ", ("Symbol", 0xB9): "≠",
    ("Symbol", 0x61): "α", ("Symbol", 0x62): "β", ("Symbol", 0x66): "φ", ("Symbol", 0xBA): "≡",
    ("Symbol", 0xB8): "÷", ("Symbol", 0xBB): "≈", ("Symbol", 0xA2): "′", ("Symbol", 0xB1): "±",
    ("Symbol", 0xA5): "∞", ("Symbol", 0xD6): "√", ("Symbol", 0xAE): "→",
    ("Wingdings 3", 0x72): "△", ("Wingdings 3", 0x81): "△",
    ("Wingdings", 0x6E): "■", ("Wingdings", 0x75): "◆", ("Wingdings", 0xAB): "☆", ("Wingdings", 0x6C): "●",
}


def _pua(text):
    """Symbol 字體的私用區字符 U+F0xx：ASCII 範圍（數字、標點）直接還原。"""
    return "".join(chr(ord(c) - 0xF000) if 0xF020 <= ord(c) <= 0xF07E else c for c in text)


def _q(prefix, name):
    return "{%s}%s" % (NS[prefix], name)


def _rels(z):
    root = etree.fromstring(z.read("word/_rels/document.xml.rels"))
    return {e.get("Id"): e.get("Target") for e in root}


class DocxExtractor:
    def __init__(self, path, out_dir, prefix):
        self.z = zipfile.ZipFile(path)
        self.rels = _rels(self.z)
        self.out_dir, self.prefix = out_dir, prefix
        self.warnings = []
        self.formula_count = 0
        self._img_n = 0
        self._img_cache = {}
        os.makedirs(out_dir, exist_ok=True)

    # ── 圖片 ──────────────────────────────────────────────────────────
    def _export_image(self, rid):
        target = self.rels.get(rid)
        if not target:
            return None
        if rid in self._img_cache:
            return self._img_cache[rid]
        member = "word/" + target.lstrip("/").replace("word/", "", 1)
        try:
            data = self.z.read(member)
        except KeyError:
            return None
        ext = member.rsplit(".", 1)[-1].lower()
        self._img_n += 1
        base = f"{self.prefix}_{self._img_n:02d}"
        raw = os.path.join(self.out_dir, base + "." + ext)
        with open(raw, "wb") as f:
            f.write(data)
        name = base + "." + ext
        if ext == "wmf" and shutil.which("wmf2svg"):
            svg = os.path.join(self.out_dir, base + ".svg")
            res = subprocess.run(["wmf2svg", "-o", svg, raw], capture_output=True)
            if res.returncode == 0 and os.path.exists(svg) and os.path.getsize(svg) > 0:
                os.remove(raw)
                name = base + ".svg"
            else:
                self.warnings.append(f"wmf2svg failed for {member}")
        self._img_cache[rid] = name
        return name

    # ── 公式 ──────────────────────────────────────────────────────────
    def _formula(self, obj):
        ole = obj.find(".//o:OLEObject", NS)
        if ole is None:
            return None
        target = self.rels.get(ole.get(_q("r", "id")))
        if not target:
            return None
        try:
            data = self.z.read("word/" + target)
        except KeyError:
            return None
        self.formula_count += 1
        res = ole_to_latex(data)
        for w in res.warnings:
            self.warnings.append(f"{target}: {w}")
        if not res.latex.strip():
            return "[[FORMULA?]]"
        return "\\(" + res.latex + "\\)"

    # ── 段落 ──────────────────────────────────────────────────────────
    def _walk(self, el, out, notes, images):
        for ch in el:
            tag = ch.tag
            if tag == _q("mc", "Fallback"):
                continue
            if tag == _q("w", "t"):
                out.append(_pua(ch.text or ""))
            elif tag == _q("w", "sym"):
                font, code = ch.get(_q("w", "font")), int((ch.get(_q("w", "char")) or "0"), 16)
                key = (font, code & 0xFF)
                if key in SYM_MAP:
                    out.append(SYM_MAP[key])
                else:
                    out.append("[[SYM?]]")
                    self.warnings.append(f"unmapped w:sym {font} {code:X}")
            elif tag == _q("w", "tab"):
                out.append("\t")
            elif tag in (_q("w", "br"), _q("w", "cr")):
                out.append("\n")
            elif tag == _q("w", "object"):
                f = self._formula(ch)
                if f is not None:
                    out.append(f)
                else:                                   # 非公式的嵌入對象（圖）
                    for im in ch.iter(_q("v", "imagedata")):
                        name = self._export_image(im.get(_q("r", "id")))
                        if name:
                            out.append(f"[[IMG:{name}]]")
                            images.append(name)
            elif tag == _q("w", "txbxContent"):
                lines = []
                for p in ch.iter(_q("w", "p")):
                    o2, n2, i2 = [], [], []
                    self._walk(p, o2, n2, i2)
                    t = "".join(o2).strip()
                    if t:
                        lines.append(t)
                    images.extend(i2)
                notes.append(" ".join(lines))
            elif tag == _q("a", "blip"):
                name = self._export_image(ch.get(_q("r", "embed")))
                if name:
                    out.append(f"[[IMG:{name}]]")
                    images.append(name)
            elif tag == _q("v", "imagedata"):
                name = self._export_image(ch.get(_q("r", "id")))
                if name:
                    out.append(f"[[IMG:{name}]]")
                    images.append(name)
            else:
                self._walk(ch, out, notes, images)

    def paragraphs(self):
        root = etree.fromstring(self.z.read("word/document.xml"))
        body = root.find("w:body", NS)
        result = []
        for blk in body:
            if blk.tag == _q("w", "tbl"):
                rows, images, notes = [], [], []
                for tr in blk.iter(_q("w", "tr")):
                    cells = []
                    for tc in tr.findall("w:tc", NS):
                        parts = []
                        for p in tc.iter(_q("w", "p")):
                            o2 = []
                            self._walk(p, o2, notes, images)
                            t = "".join(o2).strip()
                            if t:
                                parts.append(t)
                        cells.append(" ".join(parts))
                    rows.append(cells)
                result.append({"text": "\n".join(" | ".join(r) for r in rows), "table": rows,
                               "notes": [n for n in notes if n], "images": images})
                continue
            if blk.tag != _q("w", "p"):
                continue
            out, notes, images = [], [], []
            self._walk(blk, out, notes, images)
            text = "".join(out)
            if text.strip() or notes or images:
                result.append({"text": text, "notes": [n for n in notes if n], "images": images})
        return result


def extract(path, out_dir, prefix):
    ex = DocxExtractor(path, out_dir, prefix)
    paras = ex.paragraphs()
    return paras, ex.warnings, ex.formula_count
