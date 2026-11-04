/**
 * Math rendering utility — unified entry point for both formats:
 *  - format === 'latex': raw LaTeX source (format-imported DSE questions) -> LatexDraft + MathJax
 *  - anything else (legacy AI-generated questions): KaTeX auto-render, as before
 */
const KatexRender = {
    sanitize(text) {
        if (!text) return '';
        let t = text;
        t = t.replace(/\\\[/g, '$$').replace(/\\\]/g, '$$');
        t = t.replace(/\\\(/g, '$').replace(/\\\)/g, '$');
        // Fix \\) appearing inside $...$ or $$...$$ (invalid KaTeX command)
        t = t.replace(/\$\$[\s\S]*?\$\$|\$[^$]*?\$/g, (m) => m.replace(/\\\)/g, ')'));
        return t;
    },

    render(el) {
        if (!el) return;
        if (typeof renderMathInElement === 'function') {
            renderMathInElement(el, {
                delimiters: [
                    { left: '$$', right: '$$', display: true },
                    { left: '$', right: '$', display: false },
                ],
                throwOnError: false,
                errorColor: '#cc0000',
            });
        }
    },

    escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.appendChild(document.createTextNode(text));
        return div.innerHTML;
    },

    isLatex(format) {
        return format === 'latex';
    },

    /** text -> HTML string, ready for v-html. Picks the conversion path by `format`. */
    html(text, format) {
        if (!text) return '';
        if (this.isLatex(format)) return LatexDraft.html(text);
        return this.escapeHtml(this.sanitize(text));
    },

    /** Same as html(), plus the custom ![alt](file){width=…} image syntax used by legacy AI-generated questions. */
    htmlWithImages(text, format) {
        if (!text) return '';
        if (this.isLatex(format)) return LatexDraft.html(text);
        let t = this.escapeHtml(this.sanitize(text));
        t = t.replace(/!\[([^\]]*)\]\(([^)]+)\)(?:\{([^}]*)\})?/g, (match, alt, fname, styles) => {
            let style = '';
            if (styles) {
                const w = styles.match(/width=(\d+)/);
                const h = styles.match(/height=(\d+)/);
                if (w) style += `width:${w[1]}px;`;
                if (h) style += `height:${h[1]}px;`;
            }
            const src = '/api/images/' + encodeURIComponent(fname);
            return `<img src="${src}" alt="${alt || ''}" style="${style}max-width:100%;border-radius:4px;" />`;
        });
        return t;
    },

    /** Steps/solution text -> HTML string, one <div class="step-line"> per non-empty line. */
    htmlSolution(text, format) {
        if (!text) return '';
        if (this.isLatex(format)) return LatexDraft.html(text);
        const t = this.escapeHtml(this.sanitize(text));
        const steps = t.split('\n').filter((s) => s.trim());
        return steps.map((step) => '<div class="step-line">' + step.trim() + '</div>').join('');
    },

    /**
     * Typeset an element's current innerHTML. For 'latex' this must run through MathJax
     * (KaTeX must never touch a latex-format element); for everything else, the existing
     * KaTeX auto-render path. Calls are chained onto a shared promise so overlapping
     * typesets (e.g. several options re-rendering at once) never race MathJax's
     * clear/typeset cycle against each other.
     */
    typeset(el, format) {
        if (!el) return;
        if (!this.isLatex(format)) {
            this.render(el);
            return;
        }
        if (typeof MathJax === 'undefined' || !MathJax.typesetPromise) return;
        this._chain = (this._chain || Promise.resolve())
            .then(() => MathJax.typesetClear([el]))
            .then(() => MathJax.typesetPromise([el]))
            .catch((err) => console.error('MathJax typeset error', err));
    },
};
