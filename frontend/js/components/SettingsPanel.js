/**
 * SettingsPanel component — LLM API configuration modal (three sections)
 */
const SettingsPanel = {
    name: 'SettingsPanel',
    emits: ['close'],
    data() {
        return {
            // Question generation LLM
            form: {
                api_url: 'https://api.deepseek.com/chat/completions',
                api_key: '',
                model_name: 'deepseek-chat',
            },
            loading: true,
            saving: false,
            saved: false,
            testing: false,
            testResult: null,

            // Image parsing LLM (vision)
            parseForm: {
                api_url: '',
                api_key: '',
                model_name: '',
            },
            parseSaving: false,
            parseSaved: false,
            parseTesting: false,
            parseTestResult: null,

            // MinerU document parsing
            mineruForm: {
                api_url: '',
                api_key: '',
                enabled: false,
            },
            mineruSaving: false,
            mineruSaved: false,
            mineruTesting: false,
            mineruTestResult: null,
        };
    },
    template: `
        <div class="modal-overlay">
            <div class="modal-box" style="max-width:600px">
                <div class="modal-header">
                    <h3>{{ t('settingsTitle') }}</h3>
                    <button class="modal-close" @click="$emit('close')">&times;</button>
                </div>
                <div class="modal-body">
                    <div v-if="loading" class="loading-state" style="padding:20px">
                        <div class="spinner"></div>
                    </div>
                    <template v-else>
                        <!-- Section 1: Question Generation -->
                        <div class="settings-section">
                            <h4 class="settings-section-title">{{ t('genModelTitle') }}</h4>
                            <div class="form-group">
                                <label>{{ t('apiUrl') }}</label>
                                <input v-model="form.api_url" placeholder="https://api.deepseek.com/chat/completions">
                            </div>
                            <div class="form-group">
                                <label>{{ t('apiKey') }}</label>
                                <input v-model="form.api_key" type="password" placeholder="API Key">
                            </div>
                            <div class="form-group">
                                <label>{{ t('modelName') }}</label>
                                <input v-model="form.model_name" placeholder="deepseek-chat">
                                <div class="form-hint">{{ t('modelHint') }}</div>
                            </div>
                            <div class="settings-row">
                                <button class="btn btn-outline" :disabled="testing || !form.api_url || !form.api_key || !form.model_name" @click="testConnection">
                                    <span v-if="testing" class="spinner-sm"></span>
                                    {{ testing ? t('testing') : t('testConnection') }}
                                </button>
                                <button class="btn btn-primary" :disabled="saving" @click="save">
                                    {{ saving ? t('saving') : (saved ? '✔ ' + t('saved') : t('saveSettings')) }}
                                </button>
                            </div>
                            <div v-if="testResult" class="settings-msg" :style="{ color: testResult.ok ? 'var(--success)' : 'var(--danger)' }">
                                {{ testResult.ok ? '✔' : '✘' }} {{ testResult.message }}
                            </div>
                        </div>

                        <!-- Section 2: MinerU Document Parsing -->
                        <div class="settings-section">
                            <h4 class="settings-section-title">{{ t('mineruTitle') }}</h4>
                            <div class="form-hint" style="margin-bottom:12px">{{ t('mineruHint') }}</div>
                            <div class="form-group">
                                <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
                                    <input type="checkbox" v-model="mineruForm.enabled">
                                    {{ t('mineruEnable') }}
                                </label>
                            </div>
                            <div class="form-group">
                                <label>{{ t('mineruApiUrl') }}</label>
                                <input v-model="mineruForm.api_url" placeholder="https://mineru.net (Agent) 或 https://mineru.net/api/v4 (Precise)">
                            </div>
                            <div class="form-group">
                                <label>{{ t('apiKey') }}</label>
                                <input v-model="mineruForm.api_key" type="password" placeholder="API Key">
                            </div>
                            <div class="settings-row">
                                <button class="btn btn-outline" :disabled="mineruTesting || !mineruForm.api_url" @click="testMineru">
                                    <span v-if="mineruTesting" class="spinner-sm"></span>
                                    {{ mineruTesting ? t('testing') : t('testConnection') }}
                                </button>
                                <button class="btn btn-primary" :disabled="mineruSaving" @click="saveMineru">
                                    {{ mineruSaving ? t('saving') : (mineruSaved ? '✔ ' + t('saved') : t('saveSettings')) }}
                                </button>
                            </div>
                            <div v-if="mineruTestResult" class="settings-msg" :style="{ color: mineruTestResult.ok ? 'var(--success)' : 'var(--danger)' }">
                                {{ mineruTestResult.ok ? '✔' : '✘' }} {{ mineruTestResult.message }}
                            </div>
                        </div>

                        <!-- Section 3: Image Parsing LLM (Vision) -->
                        <div class="settings-section">
                            <h4 class="settings-section-title">{{ t('parseModelTitle') }}</h4>
                            <div class="form-hint" style="margin-bottom:12px">{{ t('parseModelHint') }}</div>
                            <div class="form-group">
                                <label>{{ t('apiUrl') }}</label>
                                <input v-model="parseForm.api_url" placeholder="https://openrouter.ai/api/v1/chat/completions">
                            </div>
                            <div class="form-group">
                                <label>{{ t('apiKey') }}</label>
                                <input v-model="parseForm.api_key" type="password" placeholder="API Key">
                            </div>
                            <div class="form-group">
                                <label>{{ t('modelName') }}</label>
                                <input v-model="parseForm.model_name" placeholder="openai/gpt-4o">
                                <div class="form-hint">{{ t('visionModelHint') }}</div>
                            </div>
                            <div class="settings-row">
                                <button class="btn btn-outline" :disabled="parseTesting || !parseForm.api_url || !parseForm.api_key || !parseForm.model_name" @click="testParseConnection">
                                    <span v-if="parseTesting" class="spinner-sm"></span>
                                    {{ parseTesting ? t('testing') : t('testConnection') }}
                                </button>
                                <button class="btn btn-primary" :disabled="parseSaving" @click="saveParse">
                                    {{ parseSaving ? t('saving') : (parseSaved ? '✔ ' + t('saved') : t('saveSettings')) }}
                                </button>
                            </div>
                            <div v-if="parseTestResult" class="settings-msg" :style="{ color: parseTestResult.ok ? 'var(--success)' : 'var(--danger)' }">
                                {{ parseTestResult.ok ? '✔' : '✘' }} {{ parseTestResult.message }}
                            </div>
                        </div>
                    </template>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-outline" @click="$emit('close')">{{ t('cancel') }}</button>
                </div>
            </div>
        </div>
    `,
    async mounted() {
        // Load each settings independently so one failure doesn't block others
        try {
            const genData = await API.getLLMSettings();
            this.form.api_url = genData.api_url || 'https://api.deepseek.com/chat/completions';
            this.form.model_name = genData.model_name || 'deepseek-chat';
            if (!genData.has_key) this.form.api_key = '';
            else this.form.api_key = genData.api_key || '';
        } catch (e) { console.error('Failed to load LLM settings', e); }

        try {
            const mineruData = await API.getMinerUSettings();
            this.mineruForm.api_url = mineruData.api_url || '';
            this.mineruForm.enabled = mineruData.enabled || false;
            if (!mineruData.has_key) this.mineruForm.api_key = '';
            else this.mineruForm.api_key = mineruData.api_key || '';
        } catch (e) { console.error('Failed to load MinerU settings', e); }

        try {
            const parseData = await API.getImageParseLLMSettings();
            this.parseForm.api_url = parseData.api_url || '';
            this.parseForm.model_name = parseData.model_name || '';
            if (!parseData.has_key) this.parseForm.api_key = '';
            else this.parseForm.api_key = parseData.api_key || '';
        } catch (e) { console.error('Failed to load parse settings', e); }

        this.loading = false;
    },
    methods: {
        async save() {
            this.saving = true;
            this.saved = false;
            this.testResult = null;
            try {
                console.log('[Settings] Saving LLM settings:', JSON.stringify(this.form));
                const result = await API.saveLLMSettings(this.form);
                console.log('[Settings] Save result:', result);
                this.saved = true;
                setTimeout(() => { this.saved = false; }, 5000);
            } catch (e) {
                console.error('[Settings] Save failed:', e);
                try { Dialog.alert(t('submitFail') + e.message); } catch (_) { Dialog.alert('Save failed: ' + e.message); }
            } finally {
                this.saving = false;
            }
        },

        async testConnection() {
            this.testing = true;
            this.testResult = null;
            try {
                const result = await API.testLLMConnection(this.form);
                this.testResult = { ok: true, message: result.message || t('testSuccess') };
            } catch (e) {
                this.testResult = { ok: false, message: e.message };
            } finally {
                this.testing = false;
            }
        },

        async saveParse() {
            this.parseSaving = true;
            this.parseSaved = false;
            this.parseTestResult = null;
            try {
                console.log('[Settings] Saving parse settings:', JSON.stringify(this.parseForm));
                const result = await API.saveImageParseLLMSettings(this.parseForm);
                console.log('[Settings] Parse save result:', result);
                this.parseSaved = true;
                setTimeout(() => { this.parseSaved = false; }, 5000);
            } catch (e) {
                console.error('[Settings] Parse save failed:', e);
                try { Dialog.alert(t('submitFail') + e.message); } catch (_) { Dialog.alert('Save failed: ' + e.message); }
            } finally {
                this.parseSaving = false;
            }
        },

        async testParseConnection() {
            this.parseTesting = true;
            this.parseTestResult = null;
            try {
                const result = await API.testImageParseLLMConnection(this.parseForm);
                this.parseTestResult = { ok: true, message: result.message || t('testSuccess') };
            } catch (e) {
                this.parseTestResult = { ok: false, message: e.message };
            } finally {
                this.parseTesting = false;
            }
        },

        async saveMineru() {
            this.mineruSaving = true;
            this.mineruSaved = false;
            this.mineruTestResult = null;
            try {
                console.log('[Settings] Saving MinerU settings:', JSON.stringify(this.mineruForm));
                const result = await API.saveMinerUSettings(this.mineruForm);
                console.log('[Settings] MinerU save result:', result);
                this.mineruSaved = true;
                setTimeout(() => { this.mineruSaved = false; }, 5000);
            } catch (e) {
                console.error('[Settings] MinerU save failed:', e);
                try { Dialog.alert(t('submitFail') + e.message); } catch (_) { Dialog.alert('Save failed: ' + e.message); }
            } finally {
                this.mineruSaving = false;
            }
        },

        async testMineru() {
            this.mineruTesting = true;
            this.mineruTestResult = null;
            try {
                const result = await API.testMinerUConnection(this.mineruForm);
                this.mineruTestResult = { ok: true, message: result.message || t('testSuccess') };
            } catch (e) {
                this.mineruTestResult = { ok: false, message: e.message };
            } finally {
                this.mineruTesting = false;
            }
        },
    },
};
