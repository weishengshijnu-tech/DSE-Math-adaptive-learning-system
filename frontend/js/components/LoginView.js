/**
 * LoginView component — login form + student management (teacher only)
 */
const LoginView = {
    name: 'LoginView',
    props: ['lang', 'mode'],
    emits: ['login'],
    data() {
        return {
            tab: this.mode || 'login',  // 'login' | 'students'
            username: '',
            password: '',
            loading: false,
            error: '',
            // Student management
            students: [],
            newUsername: '',
            newPassword: '',
            newDisplayName: '',
            creating: false,
            createError: '',
        };
    },
    template: `
        <div class="login-container">
            <div class="login-card">
                <div class="login-header">
                    <h1>{{ t('loginTitle') }}</h1>
                    <p>{{ t('loginSubtitle') }}</p>
                </div>

                <!-- Tabs -->
                <div class="login-tabs" v-if="mode !== 'login' && (mode === 'students' || isTeacher)">
                    <button :class="['login-tab', { active: tab === 'login' }]" @click="tab = 'login'">
                        {{ t('login') }}
                    </button>
                    <button :class="['login-tab', { active: tab === 'students' }]" @click="tab = 'students'" v-if="isTeacher">
                        {{ t('studentManagement') }}
                    </button>
                </div>

                <!-- Login Form -->
                <div v-if="tab === 'login' || mode === 'login'" class="login-form">
                    <div class="form-group">
                        <label>{{ t('username') }}</label>
                        <input
                            class="form-input"
                            type="text"
                            v-model="username"
                            placeholder=""
                            @keyup.enter="doLogin"
                            autocomplete="username"
                        />
                    </div>
                    <div class="form-group">
                        <label>{{ t('password') }}</label>
                        <input
                            class="form-input"
                            type="password"
                            v-model="password"
                            placeholder=""
                            @keyup.enter="doLogin"
                            autocomplete="current-password"
                        />
                    </div>
                    <div v-if="error" class="login-error">{{ error }}</div>
                    <button class="btn btn-primary btn-lg login-btn" :disabled="loading || !username || !password" @click="doLogin">
                        {{ loading ? t('loggingIn') : t('loginBtn') }}
                    </button>
                </div>

                <!-- Student Management (teacher only, shown when already logged in) -->
                <div v-if="tab === 'students'" class="login-students">
                    <!-- Create student -->
                    <div class="student-create-section">
                        <h3>{{ t('createStudent') }}</h3>
                        <div class="student-create-form">
                            <div class="form-group">
                                <label>{{ t('studentUsername') }}</label>
                                <input class="form-input" type="text" v-model="newUsername" placeholder="" />
                            </div>
                            <div class="form-group">
                                <label>{{ t('studentPassword') }}</label>
                                <input class="form-input" type="text" v-model="newPassword" :placeholder="t('passwordRule')" autocomplete="new-password" />
                            </div>
                            <div class="form-group">
                                <label>{{ t('displayName') }}</label>
                                <input class="form-input" type="text" v-model="newDisplayName" placeholder="" />
                            </div>
                            <div v-if="createError" class="login-error">{{ createError }}</div>
                            <button class="btn btn-primary" :disabled="creating || !newUsername || !newPassword" @click="doCreateStudent">
                                {{ creating ? t('saving') : t('createStudent') }}
                            </button>
                        </div>
                    </div>

                    <!-- Student list -->
                    <div class="student-list-section">
                        <div class="student-list-header">
                            <h3>{{ t('studentManagement') }} ({{ students.length }})</h3>
                            <button class="btn btn-sm btn-primary" @click="doExport" :disabled="students.length === 0">
                                {{ t('exportCSV') }}
                            </button>
                        </div>
                        <div v-if="students.length === 0" class="login-empty">{{ t('noStudents') }}</div>
                        <div v-for="s in students" :key="s.id" class="student-row">
                            <div class="student-info">
                                <span class="student-name">{{ s.display_name || s.username }}</span>
                                <span class="student-user">@{{ s.username }}</span>
                            </div>
                            <div class="student-actions">
                                <button class="btn btn-sm btn-ghost" @click="doResetPassword(s)">{{ t('resetPassword') }}</button>
                                <button class="btn btn-sm btn-danger" @click="doDeleteStudent(s)">{{ t('delete') }}</button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `,
    computed: {
        isTeacher() {
            return this.$root.currentUser && this.$root.currentUser.role === 'teacher';
        },
    },
    mounted() {
        if (this.isTeacher) {
            this.loadStudents();
        }
    },
    watch: {
        '$root.currentUser'(user) {
            if (user && user.role === 'teacher') {
                this.loadStudents();
            }
        },
    },
    methods: {
        async doLogin() {
            if (!this.username || !this.password) return;
            this.loading = true;
            this.error = '';
            try {
                const result = await API.login(this.username, this.password);
                API.setToken(result.token);
                this.$emit('login', result.user);
                if (result.user.role === 'teacher') {
                    this.tab = 'login';
                    this.loadStudents();
                }
            } catch (e) {
                this.error = t('loginFail') + ': ' + e.message;
            } finally {
                this.loading = false;
            }
        },

        async loadStudents() {
            try {
                this.students = await API.getStudents();
            } catch (e) {
                // Ignore - silently handle
            }
        },

        async doCreateStudent() {
            if (!this.newUsername || !this.newPassword) return;
            this.creating = true;
            this.createError = '';
            try {
                await API.createStudent(this.newUsername, this.newPassword, this.newDisplayName);
                this.newUsername = '';
                this.newPassword = '';
                this.newDisplayName = '';
                this.loadStudents();
            } catch (e) {
                this.createError = e.message;
            } finally {
                this.creating = false;
            }
        },

        async doResetPassword(s) {
            const ok = await Dialog.confirm(t('resetPasswordConfirm', { name: s.display_name || s.username }));
            if (!ok) return;
            try {
                // The server generates the new password and returns it once
                const r = await API.resetStudentPassword(s.id);
                await Dialog.show(t('resetPasswordDone'), t('newPasswordIs', { name: s.username, pw: r.password }));
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async doExport() {
            const ok = await Dialog.confirm(t('exportConfirm', { count: this.students.filter(s => s.is_active).length }),
                { danger: true, okText: t('exportConfirmOk') });
            if (!ok) return;
            try {
                const resp = await fetch(API.BASE + '/auth/students/export', {
                    method: 'POST',
                    headers: API._authHeaders(),
                    body: JSON.stringify({ confirm: true }),
                });
                if (!resp.ok) {
                    const data = await resp.json().catch(() => ({}));
                    throw new Error(data.error || 'Export failed');
                }
                const blob = await resp.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = 'students.csv';
                a.click();
                URL.revokeObjectURL(url);
                Dialog.alert(t('exportSuccess'));
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },

        async doDeleteStudent(s) {
            if (!(await Dialog.confirm(t('confirmDeleteStudent'), { danger: true }))) return;
            try {
                await API.deleteStudent(s.id);
                this.loadStudents();
            } catch (e) {
                Dialog.alert(t('batchFail') + e.message);
            }
        },
    },
};
