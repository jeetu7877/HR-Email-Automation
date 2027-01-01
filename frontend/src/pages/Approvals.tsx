import React, { useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, SkeletonRows, Textarea } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import { draftsService } from '../services/outreach.service';
import type { DraftDetail } from '../types';

export const ApprovalsPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const [filter, setFilter] = useState<'all' | 'needs_approval' | 'approved' | 'missing_draft' | 'missing_pdf'>('all');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const [review, setReview] = useState<DraftDetail | null>(null);
  const [subj, setSubj] = useState('');
  const [body, setBody] = useState('');

  const q = useQuery({ queryKey: ['drafts'], queryFn: draftsService.list });
  const unsent = useMemo(() => (q.data || []).filter((r) => !r.already_sent), [q.data]);

  const filtered = useMemo(() => {
    let rows = unsent;
    if (filter === 'needs_approval') rows = rows.filter((r) => !r.approved && r.ready_to_approve);
    else if (filter === 'approved') rows = rows.filter((r) => r.approved);
    else if (filter === 'missing_draft') rows = rows.filter((r) => !r.has_draft);
    else if (filter === 'missing_pdf') rows = rows.filter((r) => !r.resume_filename);
    if (search.trim()) {
      const s = search.trim().toLowerCase();
      rows = rows.filter((r) => r.company_name.toLowerCase().includes(s) || r.hr_email.toLowerCase().includes(s) || r.subject.toLowerCase().includes(s));
    }
    return rows;
  }, [unsent, filter, search]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['drafts'] });
    qc.invalidateQueries({ queryKey: ['contacts'] });
  };

  const bulkApprove = async (approve: boolean, selectedOnly: boolean) => {
    const ids = selectedOnly ? selected : [];
    if (selectedOnly && !ids.length) return toast.show('Select at least one contact first', 'error');
    const msg = approve
      ? `${selectedOnly ? `Approve ${ids.length} selected contact(s)` : 'Approve ALL ready unsent contacts'}?\n\nEach contact keeps its OWN unique email — nothing is overwritten.`
      : `Unapprove ${ids.length} selected contact(s)?`;
    if (!confirm(msg)) return;
    try {
      const r = await draftsService.approveBatch(ids, approve);
      toast.show(approve ? `Approved ${r.approved} unique email(s)` : `Unapproved ${r.unapproved} email(s)`, 'success');
      setSelected([]);
      invalidate();
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    }
  };

  const openReview = async (cid: string) => {
    const d = await draftsService.get(cid);
    setReview(d);
    setSubj(d.subject);
    setBody(d.body);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Email Approvals"
        subtitle="Approve each HR contact's own unique email without ever overwriting or flattening drafts."
        actions={
          <>
            <Link to="/generator"><Button size="sm">AI Generator</Button></Link>
            <Link to="/campaigns"><Button size="sm" variant="dark">Go to Campaigns &rarr;</Button></Link>
          </>
        }
      />

      <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
        <Badge tone="indigo">Unsent: {unsent.length}</Badge>
        <Badge tone="amber">Needs Approval: {unsent.filter((r) => !r.approved && r.ready_to_approve).length}</Badge>
        <Badge tone="green">Approved: {unsent.filter((r) => r.approved).length}</Badge>
        <Badge tone="red">Missing PDF: {unsent.filter((r) => !r.resume_filename).length}</Badge>
      </div>

      <Card className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {[
              ['all', 'All'],
              ['needs_approval', 'Needs Approval'],
              ['approved', 'Approved'],
              ['missing_draft', 'No Draft'],
              ['missing_pdf', 'No PDF'],
            ].map(([k, lbl]) => (
              <Button key={k} size="sm" variant={filter === k ? 'primary' : 'default'} onClick={() => setFilter(k as typeof filter)}>
                {lbl}
              </Button>
            ))}
          </div>
          <div className="w-full sm:w-60">
            <Input placeholder="Search company, email, subject…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
        </div>

        <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-slate-600"><strong>{selected.length}</strong> selected • Preserves unique text per company</span>
          <div className="flex items-center gap-1.5 flex-wrap">
            <Button size="sm" onClick={() => bulkApprove(false, true)}>Unapprove</Button>
            <Button size="sm" variant="dark" onClick={() => bulkApprove(true, true)}>Approve Selected</Button>
            <Button size="sm" variant="primary" onClick={() => bulkApprove(true, false)}>Approve All Ready</Button>
          </div>
        </div>

        {q.isLoading ? (
          <SkeletonRows rows={5} />
        ) : q.isError ? (
          <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />
        ) : !filtered.length ? (
          <EmptyState title="No contacts match this filter" />
        ) : (
          <div className="space-y-2">
            {filtered.map((r) => (
              <div key={r.contact_id} className="rounded-lg border border-slate-200 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-start gap-2.5 min-w-0 flex-1">
                  <input
                    type="checkbox"
                    className="mt-1 shrink-0"
                    checked={selected.includes(r.contact_id)}
                    onChange={(e) => setSelected((p) => (e.target.checked ? [...p, r.contact_id] : p.filter((x) => x !== r.contact_id)))}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-bold text-slate-900">{r.company_name}</span>
                      <span className="text-[11px] text-slate-500 break-all">{r.hr_email}</span>
                      <Badge tone={r.approved ? 'green' : !r.resume_filename ? 'red' : 'amber'}>
                        {r.approved ? 'Approved' : !r.has_draft ? 'No Draft' : !r.resume_filename ? 'No PDF' : 'Needs Approval'}
                      </Badge>
                    </div>
                    {r.has_draft && (
                      <>
                        <div className="text-xs font-medium text-slate-800 mt-1 truncate">{r.subject}</div>
                        <div className="text-[11px] text-slate-500 line-clamp-1">{r.body_preview}</div>
                      </>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <Button size="sm" onClick={() => openReview(r.contact_id)}>Review</Button>
                  {r.approved ? (
                    <Button size="sm" variant="danger" onClick={() => draftsService.approveBatch([r.contact_id], false).then(invalidate)}>Unapprove</Button>
                  ) : (
                    <Button size="sm" variant="primary" disabled={!r.ready_to_approve} onClick={() => draftsService.approveBatch([r.contact_id], true).then(invalidate)}>Approve</Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={!!review} onClose={() => setReview(null)} title={review?.contact.company_name || ''} subtitle={review?.contact.hr_email} maxWidth="max-w-2xl">
        <div className="space-y-3">
          <Input label="Subject (Only This Contact)" value={subj} onChange={(e) => setSubj(e.target.value)} />
          <Textarea label="Body (Only This Contact)" rows={10} value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button size="sm" onClick={async () => { if (!review) return; await draftsService.save({ contact_id: review.contact.id, subject: subj, body, resume_id: review.resume?.id || null, approve: false }); setReview(null); invalidate(); }}>Save Only</Button>
            <Button size="sm" variant="primary" disabled={!review?.resume} onClick={async () => { if (!review) return; await draftsService.save({ contact_id: review.contact.id, subject: subj, body, resume_id: review.resume?.id || null, approve: true }); setReview(null); invalidate(); }}>Approve This Email</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
