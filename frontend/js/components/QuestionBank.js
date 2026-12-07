/**
 * QuestionBank — Question bank management with CRUD, batch ops, image management.
 */
const QuestionBank = {
    components: { ImageViewer },
    props: {
        lang: { type: String, default: 'zh-HK' },
        topics: { type: Array, default: () => [] },
    },
    emits: ['back-to-map'],
    template: String.raw`
        <div class="question-bank">
            <!-- List View -->
            <div v-if="view === 'list'">
                <div class="qb-header">
                    <h2>{{ t('questionBank') }}</h2>
                    <div class="qb-header-right">
                        <div class="qb-view-toggle">
                            <button class="qb-view-btn" :class="{ active: listMode === 'table' }" @click="listMode = 'table'" :title="t('tableMode')">
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/></svg>
                            </button>
                            <button class="qb-view-btn" :class="{ active: listMode === 'read' }" @click="listMode = 'read'" :title="t('readMode')">
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 3h6a4 4 0 014 4v14a3 3 0 00-3-3H2z"/><path d="M22 3h-6a4 4 0 00-4 4v14a3 3 0 013-3h7z"/></svg>
                            </button>
                        </div>
                        <button class="btn btn-primary" @click="createQuestion">+ {{ t('createNew') }}</button>
                        <button class="btn btn-outline" @click="detectDuplicates" :disabled="duplicateDetecting">
                            {{ duplicateDetecting ? t('detectingDuplicates') : t('detectDuplicates') }}
                        </button>
                        <button class="btn btn-outline" @click="checkTopicMatch" :disabled="topicMatching"
                            :title="selectedIds.size > 0 ? t('checkTopicMatchSelected', { n: selectedIds.size }) : (hasActiveFilters ? t('checkTopicMatchFiltered') : t('checkTopicMatchAll'))">
                            {{ topicMatching ? t('checkingTopicMatch') : t('checkTopicMatch') }}
                        </button>
                        <button class="btn btn-outline" @click="calibrateDifficulty" :disabled="calibrating"
                            :title="filters.knowledge_code ? t('calibrateTopicHint', { code: filters.knowledge_code }) : t('calibrateAllHint', { min: calibrationMinN })">
                            {{ calibrating ? t('calibrating') : t('calibrateDifficulty') }}
                        </button>
                    </div>
                </div>

                <!-- Filters -->
                <div class="qb-filters">
                    <input class="form-input" v-model="filters.keyword" :placeholder="t('searchPlaceholder')"
                        @keyup.enter="loadQuestions" />
                    <select class="form-input" v-model="filters.knowledge_code" @change="loadQuestions">
                        <option value="">{{ t('filterKnowledgeCode') }}</option>
                        <optgroup v-for="group in groupedTopics" :key="group.stage" :label="t(group.title)">
                            <option v-for="tp in group.topics" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ lang === 'en' ? tp.name_en : tp.name }}</option>
                        </optgroup>
                    </select>
                    <input class="form-input" v-model="filters.exam_year" :placeholder="t('filterExamYear')"
                        @keyup.enter="loadQuestions" style="max-width:120px;" />
                    <select class="form-input" v-model="filters.is_approved" @change="loadQuestions" style="max-width:130px;">
                        <option value="">{{ t('allStatus') }}</option>
                        <option value="true">{{ t('approved') }}</option>
                        <option value="false">{{ t('unapproved') }}</option>
                    </select>
                    <select class="form-input" v-model="filters.question_type" @change="loadQuestions" style="max-width:120px;">
                        <option value="">{{ t('questionType') }}</option>
                        <option value="真題">{{ t('typeReal') }}</option>
                        <option value="模擬題">{{ t('typeMock') }}</option>
                        <option value="AI題">{{ t('typeAI') }}</option>
                    </select>
                    <select class="form-input" v-model="filters.language" @change="loadQuestions" style="max-width:110px;">
                        <option value="">{{ t('filterLanguage') }}</option>
                        <option value="zh-HK">{{ t('langZh') }}</option>
                        <option value="en">{{ t('langEn') }}</option>
                    </select>
                    <button class="btn btn-primary" @click="loadQuestions">{{ t('search') }}</button>
                    <button class="btn btn-ghost" @click="resetFilters">{{ t('resetFilters') }}</button>
                </div>

                <!-- Batch Action Bar -->
                <div v-if="selectedIds.size > 0" class="qb-batch-bar">
                    <span>{{ t('selectedCount', { count: selectedIds.size }) }}</span>
                    <button class="btn btn-sm btn-primary" @click="batchApprove">{{ t('batchApprove') }}</button>
                    <button class="btn btn-sm btn-ghost" @click="batchUnapprove">{{ t('batchUnapprove') }}</button>
                    <select class="qb-batch-type-select" @change="batchChangeType($event.target.value)">
                        <option value="">{{ t('batchChangeType') }}...</option>
                        <option value="真題">{{ t('typeReal') }}</option>
                        <option value="模擬題">{{ t('typeMock') }}</option>
                        <option value="AI題">{{ t('typeAI') }}</option>
                    </select>
                    <button class="btn btn-sm btn-outline" @click="batchReview" :disabled="batchProcessing">{{ batchProcessing ? t('reviewing') : t('batchReview') }}</button>
                    <button class="btn btn-sm btn-danger" @click="batchDelete">{{ t('batchDelete') }}</button>
                </div>

                <!-- Question Table -->
                <div v-if="loading" class="loading-state"><div class="spinner"></div></div>
                <div v-else-if="questions.length === 0" class="qb-empty">{{ t('noQuestions') }}</div>
                <div v-else-if="listMode === 'table'" class="qb-table-wrap">
                    <div class="qb-total">{{ t('totalQuestions', { count: total }) }}</div>
                    <table class="qb-table">
                        <thead>
                            <tr>
                                <th><input type="checkbox" :checked="allSelected" @change="toggleSelectAll" /></th>
                                <th>{{ t('questionPreview') }}</th>
                                <th>{{ t('knowledgeCode') }}</th>
                                <th>{{ t('examYear') }}</th>
                                <th>{{ t('questionType') }}</th>
                                <th>{{ t('difficultyB') }}</th>
                                <th>{{ t('status') }}</th>
                                <th>{{ t('images') }}</th>
                                <th>{{ t('createdAt') }}</th>
                                <th>{{ t('actions') }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="q in questions" :key="q.id" :class="{ 'qb-row-selected': selectedIds.has(q.id) }">
                                <td><input type="checkbox" :checked="selectedIds.has(q.id)" @change="toggleSelect(q.id)" /></td>
                                <td class="qb-preview" @click="editQuestion(q)">{{ truncate(q.source || q.question, 60) }}<span v-if="langBadge(q)" class="qb-lang-badge">{{ langBadge(q) }}</span></td>
                                <td><span class="qb-code">{{ q.knowledge_code }}</span></td>
                                <td>{{ q.exam_year || '-' }}</td>
                                <td><span :class="['qb-type-tag', typeClass(q.question_type)]">{{ q.question_type || 'AI題' }}</span></td>
                                <td class="qb-diff-b" :title="calibTitle(q)">
                                    {{ fmtB(q.difficulty_b) }}<template v-if="q.difficulty_b_calibrated != null"> → <strong>{{ fmtB(q.difficulty_b_calibrated) }}</strong></template>
                                    <span class="qb-calib-n">n={{ q.calibration_n || 0 }}</span>
                                </td>
                                <td>
                                    <span :class="['qb-badge', q.is_approved ? 'qb-badge-ok' : 'qb-badge-no']">
                                        {{ q.is_approved ? t('approved') : t('unapproved') }}
                                    </span>
                                </td>
                                <td>{{ (q.image_filenames || []).length }}</td>
                                <td>{{ formatDate(q.created_at) }}</td>
                                <td class="qb-actions">
                                    <button class="btn btn-sm btn-ghost" @click="editQuestion(q)">{{ t('edit') }}</button>
                                    <button class="btn btn-sm btn-danger" @click="deleteQuestion(q.id)">{{ t('delete') }}</button>
                                </td>
                            </tr>
                        </tbody>
                    </table>

                    <!-- Pagination -->
                    <div class="qb-pagination" v-if="totalPages > 1">
                        <button class="btn btn-sm btn-ghost" :disabled="page <= 1" @click="goToPage(page - 1)">&laquo;</button>
                        <button v-for="p in paginationRange" :key="p" class="btn btn-sm" :class="p === page ? 'btn-primary' : 'btn-ghost'" @click="goToPage(p)">{{ p }}</button>
                        <button class="btn btn-sm btn-ghost" :disabled="page >= totalPages" @click="goToPage(page + 1)">&raquo;</button>
                    </div>
                </div>

                <!-- Read Mode: rendered question cards -->
                <div v-else-if="listMode === 'read'" class="qb-read-grid">
                    <div v-for="q in questions" :key="q.id" class="qb-read-card" @click="editQuestion(q)">
                        <div class="qb-read-head">
                            <span :class="['qb-type-tag', typeClass(q.question_type)]">{{ q.question_type || 'AI題' }}</span>
                            <span class="qb-read-meta" v-if="q.exam_year || q.question_number">{{ q.exam_year }} {{ q.question_number }}</span>
                            <span class="qb-read-code">{{ q.knowledge_code }}</span>
                            <span v-if="langBadge(q)" class="qb-lang-badge">{{ langBadge(q) }}</span>
                        </div>
                        <div class="qb-read-stem" :data-format="q.format || ''" v-html="sanitize(q.question, q.format)"></div>
                        <div class="qb-read-opts" v-if="hasOptions(q)">
                            <div v-for="opt in ['A','B','C','D']" :key="opt" class="qb-read-opt" :class="{ 'qb-read-opt-correct': opt === q.correct_answer }">
                                <span class="qb-read-letter">{{ opt }}.</span>
                                <span class="qb-read-opt-text" :data-format="q.format || ''" v-html="sanitize(q.options[opt], q.format)"></span>
                            </div>
                        </div>
                        <div class="qb-read-footer">
                            <span v-if="hasOptions(q)" class="qb-read-answer">✓ {{ q.correct_answer }}</span>
                            <span v-else-if="q.reference_answer" class="qb-read-answer qb-read-ref">{{ t('openRefAnswer') }}：<span class="qb-read-ref-text" :data-format="q.format || ''" v-html="sanitize(q.reference_answer, q.format)"></span></span>
                            <span v-else></span>
                            <span class="qb-diff-b" :title="calibTitle(q)">
                                b {{ fmtB(q.difficulty_b) }}<template v-if="q.difficulty_b_calibrated != null"> → <strong>{{ fmtB(q.difficulty_b_calibrated) }}</strong></template>
                                <span class="qb-calib-n">n={{ q.calibration_n || 0 }}</span>
                            </span>
                            <span v-if="q.times_wrong" class="qb-read-wrong">{{ t('timesWrong', { n: q.times_wrong }) }}</span>
                        </div>
                    </div>
                    <div v-if="questions.length === 0" class="qb-empty">{{ t('noQuestions') }}</div>
                    <!-- Pagination -->
                    <div class="qb-pagination" v-if="totalPages > 1" style="grid-column: 1 / -1;">
                        <button class="btn btn-sm btn-ghost" :disabled="page <= 1" @click="goToPage(page - 1)">&laquo;</button>
                        <button v-for="p in paginationRange" :key="p" class="btn btn-sm" :class="p === page ? 'btn-primary' : 'btn-ghost'" @click="goToPage(p)">{{ p }}</button>
                        <button class="btn btn-sm btn-ghost" :disabled="page >= totalPages" @click="goToPage(page + 1)">&raquo;</button>
                    </div>
                </div>

                <!-- Review Results Panel -->
                <div v-if="reviewResults.length" class="qb-review-panel">
                    <div class="qb-review-header">
                        <h3>{{ t('reviewResults') }}</h3>
                        <button class="btn btn-sm btn-ghost" @click="reviewResults = []; selectedIds.clear(); loadQuestions()">{{ t('close') }}</button>
                    </div>
                    <div v-for="r in reviewResults" :key="r.id" class="qb-review-item"
                         :class="{'review-has-issue': (r.issues && r.issues.length) || (r.katex_errors && r.katex_errors.length)}">
                        <div class="qb-review-q">{{ truncate(r.question, 80) }}</div>
                        <div class="qb-review-summary">
                            <span class="qb-review-score">{{ t('qualityScore') }}: {{ r.quality_score }}/10</span>
                            <span class="qb-review-diff" v-if="r.difficulty">{{ t('difficultyLabel') }}: {{ r.difficulty }}</span>
                            <span v-if="r.is_correct !== null" :class="r.is_correct ? 'review-pass-badge' : 'review-fail-badge'">
                                {{ r.is_correct ? t('reviewPass') : t('reviewFail') }}
                            </span>
                            <span v-if="!r.issues || !r.issues.length && (!r.katex_errors || !r.katex_errors.length)" class="review-no-issues">{{ t('noIssues') }}</span>
                        </div>
                        <div v-if="r.katex_errors && r.katex_errors.length" class="qb-review-errors">
                            <strong>KaTeX 錯誤:</strong>
                            <div v-for="(e, ei) in r.katex_errors" :key="ei" class="qb-review-error">{{ e }}</div>
                        </div>
                        <div v-if="r.issues && r.issues.length" class="qb-review-issues">
                            <strong>{{ t('issues') }}:</strong>
                            <div v-for="(iss, ii) in r.issues" :key="ii" class="qb-review-issue">{{ iss }}</div>
                        </div>
                        <div v-if="r.suggestions && r.suggestions.length" class="qb-review-suggestions">
                            <strong>{{ t('suggestions') }}:</strong>
                            <div v-for="(sug, si) in r.suggestions" :key="si" class="qb-review-suggestion">{{ sug }}</div>
                        </div>
                        <div v-if="r.error" class="qb-review-error">{{ r.error }}</div>
                        <div v-if="r.corrected && !r.error" class="qb-review-actions">
                            <button class="btn btn-sm btn-primary" @click="applyFix(r)">{{ t('applyFix') }}</button>
                        </div>
                    </div>
                </div>

                <!-- Duplicate Detection Progress -->
                <div v-if="duplicateDetecting" class="qb-dup-progress">
                    <div class="spinner"></div>
                    <span>{{ duplicateProgress || t('detectingDuplicates') }}</span>
                </div>

                <!-- Duplicate Detection Results Panel -->
                <div v-if="duplicateGroups.length" class="qb-dup-panel">
                    <div class="qb-dup-header">
                        <h3>{{ t('duplicateResults') }} ({{ duplicateGroups.length }} {{ t('duplicateGroupCount', { count: duplicateGroups.length }).split(' ').pop() }})</h3>
                        <button class="btn btn-sm btn-ghost" @click="duplicateGroups = []">{{ t('close') }}</button>
                    </div>
                    <div v-for="(group, gi) in duplicateGroups" :key="gi" class="qb-dup-group">
                        <div class="qb-dup-reason">{{ group.reason }}</div>
                        <div class="qb-dup-items">
                            <div v-for="q in group.questions" :key="q.id" class="qb-dup-item"
                                 :class="{'qb-dup-keep': group.keepId === q.id}"
                                 @click="group.keepId = q.id">
                                <div class="qb-dup-item-header">
                                    <input type="radio" :name="'dup-keep-' + gi"
                                           :value="q.id" v-model="group.keepId" @click.stop />
                                    <span class="qb-dup-keep-label" v-if="group.keepId === q.id">{{ t('keepThis') }}</span>
                                    <span class="qb-dup-meta">{{ q.exam_year }} {{ q.question_number }} · {{ q.question_type }}</span>
                                </div>
                                <div class="qb-dup-preview">{{ truncate(q.question, 120) }}</div>
                            </div>
                        </div>
                        <div class="qb-dup-actions">
                            <button class="btn btn-sm btn-outline" @click="deleteDuplicateGroup(group, group.keepId)"
                                    :disabled="!group.keepId">
                                {{ t('deleteDuplicates') }}
                            </button>
                        </div>
                    </div>
                    <div v-if="!duplicateGroups.length && !duplicateDetecting" class="qb-dup-empty">
                        {{ t('noDuplicatesFound') }}
                    </div>
                </div>

                <!-- Topic Match Check Progress -->
                <div v-if="topicMatching" class="qb-dup-progress">
                    <div class="spinner"></div>
                    <span>{{ topicMatchProgress || t('checkingTopicMatch') }}</span>
                </div>
                <div v-else-if="topicMatchProgress && !topicMismatches.length" class="qb-dup-progress">
                    <span>{{ topicMatchProgress }}</span>
                </div>

                <!-- Topic Match Results Panel (mismatches only) -->
                <div v-if="topicMismatches.length" class="qb-dup-panel">
                    <div class="qb-dup-header">
                        <div style="display:flex;align-items:center;gap:10px;">
                            <input type="checkbox" :checked="allTopicSelected" @change="toggleAllTopicSelect" />
                            <h3>{{ t('topicMatchResults') }} ({{ topicMismatches.length }} {{ t('topicMatchMismatch') }})</h3>
                        </div>
                        <div style="display:flex;gap:8px;align-items:center;">
                            <button class="btn btn-sm btn-primary" @click="applyAllTopicFix"
                                    :disabled="topicFixing || topicSelected.size === 0">
                                {{ topicFixing ? t('saving') : t('batchFixAll') }} ({{ topicSelected.size }})
                            </button>
                            <button class="btn btn-sm btn-ghost" @click="topicMatchResults = []; loadQuestions()">{{ t('close') }}</button>
                        </div>
                    </div>
                    <div v-for="r in topicMismatches" :key="r.id" class="qb-dup-group topic-mismatch">
                        <div class="qb-dup-item-header">
                            <input type="checkbox" :checked="topicSelected.has(r.id)" @change="toggleTopicSelect(r.id)" />
                            <span class="qb-dup-reason" style="margin-left:8px;">
                                <span class="qb-code">{{ r.current_code }}</span>
                                <span style="color:var(--danger);margin:0 6px;">&#8594;</span>
                                <span class="qb-code" style="background:var(--success-light);color:var(--success);">{{ r.suggested_code }}</span>
                            </span>
                        </div>
                        <div class="qb-dup-preview" style="margin:6px 0 6px 26px;">{{ truncate(r.question, 120) }}</div>
                        <div v-if="r.reason" class="qb-review-issue" style="margin:0 0 6px 26px;">{{ r.reason }}</div>
                        <div class="qb-dup-actions" style="margin-left:26px;">
                            <button class="btn btn-sm btn-primary" @click="applyTopicFix(r)">{{ t('applyFix') }}</button>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Edit/Create View -->
            <div v-else-if="view === 'edit' || view === 'create'">
                <div class="qb-header">
                    <button class="btn btn-ghost" @click="backToList">&larr; {{ t('backToList') }}</button>
                    <h2>{{ view === 'create' ? t('createNew') : t('editQuestion') }}</h2>
                    <button v-if="view === 'edit'" class="btn btn-outline" @click="reviewCurrentQuestion" :disabled="reviewing">
                        {{ reviewing ? t('reviewing') : t('llmReview') }}
                    </button>
                </div>

                <!-- Edit Review Panel -->
                <div v-if="editReview" class="edit-review-panel">
                    <div class="edit-review-header">
                        <span :class="editReview.is_correct ? 'review-pass' : 'review-fail'">
                            {{ editReview.is_correct ? t('reviewPass') : t('reviewFail') }}
                        </span>
                        <span>{{ t('qualityScore') }}: {{ editReview.quality_score }}/10</span>
                        <span v-if="editReview.difficulty">{{ t('difficultyLabel') }}: {{ editReview.difficulty }}</span>
                    </div>
                    <div v-if="editReview.katex_errors && editReview.katex_errors.length" class="edit-review-section">
                        <strong>KaTeX 錯誤:</strong>
                        <div v-for="(e, ei) in editReview.katex_errors" :key="ei" class="qb-review-error">{{ e }}</div>
                    </div>
                    <div v-if="editReview.issues && editReview.issues.length" class="edit-review-section">
                        <strong>{{ t('issues') }}:</strong>
                        <div v-for="(iss, ii) in editReview.issues" :key="ii" class="qb-review-issue">{{ iss }}</div>
                    </div>
                    <div v-if="editReview.suggestions && editReview.suggestions.length" class="edit-review-section">
                        <strong>{{ t('suggestions') }}:</strong>
                        <div v-for="(sug, si) in editReview.suggestions" :key="si" class="qb-review-suggestion">{{ sug }}</div>
                    </div>
                    <div v-if="editReview.corrected" class="edit-review-fix">
                        <button class="btn btn-primary" @click="applyFixToForm(editReview.corrected)">
                            {{ t('oneClickFix') }}
                        </button>
                        <button class="btn btn-sm btn-ghost" @click="editReview = null">{{ t('close') }}</button>
                    </div>
                </div>

                <!-- Image Management -->
                <div class="qb-section" v-if="imageUrls.length > 0 || view === 'create'">
                    <h3>{{ t('imageManagement') }}</h3>
                    <div class="qb-images">
                        <div v-for="(url, idx) in imageUrls" :key="idx" class="qb-image-card">
                            <img :src="url" class="qb-image-thumb" />
                            <div class="qb-image-controls">
                                <div class="qb-resize-row">
                                    <label>{{ t('imageWidth') }}:</label>
                                    <input type="number" v-model.number="imageSizes[idx].width" min="50" class="form-input qb-resize-input" />
                                    <label>{{ t('imageHeight') }}:</label>
                                    <input type="number" v-model.number="imageSizes[idx].height" min="50" class="form-input qb-resize-input" />
                                    <button class="btn btn-sm btn-primary" @click="resizeImage(idx)" :disabled="resizing">{{ t('applyResize') }}</button>
                                </div>
                                <button class="btn btn-sm btn-danger" @click="deleteImage(idx)">{{ t('deleteImage') }}</button>
                            </div>
                        </div>
                    </div>
                    <div class="qb-upload-image">
                        <label class="btn btn-ghost qb-upload-btn">
                            + {{ t('uploadNewImage') }}
                            <input type="file" accept="image/*" multiple @change="addImages" style="display:none;" />
                        </label>
                    </div>
                </div>

                <!-- Split Layout: Form + Preview -->
                <div class="qb-edit-split">
                    <!-- Edit Form (Left) -->
                    <div class="qb-form">
                        <div class="form-group">
                            <label>{{ t('questionText') }}</label>
                            <div class="qb-textarea-toolbar">
                                <label class="btn btn-sm btn-ghost qb-toolbar-btn" :title="t('insertImage')">
                                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                                    {{ t('insertImage') }}
                                    <input type="file" accept="image/*" @change="insertImageFromButton" style="display:none;" />
                                </label>
                                <span class="qb-toolbar-hint">{{ t('pasteImageHint') }}</span>
                            </div>
                            <textarea class="form-input" ref="questionTextarea" v-model="editForm.question" rows="6" @paste="onPasteImage"></textarea>
                        </div>
                        <div class="form-group">
                            <label>{{ t('options') }}</label>
                            <div class="edit-options-grid">
                                <div v-for="letter in ['A','B','C','D']" :key="letter" class="edit-option-item">
                                    <span class="option-label">{{ letter }}.</span>
                                    <input class="form-input" v-model="editForm.options[letter]"
                                        :placeholder="t('optionPlaceholder', { letter })" />
                                </div>
                            </div>
                        </div>
                        <div class="edit-meta-row">
                            <div class="form-group" style="flex:0 0 120px;">
                                <label>{{ t('correctAnswer') }}</label>
                                <select class="form-input" v-model="editForm.correct_answer">
                                    <option v-for="l in ['A','B','C','D']" :key="l" :value="l">{{ l }}</option>
                                </select>
                            </div>
                            <div class="form-group" style="flex:1;">
                                <label>{{ t('knowledgeCode') }}</label>
                                <select class="form-input" v-model="editForm.knowledge_code">
                                    <optgroup v-for="group in groupedTopics" :key="group.stage" :label="t(group.title)">
                                        <option v-for="tp in group.topics" :key="tp.code" :value="tp.code">{{ tp.code }} - {{ lang === 'en' ? tp.name_en : tp.name }}</option>
                                    </optgroup>
                                </select>
                            </div>
                            <div class="form-group" style="flex:0 0 120px;">
                                <label>{{ t('examYear') }}</label>
                                <input class="form-input" v-model="editForm.exam_year" placeholder="2023" />
                            </div>
                            <div class="form-group" style="flex:0 0 120px;">
                                <label>{{ t('questionNumber') }}</label>
                                <input class="form-input" v-model="editForm.question_number" placeholder="Q5" />
                            </div>
                        </div>
                        <div class="form-group">
                            <label>{{ t('sourceLabel') }}</label>
                            <input class="form-input" v-model="editForm.source_label" placeholder="DSE 2023 P1 Q5" />
                        </div>
                        <div class="form-group">
                            <label>{{ t('questionType') }}</label>
                            <select class="form-input" v-model="editForm.question_type">
                                <option value="真題">{{ t('typeReal') }}</option>
                                <option value="模擬題">{{ t('typeMock') }}</option>
                                <option value="AI題">{{ t('typeAI') }}</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label>{{ t('trapAnalysis') }}</label>
                            <textarea class="form-input" v-model="editForm.hkdse_trap" rows="2"></textarea>
                        </div>
                        <div class="form-group">
                            <label>{{ t('solutionSteps') }}</label>
                            <textarea class="form-input" v-model="editForm.solution" rows="3"></textarea>
                        </div>
                        <div class="edit-actions">
                            <button class="btn btn-ghost" @click="backToList">{{ t('cancel') }}</button>
                            <button class="btn btn-primary" @click="saveQuestion" :disabled="saving">
                                {{ saving ? t('saving') : (view === 'create' ? t('createNew') : t('saveQuestion')) }}
                            </button>
                        </div>
                    </div>

                    <!-- Preview Panel (Right) -->
                    <div class="qb-preview-panel" @click="showPreviewModal = true">
                        <div class="qb-preview-label">{{ t('preview') }} <span class="qb-preview-hint">{{ t('clickToZoom') }}</span></div>
                        <div class="qb-preview-card">
                            <div class="qb-preview-question" ref="previewQuestion" v-html="sanitize(editForm.question, editForm.format)"></div>
                            <div class="qb-preview-options">
                                <div v-for="letter in ['A','B','C','D']" :key="letter" class="qb-preview-option">
                                    <span class="qb-preview-letter">{{ letter }}.</span>
                                    <span ref="previewOptions" v-html="sanitize(editForm.options[letter], editForm.format)"></span>
                                </div>
                            </div>
                            <div v-if="editForm.correct_answer" class="qb-preview-answer">
                                {{ t('correctAnswer') }}: <strong>{{ editForm.correct_answer }}</strong>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Fullscreen Preview Modal -->
                <div v-if="showPreviewModal" class="qb-modal-overlay" @click.self="showPreviewModal = false">
                    <div class="qb-modal-content">
                        <button class="qb-modal-close" @click="showPreviewModal = false">&times;</button>
                        <div class="qb-modal-body">
                            <div class="qb-full-preview">
                                <div v-if="imageUrls.length > 0" class="qb-full-images">
                                    <img v-for="(url, idx) in imageUrls" :key="idx" :src="url" class="qb-full-image" />
                                </div>
                                <div class="qb-full-question" ref="fullQuestion" v-html="sanitize(editForm.question, editForm.format)"></div>
                                <div class="qb-full-options">
                                    <div v-for="letter in ['A','B','C','D']" :key="letter" class="qb-full-option" :class="{ 'qb-full-option-correct': editForm.correct_answer === letter }">
                                        <span class="qb-full-letter">{{ letter }}.</span>
                                        <span ref="fullOptions" v-html="sanitize(editForm.options[letter], editForm.format)"></span>
                                    </div>
                                </div>
                                <div v-if="editForm.hkdse_trap" class="qb-full-section">
                                    <h4>{{ t('trapAnalysis') }}</h4>
                                    <div ref="fullTrap" v-html="sanitize(editForm.hkdse_trap, editForm.format)"></div>
                                </div>
                                <div v-if="editForm.solution" class="qb-full-section">
                                    <h4>{{ t('solutionSteps') }}</h4>
                                    <div ref="fullSolution" v-html="formatSolution(editForm.solution, editForm.format)"></div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `,
    data() {
        return {
            view: 'list',
            listMode: 'table', // 'table' | 'read'
            questions: [],
            total: 0,
            page: 1,
            perPage: 20,
            filters: { keyword: '', knowledge_code: '', exam_year: '', is_approved: '', question_type: '', language: '' },
            selectedIds: new Set(),
            editingQuestionId: null,
            editForm: {
                question: '',
                options: { A: '', B: '', C: '', D: '' },
                correct_answer: 'A',
                hkdse_trap: '',
                solution: '',
                knowledge_code: '',
                exam_year: '',
                question_number: '',
                source_label: '',
                question_type: 'AI題',
            },
            imageUrls: [],
            imageFilenames: [],
            imageSizes: [],
            loading: false,
            saving: false,
            resizing: false,
            batchProcessing: false,
            showPreviewModal: false,
            reviewResults: [],
            editReview: null,
            reviewing: false,
            calibrating: false,
            calibrationMinN: 10,
            duplicateDetecting: false,
            duplicateGroups: [],
            duplicateProgress: '',
            topicMatching: false,
            topicMatchResults: [],
            topicMatchProgress: '',
            topicSelected: new Set(),
            topicFixing: false,
        };
    },
    computed: {
        groupedTopics() {
            return topicGroups(this.topics);
        },
        totalPages() {
            return Math.max(1, Math.ceil(this.total / this.perPage));
        },
        allSelected() {
            return this.questions.length > 0 && this.questions.every(q => this.selectedIds.has(q.id));
        },
        paginationRange() {
            const range = [];
            const start = Math.max(1, this.page - 2);
            const end = Math.min(this.totalPages, this.page + 2);
            for (let i = start; i <= end; i++) range.push(i);
            return range;
        },
        topicMismatches() {
            return this.topicMatchResults.filter(r => !r.match && r.suggested_code);
        },
        allTopicSelected() {
            return this.topicMismatches.length > 0 && this.topicMismatches.every(r => this.topicSelected.has(r.id));
        },
        hasActiveFilters() {
            return Object.values(this.filters).some(v => v !== '');
        },
    },
    mounted() {
        this.loadQuestions();
    },
    updated() {
        this.$nextTick(() => this.renderMath());
    },
    methods: {
        sanitize(text, format) {
            return KatexRender.htmlWithImages(text || '', format);
        },
        formatSolution(text, format) {
            return KatexRender.htmlSolution(text, format);
        },
        langBadge(q) {
            // Fixed literal glyphs regardless of UI language, per spec.
            if (q.language === 'zh-HK') return '中';
            if (q.language === 'en') return '英';
            return '';
        },
        renderMath() {
            const format = this.editForm && this.editForm.format;
            if (this.$refs.previewQuestion) KatexRender.typeset(this.$refs.previewQuestion, format);
            if (this.$refs.previewOptions) {
                const opts = this.$refs.previewOptions;
                if (Array.isArray(opts)) opts.forEach(el => KatexRender.typeset(el, format));
                else KatexRender.typeset(opts, format);
            }
            if (this.$refs.fullQuestion) KatexRender.typeset(this.$refs.fullQuestion, format);
            if (this.$refs.fullOptions) {
                const opts = this.$refs.fullOptions;
                if (Array.isArray(opts)) opts.forEach(el => KatexRender.typeset(el, format));
                else KatexRender.typeset(opts, format);
            }
            if (this.$refs.fullTrap) KatexRender.typeset(this.$refs.fullTrap, format);
            if (this.$refs.fullSolution) KatexRender.typeset(this.$refs.fullSolution, format);
            // Read mode cards (guard against $el being undefined in edge cases)
            if (this.$el && this.$el.querySelectorAll) {
                this.$el.querySelectorAll('.qb-read-stem, .qb-read-opt-text, .qb-read-ref-text').forEach(el => {
                    KatexRender.typeset(el, el.dataset.format || undefined);
                });
            }
        },
        hasOptions(q) {
            // Open (non-MC) questions have no A–D options; '✓' is only their answer placeholder
            if (q.question_kind === 'open' || !q.options) return false;
            return ['A', 'B', 'C', 'D'].some(l => String(q.options[l] || '').trim());
        },
        async loadQuestions() {
            this.loading = true;
            try {
                const data = await API.getUserQuestions({
                    ...this.filters,
                    page: this.page,
                    per_page: this.perPage,
                });
                this.questions = data.items || [];
                this.total = data.total || 0;
                if (data.calibration_min_n) this.calibrationMinN = data.calibration_min_n;
                this.selectedIds.clear();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            } finally {
                this.loading = false;
            }
        },

        resetFilters() {
            this.filters = { keyword: '', knowledge_code: '', exam_year: '', is_approved: '', question_type: '', language: '' };
            this.page = 1;
            this.loadQuestions();
        },

        goToPage(p) {
            if (p < 1 || p > this.totalPages) return;
            this.page = p;
            this.loadQuestions();
        },

        toggleSelect(id) {
            if (this.selectedIds.has(id)) {
                this.selectedIds.delete(id);
            } else {
                this.selectedIds.add(id);
            }
            this.selectedIds = new Set(this.selectedIds);
        },

        toggleSelectAll() {
            if (this.allSelected) {
                this.selectedIds.clear();
            } else {
                this.questions.forEach(q => this.selectedIds.add(q.id));
            }
            this.selectedIds = new Set(this.selectedIds);
        },

        editQuestion(q) {
            this.editingQuestionId = q.id;
            // Parse options if they come as a JSON string (LLM double-encoding)
            let opts = q.options;
            if (typeof opts === 'string' && opts.trim()) {
                try { opts = JSON.parse(opts); } catch (_) {}
            }
            if (!opts || typeof opts !== 'object' || Array.isArray(opts)) {
                opts = { A: '', B: '', C: '', D: '' };
            }
            // Ensure all 4 options exist
            ['A','B','C','D'].forEach(k => { if (!(k in opts)) opts[k] = ''; });
            this.editForm = {
                question: q.question || '',
                options: { ...opts },
                correct_answer: q.correct_answer || 'A',
                hkdse_trap: q.hkdse_trap || '',
                solution: q.solution || '',
                knowledge_code: q.knowledge_code || '',
                exam_year: q.exam_year || '',
                question_number: q.question_number || '',
                source_label: q.source_label || '',
                question_type: q.question_type || 'AI題',
                format: q.format || '',
            };
            this.imageFilenames = [...(q.image_filenames || [])];
            this.imageUrls = this.imageFilenames.map(f => `/api/images/${f}`);
            this.imageSizes = this.imageFilenames.map(() => ({ width: 0, height: 0 }));
            this.view = 'edit';
        },

        createQuestion() {
            this.editingQuestionId = null;
            this.editForm = {
                question: '',
                options: { A: '', B: '', C: '', D: '' },
                correct_answer: 'A',
                hkdse_trap: '',
                solution: '',
                knowledge_code: this.topics.length > 0 ? this.topics[0].code : 'A-01',
                exam_year: '',
                question_number: '',
                source_label: '',
                question_type: 'AI題',
            };
            this.imageFilenames = [];
            this.imageUrls = [];
            this.imageSizes = [];
            this.view = 'create';
        },

        backToList() {
            this.view = 'list';
            this.loadQuestions();
        },

        extractImageFilenames(text) {
            const filenames = [];
            const re = /!\[[^\]]*\]\(([^)]+)\)/g;
            let m;
            while ((m = re.exec(text)) !== null) {
                filenames.push(m[1]);
            }
            return filenames;
        },

        async saveQuestion() {
            this.saving = true;
            try {
                // Collect all image filenames from text fields and attached images
                const textFilenames = [
                    ...this.extractImageFilenames(this.editForm.question || ''),
                    ...this.extractImageFilenames(this.editForm.hkdse_trap || ''),
                    ...this.extractImageFilenames(this.editForm.solution || ''),
                ];
                const allFilenames = [...new Set([...this.imageFilenames, ...textFilenames])];
                const payload = {
                    ...this.editForm,
                    image_filenames: allFilenames,
                };
                if (this.view === 'create') {
                    await API.createUserQuestion(payload);
                    Dialog.alert(t('createSuccess'));
                } else {
                    await API.updateUserQuestion(this.editingQuestionId, payload);
                    Dialog.alert(t('saveSuccess'));
                }
                this.backToList();
            } catch (e) {
                Dialog.alert((this.view === 'create' ? t('createFail') : t('saveFail')) + e.message);
            } finally {
                this.saving = false;
            }
        },

        async deleteQuestion(id) {
            if (!(await Dialog.confirm(t('deleteConfirm'), { danger: true }))) return;
            try {
                await API.deleteUserQuestion(id);
                Dialog.alert(t('deleteSuccess'));
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('deleteFail') + e.message);
            }
        },

        async batchDelete() {
            if (!(await Dialog.confirm(t('batchDeleteConfirm', { count: this.selectedIds.size }), { danger: true }))) return;
            try {
                await API.batchUserQuestions('delete', [...this.selectedIds]);
                Dialog.alert(t('batchSuccess'));
                this.selectedIds.clear();
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async batchApprove() {
            try {
                await API.batchUserQuestions('approve', [...this.selectedIds]);
                Dialog.alert(t('batchSuccess'));
                this.selectedIds.clear();
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async batchUnapprove() {
            try {
                await API.batchUserQuestions('unapprove', [...this.selectedIds]);
                Dialog.alert(t('batchSuccess'));
                this.selectedIds.clear();
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async batchChangeType(type) {
            if (!type) return;
            try {
                await API.batchUserQuestions('change_type', [...this.selectedIds], type);
                Dialog.alert(t('batchSuccess'));
                this.selectedIds.clear();
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async batchReview() {
            if (this.selectedIds.size === 0) return;
            this.batchProcessing = true;
            this.reviewResults = [];
            const ids = [...this.selectedIds];
            try {
                const token = API.getToken();
                const headers = { 'Content-Type': 'application/json' };
                if (token) headers['Authorization'] = 'Bearer ' + token;
                const resp = await fetch(API.BASE + '/user-questions/batch-review', {
                    method: 'POST',
                    headers: headers,
                    body: JSON.stringify({ ids }),
                });
                const reader = resp.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';
                let currentEvent = '';
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');
                    buffer = lines.pop() || '';
                    for (const line of lines) {
                        if (line.startsWith('event: ')) {
                            currentEvent = line.slice(7).trim();
                        } else if (line.startsWith('data: ')) {
                            const data = JSON.parse(line.slice(6));
                            if (currentEvent === 'result') {
                                this.reviewResults.push(data);
                            } else if (currentEvent === 'error') {
                                Dialog.alert(data.error || data);
                            }
                        }
                    }
                }
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            } finally {
                this.batchProcessing = false;
            }
        },

        async calibrateDifficulty() {
            this.calibrating = true;
            try {
                const r = await API.calibrateUserQuestions(this.filters.knowledge_code);
                Dialog.alert(t('calibrateDone', { calibrated: r.calibrated, total: r.total, insufficient: r.insufficient, min: r.min_n }));
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            } finally {
                this.calibrating = false;
            }
        },

        fmtB(b) {
            return b == null ? '-' : (b > 0 ? '+' : '') + Number(b).toFixed(2);
        },

        calibTitle(q) {
            if (q.difficulty_b_calibrated != null) {
                return t('calibratedTitle', { b: this.fmtB(q.difficulty_b_calibrated), se: Number(q.calibration_se || 0).toFixed(2), n: q.calibration_n });
            }
            return t('notCalibratedTitle', { n: q.calibration_n || 0, min: this.calibrationMinN });
        },

        async detectDuplicates() {
            this.duplicateDetecting = true;
            this.duplicateGroups = [];
            this.duplicateProgress = '';
            try {
                const token = API.getToken();
                const headers = { 'Content-Type': 'application/json' };
                if (token) headers['Authorization'] = 'Bearer ' + token;
                const resp = await fetch(API.BASE + '/user-questions/detect-duplicates', {
                    method: 'POST',
                    headers: headers,
                    body: JSON.stringify({}),
                });
                if (!resp.ok) {
                    const err = await resp.json().catch(() => ({}));
                    throw new Error(err.error || 'HTTP ' + resp.status);
                }
                const reader = resp.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');
                    buffer = lines.pop() || '';
                    let currentEvent = '';
                    for (const line of lines) {
                        if (line.startsWith('event: ')) {
                            currentEvent = line.slice(7).trim();
                        } else if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (currentEvent === 'progress') {
                                this.duplicateProgress = data;
                            } else if (currentEvent === 'group') {
                                const group = JSON.parse(data);
                                group.keepId = group.question_ids[0] || '';
                                this.duplicateGroups.push(group);
                            } else if (currentEvent === 'error') {
                                Dialog.alert(data);
                            } else if (currentEvent === 'done') {
                                const summary = JSON.parse(data);
                                if (summary.total_groups === 0) {
                                    this.duplicateProgress = t('noDuplicatesFound');
                                }
                            }
                        }
                    }
                }
                // Process remaining buffer
                if (buffer.trim()) {
                    let currentEvent = '';
                    for (const line of buffer.split('\n')) {
                        if (line.startsWith('event: ')) {
                            currentEvent = line.slice(7).trim();
                        } else if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (currentEvent === 'group') {
                                const group = JSON.parse(data);
                                group.keepId = group.question_ids[0] || '';
                                this.duplicateGroups.push(group);
                            } else if (currentEvent === 'done') {
                                const summary = JSON.parse(data);
                                if (summary.total_groups === 0) {
                                    this.duplicateProgress = t('noDuplicatesFound');
                                }
                            }
                        }
                    }
                }
            } catch (e) {
                Dialog.alert(t('parseFail') + e.message);
            } finally {
                this.duplicateDetecting = false;
            }
        },

        async deleteDuplicateGroup(group, keepId) {
            if (!keepId) return;
            const idsToDelete = group.question_ids.filter(id => id !== keepId);
            if (idsToDelete.length === 0) return;
            if (!(await Dialog.confirm(t('deleteDuplicatesConfirm'), { danger: true }))) return;
            try {
                await API.batchUserQuestions('delete', idsToDelete);
                // Remove this group from the list
                const idx = this.duplicateGroups.indexOf(group);
                if (idx !== -1) this.duplicateGroups.splice(idx, 1);
                Dialog.alert(t('duplicateDeleted'));
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async checkTopicMatch() {
            this.topicMatching = true;
            this.topicMatchResults = [];
            this.topicMatchProgress = '';
            this.topicSelected.clear();
            const ids = this.selectedIds.size > 0 ? [...this.selectedIds] : [];
            // When no specific IDs selected, pass current filters to limit scope
            const body = ids.length > 0 ? { ids } : {
                ids: [],
                knowledge_code: this.filters.knowledge_code,
                exam_year: this.filters.exam_year,
                is_approved: this.filters.is_approved,
                question_type: this.filters.question_type,
                keyword: this.filters.keyword,
            };
            try {
                const token = API.getToken();
                const headers = { 'Content-Type': 'application/json' };
                if (token) headers['Authorization'] = 'Bearer ' + token;
                const resp = await fetch(API.BASE + '/user-questions/check-topic-match', {
                    method: 'POST',
                    headers: headers,
                    body: JSON.stringify(body),
                });
                if (!resp.ok) {
                    const err = await resp.json().catch(() => ({}));
                    throw new Error(err.error || 'HTTP ' + resp.status);
                }
                const reader = resp.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');
                    buffer = lines.pop() || '';
                    let currentEvent = '';
                    for (const line of lines) {
                        if (line.startsWith('event: ')) {
                            currentEvent = line.slice(7).trim();
                        } else if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (currentEvent === 'progress') {
                                this.topicMatchProgress = data;
                            } else if (currentEvent === 'result') {
                                const r = JSON.parse(data);
                                if (!r.match && r.suggested_code) {
                                    this.topicMatchResults.push(r);
                                    this.topicSelected.add(r.id);
                                }
                            } else if (currentEvent === 'error') {
                                Dialog.alert(data);
                            } else if (currentEvent === 'done') {
                                const summary = JSON.parse(data);
                                this.topicMatchProgress = summary.message;
                            }
                        }
                    }
                }
                // Process remaining buffer
                if (buffer.trim()) {
                    let currentEvent = '';
                    for (const line of buffer.split('\n')) {
                        if (line.startsWith('event: ')) {
                            currentEvent = line.slice(7).trim();
                        } else if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (currentEvent === 'result') {
                                const r = JSON.parse(data);
                                if (!r.match && r.suggested_code) {
                                    this.topicMatchResults.push(r);
                                    this.topicSelected.add(r.id);
                                }
                            } else if (currentEvent === 'done') {
                                const summary = JSON.parse(data);
                                this.topicMatchProgress = summary.message;
                            }
                        }
                    }
                }
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            } finally {
                this.topicMatching = false;
            }
        },

        toggleTopicSelect(id) {
            if (this.topicSelected.has(id)) {
                this.topicSelected.delete(id);
            } else {
                this.topicSelected.add(id);
            }
        },

        toggleAllTopicSelect() {
            if (this.allTopicSelected) {
                this.topicSelected.clear();
            } else {
                this.topicMismatches.forEach(r => this.topicSelected.add(r.id));
            }
        },

        async applyTopicFix(r) {
            try {
                await API.updateUserQuestion(r.id, { knowledge_code: r.suggested_code });
                r.match = true;
                r.current_code = r.suggested_code;
                r.suggested_code = null;
                r.reason = '';
                this.topicSelected.delete(r.id);
                this.loadQuestions();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async applyAllTopicFix() {
            const targets = this.topicMismatches.filter(r => this.topicSelected.size === 0 || this.topicSelected.has(r.id));
            if (targets.length === 0) return;
            if (!(await Dialog.confirm(t('batchFixConfirm', { count: targets.length }), { danger: true }))) return;
            this.topicFixing = true;
            let ok = 0, fail = 0;
            for (const r of targets) {
                try {
                    await API.updateUserQuestion(r.id, { knowledge_code: r.suggested_code });
                    r.match = true;
                    r.current_code = r.suggested_code;
                    r.suggested_code = null;
                    r.reason = '';
                    ok++;
                } catch (e) {
                    fail++;
                }
            }
            this.topicSelected.clear();
            this.topicFixing = false;
            this.topicMatchResults = this.topicMatchResults.filter(r => !r.match);
            this.loadQuestions();
            Dialog.alert(t('batchFixResult', { ok, fail }));
        },

        async reviewCurrentQuestion() {
            if (!this.editingQuestionId || this.reviewing) return;
            this.reviewing = true;
            this.editReview = null;
            try {
                this.editReview = await API.reviewQuestion(this.editingQuestionId);
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            } finally {
                this.reviewing = false;
            }
        },

        async applyFix(result) {
            if (!result.corrected) return;
            try {
                await API.applyQuestionFix(result.id, result.corrected);
                Dialog.alert(t('applyFix'));
                this.reviewResults = this.reviewResults.filter(r => r.id !== result.id);
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        applyFixToForm(corrected) {
            if (corrected.question) this.editForm.question = corrected.question;
            if (corrected.options) this.editForm.options = { ...corrected.options };
            if (corrected.correct_answer) this.editForm.correct_answer = corrected.correct_answer;
            if (corrected.hkdse_trap) this.editForm.hkdse_trap = corrected.hkdse_trap;
            if (corrected.solution) this.editForm.solution = corrected.solution;
            this.editReview = null;
        },

        async deleteImage(idx) {
            if (!(await Dialog.confirm(t('deleteImageConfirm'), { danger: true }))) return;
            try {
                const fname = this.imageFilenames[idx];
                await API.deleteQuestionImage(this.editingQuestionId, fname);
                this.imageFilenames.splice(idx, 1);
                this.imageUrls.splice(idx, 1);
                this.imageSizes.splice(idx, 1);
            } catch (e) {
                Dialog.alert(t('deleteFail') + e.message);
            }
        },

        async addImages(e) {
            const files = e.target.files;
            if (!files || files.length === 0) return;
            for (const file of files) {
                try {
                    const result = await API.uploadImage(file);
                    for (const fname of result.filenames) {
                        this.imageFilenames.push(fname);
                        this.imageUrls.push(`/api/images/${fname}`);
                        this.imageSizes.push({ width: 0, height: 0 });
                    }
                } catch (err) {
                    Dialog.alert(t('uploadFail') + err.message);
                }
            }
            e.target.value = '';
        },

        async insertImageFromButton(e) {
            const file = e.target.files[0];
            if (!file) return;
            try {
                const result = await API.uploadImage(file);
                for (const fname of result.filenames) {
                    this.insertImageAtCursor(fname, 300);
                }
            } catch (err) {
                Dialog.alert(t('uploadFail') + err.message);
            }
            e.target.value = '';
        },

        async onPasteImage(e) {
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
                            this.insertImageAtCursor(fname, 300);
                        }
                    } catch (err) {
                        Dialog.alert(t('uploadFail') + err.message);
                    }
                    return;
                }
            }
        },

        insertImageAtCursor(filename, width) {
            const tag = `![img](${filename}){width=${width}}`;
            const textarea = this.$refs.questionTextarea;
            if (!textarea) {
                this.editForm.question += tag;
                return;
            }
            const start = textarea.selectionStart;
            const end = textarea.selectionEnd;
            const text = this.editForm.question;
            this.editForm.question = text.slice(0, start) + tag + text.slice(end);
            this.$nextTick(() => {
                textarea.focus();
                textarea.setSelectionRange(start + tag.length, start + tag.length);
            });
        },

        async resizeImage(idx) {
            const size = this.imageSizes[idx];
            if (!size.width && !size.height) {
                Dialog.alert(t('resizeFail') + 'Please specify width or height');
                return;
            }
            this.resizing = true;
            try {
                const fname = this.imageFilenames[idx];
                const result = await API.resizeImage(fname, size.width || 0, size.height || 0);
                size.width = result.width;
                size.height = result.height;
                // Force image refresh
                this.imageUrls[idx] = `/api/images/${fname}?t=${Date.now()}`;
                Dialog.alert(t('resizeSuccess'));
            } catch (e) {
                Dialog.alert(t('resizeFail') + e.message);
            } finally {
                this.resizing = false;
            }
        },

        typeClass(type) {
            if (type === '真題') return 'qb-type-real';
            if (type === '模擬題') return 'qb-type-mock';
            return 'qb-type-ai';
        },

        truncate(text, len) {
            if (!text) return '';
            const clean = text.replace(/\$[^$]*\$/g, '[math]').replace(/<[^>]*>/g, '');
            return clean.length > len ? clean.slice(0, len) + '...' : clean;
        },

        formatDate(iso) {
            if (!iso) return '-';
            return iso.slice(0, 10);
        },
    },
};
