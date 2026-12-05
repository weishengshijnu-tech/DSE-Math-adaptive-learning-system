/**
 * LatexDraft — render LaTeX-sourced questions (raw_ai_json.format === "latex") to HTML.
 *
 * Ported from the macOS app's Rendering/LatexDraftHTML.swift + LatexFigures.swift
 * ("草稿预览" / draft preview): a quick, approximate conversion of body commands
 * (bold, lists, tables, \hfill, …) while formulas are left as \( … \) / \[ … \]
 * for MathJax to typeset. TikZ figures show as a placeholder (pre-compiled to SVG
 * at import time in the real pipeline; not reproduced here).
 *
 * Mirrors the Swift version's step order:
 *   strip comments -> stash tikz/math/images -> HTML-escape -> tables -> lists
 *   -> text commands -> spacing -> paragraphs -> unstash.
 */
const LatexDraft = {
    html(latex) {
        return this.render(latex).html;
    },

    render(latex) {
        const keep = [];
        const stash = (h) => {
            keep.push(h);
            return '' + (keep.length - 1) + '';
        };

        let s = this._stripComments(latex || '');

        // 1. TikZ figures: placeholder (real pipeline pre-compiles these to SVG at import time)
        s = s.replace(/\\begin\{tikzpicture\}[\s\S]*?\\end\{tikzpicture\}/g, () =>
            stash('<span class="draft-fig">TikZ 圖（暫未渲染）</span>'));

        // 2. Formulas: hand raw LaTeX to MathJax untouched (extracted before body-command conversion)
        const mathEnvs = 'align\\*?|equation\\*?|gather\\*?|multline\\*?|eqnarray\\*?';
        s = s.replace(new RegExp('\\\\begin\\{(' + mathEnvs + ')\\}[\\s\\S]*?\\\\end\\{\\1\\}', 'g'), (m) =>
            stash(this._esc(m)));
        s = s.replace(/\$\$([\s\S]+?)\$\$/g, (_, g1) => stash('\\[' + this._esc(g1) + '\\]'));
        s = s.replace(/\\\[([\s\S]+?)\\\]/g, (_, g1) => stash('\\[' + this._esc(g1) + '\\]'));
        s = s.replace(/\\\(([\s\S]+?)\\\)/g, (_, g1) => stash('\\(' + this._esc(g1) + '\\)'));
        s = s.replace(/(?<!\\)\$((?:[^$\\]|\\[\s\S])+?)\$/g, (_, g1) => stash('\\(' + this._esc(g1) + '\\)'));

        // 3. Images
        s = s.replace(/\\includegraphics(?:\[([^\]]*)\])?\{([^{}]+)\}/g, (_, opts, name) => {
            const pixels = (opts || '').match(/^width\s*=\s*(\d+)px$/);
            const width = pixels ? `min(100%, ${Number(pixels[1])}px)` : `${Math.round(this._imgWidth(opts || '') * 100)}%`;
            const src = '/api/images/' + encodeURIComponent(name.trim());
            return stash(`<img class="draft-img" style="width:${width}" src="${src}">`);
        });

        s = this._esc(s);
        s = this._tables(s, stash);
        s = this._lists(s);
        s = this._textCommands(s);
        s = this._spacing(s);
        s = this._paragraphs(s);

        // Unstash (up to 3 levels deep — e.g. a formula inside a table cell)
        for (let i = 0; i < 3 && s.indexOf('') !== -1; i++) {
            s = s.replace(/(\d+)/g, (_, idx) => keep[Number(idx)] || '');
        }

        const unknown = [];
        s.replace(/<span class='unknown'>\\([A-Za-z]+)<\/span>/g, (_, cmd) => {
            unknown.push(cmd);
            return '';
        });

        return { html: `<div class="draft">${s}</div>`, unknown };
    },

    /** MathJax tex.macros — must match the config in index.html */
    mathJaxMacros: {
        boldsymbol: ['\\mathbf{#1}', 1],
        bm: ['\\mathbf{#1}', 1],
        cis: '\\operatorname{cis}',
        shaded: ['{#1}', 1],
    },

    _stripComments(s) {
        return s.replace(/(?<!\\)%[^\n]*/g, '');
    },

    _esc(s) {
        return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    },

    /** width=0.6\linewidth / \textwidth -> 0.6; default 0.6, clamped to [0.1, 1] */
    _imgWidth(opts) {
        const m = opts.match(/width\s*=\s*([0-9.]+)\s*\\(?:line|text)width/);
        if (!m) return 0.6;
        const n = parseFloat(m[1]);
        if (!isFinite(n)) return 0.6;
        return Math.min(1, Math.max(0.1, n));
    },

    _tables(s, stash) {
        for (let i = 0; i < 3 && s.indexOf('\\begin{tabular') !== -1; i++) {
            s = this._table(s, stash);
        }
        return s;
    },

    _table(s, stash) {
        const re = /\\begin\{tabular\*?\}(?:\[[^\]]*\])?(?:\{[^{}]*\})?\{((?:[^{}]|\{[^{}]*\})*)\}((?:(?!\\begin\{tabular)[\s\S])*?)\\end\{tabular\*?\}/g;
        return s.replace(re, (_, colspec, body) => {
            const ruled = colspec.indexOf('|') !== -1 || body.indexOf('\\hline') !== -1;
            const rows = body
                .replace(/\\(?:hline|cline\{[^{}]*\})/g, '')
                .split('\\\\')
                .map((r) => r.trim())
                .filter((r) => r.length > 0);
            const rowsHtml = rows
                .map((row) => {
                    const cells = row.split('&amp;').map((cell) => {
                        let c = cell.trim();
                        let span = '';
                        const mc = c.match(/^\\multicolumn\{(\d+)\}\{[^{}]*\}\{([\s\S]*)\}$/);
                        if (mc) {
                            span = ` colspan='${mc[1]}'`;
                            c = mc[2];
                        }
                        return `<td${span}>${this._spacing(this._textCommands(c))}</td>`;
                    });
                    return '<tr>' + cells.join('') + '</tr>';
                })
                .join('');
            return stash(`<table class='${ruled ? 'ruled' : ''}'>${rowsHtml}</table>`);
        });
    },

    /** enumerate / itemize -> numbered blocks (label=… from enumitem: supports \Alph*, \Roman*, \alph*, \roman*, \arabic*) */
    _lists(s) {
        if (s.indexOf('\\begin{enumerate}') === -1 && s.indexOf('\\begin{itemize}') === -1) return s;
        const re = /\\begin\{(enumerate|itemize)\}(?:\[([^\]]*)\])?|\\end\{(enumerate|itemize)\}|\\item(?:\[([^\]]*)\])?/g;
        const defaults = ['\\arabic*.', '(\\alph*)', '\\roman*.', '\\Alph*.'];
        const stack = [];
        let out = '';
        let pos = 0;
        let m;
        while ((m = re.exec(s)) !== null) {
            out += s.slice(pos, m.index);
            pos = m.index + m[0].length;
            if (m[1] !== undefined) {
                const ordered = m[1] === 'enumerate';
                let label = ordered ? defaults[Math.min(stack.length, 3)] : '•';
                if (m[2] !== undefined) {
                    const lm = m[2].match(/label\s*=\s*(\{[^{}]*\}|[^,]+)/);
                    if (lm) label = lm[1].replace(/^[{}\s]+|[{}\s]+$/g, '');
                }
                stack.push({ ordered, label, n: 0, open: false });
                out += "<div class='list'>";
            } else if (m[3] !== undefined) {
                const top = stack.pop();
                if (top) out += (top.open ? '</div></div>' : '') + '</div>';
            } else if (stack.length > 0) {
                const top = stack.pop();
                if (top.open) out += '</div></div>';
                top.n += 1;
                top.open = true;
                const label = m[4] !== undefined ? m[4] : (top.ordered ? this._formatLabel(top.label, top.n) : top.label);
                out += `<div class='item'><span class='lbl'>${label}</span><div class='body'>`;
                stack.push(top);
            }
        }
        out += s.slice(pos);
        while (stack.length > 0) {
            const top = stack.pop();
            out += (top.open ? '</div></div>' : '') + '</div>';
        }
        return out;
    },

    _formatLabel(label, n) {
        return label
            .replace(/\\arabic\*/g, String(n))
            .replace(/\\alph\*/g, this._letter(n, false))
            .replace(/\\Alph\*/g, this._letter(n, true))
            .replace(/\\roman\*/g, this._roman(n).toLowerCase())
            .replace(/\\Roman\*/g, this._roman(n))
            .replace(/\\textbf/g, '')
            .replace(/[{}]/g, '');
    },

    _letter(n, upper) {
        if (n < 1 || n > 26) return String(n);
        const base = upper ? 64 : 96;
        return String.fromCharCode(base + n);
    },

    _roman(n) {
        const table = [[10, 'X'], [9, 'IX'], [5, 'V'], [4, 'IV'], [1, 'I']];
        let out = '';
        for (const [v, r] of table) {
            while (n >= v) { out += r; n -= v; }
        }
        return out;
    },

    /** Body commands with one brace argument (applied repeatedly, innermost-first, to support nesting) */
    _textCommands(s) {
        const wraps = [
            [/\\(?:textbf|mathbf|bf)(?:\[[^\]]*\])*\{([^{}]*)\}/g, '<b>', '</b>'],
            [/\\(?:textit|emph|textsl)(?:\[[^\]]*\])*\{([^{}]*)\}/g, '<i>', '</i>'],
            [/\\(?:underline|uline)(?:\[[^\]]*\])*\{([^{}]*)\}/g, '<u>', '</u>'],
            [/\\(?:text|mbox|textrm|textnormal|hbox|makebox)(?:\[[^\]]*\])*\{([^{}]*)\}/g, '', ''],
            [/\\textsuperscript(?:\[[^\]]*\])*\{([^{}]*)\}/g, '<sup>', '</sup>'],
            [/\\textsubscript(?:\[[^\]]*\])*\{([^{}]*)\}/g, '<sub>', '</sub>'],
            [/\\shaded(?:\[[^\]]*\])*\{([^{}]*)\}/g, "<span style='background:#e4e4e4'>", '</span>'],
            [/\\smash(?:\[[^\]]*\])*\{([^{}]*)\}/g, '', ''],
            [/\\(?:phantom|hphantom)(?:\[[^\]]*\])*\{([^{}]*)\}/g, "<span style='visibility:hidden'>", '</span>'],
            [/\\(?:fbox|framebox)(?:\[[^\]]*\])*\{([^{}]*)\}/g, "<span style='border:1px solid #333;padding:1px 4px;display:inline-block'>", '</span>'],
        ];
        for (let i = 0; i < 4; i++) {
            const before = s;
            for (const [re, open, close] of wraps) {
                s = s.replace(re, (_, g1) => open + g1 + close);
            }
            s = s.replace(/\\begin\{(center|flushleft|flushright|solution|minipage|varwidth)\}(?:\[[^\]]*\])?(?:\{[^{}]*\})?([\s\S]*?)\\end\{\1\}/g, (_, env, body) => {
                const cls = env === 'center' ? 'center' : env === 'flushright' ? 'r' : '';
                return `<div class='${cls}'>${body}</div>`;
            });
            if (s === before) break;
        }
        return s;
    },

    _spacing(s) {
        s = s.replace(/\\(?:vspace|hspace|setcounter|addtocounter|setlength|fontsize|renewcommand|newcommand)\*?(?:\{[^{}]*\})+/g, '');
        s = s.replace(/\\(?:centering|raggedright|raggedleft|noindent|small|footnotesize|scriptsize|large|Large|LARGE|normalsize|selectfont|medskip|bigskip|smallskip|newpage|clearpage|par|indent|vfill)\b/g, '');
        // \hfill: right-align the rest of the line (commonly "(2 marks)")
        s = s.replace(/\\hfill\s*((?:(?!\\\\)[^\n])*)/g, (_, rest) => `<span class='r'>${rest}</span>`);
        s = s.replace(/\\\\(?:\[[^\]]*\])?|\\newline\b/g, '<br>');
        const simple = [
            ['\\qquad', '&emsp;&emsp;'], ['\\quad', '&emsp;'], ['\\,', '&thinsp;'], ['\\;', '&ensp;'], ['\\ ', ' '],
            ['\\textbullet', '•'], ['\\textdegree{}', '°'], ['\\textdegree', '°'], ['\\cr', '<br>'],
            ['\\ldots', '…'], ['\\dots', '…'], ['\\cdots', '⋯'], ['\\textendash', '–'], ['\\textemdash', '—'],
            ['\\$', '$'], ['\\%', '%'], ['\\&amp;', '&amp;'], ['\\#', '#'], ['\\_', '_'], ['\\{', '{'], ['\\}', '}'],
            ['``', '“'], ["''", '”'], ['~', '&nbsp;'],
        ];
        for (const [a, b] of simple) s = s.split(a).join(b);
        // Remaining unrecognized commands: show them greyed-out (visible in the draft, harmless after unstash)
        s = s.replace(/\\([A-Za-z]+)\*?/g, (_, cmd) => `<span class='unknown'>\\${cmd}</span>`);
        s = s.replace(/[{}]/g, '');
        return s;
    },

    /** blank line -> paragraph; line break inside a paragraph is a space, unless it holds \hfill markers or is already multi-line */
    _paragraphs(s) {
        return s
            .split(/\n[ \t]*\n/)
            .map((b) => b.trim())
            .filter((b) => b.length > 0)
            .map((block) => {
                const sep = block.indexOf("class='r'") !== -1 || block.indexOf('\n') !== -1 ? '<br>' : ' ';
                return "<div class='p'>" + block.split('\n').join(sep) + '</div>';
            })
            .join('');
    },
};
