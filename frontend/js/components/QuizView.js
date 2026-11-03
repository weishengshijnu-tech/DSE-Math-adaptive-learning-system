/**
 * QuizView component — the main quiz-taking interface
 */
const QuizView = {
    name: 'QuizView',
    props: ['session', 'questions', 'currentIndex', 'answered', 'loadingNext', 'lang'],
    emits: ['answer', 'next', 'prev', 'goTo', 'finish'],
    data() {
        return {
            selectedAnswer: null,
            feedback: null,
            submitting: false,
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
                    {{ t('questionNum', { cur: currentIndex + 1, total: totalQuestions }) }}
                </div>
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

                <div class="question-text" ref="questionText" v-html="sanitize(currentQuestion.question)"></div>

                <div class="options-list">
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
                        <span class="option-text" v-html="sanitize(currentQuestion.options[letter])"></span>
                    </button>
                </div>

                <!-- Feedback -->
                <div v-if="feedback" class="feedback-panel" :class="feedback.is_correct ? 'feedback-correct' : 'feedback-wrong'">
                    <div class="feedback-header">
                        <template v-if="feedback.is_correct">&#10004; {{ t('correctAnswer') }}</template>
                        <template v-else>&#10008; {{ t('wrongAnswer', { answer: feedback.correct_answer }) }}</template>
                    </div>
                    <div class="feedback-body">
                        <div class="trap-section">
                            <h4>{{ t('trapTitle') }}</h4>
                            <div class="trap-text" ref="trapText" v-html="sanitize(feedback.hkdse_trap)"></div>
                        </div>
                        <div class="solution-section">
                            <h4>{{ t('solutionTitle') }}</h4>
                            <div class="solution-text" ref="solutionText" v-html="formatSolution(feedback.solution)"></div>
                        </div>
                    </div>
                </div>

                <!-- Actions -->
                <div class="quiz-actions">
                    <button class="btn btn-outline btn-lg" :disabled="currentIndex === 0" @click="prevQuestion">
                        &larr; {{ t('prevQuestion') }}
                    </button>
                    <button v-if="!feedback" class="btn btn-primary btn-lg" :disabled="!selectedAnswer || submitting" @click="submitAnswer">
                        {{ submitting ? t('submitting') : t('confirmAnswer') }}
                    </button>
                    <template v-else>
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
        totalQuestions() {
            return (this.session && this.session.total_questions) || this.questions.length;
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
        sanitize(text) {
            let t = KatexRender.sanitize(text || '');
            t = KatexRender.escapeHtml(t);
            // Convert custom image syntax: ![alt](filename){width=300} -> <img>
            t = t.replace(/!\[([^\]]*)\]\(([^)]+)\)(?:\{([^}]*)\})?/g, (match, alt, fname, styles) => {
                let style = '';
                if (styles) {
                    const w = styles.match(/width=(\d+)/);
                    const h = styles.match(/height=(\d+)/);
                    if (w) style += 'width:' + w[1] + 'px;';
                    if (h) style += 'height:' + h[1] + 'px;';
                }
                const src = '/api/images/' + encodeURIComponent(fname);
                return '<img src="' + src + '" alt="' + (alt || '') + '" style="' + style + 'max-width:100%;border-radius:4px;" />';
            });
            return t;
        },
        typeClass(type) {
            if (type === '真題') return 'qz-type-real';
            if (type === '模擬題') return 'qz-type-mock';
            return 'qz-type-ai';
        },
        formatSolution(text) {
            if (!text) return '';
            let t = KatexRender.sanitize(text);
            t = KatexRender.escapeHtml(t);
            const steps = t.split('\n').filter(s => s.trim());
            return steps.map((step, i) => {
                return '<div class="step-line">' + step.trim() + '</div>';
            }).join('');
        },
        renderMath() {
            KatexRender.render(this.$refs.questionText);
            KatexRender.render(this.$refs.solutionText);
            KatexRender.render(this.$refs.trapText);
            this.$el.querySelectorAll('.option-text').forEach(el => KatexRender.render(el));
        },
        selectAnswer(letter) {
            if (this.feedback) return;
            this.selectedAnswer = letter;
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
                alert(t('submitFail') + e.message);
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
