/**
 * HKDSE Math Adaptive Practice System — Main App
 */
const { createApp, ref, reactive, onMounted, h } = Vue;

const App = {
    components: {
        KnowledgeMap,
        QuizView,
        MockExamView,
        ResultPanel,
        DashboardPanel,
        SettingsPanel,
        UploadPanel,
        QuestionBank,
        LoginView,
        AccountDialog,
    },
    template: String.raw`
        <header class="app-header" v-if="currentUser">
            <div class="header-content">
                <button v-if="previousView" class="btn btn-ghost nav-back" @click="goBack" :title="t('back')">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 18 9 12 15 6"/></svg>
                </button>
                <h1 class="logo" @click="goCourses">{{ t('title') }}</h1>
                <button class="btn btn-ghost nav-toggle" @click="menuOpen = !menuOpen"
                        :aria-expanded="menuOpen" :aria-label="t('menu')">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>
                </button>
                <nav class="nav-actions" :class="{ open: menuOpen }" @click="menuOpen = false">
                    <button class="btn btn-ghost" @click="toggleLang" title="語言">
                        {{ lang === 'zh-HK' ? 'EN' : '中文' }}
                    </button>
                    <button class="btn btn-ghost" @click="goCourses">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
                        {{ t('mapTitle') }}
                    </button>
                    <template v-if="currentUser.role === 'teacher'">
                        <button class="btn btn-ghost" @click="goUpload">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
                            {{ t('titleUpload') || t('upload') }}
                        </button>
                        <button class="btn btn-ghost" @click="goStudents" :title="t('studentManagement')">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
                            {{ t('studentManagement') }}
                        </button>
                        <button class="btn btn-ghost" @click="goQuestionBank">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
                            {{ t('titleQuestions') || t('questionBank') }}
                        </button>
                        <button class="btn btn-ghost" @click="showSettings = true">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
                            {{ t('settings') }}
                        </button>
                    </template>
                    <button class="btn btn-ghost" @click="goDashboard">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 20V10"/><path d="M12 20V4"/><path d="M6 20v-6"/></svg>
                        {{ t('titleDashboard') || t('dashboard') }}
                    </button>
                    <button class="user-chip" @click="showAccount = true" :title="t('changePassword')">{{ currentUser.display_name || currentUser.username }} ({{ t(currentUser.role === 'teacher' ? 'roleTeacher' : 'roleStudent') }})</button>
                    <button class="btn btn-sm btn-ghost" @click="doLogout">{{ t('logout') }}</button>
                </nav>
            </div>
        </header>
        <main class="main-content" :class="{ 'main-login': !currentUser }">
            <div v-if="loading" class="loading-state">
                <div class="spinner"></div>
                <p>{{ loadingText }}</p>
            </div>
            <div v-else-if="errorMsg && currentUser" class="loading-state">
                <div style="font-size:3rem;margin-bottom:16px;">&#9888;</div>
                <p style="color:#e53e3e;font-size:1.1rem;font-weight:600;">{{ errorMsg }}</p>
                <p style="color:#718096;margin-top:8px;">{{ t('errorHint') }}</p>
                <button class="btn btn-primary" style="margin-top:20px;" @click="loadTopics">{{ t('retryConnect') }}</button>
            </div>
            <LoginView
                v-else-if="!currentUser"
                :lang="lang"
                mode="login"
                @login="onLogin"
            />
            <LoginView
                v-else-if="currentView === 'students' && currentUser && currentUser.role === 'teacher'"
                :lang="lang"
                mode="students"
            />
            <KnowledgeMap
                v-else-if="currentView === 'map'"
                :topics="topics"
                :lang="lang"
                @start-quiz="(code, count, mode) => startQuiz(code, mode || 'start', count || 5)"
                @start-mock="startMock"
            />
            <QuizView
                v-else-if="currentView === 'quiz'"
                :session="currentSession"
                :questions="sessionQuestions"
                :current-index="currentQuestionIndex"
                :answered="answeredQuestions"
                :loading-next="loadingNext"
                :lang="lang"
                :topics="topics"
                @answer="submitAnswer"
                @start-topic="code => startQuiz(code, 'start', lastQuizCount)"
                @next="nextQuestion"
                @prev="prevQuestion"
                @go-to="goToQuestion"
                @finish="finishSession"
            />
            <MockExamView
                v-else-if="currentView === 'mock'"
                :key="currentSession.session_id"
                :session="currentSession"
                :questions="sessionQuestions"
                :lang="lang"
                @submit="submitMock"
            />
            <ResultPanel
                v-else-if="currentView === 'result'"
                :result="sessionResult"
                :lang="lang"
                @back-to-map="goHome"
                @retry="retryQuiz"
                @retry-wrong="retryWrong"
                @continue-practice="continuePractice"
            />
            <DashboardPanel
                v-else-if="currentView === 'dashboard'"
                :lang="lang"
                @back-to-map="goHome"
                @start-quiz="code => startQuiz(code, 'start', lastQuizCount)"
            />
            <UploadPanel
                v-else-if="currentView === 'upload'"
                :lang="lang"
                :topics="topics"
                @back-to-map="goHome"
            />
            <QuestionBank
                v-else-if="currentView === 'questions'"
                :lang="lang"
                :topics="topics"
                @back-to-map="goHome"
            />
        </main>
        <SettingsPanel
            v-if="showSettings"
            @close="showSettings = false"
        />
        <AccountDialog
            v-if="currentUser && (showAccount || currentUser.must_change_password)"
            :user="currentUser"
            :forced="currentUser.must_change_password"
            @close="showAccount = false"
            @changed="onPasswordChanged"
            @logout="doLogout"
        />
    `,
    setup() {
        const currentView = ref('map');
        const previousView = ref(null);
        const loading = ref(true);
        const errorMsg = ref('');
        const showSettings = ref(false);
        const showAccount = ref(false);
        const menuOpen = ref(false);
        const lang = ref(localStorage.getItem('dse-lang') || 'zh-HK');
        const currentUser = ref(null);

        // Set global lang before any t() calls
        window.__lang = lang.value;
        const loadingText = ref(t('loading'));

        const topics = ref([]);
        const currentSession = ref(null);
        const sessionQuestions = ref([]);
        const currentQuestionIndex = ref(0);
        const answeredQuestions = reactive({});
        const loadingNext = ref(false);
        const sessionResult = ref(null);
        const lastQuizTopic = ref(null);
        const lastQuizCount = ref(5);
        const lastQuizMode = ref('start');

        function toggleLang() {
            lang.value = lang.value === 'zh-HK' ? 'en' : 'zh-HK';
            window.__lang = lang.value;
            localStorage.setItem('dse-lang', lang.value);
            document.documentElement.lang = lang.value === 'en' ? 'en' : 'zh-HK';
            if (currentView.value === 'map' && currentUser.value) {
                loadTopics();
            }
        }

        // ── Auth ───────────────────────────────────────────────────
        function onLogin(user) {
            currentUser.value = user;
            currentView.value = 'map';
            loadTopics();
        }

        async function initAuth() {
            const token = API.getStoredToken();
            if (token) {
                try {
                    const profile = await API.getProfile();
                    currentUser.value = profile;
                    loadTopics();
                    return;
                } catch (e) {
                    API.setToken(null);
                }
            }
            try {
                const data = await API.devLogin();
                API.setToken(data.token);
                onLogin(data.user);
                return;
            } catch (e) {
                // Normal case: no test sign-in on this server
            }
            // Not logged in
            loading.value = false;
            currentUser.value = null;
        }

        function onPasswordChanged(user) {
            currentUser.value = user;
            showAccount.value = false;
            loadTopics();
        }

        function doLogout() {
            if (API.getToken()) API.logout().catch(() => {});  // revoke the token on the server
            API.setToken(null);
            showAccount.value = false;
            errorMsg.value = '';
            loading.value = false;
            currentUser.value = null;
            currentView.value = 'map';
            topics.value = [];
            currentSession.value = null;
            sessionQuestions.value = [];
            sessionResult.value = null;
        }

        // ── Data Loading ───────────────────────────────────────────
        async function loadTopics() {
            if (!currentUser.value) return;
            loading.value = true;
            errorMsg.value = '';
            loadingText.value = t('loading');
            try {
                topics.value = await API.getKnowledgeGraph();
            } catch (e) {
                console.error('Failed to load topics:', e);
                errorMsg.value = t('errorConnect') + e.message;
            } finally {
                loading.value = false;
            }
        }

        async function startQuiz(knowledgeCode, mode = 'start', count = 5) {
            if (!currentUser.value) return;
            loading.value = true;
            errorMsg.value = '';
            loadingText.value = t('generating');
            lastQuizTopic.value = knowledgeCode;
            lastQuizCount.value = count;
            lastQuizMode.value = mode;
            Object.keys(answeredQuestions).forEach(k => delete answeredQuestions[k]);
            currentQuestionIndex.value = 0;
            try {
                const sessionData = await API.createSession(knowledgeCode, count, mode);
                currentSession.value = sessionData;
                await loadServedQuestions();
                setView('quiz');
            } catch (e) {
                console.error('Failed to create session:', e);
                errorMsg.value = t('createFail') + e.message;
                setView('map');
            } finally {
                loading.value = false;
            }
        }

        async function retryWrong() {
            if (!currentUser.value || !currentSession.value) return;
            loading.value = true;
            loadingText.value = t('generating');
            try {
                const sessionData = await API.retryWrongSession(currentSession.value.session_id);
                currentSession.value = sessionData;
                await loadServedQuestions();
                Object.keys(answeredQuestions).forEach(k => delete answeredQuestions[k]);
                currentQuestionIndex.value = 0;
                setView('quiz');
            } catch (e) {
                console.error('Failed to retry wrong:', e);
                errorMsg.value = t('createFail') + e.message;
                setView('map');
            } finally {
                loading.value = false;
            }
        }

        async function continuePractice() {
            if (!lastQuizTopic.value) return;
            // a warm-up session continues at the warm-up pace; anything else continues normally
            await startQuiz(lastQuizTopic.value, lastQuizMode.value === 'easy' ? 'easy' : 'continue', lastQuizCount.value);
        }

        async function startMock(year) {
            if (!currentUser.value) return;
            if (!(await Dialog.confirm(t('mockStartConfirm')))) return;
            loading.value = true;
            errorMsg.value = '';
            loadingText.value = t('generating');
            try {
                currentSession.value = await API.createMockSession(year);
                await loadServedQuestions();
                setView('mock');
            } catch (e) {
                console.error('Failed to create mock paper:', e);
                Dialog.alert(t('createFail') + e.message);
            } finally {
                loading.value = false;
            }
        }

        // The paper view stays mounted (it shows its own "submitting" state) so a failed
        // hand-in keeps the answers and the clock
        async function submitMock({ answers, done, failed }) {
            try {
                sessionResult.value = await API.submitMock(currentSession.value.session_id, answers);
                done();
                setView('result');
            } catch (e) {
                console.error('Failed to hand in mock paper:', e);
                Dialog.alert(t('settleFail') + e.message);
                failed();
            }
        }

        function submitAnswer({ index, answer, is_correct }) {
            answeredQuestions[index] = { answer, is_correct };
        }

        // Questions are served one at a time: the backend picks the next one from the updated θ
        async function loadServedQuestions() {
            const qData = await API.getSessionQuestions(currentSession.value.session_id);
            sessionQuestions.value = qData.questions;
            currentSession.value = {
                ...currentSession.value,
                total_questions: qData.total_questions,
                session_type: qData.session_type,
                target_success: qData.target_success,
                seconds_left: qData.seconds_left,
                label: qData.label,
            };
        }

        async function nextQuestion() {
            const idx = currentQuestionIndex.value;
            if (idx < sessionQuestions.value.length - 1) {
                currentQuestionIndex.value++;
                return;
            }
            if (!answeredQuestions[idx] || loadingNext.value) return;
            loadingNext.value = true;
            try {
                await loadServedQuestions();
                if (idx < sessionQuestions.value.length - 1) {
                    currentQuestionIndex.value++;
                }
            } catch (e) {
                console.error('Failed to load next question:', e);
                Dialog.alert(t('loadNextFail') + e.message);
            } finally {
                loadingNext.value = false;
            }
        }

        function prevQuestion() {
            if (currentQuestionIndex.value > 0) {
                currentQuestionIndex.value--;
            }
        }

        function goToQuestion(index) {
            if (index >= 0 && index < sessionQuestions.value.length) {
                currentQuestionIndex.value = index;
            }
        }

        async function finishSession() {
            loading.value = true;
            loadingText.value = t('settling');
            try {
                const result = await API.completeSession(currentSession.value.session_id);
                sessionResult.value = result;
                setView('result');
            } catch (e) {
                console.error('Failed to complete session:', e);
                errorMsg.value = t('settleFail') + e.message;
                setView('map');
            } finally {
                loading.value = false;
            }
        }

        function setView(view) {
            if (currentView.value !== view) {
                previousView.value = currentView.value;
            }
            currentView.value = view;
        }

        function goBack() {
            if (previousView.value) {
                const target = previousView.value;
                previousView.value = null;
                currentView.value = target;
                if (target === 'map') loadTopics();
            }
        }

        // The header's home buttons go to the course tiles, leaving any course page (#junior / #senior / #consolidation);
        // after a quiz, goHome keeps the student on their course page.
        function goCourses() {
            if (location.hash) {
                history.pushState(null, '', location.pathname + location.search);
                window.dispatchEvent(new HashChangeEvent('hashchange'));
            }
            return goHome();
        }

        async function goHome() {
            previousView.value = null;
            currentView.value = 'map';
            await loadTopics();
        }

        function goDashboard() {
            setView('dashboard');
        }

        function goUpload() {
            setView('upload');
        }

        function goStudents() {
            setView('students');
        }

        function goQuestionBank() {
            setView('questions');
        }

        function retryQuiz() {
            if (lastQuizTopic.value) startQuiz(lastQuizTopic.value, 'start', lastQuizCount.value);
        }

        onMounted(() => {
            initAuth();
            // Any request answered 401 (session expired / revoked): show the login page with a note
            window.addEventListener('auth-expired', () => {
                if (!currentUser.value) return;
                doLogout();
                Dialog.alert(t('sessionExpired'));
            });
            window.addEventListener('must-change-password', () => {
                if (currentUser.value) currentUser.value = { ...currentUser.value, must_change_password: true };
            });
        });

        return {
            currentView, previousView, loading, loadingText, errorMsg, showSettings,
            topics, currentSession, sessionQuestions, currentQuestionIndex,
            answeredQuestions, loadingNext, sessionResult, lang, currentUser,
            startQuiz, startMock, submitMock, submitAnswer, nextQuestion, prevQuestion, goToQuestion, finishSession, goHome, retryQuiz, retryWrong, continuePractice, loadTopics,
            toggleLang, goDashboard, goUpload, goStudents, goQuestionBank, goBack, goCourses, t,
            onLogin, doLogout, showAccount, menuOpen, onPasswordChanged,
        };
    },
};

const app = createApp(App);
app.config.globalProperties.t = t;
app.mount('#app');
