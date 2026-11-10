/**
 * UploadPanel — Upload DSE questions, parse with AI, review with preview, save all.
 */
const UploadPanel = {
    components: { ImageViewer },
    props: {
        lang: { type: String, default: 'zh-HK' },
        topics: { type: Array, default: () => [] },
    },
    emits: ['back-to-map'],
    template: String.raw`
        <div class="upload-panel" :class="{ 'full-width': step === 'review' || step === 'preview' }">
            <!-- Step 1: Upload -->
            <div v-if="step === 'upload'">
                <h2 class="upload-title">{{ t('uploadTitle') }}</h2>
                <p class="upload-subtitle">{{ t('uploadSubtitle') }}</p>

                <!-- Prompt settings (editable AI prompt) -->
                <div class="prompt-panel">
                    <div class="prompt-header" @click="togglePrompt">
                        <span class="prompt-header-title">{{ t('promptTitle') }}</span>
                        <span class="prompt-header-hint">{{ t('promptHint') }}</span>
                        <span class="prompt-toggle">{{ promptExpanded ? '▲ ' + t('promptCollapse') : '▼ ' + t('promptExpand') }}</span>
                    </div>
                    <div v-show="promptExpanded" class="prompt-body">
                        <div v-if="promptsLoading" class="prompt-loading">{{ t('promptLoading') }}</div>
                        <template v-else>
                            <div class="prompt-field">
                                <label class="prompt-label">{{ t('promptVision') }} ({{ lang }})</label>
                                <textarea class="prompt-textarea" v-model="editingPrompts.vision" rows="10" :placeholder="t('promptVision')"></textarea>
                                <div class="prompt-field-hint">{{ editingPrompts.vision ? editingPrompts.vision.length + ' 字符' : '' }}</div>
                            </div>
                            <div class="prompt-field">
                                <label class="prompt-label">{{ t('promptMarkdown') }} ({{ lang }})</label>
                                <textarea class="prompt-textarea" v-model="editingPrompts.markdown" rows="10" :placeholder="t('promptMarkdown')"></textarea>
                                <div class="prompt-field-hint">{{ editingPrompts.markdown ? editingPrompts.markdown.length + ' 字符' : '' }}</div>
                            </div>
                            <div class="prompt-actions">
                                <button class="btn btn-primary" @click="savePrompts" :disabled="promptsSaving">
                                    <span v-if="promptsSaving" class="spinner-sm"></span>
                                    {{ promptsSaving ? t('promptSaving') : t('promptSave') }}
                                </button>
                                <button class="btn btn-ghost" @click="resetPrompts" :disabled="promptsSaving">{{ t('promptReset') }}</button>
                            </div>
                            <div v-if="promptSaveResult" class="prompt-result" :class="promptSaveResult.ok ? 'prompt-result-ok' : 'prompt-result-err'">
                                {{ promptSaveResult.msg }}
                            </div>
                        </template>
                    </div>
                </div>

                <!-- Input mode tabs -->
                <div class="input-mode-tabs">
                    <button class="input-mode-tab" :class="{ active: inputMode === 'file' }" @click="inputMode = 'file'">{{ t('fileUpload') }}</button>
                    <button class="input-mode-tab" :class="{ active: inputMode === 'text' }" @click="inputMode = 'text'">{{ t('textInput') }}</button>
                </div>

                <!-- File upload mode -->
                <div v-if="inputMode === 'file'">
                    <div
                        class="upload-dropzone"
                        :class="{ 'drag-over': isDragOver }"
                        @dragover.prevent="isDragOver = true"
                        @dragleave.prevent="isDragOver = false"
                        @drop.prevent="onDrop"
                        @click="$refs.fileInput.click()"
                    >
                        <input
                            ref="fileInput"
                            type="file"
                            accept="image/*,.pdf,.md"
                            multiple
                            style="display:none"
                            @change="onFileSelect"
                        />
                        <div class="dropzone-icon">&#128196;</div>
                        <p class="dropzone-text">{{ t('dropHint') }}</p>
                        <p class="dropzone-hint">{{ t('pasteHint') }}</p>
                    </div>

                    <!-- Previews -->
                    <div v-if="previews.length > 0" class="upload-previews">
                        <div v-for="(p, i) in previews" :key="i" class="preview-item">
                            <img v-if="p.url" :src="p.url" class="preview-thumb" />
                            <div v-else class="preview-file-icon">&#128196; {{ p.name }}</div>
                            <button class="preview-remove" @click="removePreview(i)">&times;</button>
                        </div>
                    </div>

                    <div class="upload-actions" v-if="previews.length > 0">
                        <button class="btn btn-primary btn-lg" @click="parseQuestion('vision')" :disabled="parsing">
                            <span v-if="parsing && parseMethod === 'vision'" class="spinner-sm"></span>
                            {{ parsing && parseMethod === 'vision' ? t('parsing') : t('parseWithAI') }}
                        </button>
                        <button class="btn btn-accent btn-lg" @click="parseQuestion('mineru')" :disabled="parsing"
                            :style="{ display: hasMdFiles ? 'none' : '' }">
                            <span v-if="parsing && parseMethod === 'mineru'" class="spinner-sm"></span>
                            {{ parsing && parseMethod === 'mineru' ? t('parsing') : t('parseWithMinerU') }}
                        </button>
                        <button class="btn btn-success btn-lg" @click="parseQuestion('md')" :disabled="parsing"
                            :style="{ display: hasMdFiles ? '' : 'none' }">
                            <span v-if="parsing && parseMethod === 'md'" class="spinner-sm"></span>
                            {{ parsing && parseMethod === 'md' ? t('parsing') : t('parseWithMd') }}
                        </button>
                    </div>
                </div>

                <!-- Text paste mode -->
                <div v-else>
                    <textarea class="text-paste-area" v-model="pastedText" :placeholder="t('pasteTextHint')"></textarea>
                    <div class="upload-actions" v-if="pastedText.trim().length > 0">
                        <button class="btn btn-primary btn-lg" @click="parseText" :disabled="parsing">
                            <span v-if="parsing" class="spinner-sm"></span>
                            {{ parsing ? t('parsing') : t('parseText') }}
                        </button>
                    </div>
                </div>

                <div v-if="progressMessage" class="upload-progress">
                    <span class="spinner-sm"></span>
                    <span>{{ progressMessage }}</span>
                    <span v-if="isCached" class="cached-badge">{{ t('cachedResult') }}</span>
                </div>

                <!-- Raw parse output panel -->
                <div v-if="rawOutputs.length > 0" class="raw-output-panel">
                    <div class="raw-output-header" @click="rawOutputExpanded = !rawOutputExpanded">
                        <span>{{ t('rawOutput') }} ({{ rawOutputs.length }})</span>
                        <span>{{ rawOutputExpanded ? '▲' : '▼' }}</span>
                    </div>
                    <div v-show="rawOutputExpanded" class="raw-output-body">
                        <div v-for="(out, i) in rawOutputs" :key="i" class="raw-output-section">
                            <div class="raw-output-label">{{ out.type === 'mineru_md' ? t('mineruMarkdown') : t('aiResponse') }}</div>
                            <pre class="raw-output-content">{{ out.content }}</pre>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Step 1.5: Preview parse result -->
            <div v-else-if="step === 'preview'" class="preview-layout">
                <div class="preview-toolbar">
                    <button class="btn btn-ghost" @click="step = 'upload'">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
                        {{ t('backToUpload') }}
                    </button>
                    <span class="preview-toolbar-title">{{ t('parseResult') }}</span>
                    <button class="btn btn-primary" @click="extractFromPreview" :disabled="parsing">
                        <span v-if="parsing" class="spinner-sm"></span>
                        {{ parsing ? t('extracting') : t('nextExtract') }} &rarr;
                    </button>
                </div>
                <div class="preview-body">
                    <textarea class="preview-textarea" v-model="rawPreview" :disabled="parsing"></textarea>
                    <p class="preview-hint" v-if="!parsing">{{ t('pasteTextHint') }}</p>
                    <div v-if="parsing" class="preview-progress">
                        <div class="preview-progress-bar">
                            <span class="spinner-sm"></span> {{ progressMessage || t('extracting') }}
                        </div>
                        <div v-if="rawOutputs.length" class="preview-raw-output">
                            <div v-for="(r, i) in rawOutputs" :key="i">
                                <div class="preview-raw-label">{{ r.type === 'mineru_md' ? t('mineruMarkdown') : t('aiResponse') }}</div>
                                <pre>{{ r.content }}</pre>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Step 2: Review all parsed questions -->
            <div v-else-if="step === 'review'" class="review-layout">
                <!-- Top toolbar -->
                <div class="review-toolbar">
                    <button class="btn btn-ghost" @click="resetUpload">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
                        {{ t('upload') }}
                    </button>
                    <div class="review-toolbar-title">
                        <span class="review-toolbar-heading">{{ t('reviewParsed') }}</span>
                        <span class="review-toolbar-count">{{ parsedQuestions.length }}</span>
                    </div>
                    <div class="review-toolbar-right">
                        <button v-if="sourceCollapsed" class="btn btn-ghost" @click="sourceCollapsed = false" title="展開原文件">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>
                        </button>
                        <button class="btn btn-ghost" @click="parseMore">+ {{ t('parseMore') }}</button>
                        <button class="btn btn-primary" @click="saveAll" :disabled="savingAll">
                            <span v-if="savingAll" class="spinner-sm"></span>
                            {{ savingAll ? t('saving') : t('saveAll') }}
                        </button>
                    </div>
                </div>

                <!-- Two independent panes -->
                <div class="review-split">
                    <!-- LEFT: question editor (main focus) -->
                    <main class="pane-editor">
                        <!-- Question directory — vertical sidebar -->
                        <div class="q-dir">
                            <button v-for="(q, idx) in parsedQuestions" :key="'dir-' + idx"
                                    class="q-dir-btn" :class="{ 'q-dir-active': editingIdx === idx, 'q-dir-done': q.saved }"
                                    @click="scrollToQuestion(idx)">
                                {{ idx + 1 }}
                            </button>
                        </div>
                        <!-- Content area -->
                        <div class="pane-content">
                            <div class="pane-head">
                                <span class="pane-title">{{ t('reviewParsed') }} ({{ parsedQuestions.length }})</span>
                                <div v-if="saveAllResult" class="pane-banner" :class="saveAllResult.ok ? 'pane-banner-ok' : 'pane-banner-err'">
                                    {{ saveAllResult.msg }}
                                    <button class="pane-banner-close" @click="saveAllResult = null">&times;</button>
                                </div>
                            </div>
                        <div class="pane-body" ref="questionPane">
                            <div class="question-stack">
                                <article v-for="(q, idx) in parsedQuestions" :key="'q-' + idx"
                                         class="q-card" :class="{ 'q-card-open': editingIdx === idx, 'q-card-done': q.saved }">
                                    <!-- Card header -->
                                    <header class="q-head" @click="toggleEdit(idx)">
                                        <div class="q-accent"></div>
                                        <span class="q-num">{{ idx + 1 }}</span>
                                        <span class="q-tag" v-if="q.editForm.knowledge_code">{{ q.editForm.knowledge_code }}</span>
                                        <span class="q-tag q-tag-year" v-if="q.editForm.exam_year">{{ q.editForm.exam_year }}</span>
                                        <span :class="['q-type-tag', typeClass(q.editForm.question_type)]">{{ q.editForm.question_type || '真題' }}</span>
                                        <span class="q-tag" v-if="q.editForm.difficulty_level" :style="{background: q.editForm.difficulty_level==='easy'?'#e6ffed':q.editForm.difficulty_level==='very_demanding'?'#ffe6e6':q.editForm.difficulty_level==='demanding'?'#fff3e0':'#e6f0ff', color: q.editForm.difficulty_level==='very_demanding'?'#c53030':q.editForm.difficulty_level==='easy'?'#0d6832':'#4a5568'}">{{ q.editForm.difficulty_level==='easy'?t('diffEasy'):q.editForm.difficulty_level==='very_demanding'?t('diffVeryDemanding'):q.editForm.difficulty_level==='demanding'?t('diffDemanding'):t('diffModerate') }}</span>
                                        <span class="q-badge-ok" v-if="q.saved">&#10003; {{ t('saved') }}</span>
                                        <div class="q-head-spacer"></div>
                                        <div class="q-actions">
                                            <button class="q-action-btn" @click.stop="toggleEdit(idx)">
                                                {{ editingIdx === idx ? t('collapse') : t('edit') }}
                                            </button>
                                            <button class="q-action-btn" @click.stop="openFullscreenEdit(idx)" title="全屏編輯">
                                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M8 3H5a2 2 0 00-2 2v3m18 0V5a2 2 0 00-2-2h-3m0 18h3a2 2 0 002-2v-3M3 16v3a2 2 0 002 2h3"/></svg>
                                            </button>
                                            <button class="q-action-btn q-action-danger" @click.stop="removeParsed(idx)">
                                                {{ t('delete') }}
                                            </button>
                                        </div>
                                    </header>

                                    <!-- Preview: rendered question + options -->
                                    <div class="q-preview" v-show="editingIdx !== idx" @click="openFullPreview(idx)">
                                        <div class="q-stem" :ref="'pq' + idx" v-html="sanitize(q.editForm.question)"></div>
                                        <div class="q-opts">
                                            <div v-for="letter in ['A','B','C','D']" :key="letter" class="q-opt">
                                                <span class="q-opt-letter">{{ letter }}</span>
                                                <span class="q-opt-text" :ref="'po' + idx" v-html="sanitize(q.editForm.options[letter])"></span>
                                            </div>
                                        </div>
                                        <div v-if="q.editForm.correct_answer" class="q-answer-bar">
                                            {{ t('correctAnswer') }}: <strong>{{ q.editForm.correct_answer }}</strong>
                                        </div>
                                        <span class="q-zoom-hint">{{ t('clickToZoom') }}</span>
                                    </div>

                                    <!-- Editor: inline edit form -->
                                    <div class="q-editor" v-show="editingIdx === idx">
                                        <div class="qe-field">
                                            <label class="qe-label">{{ t('questionText') }}</label>
                                            <div class="qe-toolbar">
                                                <label class="qe-tool-btn" :title="t('insertImage')">
                                                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                                                    {{ t('insertImage') }}
                                                    <input type="file" accept="image/*" @change="insertImageFromButton($event, idx)" style="display:none;" />
                                                </label>
                                                <span class="qe-toolbar-hint">{{ t('pasteImageHint') }}</span>
                                            </div>
                                            <textarea class="qe-textarea" :ref="'textarea' + idx" v-model="q.editForm.question" rows="4" @paste="onPasteImage($event, idx)"></textarea>
                                        </div>
                                        <div class="qe-field">
                                            <label class="qe-label">{{ t('options') }}</label>
                                            <div class="qe-opts-grid">
                                                <div v-for="letter in ['A','B','C','D']" :key="letter" class="qe-opt-row">
                                                    <span class="qe-opt-letter">{{ letter }}.</span>
                                                    <input class="qe-input" v-model="q.editForm.options[letter]" :placeholder="t('optionPlaceholder', { letter })" />
                                                </div>
                                            </div>
                                        </div>
                                        <div class="qe-meta-row">
                                            <div class="qe-meta-item" style="flex:0 0 110px;">
                                                <label class="qe-label">{{ t('correctAnswer') }}</label>
                                                <select class="qe-select" v-model="q.editForm.correct_answer">
                                                    <option v-for="l in ['A','B','C','D']" :key="l" :value="l">{{ l }}</option>
                                                </select>
                                            </div>
                                            <div class="qe-meta-item" style="flex:1;">
                                                <label class="qe-label">{{ t('knowledgeCode') }}</label>
                                                <select class="qe-select" v-model="q.editForm.knowledge_code">
                                                    <option value="">{{ t('knowledgeCode') }}...</option>
                                                    <optgroup label="初中 S1–S3">
                                                        <option v-for="tp in topics.filter(x => (x.stage === 'junior') === true)" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ tp.name }}</option>
                                                    </optgroup>
                                                    <optgroup label="高中 S4–S6">
                                                        <option v-for="tp in topics.filter(x => (x.stage === 'junior') === false)" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ tp.name }}</option>
                                                    </optgroup>
                                                </select>
                                            </div>
                                            <div class="qe-meta-item" style="flex:0 0 120px;">
                                                <label class="qe-label">{{ t('difficultyLevel') }}</label>
                                                <select class="qe-select" v-model="q.editForm.difficulty_level">
                                                    <option value="easy">{{ t('diffEasy') }}</option>
                                                    <option value="moderate">{{ t('diffModerate') }}</option>
                                                    <option value="demanding">{{ t('diffDemanding') }}</option>
                                                    <option value="very_demanding">{{ t('diffVeryDemanding') }}</option>
                                                </select>
                                            </div>
                                            <div class="qe-meta-item" style="flex:0 0 100px;">
                                                <label class="qe-label">{{ t('examYear') }}</label>
                                                <input class="qe-input" v-model="q.editForm.exam_year" placeholder="2023" />
                                            </div>
                                            <div class="qe-meta-item" style="flex:0 0 100px;">
                                                <label class="qe-label">{{ t('questionNumber') }}</label>
                                                <input class="qe-input" v-model="q.editForm.question_number" placeholder="Q5" />
                                            </div>
                                            <div class="qe-meta-item" style="flex:0 0 110px;">
                                                <label class="qe-label">{{ t('questionType') }}</label>
                                                <select class="qe-select" v-model="q.editForm.question_type">
                                                    <option value="真題">{{ t('typeReal') }}</option>
                                                    <option value="模擬題">{{ t('typeMock') }}</option>
                                                    <option value="AI題">{{ t('typeAI') }}</option>
                                                </select>
                                            </div>
                                        </div>
                                        <div class="qe-field">
                                            <label class="qe-label">{{ t('trapAnalysis') }}</label>
                                            <textarea class="qe-textarea" v-model="q.editForm.hkdse_trap" rows="2"></textarea>
                                        </div>
                                        <div class="qe-field">
                                            <label class="qe-label">{{ t('solutionSteps') }}</label>
                                            <textarea class="qe-textarea" v-model="q.editForm.solution" rows="3"></textarea>
                                        </div>
                                    </div>
                                </article>
                            </div>
                        </div>
                        </div><!-- /pane-content -->
                    </main>

                    <!-- Collapse toggle (visible when source is collapsed) -->
                    <button class="source-expand-btn" v-show="sourceCollapsed" @click="sourceCollapsed = false" title="展開原文件">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M15 18l-6-6 6-6"/></svg>
                    </button>

                    <!-- Resize grip + collapse button -->
                    <div class="review-grip" v-show="!sourceCollapsed" @mousedown="startResize">
                        <span class="grip-dots"></span>
                        <button class="grip-collapse" @click.stop="sourceCollapsed = true" title="收起原文件">
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M9 18l6-6-6-6"/></svg>
                        </button>
                    </div>

                    <!-- RIGHT: source file viewer -->
                    <aside class="pane-source" v-show="!sourceCollapsed" :style="{ width: sourceWidth + 'px' }">
                        <div class="pane-head">
                            <span class="pane-title" :title="sourceFileName">{{ sourceFileName }}</span>
                            <div class="pane-controls">
                                <button class="ctrl-btn" @click="sourceZoom = Math.max(0.25, sourceZoom - 0.25)" title="-">&#8722;</button>
                                <span class="ctrl-zoom">{{ Math.round(sourceZoom * 100) }}%</span>
                                <button class="ctrl-btn" @click="sourceZoom = Math.min(3, sourceZoom + 0.25)" title="+">&#43;</button>
                                <button class="ctrl-btn ctrl-btn-text" @click="sourceZoom = 1">{{ t('resetZoom') }}</button>
                            </div>
                        </div>
                        <div v-if="sourceFiles.length > 1" class="pane-pager">
                            <button class="ctrl-btn" @click="sourcePage = Math.max(0, sourcePage - 1)" :disabled="sourcePage === 0">&#8249;</button>
                            <span class="pager-label">{{ sourcePage + 1 }} / {{ sourceFiles.length }}</span>
                            <button class="ctrl-btn" @click="sourcePage = Math.min(sourceFiles.length - 1, sourcePage + 1)" :disabled="sourcePage >= sourceFiles.length - 1">&#8250;</button>
                        </div>
                        <div class="pane-body">
                            <div class="pane-scroll" v-if="currentSourceFile">
                                <img v-if="currentSourceFile.isImage"
                                     :src="currentSourceFile.url"
                                     :style="{ width: (sourceZoom * 100) + '%' }"
                                     class="pane-img" />
                                <pre v-else-if="currentSourceFile.isMd" class="pane-md">{{ currentSourceFile.content || '...' }}</pre>
                                <div v-else class="pane-empty">
                                    <span class="pane-empty-icon">&#128196;</span>
                                    <span>{{ currentSourceFile.name }}</span>
                                </div>
                            </div>
                        </div>
                    </aside>
                </div>
            </div>

            <!-- Fullscreen Preview Modal -->
            <div v-if="fullPreviewIdx !== null" class="qb-modal-overlay" @click.self="fullPreviewIdx = null">
                <div class="qb-modal-content">
                    <button class="qb-modal-close" @click="fullPreviewIdx = null">&times;</button>
                    <div class="qb-modal-body">
                        <div class="qb-full-preview">
                            <div v-if="parsedQuestions[fullPreviewIdx].imageUrls.length > 0" class="qb-full-images">
                                <img v-for="(url, i) in parsedQuestions[fullPreviewIdx].imageUrls" :key="i" :src="url" class="qb-full-image" />
                            </div>
                            <div class="qb-full-question" :ref="'fq'" v-html="sanitize(parsedQuestions[fullPreviewIdx].editForm.question)"></div>
                            <div class="qb-full-options">
                                <div v-for="letter in ['A','B','C','D']" :key="letter" class="qb-full-option" :class="{ 'qb-full-option-correct': parsedQuestions[fullPreviewIdx].editForm.correct_answer === letter }">
                                    <span class="qb-full-letter">{{ letter }}.</span>
                                    <span :ref="'fo'" v-html="sanitize(parsedQuestions[fullPreviewIdx].editForm.options[letter])"></span>
                                </div>
                            </div>
                            <div v-if="parsedQuestions[fullPreviewIdx].editForm.hkdse_trap" class="qb-full-section">
                                <h4>{{ t('trapAnalysis') }}</h4>
                                <div :ref="'ft'" v-html="sanitize(parsedQuestions[fullPreviewIdx].editForm.hkdse_trap)"></div>
                            </div>
                            <div v-if="parsedQuestions[fullPreviewIdx].editForm.solution" class="qb-full-section">
                                <h4>{{ t('solutionSteps') }}</h4>
                                <div :ref="'fs'" v-html="formatSolution(parsedQuestions[fullPreviewIdx].editForm.solution)"></div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Fullscreen Editor Modal -->
            <div v-if="fullscreenEditIdx !== null" class="qe-modal-overlay" @click.self="fullscreenEditIdx = null">
                <div class="qe-modal">
                    <div class="qe-modal-head">
                        <div class="qe-modal-title">
                            <span class="q-num">{{ fullscreenEditIdx + 1 }}</span>
                            <span>{{ t('edit') }} — {{ parsedQuestions[fullscreenEditIdx].editForm.knowledge_code || '' }}</span>
                            <span class="q-badge-ok" v-if="parsedQuestions[fullscreenEditIdx].saved">&#10003; {{ t('saved') }}</span>
                        </div>
                        <button class="qb-modal-close" @click="fullscreenEditIdx = null">&times;</button>
                    </div>
                    <div class="qe-modal-body">
                        <div class="qe-field">
                            <label class="qe-label">{{ t('questionText') }}</label>
                            <div class="qe-toolbar">
                                <label class="qe-tool-btn" :title="t('insertImage')">
                                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                                    {{ t('insertImage') }}
                                    <input type="file" accept="image/*" @change="insertImageFromButton($event, fullscreenEditIdx)" style="display:none;" />
                                </label>
                                <span class="qe-toolbar-hint">{{ t('pasteImageHint') }}</span>
                            </div>
                            <textarea class="qe-textarea" :ref="'fst' + fullscreenEditIdx" v-model="parsedQuestions[fullscreenEditIdx].editForm.question" rows="6" @paste="onPasteImage($event, fullscreenEditIdx)"></textarea>
                        </div>
                        <div class="qe-field">
                            <label class="qe-label">{{ t('options') }}</label>
                            <div class="qe-opts-grid">
                                <div v-for="letter in ['A','B','C','D']" :key="letter" class="qe-opt-row">
                                    <span class="qe-opt-letter">{{ letter }}.</span>
                                    <input class="qe-input" v-model="parsedQuestions[fullscreenEditIdx].editForm.options[letter]" :placeholder="t('optionPlaceholder', { letter })" />
                                </div>
                            </div>
                        </div>
                        <div class="qe-meta-row">
                            <div class="qe-meta-item" style="flex:0 0 120px;">
                                <label class="qe-label">{{ t('correctAnswer') }}</label>
                                <select class="qe-select" v-model="parsedQuestions[fullscreenEditIdx].editForm.correct_answer">
                                    <option v-for="l in ['A','B','C','D']" :key="l" :value="l">{{ l }}</option>
                                </select>
                            </div>
                            <div class="qe-meta-item" style="flex:1;">
                                <label class="qe-label">{{ t('knowledgeCode') }}</label>
                                <select class="qe-select" v-model="parsedQuestions[fullscreenEditIdx].editForm.knowledge_code">
                                    <option value="">{{ t('knowledgeCode') }}...</option>
                                    <optgroup label="初中 S1–S3">
                                        <option v-for="tp in topics.filter(x => (x.stage === 'junior') === true)" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ tp.name }}</option>
                                    </optgroup>
                                    <optgroup label="高中 S4–S6">
                                        <option v-for="tp in topics.filter(x => (x.stage === 'junior') === false)" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ tp.name }}</option>
                                    </optgroup>
                                </select>
                            </div>
                            <div class="qe-meta-item" style="flex:0 0 120px;">
                                <label class="qe-label">{{ t('difficultyLevel') }}</label>
                                <select class="qe-select" v-model="parsedQuestions[fullscreenEditIdx].editForm.difficulty_level">
                                    <option value="easy">{{ t('diffEasy') }}</option>
                                    <option value="moderate">{{ t('diffModerate') }}</option>
                                    <option value="demanding">{{ t('diffDemanding') }}</option>
                                    <option value="very_demanding">{{ t('diffVeryDemanding') }}</option>
                                </select>
                            </div>
                            <div class="qe-meta-item" style="flex:0 0 100px;">
                                <label class="qe-label">{{ t('examYear') }}</label>
                                <input class="qe-input" v-model="parsedQuestions[fullscreenEditIdx].editForm.exam_year" placeholder="2023" />
                            </div>
                            <div class="qe-meta-item" style="flex:0 0 100px;">
                                <label class="qe-label">{{ t('questionNumber') }}</label>
                                <input class="qe-input" v-model="parsedQuestions[fullscreenEditIdx].editForm.question_number" placeholder="Q5" />
                            </div>
                            <div class="qe-meta-item" style="flex:0 0 110px;">
                                <label class="qe-label">{{ t('questionType') }}</label>
                                <select class="qe-select" v-model="parsedQuestions[fullscreenEditIdx].editForm.question_type">
                                    <option value="真題">{{ t('typeReal') }}</option>
                                    <option value="模擬題">{{ t('typeMock') }}</option>
                                    <option value="AI題">{{ t('typeAI') }}</option>
                                </select>
                            </div>
                        </div>
                        <div class="qe-field">
                            <label class="qe-label">{{ t('trapAnalysis') }}</label>
                            <textarea class="qe-textarea" v-model="parsedQuestions[fullscreenEditIdx].editForm.hkdse_trap" rows="3"></textarea>
                        </div>
                        <div class="qe-field">
                            <label class="qe-label">{{ t('solutionSteps') }}</label>
                            <textarea class="qe-textarea" v-model="parsedQuestions[fullscreenEditIdx].editForm.solution" rows="4"></textarea>
                        </div>
                    </div>
                    <div class="qe-modal-foot">
                        <button class="btn btn-ghost" @click="fullscreenEditIdx = null">{{ t('collapse') }}</button>
                        <button class="btn btn-primary" @click="fullscreenEditIdx = null">{{ t('saveAll') }}</button>
                    </div>
                </div>
            </div>
        </div>
    `,
    data() {
        return {
            step: 'upload', // 'upload' | 'preview' | 'review'
            inputMode: 'file', // 'file' | 'text'
            pastedText: '',
            rawPreview: '',
            previewMethod: '', // 'mineru' | 'md' | 'text'
            isDragOver: false,
            previews: [],
            uploadedFilenames: [],
            parsing: false,
            parseMethod: '',
            progressMessage: '',
            parsedQuestions: [], // [{ id, editForm, imageUrls, imageFilenames, saved }]
            editingIdx: null,
            fullPreviewIdx: null,
            fullscreenEditIdx: null,
            savingAll: false,
            saveAllResult: null,
            rawOutputs: [],
            rawOutputExpanded: false,
            isCached: false,
            sourceZoom: 1,
            sourcePage: 0,
            sourceWidth: Math.round(Math.min(360, window.innerWidth * 0.3)),
            sourceCollapsed: true,
            _resizeHandler: null,
            // Prompt editor
            promptExpanded: false,
            prompts: null,
            editingPrompts: { vision: '', markdown: '' },
            promptsLoading: false,
            promptsSaving: false,
            promptSaveResult: null,
        };
    },
    computed: {
        hasMdFiles() {
            return this.previews.some(p => p.name && p.name.endsWith('.md'));
        },
        sourceFiles() {
            const files = [];
            const seenServerFiles = new Set();
            // Build from previews
            for (const p of this.previews) {
                if (p.url) {
                    files.push({ name: p.name, url: p.url, isImage: true });
                } else if (p.filename && /\.(png|jpe?g|gif|webp|bmp)$/i.test(p.filename)) {
                    files.push({ name: p.name, url: '/api/images/' + p.filename, isImage: true });
                    seenServerFiles.add(p.filename);
                } else if (p.name && p.name.endsWith('.md')) {
                    files.push({ name: p.name, isMd: true, content: p._mdContent || '' });
                } else {
                    files.push({ name: p.name, isImage: false });
                }
            }
            // Add remaining server files (e.g. extra PDF pages)
            for (const f of this.uploadedFilenames) {
                if (seenServerFiles.has(f)) continue;
                const isImg = /\.(png|jpe?g|gif|webp|bmp)$/i.test(f);
                if (isImg) files.push({ name: f, url: '/api/images/' + f, isImage: true });
            }
            return files;
        },
        currentSourceFile() {
            return this.sourceFiles[this.sourcePage] || null;
        },
        sourceFileName() {
            return this.currentSourceFile ? this.currentSourceFile.name : '';
        },
    },
    watch: {
        lang() { this.loadPrompts(); }
    },
    mounted() {
        this._pasteHandler = (e) => {
            const items = e.clipboardData && e.clipboardData.items;
            if (!items) return;
            for (const item of items) {
                if (item.type.startsWith('image/')) {
                    e.preventDefault();
                    const file = item.getAsFile();
                    if (file) {
                        if (this.step === 'upload') {
                            this.addPreview(file);
                        }
                    }
                    break;
                }
            }
        };
        document.addEventListener('paste', this._pasteHandler);
        this.loadPrompts();
    },
    updated() {
        this.$nextTick(() => this.renderMath());
    },
    beforeUnmount() {
        document.removeEventListener('paste', this._pasteHandler);
        if (this._resizeHandler) {
            document.removeEventListener('mousemove', this._resizeHandler);
            document.removeEventListener('mouseup', this._resizeUp);
        }
    },
    methods: {
        // ── Prompt editor ──────────────────────────────────────────
        togglePrompt() {
            this.promptExpanded = !this.promptExpanded;
            if (this.promptExpanded && !this.prompts) {
                this.loadPrompts();
            }
        },
        async loadPrompts() {
            this.promptsLoading = true;
            try {
                const data = await API.getPrompts();
                this.prompts = data;
                const isEn = this.lang === 'en';
                this.editingPrompts = {
                    vision: isEn ? data.vision_system_en : data.vision_system_zh,
                    markdown: isEn ? data.markdown_system_en : data.markdown_system_zh,
                };
            } catch (e) {
                console.error('loadPrompts failed', e);
            } finally {
                this.promptsLoading = false;
            }
        },
        async savePrompts() {
            this.promptsSaving = true;
            this.promptSaveResult = null;
            try {
                const isEn = this.lang === 'en';
                const payload = {};
                if (isEn) {
                    payload.vision_system_en = this.editingPrompts.vision;
                    payload.markdown_system_en = this.editingPrompts.markdown;
                } else {
                    payload.vision_system_zh = this.editingPrompts.vision;
                    payload.markdown_system_zh = this.editingPrompts.markdown;
                }
                await API.savePrompts(payload);
                this.promptSaveResult = { ok: true, msg: t('promptSaved') };
                await this.loadPrompts();
            } catch (e) {
                this.promptSaveResult = { ok: false, msg: e.message };
            } finally {
                this.promptsSaving = false;
                setTimeout(() => this.promptSaveResult = null, 3000);
            }
        },
        async resetPrompts() {
            if (!(await Dialog.confirm(t('confirmAction') || '確定重置為默認提示詞？', { danger: true }))) return;
            this.promptsSaving = true;
            try {
                await API.resetPrompts();
                await this.loadPrompts();
                this.promptSaveResult = { ok: true, msg: t('promptResetSuccess') };
            } catch (e) {
                this.promptSaveResult = { ok: false, msg: e.message };
            } finally {
                this.promptsSaving = false;
                setTimeout(() => this.promptSaveResult = null, 3000);
            }
        },

        sanitize(text) {
            let t = KatexRender.sanitize(text || '');
            t = KatexRender.escapeHtml(t);
            t = t.replace(/!\[([^\]]*)\]\(([^)]+)\)(?:\{([^}]*)\})?/g, (match, alt, fname, styles) => {
                let style = '';
                if (styles) {
                    const w = styles.match(/width=(\d+)/);
                    const h = styles.match(/height=(\d+)/);
                    if (w) style += `width:${w[1]}px;`;
                    if (h) style += `height:${h[1]}px;`;
                }
                const src = '/api/images/' + encodeURIComponent(fname);
                return '<img src="' + src + '" alt="' + (alt || '') + '" style="' + style + 'max-width:100%;border-radius:4px;" />';
            });
            return t;
        },
        formatSolution(text) {
            if (!text) return '';
            let t = KatexRender.sanitize(text);
            t = KatexRender.escapeHtml(t);
            const steps = t.split('\n').filter(s => s.trim());
            return steps.map(step => '<div class="step-line">' + step.trim() + '</div>').join('');
        },
        renderMath() {
            try {
                // Render preview of each visible card (pq/po refs)
                for (let i = 0; i < this.parsedQuestions.length; i++) {
                    ['pq', 'po'].forEach(prefix => {
                        const r = this.$refs[prefix + i];
                        if (!r) return;
                        if (Array.isArray(r)) r.forEach(el => { try { KatexRender.render(el); } catch(e) {} });
                        else { try { KatexRender.render(r); } catch(e) {} }
                    });
                }
                // Render fullscreen modal
                if (this.fullPreviewIdx !== null) {
                    ['fq', 'fo', 'ft', 'fs'].forEach(prefix => {
                        const r = this.$refs[prefix];
                        if (!r) return;
                        if (Array.isArray(r)) r.forEach(el => { try { KatexRender.render(el); } catch(e) {} });
                        else { try { KatexRender.render(r); } catch(e) {} }
                    });
                }
            } catch (e) { console.warn('renderMath error:', e); }
        },

        // File handling
        addPreview(file) {
            const preview = { file, name: file.name, url: null, filename: null, _mdContent: '' };
            if (file.type.startsWith('image/')) {
                preview.url = URL.createObjectURL(file);
            } else if (file.name.endsWith('.md')) {
                const reader = new FileReader();
                reader.onload = (e) => { preview._mdContent = e.target.result; };
                reader.readAsText(file);
            }
            this.previews.push(preview);
        },
        onFileSelect(e) {
            Array.from(e.target.files).forEach(f => this.addPreview(f));
            e.target.value = '';
        },
        onDrop(e) {
            this.isDragOver = false;
            Array.from(e.dataTransfer.files).forEach(f => this.addPreview(f));
        },
        removePreview(index) {
            const p = this.previews[index];
            if (p.url) URL.revokeObjectURL(p.url);
            this.previews.splice(index, 1);
        },

        // Source panel resize
        startResize(e) {
            e.preventDefault();
            const startX = e.clientX;
            const startWidth = this.sourceWidth;
            this._resizeHandler = (ev) => {
                const delta = ev.clientX - startX;
                this.sourceWidth = Math.max(250, Math.min(800, startWidth + delta));
            };
            this._resizeUp = () => {
                document.removeEventListener('mousemove', this._resizeHandler);
                document.removeEventListener('mouseup', this._resizeUp);
                this._resizeHandler = null;
                this._resizeUp = null;
            };
            document.addEventListener('mousemove', this._resizeHandler);
            document.addEventListener('mouseup', this._resizeUp);
        },

        // Parse — file upload modes
        async parseQuestion(method) {
            this.parsing = true;
            this.parseMethod = method;
            this.progressMessage = '';
            this.rawOutputs = [];
            this.rawOutputExpanded = false;
            this.isCached = false;
            try {
                const filenames = [];
                for (const p of this.previews) {
                    if (p.filename) { filenames.push(p.filename); continue; }
                    const result = await API.uploadImage(p.file);
                    if (result.filenames.length > 0) p.filename = result.filenames[0];
                    filenames.push(...result.filenames);
                }
                this.uploadedFilenames = filenames;

                if (method === 'vision') {
                    // Vision: direct extraction, skip preview
                    this.progressMessage = t('parsing');
                    const parseResult = await API.parseQuestion(filenames);
                    if (parseResult.cached) this.isCached = true;
                    if (parseResult.llm_raw_response) {
                        this.rawOutputs.push({ type: 'llm_response', content: parseResult.llm_raw_response });
                        this.rawOutputExpanded = true;
                    }
                    const questions = parseResult.questions || [parseResult];
                    for (const q of questions) {
                        const pd = q.parsed_data || q;
                        const imageFilenames = q.image_filenames || parseResult.image_filenames || [];
                        // 四档难度归一化
                        const rawDiff = pd.difficulty || pd.difficulty_level || 'moderate';
                        const normDiff = (rawDiff || 'moderate').toString().toLowerCase().replace(/[^a-z_]/g,'') || 'moderate';
                        const map = {easy:'easy', moderate:'moderate', demanding:'demanding', very_demanding:'very_demanding', medium:'moderate', hard:'very_demanding'};
                        const lvl = map[normDiff] || 'moderate';
                        this.parsedQuestions.push({
                            id: q.id || parseResult.id,
                            editForm: {
                                question: pd.question || '',
                                options: pd.options || { A: '', B: '', C: '', D: '' },
                                correct_answer: pd.correct_answer || 'A',
                                hkdse_trap: pd.hkdse_trap || '',
                                solution: pd.solution || '',
                                knowledge_code: pd.knowledge_code || '',
                                exam_year: pd.exam_year || '',
                                question_number: pd.question_number || '',
                                question_type: pd.question_type || '真題',
                                difficulty_level: pd.difficulty_level || pd.difficulty || lvl,
                            },
                            imageUrls: imageFilenames.map(f => '/api/images/' + f),
                            imageFilenames: imageFilenames,
                            saved: false,
                        });
                    }
                    this.step = 'review';
                    this.editingIdx = this.parsedQuestions.length - 1;

                } else if (method === 'mineru') {
                    // MinerU: convert only, then go to preview
                    const parseResult = await this._parseSSEStream(API.parseQuestionMineruConvertOnly(filenames));
                    this.rawPreview = parseResult.markdown || '';
                    this.previewMethod = 'mineru';
                    this.step = 'preview';

                } else if (method === 'md') {
                    // MD: read file content, go to preview
                    let mdContent = '';
                    for (const p of this.previews) {
                        if (p._mdContent) mdContent += p._mdContent + '\n\n';
                    }
                    if (!mdContent.trim()) throw new Error('MD 文件內容為空');
                    this.rawPreview = mdContent;
                    this.previewMethod = 'md';
                    this.step = 'preview';
                }
            } catch (e) {
                Dialog.alert(t('parseFail') + e.message);
            } finally {
                this.parsing = false;
                this.progressMessage = '';
            }
        },

        // Parse text from paste mode
        async parseText() {
            if (!this.pastedText.trim()) return;
            this.rawPreview = this.pastedText;
            this.previewMethod = 'text';
            this.step = 'preview';
        },

        // Extract questions from preview text
        async extractFromPreview() {
            if (!this.rawPreview.trim()) return;
            this.parsing = true;
            this.progressMessage = '';
            this.rawOutputs = [];
            this.rawOutputExpanded = false;
            try {
                const parseResult = await this._parseSSEStream(API.extractFromText(this.rawPreview));
                if (parseResult.cached) this.isCached = true;
                if (parseResult.llm_raw_response) {
                    this.rawOutputs.push({ type: 'llm_response', content: parseResult.llm_raw_response });
                    this.rawOutputExpanded = true;
                }
                const questions = parseResult.questions || [parseResult];
                for (const q of questions) {
                    const pd = q.parsed_data || q;
                    const imageFilenames = q.image_filenames || [];
                    const rawDiff2 = pd.difficulty || pd.difficulty_level || 'moderate';
                    const normDiff2 = (rawDiff2 || 'moderate').toString().toLowerCase().replace(/[^a-z_]/g,'') || 'moderate';
                    const map2 = {easy:'easy', moderate:'moderate', demanding:'demanding', very_demanding:'very_demanding', medium:'moderate', hard:'very_demanding'};
                    const lvl2 = map2[normDiff2] || 'moderate';
                    this.parsedQuestions.push({
                        id: q.id || parseResult.id,
                        editForm: {
                            question: pd.question || '',
                            options: pd.options || { A: '', B: '', C: '', D: '' },
                            correct_answer: pd.correct_answer || 'A',
                            hkdse_trap: pd.hkdse_trap || '',
                            solution: pd.solution || '',
                            knowledge_code: pd.knowledge_code || '',
                            exam_year: pd.exam_year || '',
                            question_number: pd.question_number || '',
                            question_type: pd.question_type || '真題',
                            difficulty_level: pd.difficulty_level || pd.difficulty || lvl2,
                        },
                        imageUrls: imageFilenames.map(f => '/api/images/' + f),
                        imageFilenames: imageFilenames,
                        saved: false,
                    });
                }
                this.step = 'review';
                this.editingIdx = this.parsedQuestions.length - 1;
            } catch (e) {
                Dialog.alert(t('parseFail') + e.message);
            } finally {
                this.parsing = false;
                this.progressMessage = '';
            }
        },

        async _parseSSEStream(respPromise) {
            const resp = await respPromise;
            if (!resp.ok) {
                const err = await resp.json().catch(() => ({}));
                throw new Error(err.error || 'HTTP ' + resp.status);
            }
            const reader = resp.body.getReader();
            const decoder = new TextDecoder();
            let buffer = '';
            const processLines = (lines) => {
                let currentEvent = '';
                for (const line of lines) {
                    if (line.startsWith('event: ')) {
                        currentEvent = line.slice(7).trim();
                    } else if (line.startsWith('data: ')) {
                        const data = line.slice(6);
                        if (currentEvent === 'progress') { this.progressMessage = data; }
                        else if (currentEvent === 'raw_output') {
                            try {
                                const parsed = JSON.parse(data);
                                this.rawOutputs.push(parsed);
                                this.rawOutputExpanded = true;
                            } catch {}
                        }
                        else if (currentEvent === 'done') { return JSON.parse(data); }
                        else if (currentEvent === 'error') { throw new Error(data); }
                    }
                }
                return null;
            };
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n');
                buffer = lines.pop();
                const result = processLines(lines);
                if (result !== null) return result;
            }
            // Process any remaining data in buffer after stream ends
            if (buffer.trim()) {
                const lines = buffer.split('\n');
                const result = processLines(lines);
                if (result !== null) return result;
            }
            throw new Error('AI 解析意外中斷');
        },

        parseMore() {
            this.step = 'upload';
            this.previews = [];
            this.uploadedFilenames = [];
            this.rawOutputs = [];
            this.rawOutputExpanded = false;
            this.isCached = false;
            this.sourceZoom = 1;
            this.sourcePage = 0;
            this.sourceCollapsed = false;
            this.editingIdx = null;
            this.rawPreview = '';
            this.previewMethod = '';
            this.pastedText = '';
        },

        // Edit toggles
        toggleEdit(idx) {
            this.editingIdx = this.editingIdx === idx ? null : idx;
        },
        openFullPreview(idx) {
            this.fullPreviewIdx = idx;
        },
        scrollToQuestion(idx) {
            this.editingIdx = idx;
            this.$nextTick(() => {
                const pane = this.$refs.questionPane;
                if (!pane) return;
                const cards = pane.querySelectorAll('.q-card');
                if (cards[idx]) {
                    cards[idx].scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            });
        },
        openFullscreenEdit(idx) {
            this.fullscreenEditIdx = idx;
        },
        typeClass(type) {
            if (type === '真題') return 'q-type-real';
            if (type === '模擬題') return 'q-type-mock';
            return 'q-type-ai';
        },
        removeParsed(idx) {
            this.parsedQuestions.splice(idx, 1);
            if (this.parsedQuestions.length === 0) this.step = 'upload';
            if (this.editingIdx >= this.parsedQuestions.length) this.editingIdx = null;
        },

        // Image insertion
        extractImageFilenames(text) {
            const filenames = [];
            const re = /!\[[^\]]*\]\(([^)]+)\)/g;
            let m;
            while ((m = re.exec(text)) !== null) filenames.push(m[1]);
            return filenames;
        },
        async insertImageFromButton(e, idx) {
            const file = e.target.files[0];
            if (!file) return;
            try {
                const result = await API.uploadImage(file);
                for (const fname of result.filenames) {
                    this.insertImageAtCursor(fname, 300, idx);
                }
            } catch (err) { Dialog.alert(t('uploadFail') + err.message); }
            e.target.value = '';
        },
        async onPasteImage(e, idx) {
            const items = e.clipboardData && e.clipboardData.items;
            if (!items) return;
            for (const item of items) {
                if (item.type.startsWith('image/')) {
                    e.preventDefault();
                    const file = item.getAsFile();
                    if (!file) continue;
                    try {
                        const result = await API.uploadImage(file);
                        for (const fname of result.filenames) {
                            this.insertImageAtCursor(fname, 300, idx);
                        }
                    } catch (err) { Dialog.alert(t('uploadFail') + err.message); }
                    return;
                }
            }
        },
        insertImageAtCursor(filename, width, idx) {
            const tag = '![img](' + filename + '){width=' + width + '}';
            const textarea = this.$refs['textarea' + idx];
            const q = this.parsedQuestions[idx];
            if (!textarea || !q) { q.editForm.question += tag; return; }
            const el = Array.isArray(textarea) ? textarea[0] : textarea;
            const start = el.selectionStart;
            const end = el.selectionEnd;
            const text = q.editForm.question;
            q.editForm.question = text.slice(0, start) + tag + text.slice(end);
            this.$nextTick(() => { el.focus(); el.setSelectionRange(start + tag.length, start + tag.length); });
        },

        // Save
        async saveAll() {
            this.savingAll = true;
            this.saveAllResult = null;
            let ok = 0, fail = 0;
            for (const q of this.parsedQuestions) {
                if (q.saved) { ok++; continue; }
                try {
                    const textFilenames = [
                        ...this.extractImageFilenames(q.editForm.question || ''),
                        ...this.extractImageFilenames(q.editForm.hkdse_trap || ''),
                        ...this.extractImageFilenames(q.editForm.solution || ''),
                    ];
                    const allFilenames = [...new Set([...q.imageFilenames, ...textFilenames])];
                    await API.updateUserQuestion(q.id, {
                        ...q.editForm,
                        image_filenames: allFilenames,
                        is_approved: true,
                    });
                    q.saved = true;
                    ok++;
                } catch (e) {
                    fail++;
                    console.error('Save failed for question', q.id, e);
                }
            }
            this.savingAll = false;
            this.saveAllResult = {
                ok: fail === 0,
                msg: fail === 0
                    ? t('saveAllSuccess', { count: ok })
                    : t('saveAllPartial', { ok, fail }),
            };
        },

        resetUpload() {
            this.previews.forEach(p => { if (p.url) URL.revokeObjectURL(p.url); });
            this.step = 'upload';
            this.previews = [];
            this.uploadedFilenames = [];
            this.parsedQuestions = [];
            this.editingIdx = null;
            this.fullPreviewIdx = null;
            this.fullscreenEditIdx = null;
            this.saveAllResult = null;
            this.rawOutputs = [];
            this.rawOutputExpanded = false;
            this.isCached = false;
            this.sourceZoom = 1;
            this.sourcePage = 0;
            this.sourceCollapsed = true;
            this.rawPreview = '';
            this.previewMethod = '';
            this.pastedText = '';
        },
    },
};
