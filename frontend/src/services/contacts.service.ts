import { api } from './api';
import type { HRContact, ResumeItem } from '../types';

export const contactsService = {
  async list(params?: { q?: string; status_filter?: string; company?: string; sort?: string }) {
    const { data } = await api.get<{ contacts: HRContact[]; companies: string[] }>('/api/contacts', { params });
    return data;
  },
  async create(payload: Partial<HRContact>) {
    const { data } = await api.post('/api/contacts', payload);
    return data;
  },
  async update(id: string, payload: Partial<HRContact>) {
    const { data } = await api.put(`/api/contacts/${id}`, payload);
    return data;
  },
  async remove(id: string) {
    const { data } = await api.delete(`/api/contacts/${id}`);
    return data;
  },
  async bulkDelete(contact_ids: string[]) {
    const { data } = await api.post('/api/contacts/bulk-delete', { contact_ids });
    return data;
  },
  async deleteAll() {
    const { data } = await api.delete('/api/contacts/all');
    return data;
  },
  async bulkAssignResume(contact_ids: string[], resume_id: string, preserve_existing = true) {
    const { data } = await api.post('/api/contacts/bulk-assign-resume', { contact_ids, resume_id, preserve_existing });
    return data;
  },
  async importFile(file: File) {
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
    const { data } = await api.get<{ resumes: ResumeItem[] }>('/api/resumes');
    return data.resumes;
  },
  async upload(file: File, label: string, category: string, setDefault: boolean) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('label', label);
    fd.append('category', category);
    fd.append('set_default', String(setDefault));
    const { data } = await api.post('/api/resumes', fd);
    return data;
  },
  async setDefault(id: string) {
    const { data } = await api.post(`/api/resumes/${id}/default`);
    return data;
  },
  async replace(id: string, file: File) {
    const fd = new FormData();
    fd.append('file', file);
    const { data } = await api.post(`/api/resumes/${id}/replace`, fd);
    return data;
  },
  async remove(id: string) {
    const { data } = await api.delete(`/api/resumes/${id}`);
    return data;
  },
};
