/**
 * KnowledgeMap component — shows the DAG of topics with unlock status
 */
const MAP_COURSES = [
    { key: 'junior', glyph: '∑', grade: 'courseGradeJunior', title: 'courseJuniorTitle', desc: 'courseJuniorDesc' },
    { key: 'senior', glyph: '∫', grade: 'courseGradeSenior', title: 'courseSeniorTitle', desc: 'courseSeniorDesc' },
    { key: 'consolidation', glyph: '360', grade: 'courseGradeJunior', title: 'courseConsolidationTitle', desc: 'courseConsolidationDesc' },
];
const MAP_SECTIONS = MAP_COURSES.map(c => c.key);
const LIST_SECTIONS = ['junior', 'consolidation'];  // shown as module picker + topic list

const KnowledgeMap = {
    name: 'KnowledgeMap',
    props: ['topics', 'lang'],
    emits: ['start-quiz', 'start-mock'],
    data() {
        let pace = 'start';
        try { pace = localStorage.getItem('dse-pace') === 'easy' ? 'easy' : 'start'; } catch (e) { /* ignore */ }
        return {
            questionCount: 5,
            customCount: '',
            showCustom: false,
            pace,             // 'start' = 標準（資訊量最大）| 'easy' = 熱身（約 80% 答對）
            mockPapers: null, // { questions, minutes, years: [{ year, done }] }
            mockYear: 'mixed',
            book: {},  // section → chosen book / module, remembered in localStorage
            section: MAP_SECTIONS.includes(location.hash.slice(1)) ? location.hash.slice(1) : null,
        };
    },
    template: `
        <div class="knowledge-map">
            <!-- Landing: one tile per course -->
            <template v-if="!section">
            <div class="map-header">
                <h2>{{ t('mapTitle') }}</h2>
                <p>{{ t('mapLandingSub') }}</p>
            </div>
            <div class="course-tiles">
                <button v-for="c in courses" :key="c.key" class="course-tile" :class="'course-' + c.key" @click="openSection(c.key)">
                    <span class="course-glyph" aria-hidden="true">{{ c.glyph }}</span>
                    <span class="course-grade">{{ t(c.grade) }}</span>
                    <span class="course-title">{{ t(c.title) }}</span>
                    <span class="course-desc">{{ t(c.desc) }}</span>
                    <span class="course-stats">
                        <span><strong>{{ c.topics }}</strong>{{ t('courseTopics') }}</span>
                        <span><strong>{{ c.done }}</strong> / {{ c.total }} {{ t('courseQuestions') }}</span>
                        <span><strong>{{ c.mastery }}%</strong>{{ t('mastery') }}</span>
                    </span>
                    <span class="course-bar"><span :style="{ width: bankPct(c.done, c.total) + '%' }"></span></span>
                    <span class="course-go">{{ t('courseEnter') }} <span aria-hidden="true">→</span></span>
                </button>
            </div>
            <!-- Wrong answers due for spaced review -->
            <div v-if="reviewTopics.length" class="review-banner">
                <div class="review-banner-title">{{ t('reviewDueTitle', { n: reviewTotal }) }}</div>
                <div class="review-banner-sub">{{ t('reviewDueSub') }}</div>
                <div class="review-banner-list">
                    <button v-for="tp in reviewTopics" :key="tp.code" class="btn btn-sm btn-outline"
                            @click="$emit('start-quiz', tp.code, tp.review_due, 'review')">
                        {{ tp.code }} {{ topicName(tp) }} · {{ tp.review_due }}
                    </button>
                </div>
            </div>
            </template>

            <template v-else>
            <button class="course-back" @click="openSection(null)"><span aria-hidden="true">←</span> {{ t('courseAll') }}</button>
            <div class="map-header course-header" :class="'course-' + section">
                <span class="course-grade">{{ t(currentCourse.grade) }}</span>
                <h2>{{ t(currentCourse.title) }}</h2>
                <p>{{ t('mapSubtitle') }}</p>
            </div>

            <!-- Question count selector -->
            <div class="count-selector">
                <span class="count-label">{{ t('questionCount') || '題目數量' }}:</span>
                <div class="count-buttons">
                    <button v-for="n in [5, 15, 25, 35, 45]" :key="n"
                        class="count-btn" :class="{ active: questionCount === n && !showCustom }"
                        @click="questionCount = n; showCustom = false">
                        {{ n }}
                    </button>
                    <button class="count-btn" :class="{ active: showCustom }"
                        @click="showCustom = !showCustom; if (!showCustom) customCount = ''">
                        {{ t('custom') || '自定義' }}
                    </button>
                </div>
                <div v-if="showCustom" class="count-custom">
                    <input type="number" class="form-input count-input" v-model.number="customCount"
                        :min="1" :max="100" :placeholder="t('enterCount') || '輸入數量 (1-100)'"
                        @keyup.enter="applyCustomCount" />
                    <button class="btn btn-sm btn-outline" @click="applyCustomCount">{{ t('confirm') || '確認' }}</button>
                </div>
                <span class="count-label pace-label">{{ t('paceLabel') }}:</span>
                <div class="count-buttons">
                    <button class="count-btn" :class="{ active: pace === 'start' }" @click="setPace('start')" :title="t('paceStandardHint')">{{ t('paceStandard') }}</button>
                    <button class="count-btn" :class="{ active: pace === 'easy' }" @click="setPace('easy')" :title="t('paceEasyHint')">{{ t('paceEasy') }}</button>
                </div>
            </div>
            <div v-if="pace === 'easy'" class="map-notice">{{ t('paceEasyHint') }}</div>

            <!-- Wrong answers due for spaced review -->
            <div v-if="reviewTopics.length" class="review-banner">
                <div class="review-banner-title">{{ t('reviewDueTitle', { n: reviewTotal }) }}</div>
                <div class="review-banner-sub">{{ t('reviewDueSub') }}</div>
                <div class="review-banner-list">
                    <button v-for="tp in reviewTopics" :key="tp.code" class="btn btn-sm btn-outline"
                            @click="$emit('start-quiz', tp.code, tp.review_due, 'review')">
                        {{ tp.code }} {{ topicName(tp) }} · {{ tp.review_due }}
                    </button>
                </div>
            </div>

            <!-- Timed mock paper -->
            <div v-if="mockPapers && section === 'senior'" class="mock-entry">
                <div>
                    <div class="mock-entry-title">{{ t('mockTitle') }}</div>
                    <div class="mock-entry-sub">{{ t('mockSub', { n: mockPapers.questions, m: mockPapers.minutes }) }}</div>
                </div>
                <div class="mock-entry-actions">
                    <select class="form-input mock-select" v-model="mockYear">
                        <option value="mixed">{{ t('mockPaperMixed') }}</option>
                        <option v-for="p in mockPapers.years" :key="p.year" :value="p.year">
                            {{ t('mockPaperYear', { year: p.year }) }}{{ p.done ? ' ✓' : '' }}
                        </option>
                    </select>
                    <button class="btn btn-primary" @click="$emit('start-mock', mockYear)">{{ t('mockStart') }}</button>
                </div>
            </div>

            <!-- Junior and 360: pick a module / book, then its topics as a list -->
            <div v-if="LIST_SECTIONS.includes(section)" class="c360" :class="'course-' + section">
                <div class="c360-books">
                    <button v-for="b in books" :key="b.name" class="c360-book" :class="{ active: b.name === activeBook.name }" @click="pickBook(b.name)">
                        <span class="c360-book-grade">{{ b.grade ? t(b.grade) : t('c360TopicCount', { n: b.topics.length }) }}</span>
                        <span class="c360-book-name" :class="{ 'c360-book-name-long': b.name.length > 4 }">{{ b.name }}</span>
                        <span class="c360-book-count">{{ b.done }} / {{ b.total }}</span>
                        <span class="course-bar"><span :style="{ width: bankPct(b.done, b.total) + '%' }"></span></span>
                    </button>
                </div>
                <div v-if="activeBook.name" class="c360-panel">
                    <div class="c360-panel-head">
                        <h3>{{ section === 'consolidation' ? t('consolidationVolume', { volume: activeBook.name }) : activeBook.name }}</h3>
                        <span>{{ t(section === 'consolidation' ? 'c360BookSummary' : 'c360ModuleSummary', { n: activeBook.topics.length, done: activeBook.done, total: activeBook.total, m: activeBook.mastery }) }}</span>
                    </div>
                    <div v-for="topic in activeBook.topics" :key="topic.code" class="c360-row" :class="{ 'c360-row-empty': isEmpty(topic), 'c360-row-passed': topic.is_passed }">
                        <span class="c360-ch" :class="{ 'c360-ch-code': !topic.chapter }">{{ topic.chapter || topic.code }}</span>
                        <span class="c360-name">
                            <span class="c360-name-main">{{ topicName(topic) }}</span>
                            <span v-if="lang !== 'en'" class="c360-name-en">{{ topic.name_en }}</span>
                            <span v-if="topic.note && lang !== 'en'" class="c360-note">{{ topic.note }}</span>
                        </span>
                        <span class="c360-progress">
                            <template v-if="topic.bank_total">
                                <span class="c360-progress-text">{{ t('bankProgress', { done: topic.bank_practiced || 0, total: topic.bank_total }) }}</span>
                                <span class="course-bar"><span :style="{ width: bankPct(topic.bank_practiced, topic.bank_total) + '%' }"></span></span>
                            </template>
                        </span>
                        <span class="c360-mastery">
                            <template v-if="isEmpty(topic)"></template>
                            <span v-else-if="topic.is_passed" class="topic-badge badge-passed">{{ t('badgePassed') }}</span>
                            <template v-else-if="topic.answered_count">{{ t('mastery') }} <strong>{{ (topic.mastery || 0).toFixed(0) }}%</strong></template>
                            <template v-else>{{ t('mastery') }} {{ t('notMeasured') }}</template>
                        </span>
                        <span class="c360-actions">
                            <button v-if="topic.review_due" class="btn btn-sm btn-outline" @click="$emit('start-quiz', topic.code, topic.review_due, 'review')">{{ t('reviewWrongBtn', { n: topic.review_due }) }}</button>
                            <button v-if="!isEmpty(topic)" class="btn btn-sm btn-primary c360-start" @click="$emit('start-quiz', topic.code, practiceCount(topic), pace)">
                                {{ t(pace === 'easy' ? 'startWarmup' : 'startQuiz') }} ({{ practiceCount(topic) }})
                            </button>
                            <span v-else class="c360-none">{{ t('consolidationEmpty') }}</span>
                        </span>
                    </div>
                </div>
            </div>

            <div v-for="stg in stages.filter(x => x.key === section && !LIST_SECTIONS.includes(x.key))" :key="stg.key" class="stage-section" :class="'stage-' + stg.key">
            <div v-for="mod in stg.modules" :key="mod.name" class="module-section">
                <div class="module-header">
                    <h3 class="module-title">{{ mod.name }}</h3>
                    <div class="module-progress">
                        <span class="module-bank-label">{{ t('bankProgress', bankCounts(mod.topics)) }}</span>
                        <span class="module-mastery-label">{{ t('mastery') }} {{ moduleMastery(mod.topics) }}%</span>
                        <div class="mastery-bar">
                            <div class="mastery-fill" :class="masteryClass(moduleMastery(mod.topics))"
                                :style="{ width: moduleMastery(mod.topics) + '%' }"></div>
                        </div>
                    </div>
                </div>
                <div class="topic-grid">
                    <div
                        v-for="topic in mod.topics"
                        :key="topic.code"
                        class="topic-card"
                    >
                        <div class="card-top">
                            <span class="topic-code">{{ topic.chapter ? t('consolidationChapter', { n: topic.chapter }) : topic.code }}</span>
                            <span v-if="topic.is_passed" class="topic-badge badge-passed">{{ t('badgePassed') }}</span>
                            <span v-else-if="topic.is_unlocked" class="topic-badge badge-open">{{ t('badgeOpen') }}</span>
                            <span v-else class="topic-badge badge-prereq">{{ t('badgePrereq', { codes: (topic.missing_prereqs || []).join(', ') }) }}</span>
                        </div>
                        <div class="topic-name">{{ topicName(topic) }}</div>
                        <div v-if="lang !== 'en'" class="topic-name-en">{{ topic.name_en }}</div>
                        <div v-if="topic.note && lang !== 'en'" class="topic-note">{{ topic.note }}</div>
                        <div class="topic-meta">
                            <span>{{ topic.dse_weight }}</span>
                            <span v-if="topic.core_points.length">{{ topic.core_points.length }} {{ t('corePoints') }}</span>
                        </div>
                        <div class="topic-bank">
                            {{ t('bankProgress', { done: topic.bank_practiced || 0, total: topic.bank_total || 0 }) }}
                            <div class="bank-bar"><div class="bank-fill"
                                :style="{ width: bankPct(topic.bank_practiced, topic.bank_total) + '%' }"></div></div>
                        </div>
                        <div v-if="bankDone(topic)" class="topic-bank-done">{{ t('bankDoneNote') }}</div>
                        <div class="mastery-bar">
                            <div v-if="isRough(topic)" class="mastery-range"
                                :style="{ left: topic.mastery_low + '%', width: (topic.mastery_high - topic.mastery_low) + '%' }"></div>
                            <div class="mastery-fill" :class="masteryClass(topic.mastery || 0)"
                                :style="{ width: (topic.mastery || 0) + '%' }"></div>
                        </div>
                        <div class="mastery-label">
                            <template v-if="!topic.answered_count">{{ t('mastery') }} {{ t('notMeasured') }}</template>
                            <template v-else-if="isRough(topic)">{{ t('masteryRange', { low: topic.mastery_low.toFixed(0), high: topic.mastery_high.toFixed(0) }) }}</template>
                            <template v-else>{{ t('mastery') }} {{ (topic.mastery || 0).toFixed(0) }}%</template>
                        </div>
                        <div v-if="!topic.is_passed" class="pass-progress">
                            <div class="pass-progress-bar"><div class="pass-progress-fill"
                                :style="{ width: passPct(topic) + '%' }"></div></div>
                            <div class="pass-progress-label">{{ passText(topic) }}</div>
                        </div>
                        <button class="btn btn-primary btn-lg" style="width:100%" :disabled="practiceCount(topic) === 0" @click="$emit('start-quiz', topic.code, practiceCount(topic), pace)">
                            {{ practiceCount(topic) ? t(pace === 'easy' ? 'startWarmup' : 'startQuiz') + ' (' + practiceCount(topic) + ')' : t('consolidationEmpty') }}
                        </button>
                        <button v-if="topic.review_due" class="btn btn-outline topic-review-btn" @click="$emit('start-quiz', topic.code, topic.review_due, 'review')">
                            {{ t('reviewWrongBtn', { n: topic.review_due }) }}
                        </button>
                    </div>
                </div>
            </div>
            </div>
            </template>
        </div>
    `,
    computed: {
        // 教材練習按原書分冊，其餘題目保留學段和模塊。
        stages() {
            const byStage = { junior: {}, consolidation: {}, senior: {} };
            for (const t of this.topics) {
                const groups = byStage[t.stage] || byStage.senior;
                const group = t.volume || t.module;
                (groups[group] ||= []).push(t);
            }
            return Object.entries(byStage)
                .map(([key, groups]) => ({
                    key,
                    modules: Object.entries(groups).map(([name, topics]) => ({ name, topics })),
                }))
                .filter(s => s.modules.length);
        },
        courses() {
            return MAP_COURSES.map(c => {
                const topics = this.topics.filter(x => x.stage === c.key);
                const { done, total } = this.bankCounts(topics);
                return { ...c, topics: topics.length, done, total, mastery: this.moduleMastery(topics) };
            });
        },
        books() {
            const st = this.stages.find(x => x.key === this.section);
            return (st ? st.modules : []).map(m => {
                const { done, total } = this.bankCounts(m.topics);
                const grade = this.section === 'consolidation' ? { 1: 'c360Grade1', 2: 'c360Grade2', 3: 'c360Grade3' }[m.name[0]] : '';
                return { name: m.name, topics: m.topics, done, total, grade, mastery: this.moduleMastery(m.topics) };
            });
        },
        activeBook() {
            const chosen = this.book[this.section] ?? this.storedBook(this.section);
            return this.books.find(b => b.name === chosen) || this.books[0] || { topics: [] };
        },
        LIST_SECTIONS: () => LIST_SECTIONS,
        currentCourse() {
            return MAP_COURSES.find(c => c.key === this.section) || MAP_COURSES[0];
        },
        reviewTopics() {
            return this.topics.filter(x => x.review_due > 0 && (!this.section || x.stage === this.section));
        },
        reviewTotal() {
            return this.reviewTopics.reduce((s, x) => s + x.review_due, 0);
        },
        effectiveCount() {
            if (this.showCustom && this.customCount > 0) {
                return Math.min(Math.max(Math.floor(this.customCount), 1), 100);
            }
            return this.questionCount;
        },
    },
    created() {
        this.onHash = () => {
            const h = location.hash.slice(1);
            this.section = MAP_SECTIONS.includes(h) ? h : null;
        };
        window.addEventListener('hashchange', this.onHash);
    },
    beforeUnmount() {
        window.removeEventListener('hashchange', this.onHash);
    },
    async mounted() {
        try {
            this.mockPapers = await API.getMockPapers();
        } catch (e) {
            console.error('Failed to load mock papers', e);
        }
    },
    methods: {
        // Each course is its own page (#junior, #senior, #consolidation), so the browser back button works
        openSection(key) {
            if (key) location.hash = key;
            else history.pushState(null, '', location.pathname + location.search);
            this.section = key;
            window.scrollTo({ top: 0 });
        },
        pickBook(name) {
            this.book = { ...this.book, [this.section]: name };
            try { localStorage.setItem('dse-book-' + this.section, name); } catch (e) { /* ignore */ }
        },
        storedBook(section) {
            try { return localStorage.getItem('dse-book-' + section) || ''; } catch (e) { return ''; }
        },
        // A 360 chapter with no questions in this language cannot be practised (other topics are generated)
        isEmpty(topic) {
            return topic.stage === 'consolidation' && !topic.bank_total;
        },
        setPace(p) {
            this.pace = p;
            try { localStorage.setItem('dse-pace', p); } catch (e) { /* ignore */ }
        },
        // 摸底中：估計還不穩（後驗 SD ≥ 0.5）時顯示區間而不是單一數字
        isRough(topic) {
            return topic.answered_count > 0 && topic.confidence !== 'high' && topic.mastery_high != null;
        },
        bankDone(topic) {
            return topic.bank_total > 0 && topic.bank_practiced >= topic.bank_total;
        },
        // 過關把握相對於所需把握的進度（達到所需把握且題數夠 = 100%）
        passPct(topic) {
            const need = topic.pass_required || 0.8;
            const byProb = Math.min(1, (topic.pass_probability || 0) / need);
            const byCount = Math.min(1, (topic.scored_count || 0) / (topic.min_scored_for_pass || 8));
            return Math.round(Math.min(byProb, byCount) * 100);
        },
        passText(topic) {
            const p = Math.floor((topic.pass_probability || 0) * 100);
            if (topic.answers_to_pass == null) return t('passFar', { p });
            if (!topic.scored_count) return t('passFresh', { n: topic.answers_to_pass });
            return t('passNeed', { p, n: topic.answers_to_pass });
        },
        topicName(topic) {
            return this.lang === 'en' ? topic.name_en : topic.name;
        },
        practiceCount(topic) {
            return topic.stage === 'consolidation'
                ? Math.min(this.effectiveCount, topic.bank_total || 0)
                : this.effectiveCount;
        },
        bankCounts(topics) {
            return {
                done: topics.reduce((s, x) => s + (x.bank_practiced || 0), 0),
                total: topics.reduce((s, x) => s + (x.bank_total || 0), 0),
            };
        },
        bankPct(done, total) {
            return total ? Math.min(100, Math.round((done || 0) / total * 100)) : 0;
        },
        moduleMastery(topics) {
            if (!topics.length) return 0;
            const sum = topics.reduce((s, t) => s + (t.mastery || 0), 0);
            return Math.round(sum / topics.length);
        },
        masteryClass(val) {
            if (val < 40) return 'mastery-low';
            if (val < 70) return 'mastery-mid';
            return 'mastery-high';
        },
        applyCustomCount() {
            if (this.customCount > 0) {
                this.questionCount = Math.min(Math.max(Math.floor(this.customCount), 1), 100);
            }
        },
    },
};
