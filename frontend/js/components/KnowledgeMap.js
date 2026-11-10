/**
 * KnowledgeMap component — shows the DAG of topics with unlock status
 */
const KnowledgeMap = {
    name: 'KnowledgeMap',
    props: ['topics', 'lang'],
    emits: ['start-quiz'],
    data() {
        return {
            questionCount: 5,
            customCount: '',
            showCustom: false,
        };
    },
    template: `
        <div class="knowledge-map">
            <div class="map-header">
                <h2>{{ t('mapTitle') }}</h2>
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
            </div>

            <div v-for="stg in stages" :key="stg.key" class="stage-section" :class="'stage-' + stg.key">
            <div class="stage-header">
                <h2 class="stage-title">{{ stageTitle(stg.key) }}</h2>
                <span class="stage-sub">{{ stageSub(stg.key) }}</span>
            </div>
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
                            <span class="topic-code">{{ topic.code }}</span>
                            <span v-if="topic.is_passed" class="topic-badge badge-passed">{{ t('badgePassed') }}</span>
                            <span v-else-if="topic.is_unlocked" class="topic-badge badge-open">{{ t('badgeOpen') }}</span>
                            <span v-else class="topic-badge badge-prereq">{{ t('badgePrereq', { codes: (topic.missing_prereqs || []).join(', ') }) }}</span>
                        </div>
                        <div class="topic-name">{{ topicName(topic) }}</div>
                        <div class="topic-name-en">{{ topic.name_en }}</div>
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
                        <div class="mastery-bar">
                            <div class="mastery-fill" :class="masteryClass(topic.mastery || 0)"
                                :style="{ width: (topic.mastery || 0) + '%' }"></div>
                        </div>
                        <div class="mastery-label">{{ t('mastery') }} {{ (topic.mastery || 0).toFixed(0) }}%</div>
                        <button class="btn btn-primary btn-lg" style="width:100%" @click="$emit('start-quiz', topic.code, effectiveCount)">
                            {{ t('startQuiz') }} ({{ effectiveCount }})
                        </button>
                    </div>
                </div>
            </div>
            </div>
        </div>
    `,
    computed: {
        // 先按學段（初中 / 高中）分，段內再按模塊分
        stages() {
            const byStage = { junior: {}, senior: {} };
            for (const t of this.topics) {
                const st = t.stage === 'junior' ? 'junior' : 'senior';
                if (!byStage[st][t.module]) byStage[st][t.module] = [];
                byStage[st][t.module].push(t);
            }
            return ['junior', 'senior']
                .map(key => ({
                    key,
                    modules: Object.entries(byStage[key]).map(([name, topics]) => ({ name, topics })),
                }))
                .filter(s => s.modules.length);
        },
        effectiveCount() {
            if (this.showCustom && this.customCount > 0) {
                return Math.min(Math.max(Math.floor(this.customCount), 1), 100);
            }
            return this.questionCount;
        },
    },
    methods: {
        stageTitle(key) {
            return t(key === 'junior' ? 'stageJunior' : 'stageSenior');
        },
        stageSub(key) {
            return t(key === 'junior' ? 'stageJuniorSub' : 'stageSeniorSub');
        },
        topicName(topic) {
            return this.lang === 'en' ? topic.name_en : topic.name;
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
