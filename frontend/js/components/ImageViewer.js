/**
 * ImageViewer — Zoomable image viewer with scale controls and fullscreen.
 */
const ImageViewer = {
    props: {
        images: { type: Array, default: () => [] },
        initialIndex: { type: Number, default: 0 },
    },
    template: String.raw`
        <div class="image-viewer" v-if="images.length > 0">
            <div class="viewer-main">
                <img
                    :src="currentSrc"
                    :style="imgStyle"
                    @load="onLoad"
                    class="viewer-img"
                    ref="imgEl"
                />
            </div>
            <div class="viewer-controls">
                <button class="btn btn-outline btn-sm" @click="zoomOut" :disabled="scale <= 0.25">−</button>
                <span class="viewer-zoom-label">{{ Math.round(scale * 100) }}%</span>
                <button class="btn btn-outline btn-sm" @click="zoomIn" :disabled="scale >= 3">+</button>
                <button class="btn btn-outline btn-sm" @click="resetZoom">{{ t('resetZoom') }}</button>
                <button class="btn btn-outline btn-sm" @click="toggleFullscreen">{{ t('fullscreen') }}</button>
            </div>
            <div class="viewer-thumbs" v-if="images.length > 1">
                <button
                    v-for="(img, i) in images"
                    :key="i"
                    class="viewer-thumb"
                    :class="{ active: i === activeIndex }"
                    @click="activeIndex = i"
                >
                    {{ i + 1 }}
                </button>
            </div>
            <div v-if="isFullscreen" class="viewer-fullscreen-overlay" @click="toggleFullscreen">
                <img
                    :src="currentSrc"
                    :style="imgStyle"
                    class="viewer-fullscreen-img"
                    @click.stop
                />
                <button class="viewer-fullscreen-close" @click="toggleFullscreen">&times;</button>
            </div>
        </div>
    `,
    data() {
        return {
            scale: 1,
            activeIndex: this.initialIndex,
            isFullscreen: false,
        };
    },
    computed: {
        currentSrc() {
            return this.images[this.activeIndex] || '';
        },
        imgStyle() {
            return {
                transform: `scale(${this.scale})`,
                transformOrigin: 'center center',
            };
        },
    },
    methods: {
        zoomIn() {
            this.scale = Math.min(3, this.scale + 0.25);
        },
        zoomOut() {
            this.scale = Math.max(0.25, this.scale - 0.25);
        },
        resetZoom() {
            this.scale = 1;
        },
        toggleFullscreen() {
            this.isFullscreen = !this.isFullscreen;
        },
        onLoad() {},
    },
    watch: {
        initialIndex(val) {
            this.activeIndex = val;
        },
    },
};
