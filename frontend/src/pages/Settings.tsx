import React, { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Badge, Button, Card, Input, PageHeader, Textarea } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDateTime } from '../services/api';
import { authService } from '../services/auth.service';
import { analyticsService } from '../services/outreach.service';

export const SettingsPage: React.FC = () => {
  const { session, refresh } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();

  const [profile, setProfile] = useState({
    full_name: '', phone: '', institution: '', degree: '', branch: '', graduation_year: '', cgpa: '',
    skills: '', projects: '', linkedin_url: '', github_url: '', leetcode_url: '', signature: '',
  });
  const [sendSet, setSendSet] = useState({
    default_subject: '', daily_send_limit: 20, batch_send_limit: 10, send_delay_seconds: 6,
    max_send_retries: 2, notify_on_batch_complete: true, notify_on_failure: true,
  });
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '' });

  const sessQ = useQuery({ queryKey: ['sessions'], queryFn: authService.sessions });

  useEffect(() => {
    if (session) {
      setProfile({ ...profile, ...session.profile });
      setSendSet({
        default_subject: session.settings.default_subject,
        daily_send_limit: session.settings.daily_send_limit,
        batch_send_limit: session.settings.batch_send_limit,
        send_delay_seconds: session.settings.send_delay_seconds,
        max_send_retries: session.settings.max_send_retries,
        notify_on_batch_complete: session.settings.notify_on_batch_complete,
        notify_on_failure: session.settings.notify_on_failure,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.user.id]);

  const g = session?.gmail;

  return (
    <div className="space-y-4">
      <PageHeader title="Settings" subtitle="Manage your Gmail connection, sender profile, outreach limits, and security." />

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Gmail OAuth 2.0 Integration</h2>
            <p className="text-xs text-slate-500">{g?.connected ? `Connected as ${g.email}` : 'Not connected yet — connect your personal Gmail.'}</p>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <Badge tone={g?.has_send_scope ? 'green' : 'red'}>Send</Badge>
            <Badge tone={g?.has_compose_scope ? 'green' : 'amber'}>Drafts</Badge>
            <Badge tone={g?.has_readonly_scope ? 'green' : 'amber'}>Replies</Badge>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <a href={`/integrations/gmail/connect?email=${encodeURIComponent(g?.email || session?.user.email || '')}`}>
            <Button size="sm" variant="primary">{g?.connected ? 'Reconnect Gmail' : 'Connect Gmail'}</Button>
          </a>
          {g?.connected && (
            <Button size="sm" variant="danger" onClick={async () => { if (!confirm('Disconnect Gmail?')) return; await authService.disconnectGmail(); await refresh(); toast.show('Gmail disconnected', 'success'); }}>
              Disconnect
            </Button>
          )}
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <h2 className="text-sm font-bold text-slate-900 mb-3">Sender Profile &amp; Signature</h2>
          <form
            className="space-y-2.5"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await analyticsService.saveProfile(profile);
                await refresh();
                toast.show('Profile saved', 'success');
              } catch (err) { toast.show(extractApiError(err), 'error'); }
            }}
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <Input label="Full Name" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
              <Input label="Institution" value={profile.institution} onChange={(e) => setProfile({ ...profile, institution: e.target.value })} />
              <Input label="LinkedIn URL" value={profile.linkedin_url} onChange={(e) => setProfile({ ...profile, linkedin_url: e.target.value })} />
              <Input label="GitHub URL" value={profile.github_url} onChange={(e) => setProfile({ ...profile, github_url: e.target.value })} />
            </div>
            <Textarea label="Key Skills" rows={2} value={profile.skills} onChange={(e) => setProfile({ ...profile, skills: e.target.value })} />
            <Textarea label="Projects" rows={2} value={profile.projects} onChange={(e) => setProfile({ ...profile, projects: e.target.value })} />
            <Textarea label="Email Signature" rows={2} value={profile.signature} onChange={(e) => setProfile({ ...profile, signature: e.target.value })} />
            <Button type="submit" size="sm" variant="primary">Save Profile</Button>
          </form>
        </Card>

        <div className="space-y-4">
          <Card>
            <h2 className="text-sm font-bold text-slate-900 mb-3">Sending Preferences ({session?.plan.name})</h2>
            <form
              className="space-y-2.5"
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await analyticsService.saveSettings(sendSet);
                  await refresh();
                  toast.show('Sending preferences updated', 'success');
                } catch (err) { toast.show(extractApiError(err), 'error'); }
              }}
            >
              <Input label="Default Subject" value={sendSet.default_subject} onChange={(e) => setSendSet({ ...sendSet, default_subject: e.target.value })} />
              <div className="grid grid-cols-2 gap-2.5">
                <Input label="Daily Limit" type="number" value={sendSet.daily_send_limit} onChange={(e) => setSendSet({ ...sendSet, daily_send_limit: Number(e.target.value) })} />
                <Input label="Delay (seconds)" type="number" value={sendSet.send_delay_seconds} onChange={(e) => setSendSet({ ...sendSet, send_delay_seconds: Number(e.target.value) })} />
                <Input label="Batch Size" type="number" value={sendSet.batch_send_limit} onChange={(e) => setSendSet({ ...sendSet, batch_send_limit: Number(e.target.value) })} />
                <Input label="Max Retries" type="number" min={0} max={3} value={sendSet.max_send_retries} onChange={(e) => setSendSet({ ...sendSet, max_send_retries: Number(e.target.value) })} />
              </div>
              <Button type="submit" size="sm" variant="dark">Save Preferences</Button>
            </form>
          </Card>

          <Card>
            <h2 className="text-sm font-bold text-slate-900 mb-3">Change Password</h2>
            <form
              className="space-y-2.5"
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await authService.changePassword(pwForm.current_password, pwForm.new_password);
                  setPwForm({ current_password: '', new_password: '' });
                  toast.show('Password updated; other sessions revoked', 'success');
                  qc.invalidateQueries({ queryKey: ['sessions'] });
                } catch (err) { toast.show(extractApiError(err), 'error'); }
              }}
            >
              <Input label="Current Password" type="password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} />
              <Input label="New Password (min 8 chars)" type="password" minLength={8} value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} required />
              <Button type="submit" size="sm">Update Password</Button>
            </form>
          </Card>
        </div>
      </div>

      <Card>
        <h2 className="text-sm font-bold text-slate-900 mb-2">Active Sessions</h2>
        <div className="divide-y divide-slate-100 text-xs">
          {(sessQ.data || []).map((s) => (
            <div key={s.id} className="py-2 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-semibold text-slate-900 truncate">{s.ip_address || 'Unknown IP'} {s.is_current && <Badge tone="green">Current</Badge>}</div>
                <div className="text-[11px] text-slate-500 truncate">{s.user_agent} • {formatDateTime(s.created_at)}</div>
              </div>
              {!s.is_current && (
                <Button size="sm" variant="danger" onClick={async () => { await authService.revokeSession(s.id); qc.invalidateQueries({ queryKey: ['sessions'] }); }}>
                  Revoke
                </Button>
              )}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
};
