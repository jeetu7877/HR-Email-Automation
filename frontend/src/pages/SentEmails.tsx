import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, SkeletonRows } from '../components/common/UI';
import { extractApiError, formatDateTime } from '../services/api';
import { emailsService } from '../services/outreach.service';
import type { SentEmailItem } from '../types';

export const SentEmailsPage: React.FC = () => {
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [detail, setDetail] = useState<SentEmailItem | null>(null);

  const histQ = useQuery({
    queryKey: ['history', statusFilter, q],
    queryFn: () => emailsService.history({ status_filter: statusFilter, q }),
  });
  const items = histQ.data || [];

  return (
    <div className="space-y-4">
      <PageHeader title="Sent Emails" subtitle="Permanent audit log of every individual email dispatched via your Gmail." />
      <Card className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div className="flex items-center gap-1.5">
            {['All', 'Sent', 'Failed'].map((st) => (
              <Button key={st} size="sm" variant={statusFilter === st ? 'primary' : 'default'} onClick={() => setStatusFilter(st)}>{st}</Button>
            ))}
          </div>
          <div className="w-full sm:w-64"><Input placeholder="Search company or email…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        </div>

        {histQ.isLoading ? (
          <SkeletonRows rows={5} />
        ) : histQ.isError ? (
          <ErrorState message={extractApiError(histQ.error)} onRetry={() => histQ.refetch()} />
        ) : !items.length ? (
          <EmptyState title="No sent emails yet" />
        ) : (
          <div className="divide-y divide-slate-100">
            {items.map((h) => (
              <div key={h.id} className="py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-bold text-slate-900">{h.company_name}</span>
                    <span className="text-[11px] text-slate-500 break-all">{h.recipient_email}</span>
                    <Badge tone={h.status === 'Sent' ? 'green' : 'red'}>{h.status}</Badge>
                  </div>
                  <div className="text-xs text-slate-700 truncate mt-0.5">{h.subject}</div>
                  {h.error_message && <div className="text-[11px] text-red-600 mt-0.5 break-words">{h.error_message}</div>}
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[11px] text-slate-400">{formatDateTime(h.sent_at)}</span>
                  <Button size="sm" onClick={() => setDetail(h)}>View</Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail?.subject || ''} subtitle={`To: ${detail?.recipient_email} • ${detail?.company_name}`} maxWidth="max-w-2xl">
        <div className="space-y-3 text-xs">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge tone={detail?.status === 'Sent' ? 'green' : 'red'}>{detail?.status}</Badge>
            {detail?.resume_filename && <Badge tone="indigo">Attachment: {detail.resume_filename}</Badge>}
            <span className="text-slate-400">{formatDateTime(detail?.sent_at)}</span>
          </div>
          <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed bg-slate-50 border border-slate-200 rounded-lg p-3 max-h-80 overflow-y-auto">
            {detail?.body}
          </pre>
        </div>
      </Modal>
    </div>
  );
};
