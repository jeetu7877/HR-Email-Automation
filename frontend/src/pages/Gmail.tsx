import React, { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { Mail, RefreshCw, ShieldCheck, Unplug } from 'lucide-react';
import { Badge, Button, Card, Input, PageHeader } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDateTime } from '../services/api';
import { authService } from '../services/auth.service';
import { repliesService } from '../services/outreach.service';

export const GmailPage: React.FC = () => {
  const { session, refresh } = useAuth();
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const toast = useToast();
  const [gmailHint, setGmailHint] = useState('');
  const [syncing, setSyncing] = useState(false);

  const syncQ = useQuery({
    queryKey: ['sync-history'],
    queryFn: authService.syncHistory,
    enabled: Boolean(session?.gmail.connected),
  });

  useEffect(() => {
    if (session) {
      setGmailHint(session.gmail.email || session.user.email || '');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.user.id, session?.gmail.email]);

  const g = session?.gmail;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Gmail Integration"
        subtitle="Connect your personal Gmail via Google OAuth 2.0. Tokens are Fernet-encrypted and isolated strictly to your account."
        actions={
          <Badge tone={g?.connected ? 'green' : 'amber'}>
            {g?.connected ? 'Connected' : 'Not Connected'}
          </Badge>
        }
      />

      {params.get('error') && (
        <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-2.5 text-xs text-red-800 break-words">
          {params.get('error')}
        </div>
      )}
      {params.get('msg') && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs text-emerald-800 break-words">
          {params.get('msg')}
        </div>
      )}

      <Card className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <div className="h-10 w-10 rounded-xl bg-[#EEF2FF] text-[#5638F5] flex items-center justify-center shrink-0">
              <Mail className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-slate-900">
                {g?.connected ? 'Connected Gmail Account' : 'Connect Your Personal Gmail'}
              </h2>
              <p className="text-xs text-slate-500 mt-0.5 break-all">
                {g?.connected
                  ? g.email
                  : 'Emails are dispatched strictly from your own Gmail account — never from anyone else.'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <Badge tone={g?.has_send_scope ? 'green' : 'red'}>Send</Badge>
            <Badge tone={g?.has_compose_scope ? 'green' : 'amber'}>Drafts</Badge>
            <Badge tone={g?.has_readonly_scope ? 'green' : 'amber'}>Replies</Badge>
          </div>
        </div>

        {!session?.features.google_oauth_enabled ? (
          <div className="rounded-lg bg-amber-50 border border-amber-200 px-3.5 py-2.5 text-xs text-amber-900 leading-relaxed">
            <strong>Google OAuth is not configured on this server yet.</strong> Add <code>GOOGLE_CLIENT_ID</code> and{' '}
            <code>GOOGLE_CLIENT_SECRET</code> to your server environment variables and redeploy. Authorized redirect URI:
            <br />
            <code className="break-all">{`${window.location.origin}/integrations/gmail/callback`}</code>
          </div>
        ) : (
          <div className="flex flex-col sm:flex-row sm:items-end gap-2.5">
            <div className="flex-1 max-w-sm">
              <Input
                label="Your Gmail Address"
                type="email"
                value={gmailHint}
                onChange={(e) => setGmailHint(e.target.value)}
                placeholder="you@gmail.com"
              />
            </div>
            <a
              href={`/integrations/gmail/connect?email=${encodeURIComponent(
                gmailHint || g?.email || session?.user.email || ''
              )}`}
            >
              <Button size="md" variant="primary">
                {g?.connected ? 'Reconnect Gmail' : 'Connect Gmail with Google →'}
              </Button>
            </a>
          </div>
        )}

        {g?.connected && (
          <div className="flex items-center gap-2 flex-wrap pt-1 border-t border-slate-100">
            <Button
              size="sm"
              variant="dark"
              disabled={!g.has_readonly_scope || syncing}
              onClick={async () => {
                setSyncing(true);
                try {
                  const r = await repliesService.sync();
                  toast.show(
                    r.ok
                      ? `Synced! Checked ${r.messages_checked}, found ${r.replies_found} new repl${
                          r.replies_found === 1 ? 'y' : 'ies'
                        }`
                      : r.error || 'Sync failed',
                    r.ok ? 'success' : 'error'
                  );
                  qc.invalidateQueries({ queryKey: ['sync-history'] });
                  await refresh();
                } catch (e) {
                  toast.show(extractApiError(e), 'error');
                } finally {
                  setSyncing(false);
                }
              }}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing…' : 'Sync Replies Now'}
            </Button>
            <Button
              size="sm"
              onClick={async () => {
                try {
                  await authService.toggleGmailSync(!g.sync_enabled);
                  await refresh();
                  qc.invalidateQueries({ queryKey: ['sync-history'] });
                  toast.show(g.sync_enabled ? 'Auto-sync paused' : 'Auto-sync enabled', 'success');
                } catch (e) {
                  toast.show(extractApiError(e), 'error');
                }
              }}
            >
              {g.sync_enabled ? 'Pause Auto-Sync' : 'Enable Auto-Sync'}
            </Button>
            <Button
              size="sm"
              variant="danger"
              onClick={async () => {
                if (!confirm('Disconnect Gmail? You can reconnect anytime.')) return;
                await authService.disconnectGmail();
                await refresh();
                toast.show('Gmail disconnected', 'success');
              }}
            >
              <Unplug className="h-3.5 w-3.5" /> Disconnect
            </Button>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <Card className="p-4 space-y-1">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Security</div>
          <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-emerald-600" /> Fernet Encrypted
          </div>
          <p className="text-[11.5px] text-slate-500">OAuth refresh tokens are encrypted at rest and never shared across users.</p>
        </Card>
        <Card className="p-4 space-y-1">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Auto Reply Sync</div>
          <div className="text-sm font-bold text-slate-900">
            {g?.connected ? (g.sync_enabled ? 'Enabled' : 'Paused') : 'Inactive'}
          </div>
          <p className="text-[11.5px] text-slate-500">
            Last sync: {syncQ.data?.last_synced_at ? formatDateTime(syncQ.data.last_synced_at) : 'Never yet'}
          </p>
        </Card>
        <Card className="p-4 space-y-1">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Related Pages</div>
          <div className="flex flex-wrap gap-2 pt-1">
            <Link to="/replies" className="text-xs font-semibold text-[#5638F5] hover:underline">HR Replies →</Link>
            <Link to="/follow-ups" className="text-xs font-semibold text-[#5638F5] hover:underline">Follow-up Drafts →</Link>
            <Link to="/settings" className="text-xs font-semibold text-slate-600 hover:underline">Account Settings →</Link>
          </div>
        </Card>
      </div>

      {g?.connected && (
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">Gmail Sync History</h2>
            <span className="text-[11px] text-slate-500">
              Last sync: {syncQ.data?.last_synced_at ? formatDateTime(syncQ.data.last_synced_at) : 'Never yet'}
            </span>
          </div>
          {syncQ.data?.last_sync_error && (
            <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700 break-words">
              {syncQ.data.last_sync_error}
            </div>
          )}
          {(syncQ.data?.runs || []).length ? (
            <div className="overflow-x-auto border border-slate-200 rounded-lg">
              <table className="w-full text-[11.5px] text-left min-w-[520px]">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="p-2.5">Type</th>
                    <th className="p-2.5">Status</th>
                    <th className="p-2.5">Checked</th>
                    <th className="p-2.5">Replies</th>
                    <th className="p-2.5">Time</th>
                    <th className="p-2.5">Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(syncQ.data?.runs || []).map((run: any) => (
                    <tr key={run.id}>
                      <td className="p-2.5 capitalize">{run.sync_type}</td>
                      <td className="p-2.5">
                        <Badge tone={run.status === 'success' ? 'green' : 'red'}>{run.status}</Badge>
                      </td>
                      <td className="p-2.5">{run.messages_checked}</td>
                      <td className="p-2.5">{run.replies_found}</td>
                      <td className="p-2.5 text-slate-500 whitespace-nowrap">{formatDateTime(run.started_at)}</td>
                      <td className="p-2.5 text-red-600 max-w-[200px] truncate">{run.error_message || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-xs text-slate-500">No synchronization runs recorded yet.</div>
          )}
        </Card>
      )}
    </div>
  );
};
