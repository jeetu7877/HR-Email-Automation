import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Send } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, SkeletonRows } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDateTime } from '../services/api';
import { contactsService } from '../services/contacts.service';
import { emailsService } from '../services/outreach.service';

export const CampaignsPage: React.FC = () => {
  const { session } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [selected, setSelected] = useState<string[]>([]);
  const [sending, setSending] = useState(false);
  const [lastResult, setLastResult] = useState<{ sent: number; failed: number; skipped: number; results: Array<{ email: string; status: string; reason?: string }> } | null>(null);

  const contactsQ = useQuery({ queryKey: ['contacts'], queryFn: () => contactsService.list() });
  const campsQ = useQuery({ queryKey: ['campaigns'], queryFn: emailsService.campaigns });

  const contacts = contactsQ.data?.contacts || [];
  const campaigns = campsQ.data || [];
  const canSend = Boolean(session?.gmail.connected && session?.gmail.has_send_scope);

  const sendBatch = async (mode: 'selected' | 'all_unsent' | 'retry') => {
    if (mode === 'selected' && !selected.length) return toast.show('Select approved contacts first', 'error');
    const lbl = mode === 'all_unsent' ? 'ALL approved unsent contacts' : mode === 'retry' ? 'ALL failed contacts' : `${selected.length} selected contact(s)`;
    if (!confirm(`Send individual emails to ${lbl} through your connected Gmail?`)) return;
    setSending(true);
    try {
      const r = await emailsService.sendBatch(mode, selected);
      setLastResult(r);
      toast.show(`Sent: ${r.sent}, Failed: ${r.failed}, Skipped: ${r.skipped}`, r.failed > 0 ? 'error' : 'success');
      qc.invalidateQueries({ queryKey: ['contacts'] });
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['history'] });
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Campaigns & Send Center"
        subtitle="Dispatch approved individual emails via your connected Gmail with permanent duplicate locking."
        actions={<Link to="/approvals"><Button size="sm">Review Approvals</Button></Link>}
      />

      {!canSend && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 flex items-center justify-between gap-2 flex-wrap">
          <span>{session?.gmail.connected ? 'Missing Gmail Send permission — reconnect Gmail and check Send email.' : 'Connect your Gmail account in Settings before sending campaigns.'}</span>
          <Link to="/settings"><Button size="sm" variant="dark">Gmail Settings</Button></Link>
        </div>
      )}

      {lastResult && (
        <Card className="border-indigo-200 bg-indigo-50/40 space-y-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge tone="green">Sent: {lastResult.sent}</Badge>
            <Badge tone="red">Failed: {lastResult.failed}</Badge>
            <Badge tone="amber">Skipped: {lastResult.skipped}</Badge>
          </div>
          <div className="max-h-40 overflow-y-auto divide-y divide-slate-200/70 text-xs">
            {lastResult.results.map((r, i) => (
              <div key={i} className="py-1 flex items-center justify-between gap-2">
                <span className="truncate">{r.email}</span>
                <span className="text-slate-500 shrink-0">{r.status}{r.reason ? ` — ${r.reason}` : ''}</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 flex-wrap">
            <Badge tone="indigo">Total: {contacts.length}</Badge>
            <Badge tone="green">Ready: {contacts.filter((c) => !c.already_sent && c.approved && c.resume_filename).length}</Badge>
            <Badge tone="amber">Unapproved: {contacts.filter((c) => !c.already_sent && !c.approved).length}</Badge>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <Button size="sm" disabled={!canSend || sending} onClick={() => sendBatch('retry')}>Retry Failed</Button>
            <Button size="sm" disabled={!canSend || sending} onClick={() => sendBatch('selected')}>Send Selected</Button>
            <Button size="sm" variant="primary" disabled={!canSend || sending} onClick={() => sendBatch('all_unsent')}>
              <Send className="h-3.5 w-3.5" /> {sending ? 'Sending…' : 'Send All Approved'}
            </Button>
          </div>
        </div>

        {contactsQ.isLoading ? (
          <SkeletonRows rows={4} />
        ) : contactsQ.isError ? (
          <ErrorState message={extractApiError(contactsQ.error)} onRetry={() => contactsQ.refetch()} />
        ) : !contacts.length ? (
          <EmptyState title="No contacts queued" />
        ) : (
          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-xs text-left min-w-[600px]">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="p-2.5 w-8"><input type="checkbox" onChange={(e) => setSelected(e.target.checked ? contacts.filter((c) => !c.already_sent && c.approved && c.resume_filename).map((c) => c.id) : [])} /></th>
                  <th className="p-2.5">Company</th>
                  <th className="p-2.5">HR Email</th>
                  <th className="p-2.5">Resume</th>
                  <th className="p-2.5">Approval</th>
                  <th className="p-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {contacts.map((c) => {
                  const disabled = c.already_sent || !c.approved || !c.resume_filename;
                  return (
                    <tr key={c.id}>
                      <td className="p-2.5"><input type="checkbox" disabled={disabled} checked={selected.includes(c.id)} onChange={(e) => setSelected((p) => (e.target.checked ? [...p, c.id] : p.filter((x) => x !== c.id)))} /></td>
                      <td className="p-2.5 font-semibold">{c.company_name}</td>
                      <td className="p-2.5 text-slate-600">{c.hr_email}</td>
                      <td className="p-2.5">{c.resume_filename ? <Badge tone="indigo">{c.resume_filename}</Badge> : <Badge tone="red">Missing</Badge>}</td>
                      <td className="p-2.5"><Badge tone={c.approved ? 'green' : 'amber'}>{c.approved ? 'Approved' : 'Pending'}</Badge></td>
                      <td className="p-2.5"><Badge tone={c.already_sent ? 'green' : c.status === 'Failed' ? 'red' : 'neutral'}>{c.already_sent ? 'Already Sent' : c.status}</Badge></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <h2 className="text-sm font-bold text-slate-900 mb-3">Campaign History</h2>
        {!campaigns.length ? (
          <EmptyState title="No campaigns run yet" />
        ) : (
          <div className="divide-y divide-slate-100 text-xs">
            {campaigns.map((camp) => (
              <div key={camp.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-slate-900">{camp.name}</div>
                  <div className="text-[11px] text-slate-500">{formatDateTime(camp.created_at)}</div>
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <Badge tone="green">Sent: {camp.sent_count}</Badge>
                  <Badge tone="red">Failed: {camp.failed_count}</Badge>
                  <Badge tone="amber">Skipped: {camp.skipped_count}</Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
