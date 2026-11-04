/**
 * AccountDialog — change your own password.
 * forced: shown after login when the account still has an initial/default password; cannot be dismissed.
 */
const AccountDialog = {
    name: 'AccountDialog',
    props: ['user', 'forced'],
    emits: ['close', 'changed', 'logout'],
    data() {
        return { oldPassword: '', newPassword: '', confirmPassword: '', error: '', saving: false };
    },
    template: `
        <div class="dlg-overlay" @click.self="!forced && $emit('close')">
            <div class="dlg account-dlg" role="dialog" aria-modal="true">
                <div class="dlg-title">{{ forced ? t('mustChangePasswordTitle') : t('changePassword') }}</div>
                <div class="dlg-body">
                    <p v-if="forced" class="account-hint">{{ t('mustChangePasswordHint') }}</p>
                    <p class="account-user">{{ user.display_name || user.username }} · @{{ user.username }}</p>
                    <div class="form-group">
                        <label>{{ t('oldPassword') }}</label>
                        <input class="form-input" type="password" v-model="oldPassword" autocomplete="current-password" />
                    </div>
                    <div class="form-group">
                        <label>{{ t('newPassword') }}</label>
                        <input class="form-input" type="password" v-model="newPassword" autocomplete="new-password"
                               :placeholder="t('passwordRule')" />
                    </div>
                    <div class="form-group">
                        <label>{{ t('confirmNewPassword') }}</label>
                        <input class="form-input" type="password" v-model="confirmPassword" autocomplete="new-password"
                               @keyup.enter="save" />
                    </div>
                    <div v-if="error" class="login-error">{{ error }}</div>
                </div>
                <div class="dlg-actions">
                    <button v-if="forced" class="btn btn-outline" @click="$emit('logout')">{{ t('logout') }}</button>
                    <button v-else class="btn btn-outline" @click="$emit('close')">{{ t('cancel') }}</button>
                    <button class="btn btn-primary" :disabled="saving" @click="save">
                        {{ saving ? t('saving') : t('changePassword') }}
                    </button>
                </div>
            </div>
        </div>
    `,
    methods: {
        async save() {
            this.error = '';
            if (this.newPassword.length < 8 || !/[A-Za-z]/.test(this.newPassword) || !/\d/.test(this.newPassword)) {
                this.error = t('passwordRule');
                return;
            }
            if (this.newPassword !== this.confirmPassword) {
                this.error = t('passwordMismatch');
                return;
            }
            this.saving = true;
            try {
                const r = await API.changePassword(this.oldPassword, this.newPassword);
                Dialog.alert(t('passwordChanged'));
                this.$emit('changed', r.user);
            } catch (e) {
                this.error = e.message;
            } finally {
                this.saving = false;
            }
        },
    },
};
