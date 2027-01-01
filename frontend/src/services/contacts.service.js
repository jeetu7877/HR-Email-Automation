import { api } from './api';
export const contactsService = {
    async list(params) {
        const { data } = await api.get('/api/contacts', { params });
        return data;
    },
    async create(payload) {
        const { data } = await api.post('/api/contacts', payload);
        return data;
    },
    async update(id, payload) {
        const { data } = await api.put(`/api/contacts/${id}`, payload);
        return data;
    },
    async remove(id) {
        const { data } = await api.delete(`/api/contacts/${id}`);
        return data;
    },
    async bulkDelete(contact_ids) {
        const { data } = await api.post('/api/contacts/bulk-delete', { contact_ids });
        return data;
    },
    async deleteAll() {
        const { data } = await api.delete('/api/contacts/all');
        return data;
    },
    async bulkAssignResume(contact_ids, resume_id, preserve_existing = true) {
        const { data } = await api.post('/api/contacts/bulk-assign-resume', { contact_ids, resume_id, preserve_existing });
        return data;
    },
    async importFile(file) {
        const fd = new FormData();
        fd.append('file', file);
        const { data } = await api.post('/api/contacts/import', fd);
        return data;
    },
    exportUrl() {
        return '/api/contacts/export';
    },
};
export const resumesService = {
    async list() {
        const { data } = await api.get('/api/resumes');
        return data.resumes;
    },
    async upload(file, label, category, setDefault) {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('label', label);
        fd.append('category', category);
        fd.append('set_default', String(setDefault));
        const { data } = await api.post('/api/resumes', fd);
        return data;
    },
    async setDefault(id) {
        const { data } = await api.post(`/api/resumes/${id}/default`);
        return data;
    },
    async replace(id, file) {
        const fd = new FormData();
        fd.append('file', file);
        const { data } = await api.post(`/api/resumes/${id}/replace`, fd);
        return data;
    },
    async remove(id) {
        const { data } = await api.delete(`/api/resumes/${id}`);
        return data;
    },
};
