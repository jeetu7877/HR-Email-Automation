import { api } from './api';
export const draftsService = {
    async list() {
        const { data } = await api.get('/api/drafts');
        return data.drafts;
    },
    async get(contactId) {
        const { data } = await api.get(`/api/drafts/${contactId}`);
        return data;
    },
    async save(payload) {
        const { data } = await api.post('/api/drafts', payload);
        return data;
    },
    async generateOne(contact_id, tone = 'professional') {
        const { data } = await api.post('/api/drafts/generate', { contact_id, tone });
        return data;
    },
    async generateBatch(contact_ids, tone = 'professional') {
        const { data } = await api.post('/api/drafts/generate-batch', { contact_ids, tone });
        return data;
    },
    async approveBatch(contact_ids, approve) {
        const { data } = await api.post('/api/drafts/approve-batch', { contact_ids, approve });
        return data;
    },
    async applyAll(payload) {
        const { data } = await api.post('/api/drafts/apply-all', payload);
        return data;
    },
};
export const emailsService = {
    async sendBatch(mode, contact_ids = []) {
        const { data } = await api.post('/api/send/batch', { mode, contact_ids });
        return data;
    },
    async history(params) {
        const { data } = await api.get('/api/history', { params });
        return data.history;
    },
    async campaigns() {
        const { data } = await api.get('/api/spa/campaigns');
        return data.campaigns;
    },
    async templates() {
        const { data } = await api.get('/api/spa/templates');
        return data.templates;
    },
    async createTemplate(payload) {
        const { data } = await api.post('/api/spa/templates', payload);
        return data;
    },
    async updateTemplate(id, payload) {
        const { data } = await api.put(`/api/spa/templates/${id}`, payload);
        return data;
    },
    async deleteTemplate(id) {
        const { data } = await api.delete(`/api/spa/templates/${id}`);
        return data;
    },
};
export const repliesService = {
    async list(category = 'All', q = '') {
        const { data } = await api.get('/api/replies', { params: { category, q } });
        return data;
    },
    async detail(id) {
        const { data } = await api.get(`/api/replies/${id}`);
        return data;
    },
    async setRead(id, is_read) {
        const { data } = await api.post(`/api/replies/${id}/read`, { is_read });
        return data;
    },
    async sync() {
        const { data } = await api.post('/api/replies/sync');
        return data;
    },
};
export const followupsService = {
    async list(status_filter = 'All') {
        const { data } = await api.get('/api/followups', { params: { status_filter } });
        return data;
    },
    async run() {
        const { data } = await api.post('/api/followups/run');
        return data;
    },
    async regenerate(id) {
        const { data } = await api.post(`/api/followups/${id}/regenerate`);
        return data;
    },
    async dismiss(id) {
        const { data } = await api.post(`/api/followups/${id}/dismiss`);
        return data;
    },
    async saveSettings(followup_enabled, followup_delay_days) {
        const { data } = await api.patch('/api/followups/settings', { followup_enabled, followup_delay_days });
        return data;
    },
};
export const analyticsService = {
    async dashboard() {
        const { data } = await api.get('/api/spa/dashboard');
        return data;
    },
    async overview() {
        const { data } = await api.get('/api/spa/analytics');
        return data;
    },
    async saveProfile(payload) {
        const { data } = await api.post('/api/profile', payload);
        return data;
    },
    async saveSettings(payload) {
        const { data } = await api.post('/api/settings', payload);
        return data;
    },
};
