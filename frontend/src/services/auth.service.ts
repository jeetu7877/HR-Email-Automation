import { api, ensureCsrfCookie } from './api';
import type { SessionDevice, SessionPayload } from '../types';

export const authService = {
  async me(): Promise<SessionPayload> {
    const { data } = await api.get<SessionPayload>('/api/spa/me');
    return data;
  },
  async login(email: string, password: string): Promise<{ ok: boolean; session: SessionPayload }> {
    await ensureCsrfCookie();
    const { data } = await api.post('/api/spa/auth/login', { email, password });
    return data;
  },
  async signup(payload: { full_name: string; email: string; password: string; confirm_password: string }) {
    await ensureCsrfCookie();
    const { data } = await api.post<{
      ok: boolean;
      email: string;
      email_sent: boolean;
      delivery_status: string;
      cooldown_seconds: number;
      otp_expires_minutes: number;
      message: string;
    }>('/api/spa/auth/signup', payload);
    return data;
  },
  async logout() {
    await api.post('/api/spa/auth/logout');
  },
  async verifyEmail(token: string) {
    const { data } = await api.post<{ ok: boolean; message: string }>('/api/spa/auth/verify-email', { token });
    return data;
  },
  async verifyOtp(email: string, otp: string) {
    await ensureCsrfCookie();
    const { data } = await api.post<{ ok: boolean; message: string }>('/api/spa/auth/verify-otp', { email, otp });
    return data;
  },
  async resendVerification(email: string) {
    await ensureCsrfCookie();
    const { data } = await api.post<{
      ok: boolean;
      email_sent?: boolean | null;
      delivery_status?: string;
      cooldown_seconds?: number;
      message: string;
    }>('/api/spa/auth/resend-verification', { email });
    return data;
  },
  async forgotPassword(email: string) {
    await ensureCsrfCookie();
    const { data } = await api.post<{ ok: boolean; message: string }>('/api/spa/auth/forgot-password', { email });
    return data;
  },
  async resetPassword(token: string, new_password: string) {
    await ensureCsrfCookie();
    const { data } = await api.post<{ ok: boolean; message: string }>('/api/spa/auth/reset-password', { token, new_password });
    return data;
  },
  async sessions(): Promise<SessionDevice[]> {
    const { data } = await api.get<{ sessions: SessionDevice[] }>('/api/spa/account/sessions');
    return data.sessions;
  },
  async revokeSession(sessionId: string) {
    const { data } = await api.delete(`/api/account/sessions/${sessionId}`);
    return data;
  },
  async changePassword(current_password: string, new_password: string) {
    const { data } = await api.post('/api/account/password', { current_password, new_password });
    return data;
  },
  async disconnectGmail() {
    const { data } = await api.post('/api/gmail/disconnect');
    return data;
  },
  async toggleGmailSync(sync_enabled: boolean) {
    const { data } = await api.post('/api/gmail/sync-settings', { sync_enabled });
    return data;
  },
  async syncHistory() {
    const { data } = await api.get('/api/sync/history');
    return data;
  },
};
