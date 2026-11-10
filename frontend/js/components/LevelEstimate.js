/**
 * LevelEstimate — rough position among HKDSE candidates, from the ability estimate θ.
 *
 * `position` comes from the backend: { percentile, percentile_low, percentile_high,
 * level, level_low, level_high }. The level bands use approximate cohort shares, so the
 * page always says this is a rough guide, never a grade prediction.
 */
const LevelEstimate = {
    name: 'LevelEstimate',
    props: ['position', 'scope'],  // scope: 'overall' | 'topic'
    data() {
        // Approximate share of candidates in each level, lowest first (sums to 100)
        return {
            bands: [
                { level: 'U', share: 8, color: '#e53e3e' },
                { level: '1', share: 14, color: '#dd6b20' },
                { level: '2', share: 21, color: '#d69e2e' },
                { level: '3', share: 22, color: '#38a169' },
                { level: '4', share: 19, color: '#2b6cb0' },
                { level: '5', share: 8, color: '#2c5282' },
                { level: '5*', share: 5.5, color: '#553c9a' },
                { level: '5**', share: 2.5, color: '#702459' },
            ],
        };
    },
    template: `
        <div class="level-estimate">
            <template v-if="position">
                <div class="level-estimate-head">
                    <span class="level-estimate-level" :style="{ color: colorOf(position.level) }">Level {{ position.level }}</span>
                    <span v-if="position.level_low !== position.level_high" class="level-estimate-range">
                        {{ t('levelRange', { low: position.level_low, high: position.level_high }) }}
                    </span>
                </div>
                <div class="level-estimate-sub">
                    {{ t(scope === 'topic' ? 'positionTopic' : 'positionOverall', { p: pct(position.percentile), low: pct(position.percentile_low), high: pct(position.percentile_high) }) }}
                </div>
                <div class="level-estimate-bar">
                    <div class="level-estimate-band" v-for="b in bands" :key="b.level"
                         :style="{ width: b.share + '%', background: b.color }"
                         :class="{ active: b.level === position.level }">{{ b.level }}</div>
                    <div class="level-estimate-range-mark" :style="rangeStyle"></div>
                    <div class="level-estimate-pointer" :style="{ left: pct(position.percentile) + '%' }"></div>
                </div>
                <div class="level-estimate-note">{{ t('positionNote') }}</div>
            </template>
            <div v-else class="level-estimate-empty">{{ t(scope === 'topic' ? 'positionTopicPending' : 'positionPending') }}</div>
        </div>
    `,
    computed: {
        rangeStyle() {
            const lo = this.pct(this.position.percentile_low), hi = this.pct(this.position.percentile_high);
            return { left: lo + '%', width: Math.max(1, hi - lo) + '%' };
        },
    },
    methods: {
        pct(x) {
            return Math.round((x || 0) * 100);
        },
        colorOf(level) {
            const b = this.bands.find(x => x.level === level);
            return b ? b.color : 'inherit';
        },
    },
};
