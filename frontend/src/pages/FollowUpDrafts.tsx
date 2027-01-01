import React, { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Modal, PageHeader, SkeletonRows } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDate } from '../services/api';
import { followupsService } from '../services/outreach.service';
import type { FollowUpItem } from '../types';

export const FollowUpDraftsPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const [filter, setFilter] = useState('All');
  const [enabled, setEnabled] = useState(true);
  const [days, setDays] = useState(5);
  const [running, setRunning] = useState(false);
  const [preview, setPreview] = useState<FollowUpItem | null>(null);

  const q = useQuery({ queryKey: ['followups', filter], queryFn: () => followupsService.list(filter) });

  useEffect(() => {
    if (q.data?.settings) {
      setEnabled(q.data.settings.followup_enabled);
      setDays(q.data.settings.followup_delay_days);
    }
  }, [q.data]);

  const items = q.data?.followups || [];

  const runNow = async () => {
    setRunning(true);
    try {
      const r = await followupsService.run();
      toast.show(`Created ${r.created} draft(s), skipped ${r.skipped_replied} replied / ${r.skipped_dup} duplicates`, r.errors > 0 ? 'error' : 'success');
      qc.invalidateQueries({ queryKey: ['followups'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Follow-up Drafts"
        subtitle="Creates polite Gmail reply drafts for unreplied emails. Never sends automatically."
        actions={
          <Button size="sm" variant="primary" disabled={running} onClick={runNow}>
            <RefreshCw className={`h-3.5 w-3.5 ${running ? 'animate-spin' : ''}`} /> {running ? 'Checking…' : 'Check & Generate Now'}
          </Button>
        }
      />

      {q.data && q.data.gmail_connected && !q.data.has_compose_scope && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          Reconnect Gmail in <strong>Settings</strong> and check <em>"Manage drafts and send email"</em> to save follow-ups directly inside Gmail Drafts.
        </div>
      )}

      <Card className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="text-xs font-bold text-slate-900">Daily Follow-up Automation</div>
          <div className="text-[11px] text-slate-500">Auto-cancels drafts immediately when an HR reply arrives.</div>
        </div>
        <div className="flex items-center gap-2.5 flex-wrap">
          <label className="text-xs text-slate-700 flex items-center gap-1.5">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} /> Enabled
          </label>
          <label className="text-xs text-slate-700 flex items-center gap-1.5">
            Wait
            <input type="number" min={1} max={90} value={days} onChange={(e) => setDays(Number(e.target.value) || 5)} className="w-16 h-8 px-2 rounded-md border border-slate-200 text-xs" />
            days
          </label>
          <Button
            size="sm"
            variant="dark"
            onClick={async () => {
              await followupsService.saveSettings(enabled, days);
              toast.show('Follow-up settings saved', 'success');
            }}
          >
            Save
          </Button>
        </div>
      </Card>

      <Card className="space-y-3">
        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
          {[
            ['All', 'All'],
            ['draft_created', 'Draft Ready'],
            ['cancelled_replied', 'Cancelled (Replied)'],
            ['not_needed', 'Not Needed'],
            ['error', 'Errors'],
          ].map(([k, lbl]) => (
            <Button key={k} size="sm" variant={filter === k ? 'primary' : 'default'} onClick={() => setFilter(k)}>{lbl}</Button>
          ))}
        </div>

        {q.isLoading ? (
          <SkeletonRows rows={4} />
        ) : q.isError ? (
          <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />
        ) : !items.length ? (
          <EmptyState title="No follow-up drafts yet" description="Unreplied emails older than your waiting period appear here." />
        ) : (
          <div className="space-y-2">
            {items.map((f) => (
              <div key={f.id} className="rounded-lg border border-slate-200 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-bold text-slate-900">{f.company_name}</span>
                    <span className="text-[11px] text-slate-500 break-all">{f.hr_email}</span>
                    <Badge tone={f.status === 'draft_created' ? 'green' : f.status === 'cancelled_replied' ? 'indigo' : f.status === 'error' ? 'red' : 'amber'}>
                      {f.status === 'draft_created' ? 'Draft Ready' : f.status === 'cancelled_replied' ? 'Replied' : f.status === 'not_needed' ? 'Not Needed' : 'Error'}
                    </Badge>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Sent {formatDate(f.original_sent_at)} • <strong>{f.days_without_reply} days</strong> without reply
                  </div>
                  {f.error_message && <div className="text-[11px] text-red-600 mt-0.5">{f.error_message}</div>}
                </div>
                <div className="flex items-center gap-1.5 flex-wrap shrink-0">
                  <Button size="sm" onClick={() => setPreview(f)}>Preview</Button>
                  {f.status === 'draft_created' && (
                    <a href={f.gmail_open_url} target="_blank" rel="noreferrer">
                      <Button size="sm" variant="primary"><ExternalLink className="h-3 w-3" /> Open Draft</Button>
                    </a>
                  )}
                  {(f.status === 'draft_created' || f.status === 'error') && (
                    <>
                      <Button size="sm" onClick={async () => { try { await followupsService.regenerate(f.id); toast.show('Draft regenerated', 'success'); qc.invalidateQueries({ queryKey: ['followups'] }); } catch (e) { toast.show(extractApiError(e), 'error'); } }}>Regenerate</Button>
                      <Button size="sm" variant="danger" onClick={async () => { if (!confirm('Mark as not needed and remove unsent draft?')) return; await followupsService.dismiss(f.id); toast.show('Dismissed', 'success'); qc.invalidateQueries({ queryKey: ['followups'] }); }}>Not Needed</Button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={!!preview} onClose={() => setPreview(null)} title={preview?.subject || ''} subtitle={`To: ${preview?.hr_email} • ${preview?.company_name}`} maxWidth="max-w-xl">
        <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed bg-slate-50 border border-slate-200 rounded-lg p-3">{preview?.body}</pre>
      </Modal>
    </div>
  );
};
