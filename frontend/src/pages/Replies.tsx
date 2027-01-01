import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, SkeletonRows } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatDateTime } from '../services/api';
import { repliesService } from '../services/outreach.service';
import type { ReplyItem } from '../types';

const CATEGORIES = ['All', 'Unread', 'Interested', 'Interview Scheduled', 'Resume Requested', 'Rejected', 'Other'];

export const RepliesPage: React.FC = () => {
  const { session, refresh: refreshAuth } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [filter, setFilter] = useState('All');
  const [q, setQ] = useState('');
  const [syncing, setSyncing] = useState(false);
  const [openReply, setOpenReply] = useState<ReplyItem | null>(null);

  const listQ = useQuery({ queryKey: ['replies', filter, q], queryFn: () => repliesService.list(filter, q) });
  const replies = listQ.data?.replies || [];
  const canRead = Boolean(session?.gmail.connected && session?.gmail.has_readonly_scope);

  const syncNow = async () => {
    setSyncing(true);
    try {
      const r = await repliesService.sync();
      toast.show(r.ok ? `Checked ${r.messages_checked} msgs, found ${r.replies_found} new repl${r.replies_found === 1 ? 'y' : 'ies'}` : r.error || 'Sync failed', r.ok ? 'success' : 'error');
      qc.invalidateQueries({ queryKey: ['replies'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      void refreshAuth();
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    } finally {
      setSyncing(false);
    }
  };

  const viewOne = async (id: string) => {
    try {
      const d = await repliesService.detail(id);
      setOpenReply(d);
      qc.invalidateQueries({ queryKey: ['replies'] });
      void refreshAuth();
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="HR Replies"
        subtitle="Real replies synced from your Gmail inbox matched by threadId, In-Reply-To, References, and sender."
        actions={
          <Button size="sm" variant="primary" disabled={!canRead || syncing} onClick={syncNow}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} /> {syncing ? 'Syncing…' : 'Sync Now'}
          </Button>
        }
      />

      {!canRead && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          Missing Gmail Read permission. Go to <strong>Settings → Reconnect Gmail</strong> and check the read-email permission box.
        </div>
      )}

      <Card className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {CATEGORIES.map((c) => (
              <Button key={c} size="sm" variant={filter === c ? 'primary' : 'default'} onClick={() => setFilter(c)}>{c}</Button>
            ))}
          </div>
          <div className="w-full sm:w-60"><Input placeholder="Search company, HR, reply…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        </div>

        {listQ.isLoading ? (
          <SkeletonRows rows={5} />
        ) : listQ.isError ? (
          <ErrorState message={extractApiError(listQ.error)} onRetry={() => listQ.refetch()} />
        ) : !replies.length ? (
          <EmptyState title="No replies matched this filter" description="Real incoming HR replies will appear automatically after sync." />
        ) : (
          <div className="divide-y divide-slate-100">
            {replies.map((r) => (
              <div key={r.id} className={`py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 ${!r.is_read ? 'bg-indigo-50/30 -mx-4 px-4' : ''}`}>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    {!r.is_read && <span className="h-2 w-2 rounded-full bg-indigo-600 shrink-0" />}
                    <span className="text-xs font-bold text-slate-900">{r.company_name}</span>
                    <span className="text-[11px] text-slate-500 break-all">{r.hr_email}</span>
                    <Badge tone={r.category === 'Interview Scheduled' ? 'green' : r.category === 'Rejected' ? 'red' : 'indigo'}>{r.category}</Badge>
                  </div>
                  <div className="text-xs text-slate-700 mt-0.5 line-clamp-1">{r.summary || r.subject}</div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[11px] text-slate-400">{formatDateTime(r.received_at)}</span>
                  <Button size="sm" onClick={() => viewOne(r.id)}>Open</Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={!!openReply} onClose={() => setOpenReply(null)} title={openReply?.company_name || ''} subtitle={`${openReply?.hr_email} • matched via ${openReply?.matched_by}`} maxWidth="max-w-2xl">
        {openReply && (
          <div className="space-y-3 text-xs">
            <div className="rounded-lg bg-indigo-50 border border-indigo-200 p-2.5 text-indigo-900">
              <strong>{openReply.category}:</strong> {openReply.summary}
            </div>
            <div>
              <div className="font-semibold text-slate-700 mb-1">HR's Reply</div>
              <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed bg-white border border-slate-200 rounded-lg p-3 max-h-60 overflow-y-auto">
                {openReply.reply_body}
              </pre>
            </div>
            <details className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
              <summary className="cursor-pointer font-semibold text-slate-600">View Original Sent Email</summary>
              <div className="mt-2 font-semibold">{openReply.original_subject}</div>
              <pre className="whitespace-pre-wrap font-sans text-[12px] text-slate-600 mt-1 max-h-40 overflow-y-auto">{openReply.original_body}</pre>
            </details>
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <a href={openReply.gmail_url} target="_blank" rel="noreferrer">
                <Button size="sm" variant="primary"><ExternalLink className="h-3.5 w-3.5" /> Open in Gmail</Button>
              </a>
              <Button
                size="sm"
                onClick={async () => {
                  await repliesService.setRead(openReply.id, false);
                  setOpenReply(null);
                  qc.invalidateQueries({ queryKey: ['replies'] });
                  void refreshAuth();
                }}
              >
                Mark Unread
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
