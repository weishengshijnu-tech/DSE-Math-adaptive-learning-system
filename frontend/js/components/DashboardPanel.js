/**
 * DashboardPanel component — overall practice statistics
 */
const DashboardPanel = {
    name: 'DashboardPanel',
    props: ['lang'],
    emits: ['back-to-map', 'start-quiz'],
    components: { LevelEstimate },
    data() {
        return {
            stats: null,
            loading: true,
        };
    },
    template: `
        <div class="dashboard-panel" v-if="!loading && stats">
            <div class="dashboard-header">
                <h2>{{ t('dashboard') }}</h2>
                <p>{{ t('dashboardSubtitle') }}</p>
            </div>

            <!-- Stats Cards -->
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-card-icon sessions-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 8v4l3 3"/><circle cx="12" cy="12" r="10"/></svg>
                    </div>
                    <div class="stat-card-value">{{ stats.total_sessions }}</div>
                    <div class="stat-card-label">{{ t('totalSessions') }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-card-icon questions-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
                    </div>
                    <div class="stat-card-value">{{ stats.total_questions }}</div>
                    <div class="stat-card-label">{{ t('questionsDone') }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-card-icon accuracy-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                    </div>
                    <div class="stat-card-value">{{ stats.accuracy }}%</div>
                    <div class="stat-card-label">{{ t('overallAccuracy') }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-card-icon duration-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>
                    </div>
                    <div class="stat-card-value">{{ formatDuration(stats.total_seconds) }}</div>
                    <div class="stat-card-label">{{ t('practiceDuration') }}</div>
                </div>
                <div class="stat-card highlight">
                    <div class="stat-card-icon level-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                    </div>
                    <div class="stat-card-value">{{ stats.position ? stats.position.level : '—' }}</div>
                    <div class="stat-card-label">{{ t('estimatedLevel') }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-card-icon theta-icon">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
                    </div>
                    <div class="stat-card-value">{{ stats.avg_theta.toFixed(2) }}</div>
                    <div class="stat-card-label">{{ t('avgAbility') }}</div>
                </div>
            </div>

            <!-- Position among DSE candidates, from θ across topics (rough) -->
            <div class="dashboard-section">
                <h3>{{ t('positionTitle') }}</h3>
                <LevelEstimate :position="stats.position" scope="overall" />
            </div>

            <div v-if="stats.review_due" class="review-banner">
                <div class="review-banner-title">{{ t('reviewDueTitle', { n: stats.review_due }) }}</div>
                <div class="review-banner-sub">{{ t('reviewDueGoMap') }}</div>
            </div>

            <!-- Sub-skills scoring below what the student's ability predicts -->
            <div class="dashboard-section">
                <h3>{{ t('weakTitle') }}</h3>
                <p class="dashboard-section-sub">{{ t('weakSub') }}</p>
                <div v-if="stats.weak_points && stats.weak_points.length" class="weak-list">
                    <div v-for="w in stats.weak_points" :key="w.tag" class="weak-item">
                        <div class="weak-info">
                            <div class="weak-tag">{{ w.tag }}</div>
                            <div class="weak-meta">{{ w.knowledge_code }} {{ lang === 'en' ? w.topic_name_en : w.topic_name }}
                                · {{ t('weakStats', { c: w.correct, n: w.answered, e: w.expected }) }}</div>
                        </div>
                        <button class="btn btn-sm btn-outline" @click="$emit('start-quiz', w.knowledge_code)">{{ t('weakPractice') }}</button>
                    </div>
                </div>
                <div v-else class="dashboard-section-sub">{{ t('weakNone') }}</div>
            </div>

            <!-- Mock papers -->
            <div v-if="stats.mocks && stats.mocks.length" class="dashboard-section">
                <h3>{{ t('mockHistory') }}</h3>
                <div class="topic-row" v-for="m in stats.mocks" :key="m.session_id">
                    <div class="topic-row-info">
                        <span class="topic-row-name">{{ m.label && m.label !== 'mixed' ? t('mockPaperYear', { year: m.label }) : t('mockPaperMixed') }}</span>
                        <span class="topic-row-meta">{{ formatDate(m.created_at) }}</span>
                    </div>
                    <div class="topic-row-bar">
                        <div class="topic-row-fill" :style="{ width: (m.total ? m.correct / m.total * 100 : 0) + '%', background: barColor(m.total ? m.correct / m.total * 100 : 0) }"></div>
                    </div>
                    <span class="topic-row-pct">{{ m.correct }}/{{ m.total }}</span>
                </div>
            </div>

            <!-- Topic Breakdown -->
            <div class="topic-breakdown" v-if="stats.topic_stats && stats.topic_stats.length">
                <h3>{{ t('topicBreakdown') }}</h3>
                <div class="topic-row" v-for="tp in stats.topic_stats" :key="tp.code">
                    <div class="topic-row-info">
                        <span class="topic-row-code">{{ tp.code }}</span>
                        <span class="topic-row-name">{{ topicName(tp) }}</span>
                        <span class="topic-row-meta">{{ tp.correct }}/{{ tp.questions }} &middot; {{ tp.sessions }}x</span>
                    </div>
                    <div class="topic-row-bar">
                        <div class="topic-row-fill" :style="{ width: tp.accuracy + '%', background: barColor(tp.accuracy) }"></div>
                    </div>
                    <span class="topic-row-pct" :style="{ color: barColor(tp.accuracy) }">{{ tp.accuracy }}%</span>
                </div>
            </div>

            <div class="empty-state" v-else>
                <p>{{ t('noData') }}</p>
            </div>

            <div class="dashboard-actions">
                <button class="btn btn-outline btn-lg" @click="$emit('back-to-map')">
                    {{ t('backToMap') }}
                </button>
            </div>
        </div>
        <div v-else-if="loading" class="loading-state">
            <div class="spinner"></div>
        </div>
    `,
    async mounted() {
        try {
            this.stats = await API.getDashboard();
        } catch (e) {
            console.error('Failed to load dashboard', e);
        } finally {
            this.loading = false;
        }
    },
    methods: {
        topicName(tp) {
            return this.lang === 'en' ? tp.name_en : tp.name;
        },
        formatDuration(sec) {
            if (!sec || sec <= 0) return '0 ' + t('minutes');
            const m = Math.floor(sec / 60);
            const s = sec % 60;
            if (m >= 60) {
                const h = Math.floor(m / 60);
                const rm = m % 60;
                return h + 'h ' + rm + 'm';
            }
            if (m > 0) return m + ' ' + t('minutes');
            return s + ' ' + t('seconds');
        },
        formatDate(iso) {
            if (!iso) return '';
            const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z');
            return d.toLocaleDateString(this.lang === 'en' ? 'en-GB' : 'zh-HK');
        },
        barColor(acc) {
            if (acc >= 90) return '#38a169';
            if (acc >= 65) return '#2b6cb0';
            if (acc >= 50) return '#d69e2e';
            return '#e53e3e';
        },
    },
};
