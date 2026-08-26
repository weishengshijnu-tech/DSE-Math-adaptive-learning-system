/**
 * KaTeX rendering utility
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
};
