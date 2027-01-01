import React, { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Mail, User } from 'lucide-react';
import { Badge, Button, Card, Input, PageHeader } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDateTime } from '../services/api';
import { authService } from '../services/auth.service';
import { analyticsService } from '../services/outreach.service';

export const SettingsPage: React.FC = () => {
  const { session, refresh } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();

  const [sendSet, setSendSet] = useState({
    default_subject: '',
    daily_send_limit: 20,
    batch_send_limit: 10,
    send_delay_seconds: 6,
    max_send_retries: 2,
    notify_on_batch_complete: true,
    notify_on_failure: true,
  });
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '' });

  const sessQ = useQuery({ queryKey: ['sessions'], queryFn: authService.sessions });

  useEffect(() => {
    if (session) {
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

  return (
    <div className="space-y-4">
      <PageHeader
        title="Account Settings"
        subtitle="Configure sending limits, default outreach subject, password security, and active login sessions."
      />

      {/* Quick navigation cards to separate Gmail & Profile pages */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Link to="/gmail" className="block">
          <Card className="p-4 flex items-center justify-between gap-3 hover:border-[#5638F5]/50 transition">
            <div className="flex items-center gap-3 min-w-0">
              <div className="h-9 w-9 rounded-lg bg-[#EEF2FF] text-[#5638F5] flex items-center justify-center shrink-0">
                <Mail className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <div className="text-sm font-bold text-slate-900">Gmail Integration</div>
                <div className="text-[11.5px] text-slate-500 truncate">
                  {session?.gmail.connected ? `Connected: ${session.gmail.email}` : 'Connect your personal Gmail'}
                </div>
              </div>
            </div>
            <Badge tone={session?.gmail.connected ? 'green' : 'amber'}>
              {session?.gmail.connected ? 'Connected' : 'Setup'}
            </Badge>
          </Card>
        </Link>

        <Link to="/profile" className="block">
          <Card className="p-4 flex items-center justify-between gap-3 hover:border-[#5638F5]/50 transition">
            <div className="flex items-center gap-3 min-w-0">
              <div className="h-9 w-9 rounded-lg bg-teal-50 text-teal-700 flex items-center justify-center shrink-0">
                <User className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <div className="text-sm font-bold text-slate-900">Profile &amp; Signature</div>
                <div className="text-[11.5px] text-slate-500 truncate">
                  {session?.profile.full_name || session?.user.email}
                </div>
              </div>
            </div>
            <span className="text-xs font-semibold text-[#5638F5] shrink-0">Open →</span>
          </Card>
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <h2 className="text-sm font-bold text-slate-900 mb-3">
            Sending Preferences ({session?.plan.name})
          </h2>
          <form
            className="space-y-3"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await analyticsService.saveSettings(sendSet);
                await refresh();
                toast.show('Sending preferences updated', 'success');
              } catch (err) {
                toast.show(extractApiError(err), 'error');
              }
            }}
          >
            <Input
              label="Default Subject"
              value={sendSet.default_subject}
              onChange={(e) => setSendSet({ ...sendSet, default_subject: e.target.value })}
            />
            <div className="grid grid-cols-2 gap-2.5">
              <Input
                label="Daily Limit"
                type="number"
                value={sendSet.daily_send_limit}
                onChange={(e) => setSendSet({ ...sendSet, daily_send_limit: Number(e.target.value) })}
              />
              <Input
                label="Delay (seconds)"
                type="number"
                value={sendSet.send_delay_seconds}
                onChange={(e) => setSendSet({ ...sendSet, send_delay_seconds: Number(e.target.value) })}
              />
              <Input
                label="Batch Size"
                type="number"
                value={sendSet.batch_send_limit}
                onChange={(e) => setSendSet({ ...sendSet, batch_send_limit: Number(e.target.value) })}
              />
              <Input
                label="Max Retries"
                type="number"
                min={0}
                max={3}
                value={sendSet.max_send_retries}
                onChange={(e) => setSendSet({ ...sendSet, max_send_retries: Number(e.target.value) })}
              />
            </div>
            <div className="space-y-1.5 pt-1 text-xs text-slate-700">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={sendSet.notify_on_batch_complete}
                  onChange={(e) => setSendSet({ ...sendSet, notify_on_batch_complete: e.target.checked })}
                />
                Notify when batch sending completes
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={sendSet.notify_on_failure}
                  onChange={(e) => setSendSet({ ...sendSet, notify_on_failure: e.target.checked })}
                />
                Notify when an email fails to send
              </label>
            </div>
            <Button type="submit" size="sm" variant="dark">
              Save Preferences
            </Button>
          </form>
        </Card>

        <Card>
          <h2 className="text-sm font-bold text-slate-900 mb-3">Change Password</h2>
          <form
            className="space-y-3"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await authService.changePassword(pwForm.current_password, pwForm.new_password);
                setPwForm({ current_password: '', new_password: '' });
                toast.show('Password updated; other sessions revoked', 'success');
                qc.invalidateQueries({ queryKey: ['sessions'] });
              } catch (err) {
                toast.show(extractApiError(err), 'error');
              }
            }}
          >
            <Input
              label="Current Password"
              type="password"
              value={pwForm.current_password}
              onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
            />
            <Input
              label="New Password (min 8 chars)"
              type="password"
              minLength={8}
              value={pwForm.new_password}
              onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
              required
            />
            <Button type="submit" size="sm" variant="primary">
              Update Password
            </Button>
          </form>
        </Card>
      </div>

      <Card>
        <h2 className="text-sm font-bold text-slate-900 mb-2">Active Sessions</h2>
        <div className="divide-y divide-slate-100 text-xs">
          {(sessQ.data || []).map((s) => (
            <div key={s.id} className="py-2.5 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-semibold text-slate-900 truncate flex items-center gap-1.5">
                  <span>{s.ip_address || 'Unknown IP'}</span>
                  {s.is_current && <Badge tone="green">Current</Badge>}
                </div>
                <div className="text-[11px] text-slate-500 truncate">
                  {s.user_agent} • {formatDateTime(s.created_at)}
                </div>
              </div>
              {!s.is_current && (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={async () => {
                    await authService.revokeSession(s.id);
                    qc.invalidateQueries({ queryKey: ['sessions'] });
                  }}
                >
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
