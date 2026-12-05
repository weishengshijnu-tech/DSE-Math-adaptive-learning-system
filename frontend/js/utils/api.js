/**
 * API utility — wraps all backend calls
 */
const API = {
    BASE: window.location.origin + '/api',
    _token: null,

    _lang() {
        return window.__lang || 'zh-HK';
    },

    setToken(token) {
        this._token = token;
        if (token) localStorage.setItem('auth_token', token);
        else localStorage.removeItem('auth_token');
    },

    getToken() {
        if (!this._token) {
            this._token = localStorage.getItem('auth_token') || null;
        }
        return this._token;
    },

    getStoredToken() {
        return localStorage.getItem('auth_token') || null;
    },

    _authHeaders() {
        const h = { 'Content-Type': 'application/json' };
        const t = this.getToken();
        if (t) {
            // X-Auth-Token is what the deployed environment actually honours: the hosting
            // reverse proxy replaces Authorization with its own JWT. Authorization is kept
            // so direct/local runs and any non-proxied setup keep working.
            h['X-Auth-Token'] = t;
            h['Authorization'] = 'Bearer ' + t;
        }
        return h;
    },

    async _fetch(path, options = {}) {
        const url = this.BASE + path;
        const defaults = {
            headers: this._authHeaders(),
        };
        // Merge headers properly
        const opts = { ...defaults, ...options };
        if (options.headers) {
            opts.headers = { ...defaults.headers, ...options.headers };
        }
        const resp = await fetch(url, opts);
        let data;
        try {
            data = await resp.json();
        } catch {
            const text = await resp.text().catch(() => '');
            throw new Error(`伺服器錯誤 (${resp.status}): ${text.slice(0, 200)}`);
        }
        if (!resp.ok) {
            // Session gone (expired, logged out elsewhere, password changed): back to the login page
            if (resp.status === 401 && this.getToken() && path !== '/auth/login') {
                this.setToken(null);
                window.dispatchEvent(new CustomEvent('auth-expired'));
            }
            if (resp.status === 403 && data.code === 'MUST_CHANGE_PASSWORD') {
                window.dispatchEvent(new CustomEvent('must-change-password'));
            }
            const err = new Error(data.error || `HTTP ${resp.status}`);
            err.status = resp.status;
            err.code = data.code;
            throw err;
        }
        return data;
    },

    // ── Auth ──────────────────────────────────────────────────────
    login(username, password) {
        return this._fetch('/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password }),
        });
    },

    // Local testing only: the server answers 404 unless DEV_AUTO_LOGIN is set.
    devLogin() {
        return this._fetch('/auth/dev-login', { method: 'POST' });
    },

    getProfile() {
        return this._fetch('/auth/profile');
    },

    logout() {
        return this._fetch('/auth/logout', { method: 'POST' });
    },

    changePassword(oldPassword, newPassword) {
        return this._fetch('/auth/password', {
            method: 'POST',
            body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
        });
    },

    getStudents() {
        return this._fetch('/auth/students');
    },

    createStudent(username, password, displayName) {
        return this._fetch('/auth/students', {
            method: 'POST',
            body: JSON.stringify({ username, password, display_name: displayName }),
        });
    },

    deleteStudent(id) {
        return this._fetch(`/auth/students/${id}`, { method: 'DELETE' });
    },

    // Without a password the server generates one and returns it
    resetStudentPassword(id, password) {
        return this._fetch(`/auth/students/${id}/password`, {
            method: 'PUT',
            body: JSON.stringify(password ? { password } : {}),
        });
    },

    // ── Knowledge Graph ───────────────────────────────────────────
    getKnowledgeGraph(studentId) {
        let url = `/knowledge-graph?lang=${this._lang()}`;
        if (studentId) url += `&student_id=${studentId}`;
        return this._fetch(url);
    },

    // ── Practice Sessions ─────────────────────────────────────────
    createSession(knowledgeCode, count = 5, mode = 'start') {
        return this._fetch('/sessions', {
            method: 'POST',
            body: JSON.stringify({
                knowledge_code: knowledgeCode,
                count: count,
                lang: this._lang(),
                mode: mode,
            }),
        });
    },

    retryWrongSession(sessionId) {
        return this._fetch(`/sessions/${sessionId}/retry-wrong`, {
            method: 'POST',
        });
    },

    getSessionQuestions(sessionId) {
        return this._fetch(`/sessions/${sessionId}/questions`);
    },

    submitAnswer(questionId, answer) {
        return this._fetch(`/questions/${questionId}/answer`, {
            method: 'POST',
            body: JSON.stringify({ answer }),
        });
    },

    completeSession(sessionId) {
        return this._fetch(`/sessions/${sessionId}/complete`, {
            method: 'POST',
        });
    },

    // ── Mock paper ────────────────────────────────────────────────
    getMockPapers() {
        return this._fetch(`/mock-papers?lang=${this._lang()}`);
    },

    createMockSession(year) {
        return this._fetch('/mock-sessions', {
            method: 'POST',
            body: JSON.stringify({ year: year || 'mixed', lang: this._lang() }),
        });
    },

    submitMock(sessionId, answers) {
        return this._fetch(`/sessions/${sessionId}/submit-mock`, {
            method: 'POST',
            body: JSON.stringify({ answers }),
        });
    },

    // ── Settings ──────────────────────────────────────────────────
    getLLMSettings() {
        return this._fetch('/settings/llm');
    },
    saveLLMSettings(settings) {
        return this._fetch('/settings/llm', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },
    testLLMConnection(settings) {
        return this._fetch('/settings/llm/test', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },
    getImageParseLLMSettings() {
        return this._fetch('/settings/image-parse-llm');
    },
    saveImageParseLLMSettings(settings) {
        return this._fetch('/settings/image-parse-llm', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },
    testImageParseLLMConnection(settings) {
        return this._fetch('/settings/image-parse-llm/test', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },
    getMinerUSettings() {
        return this._fetch('/settings/mineru');
    },
    saveMinerUSettings(settings) {
        return this._fetch('/settings/mineru', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },
    testMinerUConnection(settings) {
        return this._fetch('/settings/mineru/test', {
            method: 'POST',
            body: JSON.stringify(settings),
        });
    },

    // ── Upload & Parse ────────────────────────────────────────────
    uploadImage(file) {
        const formData = new FormData();
        formData.append('file', file);
        const url = this.BASE + '/upload/image';
        return fetch(url, {
            method: 'POST',
            headers: { 'Authorization': 'Bearer ' + this.getToken() },
            body: formData,
        }).then(r => r.json().then(data => {
            if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
            return data;
        }));
    },

    parseQuestion(imageFilenames) {
        return this._fetch('/questions/upload', {
            method: 'POST',
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
            }),
        });
    },

    parseQuestionMineru(imageFilenames) {
        return this._fetch('/questions/upload-mineru', {
            method: 'POST',
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
            }),
        });
    },

    parseQuestionMineruStream(imageFilenames) {
        return fetch(this.BASE + '/questions/upload-mineru-stream', {
            method: 'POST',
            headers: this._authHeaders(),
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
            }),
        });
    },

    parseQuestionMineruConvertOnly(imageFilenames) {
        return fetch(this.BASE + '/questions/upload-mineru-stream', {
            method: 'POST',
            headers: this._authHeaders(),
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
                convert_only: true,
            }),
        });
    },

    parseQuestionMd(imageFilenames) {
        return this._fetch('/questions/upload-md', {
            method: 'POST',
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
            }),
        });
    },

    parseQuestionMdStream(imageFilenames) {
        return fetch(this.BASE + '/questions/upload-md-stream', {
            method: 'POST',
            headers: this._authHeaders(),
            body: JSON.stringify({
                image_filenames: imageFilenames,
                lang: this._lang(),
            }),
        });
    },

    extractFromText(text) {
        return fetch(this.BASE + '/questions/extract-from-text', {
            method: 'POST',
            headers: this._authHeaders(),
            body: JSON.stringify({
                text: text,
                lang: this._lang(),
            }),
        });
    },

    // ── Dashboard ─────────────────────────────────────────────────
    getDashboard(studentId) {
        let url = '/dashboard';
        if (studentId) url += `?student_id=${studentId}`;
        return this._fetch(url);
    },

    // ── User Questions ────────────────────────────────────────────
    getUserQuestions(filters = {}) {
        const params = new URLSearchParams();
        if (filters.knowledge_code) params.set('knowledge_code', filters.knowledge_code);
        if (filters.keyword) params.set('keyword', filters.keyword);
        if (filters.exam_year) params.set('exam_year', filters.exam_year);
        if (filters.is_approved !== undefined && filters.is_approved !== '') params.set('is_approved', filters.is_approved);
        if (filters.question_type) params.set('question_type', filters.question_type);
        if (filters.language) params.set('language', filters.language);
        if (filters.page) params.set('page', filters.page);
        if (filters.per_page) params.set('per_page', filters.per_page);
        return this._fetch(`/user-questions?${params.toString()}`);
    },

    createUserQuestion(data) {
        return this._fetch('/user-questions', {
            method: 'POST',
            body: JSON.stringify(data),
        });
    },

    updateUserQuestion(questionId, data) {
        return this._fetch(`/user-questions/${questionId}`, {
            method: 'PUT',
            body: JSON.stringify(data),
        });
    },

    deleteUserQuestion(questionId) {
        return this._fetch(`/user-questions/${questionId}`, {
            method: 'DELETE',
        });
    },

    batchUserQuestions(action, ids, questionType) {
        const body = { action, ids };
        if (questionType) body.question_type = questionType;
        return this._fetch('/user-questions/batch', {
            method: 'POST',
            body: JSON.stringify(body),
        });
    },

    calibrateUserQuestions(knowledgeCode) {
        return this._fetch('/user-questions/calibrate', {
            method: 'POST',
            body: JSON.stringify(knowledgeCode ? { knowledge_code: knowledgeCode } : {}),
        });
    },

    deleteQuestionImage(questionId, filename) {
        return this._fetch(`/user-questions/${questionId}/images/${encodeURIComponent(filename)}`, {
            method: 'DELETE',
        });
    },

    resizeImage(filename, width, height) {
        return this._fetch(`/images/${encodeURIComponent(filename)}/resize`, {
            method: 'POST',
            body: JSON.stringify({ width, height }),
        });
    },

    getParseCache() {
        return this._fetch('/parse-cache');
    },

    deleteParseCache(id) {
        return this._fetch(`/parse-cache/${id}`, { method: 'DELETE' });
    },

    clearParseCache() {
        return this._fetch('/parse-cache', { method: 'DELETE' });
    },

    // ── Prompt Settings (editable AI prompts) ─────────────────────
    getPrompts() {
        return this._fetch('/settings/prompts');
    },
    savePrompts(prompts) {
        return this._fetch('/settings/prompts', {
            method: 'POST',
            body: JSON.stringify(prompts),
        });
    },
    getDefaultPrompts() {
        return this._fetch('/settings/prompts/defaults');
    },
    resetPrompts() {
        return this._fetch('/settings/prompts/reset', { method: 'POST' });
    },

    // ── LLM Review ────────────────────────────────────────────────
    reviewQuestion(questionId) {
        return this._fetch('/questions/review', {
            method: 'POST',
            body: JSON.stringify({ question_id: questionId }),
        });
    },

    applyQuestionFix(questionId, corrected) {
        return this._fetch(`/user-questions/${questionId}/apply-fix`, {
            method: 'POST',
            body: JSON.stringify({ corrected }),
        });
    },
};
