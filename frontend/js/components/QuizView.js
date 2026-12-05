/**
 * QuizView component — the main quiz-taking interface
 */
const QuizView = {
    name: 'QuizView',
    props: ['session', 'questions', 'currentIndex', 'answered', 'loadingNext', 'lang', 'topics'],
    emits: ['answer', 'next', 'prev', 'goTo', 'finish', 'start-topic'],
    data() {
        return {
            selectedAnswer: null,
            feedback: null,
            submitting: false,
            showRef: {},        // { index: true } 非選擇題已展開參考答案
            feedbackCache: {},  // { index: { is_correct, correct_answer, hkdse_trap, solution, ... } }
        };
    },
    template: `
        <div class="quiz-view">
            <!-- Progress dots: only questions served so far (the next one is chosen after each answer) -->
            <div class="quiz-progress">
                <div class="progress-dots">
                    <div
                        v-for="(q, i) in questions"
                        :key="i"
                        class="progress-dot"
                        :class="{
                            current: i === currentIndex && !answered[i],
                            correct: answered[i] && answered[i].is_correct,
                            wrong: answered[i] && answered[i].is_correct === false,
                        }"
                        @click="goToQuestion(i)"
                    ></div>
                </div>
                <div class="progress-label">
                    <span v-if="sessionBadge" class="session-badge">{{ sessionBadge }}</span>
                    {{ t('questionNum', { cur: currentIndex + 1, total: totalQuestions }) }}
                </div>
            </div>

            <!-- Pass progress on this topic (updated after every scored answer) -->
            <div v-if="progress && session.session_type !== 'retry'" class="quiz-pass-strip">
                <template v-if="progress.is_passed">{{ t('quizPassed') }}</template>
                <template v-else>
                    <div class="pass-progress-bar"><div class="pass-progress-fill" :style="{ width: passPct + '%' }"></div></div>
                    <span>{{ passText }}</span>
                </template>
                <span v-if="progress.mastery_low != null && progress.confidence !== 'high' && progress.scored_count" class="quiz-pass-mastery">
                    · {{ t('masteryRange', { low: Math.round(progress.mastery_low), high: Math.round(progress.mastery_high) }) }}
                </span>
            </div>

            <!-- This topic has no unseen questions left: say so and suggest another topic -->
            <div v-if="currentQuestion && currentQuestion.repeat" class="map-notice repeat-notice">
                {{ t('repeatNotice') }}
                <template v-if="suggestedTopic">
                    {{ t('repeatSuggest') }}
                    <button class="btn btn-sm btn-outline" @click="$emit('start-topic', suggestedTopic.code)">
                        {{ suggestedTopic.code }} {{ lang === 'en' ? suggestedTopic.name_en : suggestedTopic.name }}
                    </button>
                </template>
            </div>

            <!-- Question Card -->
            <div class="question-card" v-if="currentQuestion">
                <!-- Metadata bar -->
                <div class="qz-meta">
                    <span v-if="currentQuestion.source" class="qz-meta-item qz-source">{{ currentQuestion.source }}</span>
                    <span v-if="currentQuestion.question_type" :class="['qz-meta-item', 'qz-type', typeClass(currentQuestion.question_type)]">{{ currentQuestion.question_type }}</span>
                    <span class="qz-meta-item qz-diff">{{ t('difficultyLabel') }} {{ (currentQuestion.question_difficulty != null ? currentQuestion.question_difficulty : session.target_difficulty) || '-' }}</span>
                    <span v-if="currentQuestion.scored === false" class="qz-meta-item qz-practice" :title="t('practiceOnlyHint')">{{ t('practiceOnly') }}</span>
                    <span v-if="currentQuestion.times_wrong" class="qz-meta-item qz-wrong">{{ t('timesWrong', { n: currentQuestion.times_wrong }) }}</span>
                </div>
                <div class="question-number">
                    {{ t('questionLabel') }} {{ currentIndex + 1 }}
                </div>

                <div class="question-text" ref="questionText" v-html="sanitize(currentQuestion.question, currentQuestion.format)"></div>

                <!-- 非選擇題：先作答 → 展開參考答案 → 自評 -->
                <div v-if="isOpen" class="open-box">
                    <div v-if="currentQuestion.source_exam" class="qz-meta-item qz-source">{{ currentQuestion.source_exam }}</div>
                    <div v-if="!feedback && !showRef[currentIndex]" class="open-hint">{{ t('openHint') }}</div>
                    <button v-if="!feedback && !showRef[currentIndex]" class="btn btn-outline btn-lg" @click="revealRef">{{ t('openShowAnswer') }}</button>
                    <div v-if="showRef[currentIndex] || feedback" class="open-ref">
                        <template v-if="currentQuestion.reference_answer">
                            <h4>{{ t('openRefAnswer') }}</h4>
                            <div class="solution-text open-final" ref="refText" v-html="sanitize(currentQuestion.reference_answer, currentQuestion.format)"></div>
                        </template>
                        <template v-if="currentQuestion.solution">
                            <h4 class="open-sol-title">{{ t('openSolution') }}</h4>
                            <div class="solution-text" ref="openSolText" v-html="formatSolution(currentQuestion.solution, currentQuestion.format)"></div>
                        </template>
                    </div>
                    <div v-if="showRef[currentIndex] && !feedback" class="open-grade">
                        <div class="open-hint" style="width:100%">{{ t('openSelfGradePrompt') }}</div>
                        <button class="btn btn-success btn-lg" :disabled="submitting" @click="selfGrade('✓')">{{ t('openGotIt') }}</button>
                        <button class="btn btn-outline btn-lg" :disabled="submitting" @click="selfGrade('✗')">{{ t('openMissed') }}</button>
                    </div>
                </div>

                <div class="options-list" v-else>
                    <button
                        v-for="letter in ['A','B','C','D']"
                        :key="letter"
                        class="option-btn"
                        :class="{
                            selected: selectedAnswer === letter && !feedback,
                            'correct-answer': feedback && feedback.correct_answer === letter,
                            'wrong-answer': feedback && selectedAnswer === letter && feedback.correct_answer !== letter,
                        }"
                        :disabled="!!feedback"
                        @click="selectAnswer(letter)"
                    >
                        <span class="option-letter">{{ letter }}</span>
                        <span class="option-text" v-html="sanitize(currentQuestion.options[letter], currentQuestion.format)"></span>
                    </button>
                </div>

                <!-- Feedback -->
                <div v-if="feedback" class="feedback-panel" :class="feedback.is_correct ? 'feedback-correct' : 'feedback-wrong'">
                    <div class="feedback-header">
                        <template v-if="feedback.is_correct">&#10004; {{ t('correctAnswer') }}</template>
                        <template v-else-if="isOpen">&#10008; {{ t('openSelfGraded') }}: {{ t('openMissed') }}</template>
                        <template v-else>&#10008; {{ t('wrongAnswer', { answer: feedback.correct_answer }) }}</template>
                    </div>
                    <div class="feedback-body">
                        <div class="trap-section" v-if="feedback.hkdse_trap">
                            <h4>{{ t('trapTitle') }}</h4>
                            <div class="trap-text" ref="trapText" v-html="sanitize(feedback.hkdse_trap, currentQuestion.format)"></div>
                        </div>
                        <div class="solution-section">
                            <h4>{{ t('solutionTitle') }}</h4>
                            <div class="solution-text" ref="solutionText" v-html="formatSolution(feedback.solution, currentQuestion.format)"></div>
                        </div>
                    </div>
                </div>

                <!-- Actions -->
                <div class="quiz-actions">
                    <button class="btn btn-outline btn-lg" :disabled="currentIndex === 0" @click="prevQuestion">
                        &larr; {{ t('prevQuestion') }}
                    </button>
                    <button v-if="!feedback && !isOpen" class="btn btn-primary btn-lg" :disabled="!selectedAnswer || submitting" @click="submitAnswer">
                        {{ submitting ? t('submitting') : t('confirmAnswer') }}
                    </button>
                    <template v-else-if="feedback">
                        <button v-if="currentIndex < totalQuestions - 1" class="btn btn-primary btn-lg" :disabled="loadingNext" @click="nextQuestion">
                            {{ loadingNext ? t('loadingNext') : t('nextQuestion') }} &rarr;
                        </button>
                        <button v-else class="btn btn-success btn-lg" @click="finishQuiz">
                            {{ t('viewResult') }}
                        </button>
                    </template>
                </div>
            </div>
        </div>
    `,
    computed: {
        currentQuestion() {
            return this.questions[this.currentIndex] || null;
        },
        isOpen() {
            return !!this.currentQuestion && this.currentQuestion.question_kind === 'open';
        },
        totalQuestions() {
            return (this.session && this.session.total_questions) || this.questions.length;
        },
        topic() {
            return (this.topics || []).find(x => x.code === (this.session && this.session.knowledge_code)) || null;
        },
        // Latest pass progress: from the most recent answer, else from the knowledge map
        progress() {
            let latest = null;
            for (const [i, fb] of Object.entries(this.feedbackCache)) {
                if (fb && fb.pass_probability != null && (latest === null || +i > latest.i)) latest = { i: +i, fb };
            }
            return latest ? latest.fb : this.topic;
        },
        passPct() {
            const p = this.progress;
            const byProb = Math.min(1, (p.pass_probability || 0) / (p.pass_required || 0.8));
            const byCount = Math.min(1, (p.scored_count || 0) / (p.min_scored_for_pass || 8));
            return Math.round(Math.min(byProb, byCount) * 100);
        },
        passText() {
            const p = this.progress, pct = Math.floor((p.pass_probability || 0) * 100);
            if (p.answers_to_pass == null) return t('passFar', { p: pct });
            if (!p.scored_count) return t('passFresh', { n: p.answers_to_pass });
            return t('passNeed', { p: pct, n: p.answers_to_pass });
        },
        sessionBadge() {
            const s = this.session || {};
            if (s.session_type === 'review') return t('badgeReview');
            if (s.session_type === 'retry') return t('badgeRetry');
            if (s.target_success) return t('badgeWarmup');
            return '';
        },
        // Another topic with unseen questions: unlocked and not passed, same module first
        suggestedTopic() {
            const here = this.topic;
            const open = (this.topics || []).filter(x => x.code !== (here && here.code) && x.is_unlocked
                && !x.is_passed && x.bank_total > x.bank_practiced);
            return open.find(x => here && x.module === here.module) || open[0] || null;
        },
    },
    watch: {
        currentIndex(newIdx) {
            // Restore cached feedback for answered questions
            if (this.feedbackCache[newIdx]) {
                this.feedback = this.feedbackCache[newIdx];
                this.selectedAnswer = this.answered[newIdx]?.answer || null;
            } else {
                this.feedback = null;
                this.selectedAnswer = null;
            }
            this.submitting = false;
            this.$nextTick(() => this.renderMath());
        },
    },
    mounted() {
        this.$nextTick(() => this.renderMath());
    },
    updated() {
        this.$nextTick(() => this.renderMath());
    },
    methods: {
        sanitize(text, format) {
            return KatexRender.htmlWithImages(text || '', format);
        },
        typeClass(type) {
            if (type === '真題') return 'qz-type-real';
            if (type === '模擬題') return 'qz-type-mock';
            return 'qz-type-ai';
        },
        formatSolution(text, format) {
            return KatexRender.htmlSolution(text, format);
        },
        renderMath() {
            const format = this.currentQuestion && this.currentQuestion.format;
            KatexRender.typeset(this.$refs.questionText, format);
            KatexRender.typeset(this.$refs.solutionText, format);
            KatexRender.typeset(this.$refs.trapText, format);
            KatexRender.typeset(this.$refs.refText, format);
            KatexRender.typeset(this.$refs.openSolText, format);
            this.$el.querySelectorAll('.option-text').forEach(el => KatexRender.typeset(el, format));
        },
        selectAnswer(letter) {
            if (this.feedback) return;
            this.selectedAnswer = letter;
        },
        revealRef() {
            this.showRef = { ...this.showRef, [this.currentIndex]: true };
        },
        selfGrade(mark) {
            this.selectedAnswer = mark;
            return this.submitAnswer();
        },
        async submitAnswer() {
            if (!this.selectedAnswer || this.submitting) return;
            this.submitting = true;
            try {
                const result = await API.submitAnswer(this.currentQuestion.id, this.selectedAnswer);
                this.feedback = result;
                // Cache feedback so it persists when navigating away and back
                this.feedbackCache[this.currentIndex] = result;
                this.$emit('answer', {
                    index: this.currentIndex,
                    answer: this.selectedAnswer,
                    is_correct: result.is_correct,
                });
            } catch (e) {
                Dialog.alert(t('submitFail') + e.message);
            } finally {
                this.submitting = false;
            }
        },
        prevQuestion() {
            this.$emit('prev');
        },
        nextQuestion() {
            this.$emit('next');
        },
        goToQuestion(index) {
            if (index !== this.currentIndex) {
                this.$emit('goTo', index);
            }
        },
        finishQuiz() {
            this.$emit('finish');
        },
    },
};
