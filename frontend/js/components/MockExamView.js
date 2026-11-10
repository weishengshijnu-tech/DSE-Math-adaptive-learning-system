/**
 * MockExamView — timed mock paper (DSE Paper 2 format). The whole paper is shown at once,
 * answers stay on this device until the paper is handed in, and it is handed in
 * automatically when the time runs out.
 */
const MockExamView = {
    name: 'MockExamView',
    props: ['session', 'questions', 'lang'],
    emits: ['submit'],
    data() {
        return {
            index: 0,
            answers: {},      // { question id: 'A'..'D' }
            flagged: {},      // { question id: true } marked to come back to
            secondsLeft: null,
            timer: null,
            submitting: false,
        };
    },
    template: `
        <div class="mock-view">
            <div class="mock-bar">
                <div class="mock-title">{{ paperTitle }}</div>
                <div class="mock-timer" :class="{ 'mock-timer-low': secondsLeft !== null && secondsLeft <= 300 }">
                    &#9201; {{ clock }}
                </div>
                <div class="mock-count">{{ t('mockAnswered', { n: answeredCount, total: questions.length }) }}</div>
                <button class="btn btn-success" :disabled="submitting" @click="handIn(false)">{{ submitting ? t('submitting') : t('mockHandIn') }}</button>
            </div>

            <div class="mock-grid">
                <button v-for="(q, i) in questions" :key="q.id" class="mock-cell"
                        :class="{ current: i === index, done: !!answers[q.id], flagged: !!flagged[q.id] }"
                        @click="go(i)">{{ i + 1 }}</button>
            </div>

            <div class="question-card" v-if="current">
                <div class="qz-meta">
                    <span class="qz-meta-item qz-source">{{ t('questionLabel') }} {{ index + 1 }} / {{ questions.length }}</span>
                    <button class="btn btn-sm btn-ghost mock-flag" :class="{ on: flagged[current.id] }" @click="toggleFlag">
                        &#9873; {{ flagged[current.id] ? t('mockUnflag') : t('mockFlag') }}
                    </button>
                </div>
                <div class="question-text" ref="questionText" v-html="sanitize(current.question, current.format)"></div>
                <div class="options-list">
                    <button v-for="letter in ['A','B','C','D']" :key="letter" class="option-btn"
                            :class="{ selected: answers[current.id] === letter }" @click="pick(letter)">
                        <span class="option-letter">{{ letter }}</span>
                        <span class="option-text" v-html="sanitize(current.options[letter], current.format)"></span>
                    </button>
                </div>
                <div class="quiz-actions">
                    <button class="btn btn-outline btn-lg" :disabled="index === 0" @click="go(index - 1)">&larr; {{ t('prevQuestion') }}</button>
                    <button v-if="answers[current.id]" class="btn btn-ghost" @click="clear">{{ t('mockClear') }}</button>
                    <button class="btn btn-primary btn-lg" :disabled="index >= questions.length - 1" @click="go(index + 1)">{{ t('nextQuestion') }} &rarr;</button>
                </div>
            </div>
            <p class="mock-hint">{{ t('mockHint') }}</p>
        </div>
    `,
    computed: {
        current() {
            return this.questions[this.index] || null;
        },
        answeredCount() {
            return this.questions.filter(q => this.answers[q.id]).length;
        },
        clock() {
            if (this.secondsLeft === null) return '--:--';
            const m = Math.floor(this.secondsLeft / 60), s = this.secondsLeft % 60;
            return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
        },
        paperTitle() {
            const label = this.session && this.session.label;
            return label && label !== 'mixed' ? t('mockPaperYear', { year: label }) : t('mockPaperMixed');
        },
        storageKey() {
            return 'dse-mock-' + (this.session && this.session.session_id);
        },
    },
    watch: {
        index() {
            this.$nextTick(() => this.renderMath());
        },
    },
    mounted() {
        try {
            const saved = JSON.parse(localStorage.getItem(this.storageKey) || 'null');
            if (saved) {
                this.answers = saved.answers || {};
                this.flagged = saved.flagged || {};
            }
        } catch (e) { /* storage unavailable: answers stay in memory */ }
        const left = this.session && this.session.seconds_left;
        if (left != null) {
            const deadline = Date.now() + left * 1000;
            const tick = () => {
                this.secondsLeft = Math.max(0, Math.round((deadline - Date.now()) / 1000));
                if (this.secondsLeft === 0) this.handIn(true);
            };
            tick();
            this.timer = setInterval(tick, 1000);
        }
        this.$nextTick(() => this.renderMath());
    },
    beforeUnmount() {
        clearInterval(this.timer);
    },
    methods: {
        sanitize(text, format) {
            return KatexRender.htmlWithImages(text || '', format);
        },
        renderMath() {
            const format = this.current && this.current.format;
            KatexRender.typeset(this.$refs.questionText, format);
            this.$el.querySelectorAll('.option-text').forEach(el => KatexRender.typeset(el, format));
        },
        save() {
            try {
                localStorage.setItem(this.storageKey, JSON.stringify({ answers: this.answers, flagged: this.flagged }));
            } catch (e) { /* ignore */ }
        },
        go(i) {
            if (i >= 0 && i < this.questions.length) this.index = i;
        },
        pick(letter) {
            this.answers = { ...this.answers, [this.current.id]: letter };
            this.save();
        },
        clear() {
            const a = { ...this.answers };
            delete a[this.current.id];
            this.answers = a;
            this.save();
        },
        toggleFlag() {
            this.flagged = { ...this.flagged, [this.current.id]: !this.flagged[this.current.id] };
            this.save();
        },
        async handIn(timeUp) {
            if (this.submitting) return;
            if (!timeUp) {
                const blank = this.questions.length - this.answeredCount;
                const msg = blank ? t('mockConfirmBlank', { n: blank }) : t('mockConfirm');
                if (!(await Dialog.confirm(msg))) return;
            }
            this.submitting = true;
            clearInterval(this.timer);
            if (timeUp) Dialog.alert(t('mockTimeUp'));
            this.$emit('submit', { answers: { ...this.answers }, done: () => {
                try { localStorage.removeItem(this.storageKey); } catch (e) { /* ignore */ }
            }, failed: () => { this.submitting = false; } });
        },
    },
};
