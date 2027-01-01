import { api } from './api';
import type { CampaignItem, DraftDetail, DraftRow, EmailTemplateItem, FollowUpItem, ReplyItem, SentEmailItem } from '../types';

export const draftsService = {
  async list(): Promise<DraftRow[]> {
    const { data } = await api.get<{ drafts: DraftRow[] }>('/api/drafts');
    return data.drafts;
  },
  async get(contactId: string): Promise<DraftDetail> {
    const { data } = await api.get<DraftDetail>(`/api/drafts/${contactId}`);
    return data;
  },
  async save(payload: { contact_id: string; subject: string; body: string; resume_id: string | null; approve: boolean }) {
    const { data } = await api.post('/api/drafts', payload);
    return data;
  },
  async generateOne(contact_id: string, tone = 'professional') {
    const { data } = await api.post<{ ok: boolean; subject: string; body: string; source: string }>('/api/drafts/generate', { contact_id, tone });
    return data;
  },
  async generateBatch(contact_ids: string[], tone = 'professional') {
    const { data } = await api.post<{ ok: boolean; generated: number }>('/api/drafts/generate-batch', { contact_ids, tone });
    return data;
  },
  async approveBatch(contact_ids: string[], approve: boolean) {
    const { data } = await api.post<{ ok: boolean; approved: number; unapproved: number; missing_pdf: number; missing_draft: number; skipped_sent: number }>('/api/drafts/approve-batch', { contact_ids, approve });
    return data;
  },
  async applyAll(payload: { source_contact_id: string | null; subject: string; body: string; approve_eligible: boolean }) {
    const { data } = await api.post('/api/drafts/apply-all', payload);
    return data;
  },
};

export const emailsService = {
  async sendBatch(mode: 'selected' | 'all_unsent' | 'retry', contact_ids: string[] = []) {
    const { data } = await api.post<{ ok: boolean; sent: number; failed: number; skipped: number; results: Array<{ email: string; status: string; reason?: string }> }>('/api/send/batch', { mode, contact_ids });
    return data;
  },
  async history(params?: { status_filter?: string; q?: string }): Promise<SentEmailItem[]> {
    const { data } = await api.get<{ history: SentEmailItem[] }>('/api/history', { params });
    return data.history;
  },
  async campaigns(): Promise<CampaignItem[]> {
    const { data } = await api.get<{ campaigns: CampaignItem[] }>('/api/spa/campaigns');
    return data.campaigns;
  },
  async templates(): Promise<EmailTemplateItem[]> {
    const { data } = await api.get<{ templates: EmailTemplateItem[] }>('/api/spa/templates');
    return data.templates;
  },
  async createTemplate(payload: { name: string; subject: string; body: string; is_default: boolean }) {
    const { data } = await api.post('/api/spa/templates', payload);
    return data;
  },
  async updateTemplate(id: string, payload: { name: string; subject: string; body: string; is_default: boolean }) {
    const { data } = await api.put(`/api/spa/templates/${id}`, payload);
    return data;
  },
  async deleteTemplate(id: string) {
    const { data } = await api.delete(`/api/spa/templates/${id}`);
    return data;
  },
};

export const repliesService = {
  async list(category = 'All', q = '') {
    const { data } = await api.get<{ replies: ReplyItem[]; unread_total: number }>('/api/replies', { params: { category, q } });
    return data;
  },
  async detail(id: string): Promise<ReplyItem> {
    const { data } = await api.get<ReplyItem>(`/api/replies/${id}`);
    return data;
  },
  async setRead(id: string, is_read: boolean) {
    const { data } = await api.post(`/api/replies/${id}/read`, { is_read });
    return data;
  },
  async sync() {
    const { data } = await api.post<{ ok: boolean; messages_checked: number; replies_found: number; error?: string }>('/api/replies/sync');
    return data;
  },
};

export const followupsService = {
  async list(status_filter = 'All') {
    const { data } = await api.get<{
      followups: FollowUpItem[];
      settings: { followup_enabled: boolean; followup_delay_days: number };
      has_compose_scope: boolean;
      gmail_connected: boolean;
    }>('/api/followups', { params: { status_filter } });
    return data;
  },
  async run() {
    const { data } = await api.post<{ ok: boolean; checked: number; created: number; skipped_recent: number; skipped_replied: number; skipped_dup: number; cancelled: number; errors: number; error?: string }>('/api/followups/run');
    return data;
  },
  async regenerate(id: string) {
    const { data } = await api.post(`/api/followups/${id}/regenerate`);
    return data;
  },
  async dismiss(id: string) {
    const { data } = await api.post(`/api/followups/${id}/dismiss`);
    return data;
  },
  async saveSettings(followup_enabled: boolean, followup_delay_days: number) {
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
  async saveProfile(payload: Record<string, string>) {
    const { data } = await api.post('/api/profile', payload);
    return data;
  },
  async saveSettings(payload: {
    default_subject: string;
    daily_send_limit: number;
    batch_send_limit: number;
    send_delay_seconds: number;
    max_send_retries: number;
    notify_on_batch_complete: boolean;
    notify_on_failure: boolean;
  }) {
    const { data } = await api.post('/api/settings', payload);
    return data;
  },
};
