import { api, ensureCsrfCookie } from './api';
export const authService = {
    async me() {
        const { data } = await api.get('/api/spa/me');
        return data;
    },
    async login(email, password) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/login', { email, password });
        return data;
    },
    async signup(payload) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/signup', payload);
        return data;
    },
    async logout() {
        await api.post('/api/spa/auth/logout');
    },
    async verifyEmail(token) {
        const { data } = await api.post('/api/spa/auth/verify-email', { token });
        return data;
    },
    async verifyOtp(email, otp) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/verify-otp', { email, otp });
        return data;
    },
    async resendVerification(email) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/resend-verification', { email });
        return data;
    },
    async forgotPassword(email) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/forgot-password', { email });
        return data;
    },
    async resetPassword(token, new_password) {
        await ensureCsrfCookie();
        const { data } = await api.post('/api/spa/auth/reset-password', { token, new_password });
        return data;
    },
    async sessions() {
        const { data } = await api.get('/api/spa/account/sessions');
        return data.sessions;
    },
    async revokeSession(sessionId) {
        const { data } = await api.delete(`/api/account/sessions/${sessionId}`);
        return data;
    },
    async changePassword(current_password, new_password) {
        const { data } = await api.post('/api/account/password', { current_password, new_password });
        return data;
    },
    async disconnectGmail() {
        const { data } = await api.post('/api/gmail/disconnect');
        return data;
    },
    async toggleGmailSync(sync_enabled) {
        const { data } = await api.post('/api/gmail/sync-settings', { sync_enabled });
        return data;
    },
    async syncHistory() {
        const { data } = await api.get('/api/sync/history');
        return data;
    },
};
