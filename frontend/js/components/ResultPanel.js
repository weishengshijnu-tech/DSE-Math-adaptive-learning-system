/**
 * ResultPanel component — session completion summary with DSE level estimation
 */
const ResultPanel = {
    name: 'ResultPanel',
    props: ['result', 'lang'],
    emits: ['back-to-map', 'retry', 'retry-wrong', 'continue-practice'],
    components: { LevelEstimate },
    template: `
        <div class="result-panel">
            <!-- Mock paper -->
            <div v-if="isMock" class="result-header">
                <div class="result-icon">&#128221;</div>
                <div class="result-title result-unlocked">{{ t('mockResultTitle') }}</div>
                <div class="result-message">{{ result.label && result.label !== 'mixed' ? t('mockPaperYear', { year: result.label }) : t('mockPaperMixed') }}</div>
                <div v-if="result.late" class="result-pass-status pass-info">{{ t('mockLate') }}</div>
                <div class="result-stats">
                    <div class="stat-item">
                        <div class="stat-value">{{ result.correct_count }}/{{ result.total_questions }}</div>
                        <div class="stat-label">{{ t('correctCount') }}</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">{{ result.accuracy }}%</div>
                        <div class="stat-label">{{ t('accuracy') }}</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">{{ result.answered }}</div>
                        <div class="stat-label">{{ t('mockAnsweredLabel') }}</div>
                    </div>
                </div>
                <LevelEstimate :position="result.position" scope="overall" />
                <div class="mock-topics">
                    <h3>{{ t('mockByTopic') }}</h3>
                    <div class="topic-row" v-for="tp in result.topics" :key="tp.code">
                        <div class="topic-row-info">
                            <span class="topic-row-code">{{ tp.code }}</span>
                            <span class="topic-row-name">{{ lang === 'en' ? tp.name_en : tp.name }}</span>
                        </div>
                        <div class="topic-row-bar">
                            <div class="topic-row-fill" :style="{ width: (tp.correct / tp.total * 100) + '%', background: barColor(tp.correct / tp.total * 100) }"></div>
                        </div>
                        <span class="topic-row-pct">{{ tp.correct }}/{{ tp.total }}</span>
                    </div>
                    <p class="mock-hint">{{ t('mockAfterNote') }}</p>
                </div>
            </div>

            <!-- Header -->
            <div v-else class="result-header">
                <div class="result-icon">
                    <template v-if="result.action === 'EXCELLENT'">&#127881;</template>
                    <template v-else>&#128218;</template>
                </div>
                <div class="result-title" :class="result.action === 'EXCELLENT' ? 'result-unlocked' : 'result-remedial'">
                    <template v-if="result.action === 'EXCELLENT'">{{ t('excellentTitle') }}</template>
                    <template v-else>{{ t('practiceTitle') }}</template>
                </div>
                <div class="result-message">{{ result.message }}</div>
                <div v-if="result.passed" class="result-pass-status pass-ok">
                    {{ t('passOk') }}<template v-if="result.unlocked_next && result.unlocked_next.length"> · {{ t('passUnlocked', { codes: result.unlocked_next.join(', ') }) }}</template>
                </div>
                <div v-else-if="result.pass_blocked_reason === 'retry'" class="result-pass-status pass-info">{{ t('passBlockedRetry') }}</div>
                <div v-else-if="result.pass_blocked_reason === 'too_few_scored'" class="result-pass-status pass-info">{{ t('passBlockedFewScored', passInfo) }}</div>
                <div v-else-if="result.pass_blocked_reason === 'below_threshold'" class="result-pass-status pass-info">{{ t('passBlockedBelow', passInfo) }}</div>
                <div v-if="result.passed && result.pass_probability != null" class="result-pass-status pass-info">{{ t('passProgress', passInfo) }}</div>
                <div v-if="!result.passed && result.pass_blocked_reason !== 'retry' && result.answers_to_pass" class="result-pass-status pass-info">{{ t('passNextHint', { n: result.answers_to_pass }) }}</div>
                <div v-if="result.session_type === 'review'" class="result-pass-status pass-info">{{ t('reviewDoneNote') }}</div>
                <div v-if="result.scored_total != null && result.scored_total < result.total_questions && result.session_type !== 'retry'" class="result-pass-status pass-info">
                    {{ t('unscoredNote', { n: result.total_questions - result.scored_total }) }}
                </div>

                <div class="result-stats">
                    <div class="stat-item">
                        <div class="stat-value">{{ result.correct_count }}/{{ result.total_questions }}</div>
                        <div class="stat-label">{{ t('correctCount') }}</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">{{ result.accuracy }}%</div>
                        <div class="stat-label">{{ t('accuracy') }}</div>
                    </div>
                </div>

                <!-- Position of this topic's ability among DSE candidates (rough) -->
                <LevelEstimate v-if="result.session_type !== 'retry'" :position="result.position" scope="topic" />
            </div>

            <!-- Answers Review -->
            <div class="answers-review" v-if="result.answers && result.answers.length">
                <h3>{{ t('reviewTitle') }}</h3>
                <div v-for="(a, i) in result.answers" :key="i" class="review-item review-item-clickable" :data-format="a.format || ''" @click="openDetail(i)">
                    <div class="review-dot" :class="a.is_correct ? 'correct' : (a.student_answer ? 'wrong' : 'blank')"></div>
                    <div class="review-text" v-html="sanitize(a.question, a.format)"></div>
                    <div class="review-answer">
                        {{ t('yourAnswer') }}：<strong :class="a.is_correct ? 'text-success' : 'text-danger'">{{ a.student_answer || '-' }}</strong>
                        <template v-if="!a.is_correct">
                            &nbsp;{{ t('correctLabel') }}：<strong>{{ a.correct_answer }}</strong>
                        </template>
                    </div>
                </div>
            </div>

            <!-- Question Detail Modal -->
            <div class="modal-overlay" v-if="detailIndex !== null" @click.self="closeDetail">
                <div class="modal-content modal-lg">
                    <div class="modal-header">
                        <h3>{{ t('questionNum', { cur: detail.order_index + 1, total: result.answers.length }) }}</h3>
                        <button class="btn btn-ghost btn-sm" @click="closeDetail">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="detail-status" :class="detail.is_correct ? 'detail-correct' : 'detail-wrong'">
                            <span v-if="detail.is_correct">&#10003; {{ t('correctAnswer') }}</span>
                            <span v-else>&#10007; {{ t('wrongAnswer', { answer: detail.correct_answer }) }}</span>
                        </div>
                        <div class="detail-question" v-html="sanitize(detail.question, detail.format)"></div>
                        <div v-if="detail.options && detail.options.length" class="detail-options">
                            <div v-for="(opt, oi) in detail.options" :key="oi" class="detail-option"
                                 :class="optionClass(opt, detail)">
                                <span class="option-letter">{{ String.fromCharCode(65 + oi) }}.</span>
                                <span v-html="sanitize(opt, detail.format)"></span>
                            </div>
                        </div>
                        <div class="detail-answers">
                            <div class="detail-row">
                                <span class="detail-label">{{ t('yourAnswer') }}</span>
                                <strong :class="detail.is_correct ? 'text-success' : 'text-danger'">{{ detail.student_answer || '-' }}</strong>
                            </div>
                            <div class="detail-row" v-if="!detail.is_correct">
                                <span class="detail-label">{{ t('correctLabel') }}</span>
                                <strong class="text-success">{{ detail.correct_answer }}</strong>
                            </div>
                        </div>
                        <div v-if="detail.trap_analysis" class="detail-section">
                            <h4>{{ t('trapTitle') }}</h4>
                            <div v-html="sanitize(detail.trap_analysis, detail.format)"></div>
                        </div>
                        <div v-if="detail.solution_steps || detail.solution" class="detail-section">
                            <h4>{{ t('solutionTitle') }}</h4>
                            <div v-html="sanitize(detail.solution_steps || detail.solution, detail.format)"></div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Actions -->
            <div class="result-actions">
                <button class="btn btn-outline btn-lg" @click="$emit('back-to-map')">
                    {{ t('backToMap') }}
                </button>
                <template v-if="!isMock">
                <button class="btn btn-lg" style="background:var(--warning,#dd6b20);color:white;" @click="$emit('retry-wrong')">
                    {{ t('retryWrong') }}
                </button>
                <button class="btn btn-primary btn-lg" @click="$emit('continue-practice')">
                    {{ t('continuePractice') }}
                </button>
                </template>
            </div>
        </div>
    `,
    data() {
        return {
            detailIndex: null,
        };
    },
    computed: {
        // 過關把握：按本章累計的計分作答計算。向下取整，未達標時不會顯示成剛好達標
        passInfo() {
            const r = this.result;
            return {
                p: Math.floor((r.pass_probability || 0) * 100),
                need: Math.round((r.pass_required || 0) * 100),
                n: r.topic_scored_count || 0,
                min: r.min_scored_for_pass || 0,
            };
        },
        isMock() {
            return this.result.session_type === 'mock';
        },
        detail() {
            if (this.detailIndex === null || !this.result.answers) return {};
            return this.result.answers[this.detailIndex] || {};
        },
    },
    mounted() {
        this.$nextTick(() => this.renderAllMath());
    },
    updated() {
        this.$nextTick(() => this.renderAllMath());
    },
    methods: {
        sanitize(text, format) {
            return KatexRender.html(text, format);
        },
        renderAllMath() {
            const format = this.detail && this.detail.format;
            this.$el.querySelectorAll('.review-item').forEach(item => {
                const el = item.querySelector('.review-text');
                if (el) KatexRender.typeset(el, item.dataset.format || undefined);
            });
            this.$el.querySelectorAll('.detail-question, .detail-option, .detail-section').forEach(el => {
                KatexRender.typeset(el, format);
            });
        },
        openDetail(i) {
            this.detailIndex = i;
            this.$nextTick(() => this.renderAllMath());
        },
        closeDetail() {
            this.detailIndex = null;
        },
        optionClass(opt, detail) {
            if (!detail.correct_answer) return '';
            const letter = opt.trim().charAt(0);
            const isCorrect = letter === detail.correct_answer || opt.trim() === detail.correct_answer;
            const isStudent = letter === (detail.student_answer || '').trim() || opt.trim() === (detail.student_answer || '').trim();
            if (isCorrect) return 'option-correct';
            if (isStudent && !detail.is_correct) return 'option-wrong';
            return '';
        },
        barColor(acc) {
            if (acc >= 90) return '#38a169';
            if (acc >= 65) return '#2b6cb0';
            if (acc >= 50) return '#d69e2e';
            return '#e53e3e';
        },
    },
};
