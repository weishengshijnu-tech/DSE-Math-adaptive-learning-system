/**
 * In-page dialogs replacing window.alert / confirm / prompt (which look out of place
 * and are hard to use on phones). All return Promises.
 *   Dialog.alert(msg)                     → toast, auto-dismisses
 *   await Dialog.confirm(msg, {danger})   → true / false
 *   await Dialog.prompt(msg, {value})     → string, or null when cancelled
 *   await Dialog.show(title, body)        → modal with selectable text (e.g. a new password)
 */
const Dialog = {
    _esc(text) {
        const div = document.createElement('div');
        div.textContent = text == null ? '' : String(text);
        return div.innerHTML;
    },

    _label(key, fallback) {
        return (typeof t === 'function' && t(key) !== key) ? t(key) : fallback;
    },

    alert(message) {
        let host = document.getElementById('toast-host');
        if (!host) {
            host = document.createElement('div');
            host.id = 'toast-host';
            host.setAttribute('role', 'status');
            host.setAttribute('aria-live', 'polite');
            document.body.appendChild(host);
        }
        const el = document.createElement('div');
        el.className = 'toast';
        el.textContent = message == null ? '' : String(message);
        el.addEventListener('click', () => el.remove());
        host.appendChild(el);
        setTimeout(() => el.classList.add('toast-out'), 3600);
        setTimeout(() => el.remove(), 4000);
        return Promise.resolve();
    },

    _modal({ title, body, input, okText, cancelText, danger, selectable }) {
        return new Promise((resolve) => {
            const overlay = document.createElement('div');
            overlay.className = 'dlg-overlay';
            overlay.innerHTML = `
                <div class="dlg" role="dialog" aria-modal="true">
                    ${title ? `<div class="dlg-title">${this._esc(title)}</div>` : ''}
                    <div class="dlg-body${selectable ? ' dlg-selectable' : ''}">${this._esc(body)}</div>
                    ${input ? `<input class="form-input dlg-input" type="${input.type || 'text'}" value="${this._esc(input.value || '')}">` : ''}
                    <div class="dlg-actions">
                        ${cancelText ? `<button class="btn btn-outline dlg-cancel">${this._esc(cancelText)}</button>` : ''}
                        <button class="btn ${danger ? 'btn-danger' : 'btn-primary'} dlg-ok">${this._esc(okText)}</button>
                    </div>
                </div>`;
            document.body.appendChild(overlay);
            const field = overlay.querySelector('.dlg-input');
            const finish = (ok) => {
                document.removeEventListener('keydown', onKey);
                overlay.remove();
                resolve(input ? (ok ? field.value : null) : ok);
            };
            const onKey = (e) => {
                if (e.key === 'Escape' && cancelText) finish(false);
                if (e.key === 'Enter' && (!field || document.activeElement === field)) finish(true);
            };
            document.addEventListener('keydown', onKey);
            overlay.querySelector('.dlg-ok').addEventListener('click', () => finish(true));
            const cancel = overlay.querySelector('.dlg-cancel');
            if (cancel) cancel.addEventListener('click', () => finish(false));
            overlay.addEventListener('click', (e) => { if (e.target === overlay && cancelText) finish(false); });
            (field || overlay.querySelector('.dlg-ok')).focus();
        });
    },

    confirm(message, opts = {}) {
        return this._modal({
            title: opts.title,
            body: message,
            okText: opts.okText || this._label('confirm', '確認'),
            cancelText: this._label('cancel', '取消'),
            danger: opts.danger,
        });
    },

    prompt(message, opts = {}) {
        return this._modal({
            title: opts.title,
            body: message,
            input: { value: opts.value, type: opts.type },
            okText: this._label('confirm', '確認'),
            cancelText: this._label('cancel', '取消'),
        });
    },

    show(title, body) {
        return this._modal({ title, body, okText: this._label('close', '關閉'), selectable: true });
    },
};
