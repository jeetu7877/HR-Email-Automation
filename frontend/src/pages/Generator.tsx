import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, Select, SkeletonRows, Textarea } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import { draftsService } from '../services/outreach.service';
import type { DraftDetail } from '../types';

export const GeneratorPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const [tone, setTone] = useState('professional');
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<DraftDetail | null>(null);
  const [subj, setSubj] = useState('');
  const [body, setBody] = useState('');

  const q = useQuery({ queryKey: ['drafts'], queryFn: draftsService.list });
  const rows = q.data || [];

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['drafts'] });
    qc.invalidateQueries({ queryKey: ['contacts'] });
  };

  const genBatch = async (selectedOnly: boolean) => {
    const ids = selectedOnly ? selected : [];
    if (selectedOnly && !ids.length) return toast.show('Select at least one contact first', 'error');
    setBusy(true);
    try {
      const r = await draftsService.generateBatch(ids, tone);
      toast.show(`Generated ${r.generated} unique company-specific email(s)`, 'success');
      invalidate();
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  const openPreview = async (contactId: string) => {
    try {
      const d = await draftsService.get(contactId);
      setEditing(d);
      setSubj(d.subject);
      setBody(d.body);
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    }
  };

  const saveModal = async (approve: boolean) => {
    if (!editing) return;
    try {
      await draftsService.save({
        contact_id: editing.contact.id,
        subject: subj,
        body,
        resume_id: editing.resume?.id || null,
        approve,
      });
      toast.show(approve ? 'Approved for sending!' : 'Draft saved!', 'success');
      setEditing(null);
      invalidate();
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Personalized Email Generator"
        subtitle="Generate unique, company-specific English emails grounded in your verified profile and resume PDF."
        actions={<Link to="/approvals"><Button size="sm" variant="dark">Go to Approvals &rarr;</Button></Link>}
      />

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Select value={tone} onChange={(e) => setTone(e.target.value)} className="w-40">
              <option value="professional">Professional</option>
              <option value="concise">Concise &amp; Direct</option>
              <option value="warm">Warm</option>
            </Select>
            <Button size="sm" disabled={busy} onClick={() => genBatch(true)}>Generate Selected</Button>
            <Button size="sm" variant="primary" disabled={busy} onClick={() => genBatch(false)}>
              <Sparkles className="h-3.5 w-3.5" /> {busy ? 'Generating…' : 'Generate All Unsent'}
            </Button>
          </div>
          {selected.length > 0 && (
            <Button
              size="sm"
              onClick={async () => {
                if (!confirm(`Approve ${selected.length} selected contact(s)? Unique text is preserved.`)) return;
                const r = await draftsService.approveBatch(selected, true);
                toast.show(`Approved ${r.approved} unique email(s)`, 'success');
                invalidate();
              }}
            >
              Approve Selected ({selected.length})
            </Button>
          )}
        </div>

        {q.isLoading ? (
          <SkeletonRows rows={5} />
        ) : q.isError ? (
          <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />
        ) : !rows.length ? (
          <EmptyState title="No contacts yet" description="Add HR contacts first to generate personalized emails." />
        ) : (
          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-xs text-left min-w-[600px]">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="p-2.5 w-8"><input type="checkbox" onChange={(e) => setSelected(e.target.checked ? rows.filter((x) => !x.already_sent).map((x) => x.contact_id) : [])} /></th>
                  <th className="p-2.5">Company</th>
                  <th className="p-2.5">HR Email</th>
                  <th className="p-2.5">Generated Subject</th>
                  <th className="p-2.5">Status</th>
                  <th className="p-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.contact_id} className="hover:bg-slate-50/60">
                    <td className="p-2.5">
                      <input type="checkbox" disabled={r.already_sent} checked={selected.includes(r.contact_id)} onChange={(e) => setSelected((p) => (e.target.checked ? [...p, r.contact_id] : p.filter((x) => x !== r.contact_id)))} />
                    </td>
                    <td className="p-2.5 font-semibold text-slate-900">{r.company_name}</td>
                    <td className="p-2.5 text-slate-600">{r.hr_email}</td>
                    <td className="p-2.5 max-w-[260px] truncate">{r.subject || <span className="text-slate-400">Not generated</span>}</td>
                    <td className="p-2.5">
                      <Badge tone={r.personalization_status === 'Approved' || r.personalization_status === 'Sent' ? 'green' : r.personalization_status === 'Generated' ? 'indigo' : 'amber'}>
                        {r.personalization_status}
                      </Badge>
                    </td>
                    <td className="p-2.5 text-right"><Button size="sm" onClick={() => openPreview(r.contact_id)}>Preview</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.contact.company_name || ''} subtitle={editing?.contact.hr_email} maxWidth="max-w-2xl">
        <div className="space-y-3">
          <Input label="Subject" value={subj} onChange={(e) => setSubj(e.target.value)} />
          <Textarea label="Email Body" rows={10} value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              size="sm"
              onClick={async () => {
                if (!editing) return;
                const r = await draftsService.generateOne(editing.contact.id, tone);
                setSubj(r.subject);
                setBody(r.body);
                toast.show(`Regenerated (${r.source})`, 'success');
              }}
            >
              Regenerate
            </Button>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => saveModal(false)}>Save Draft</Button>
              <Button size="sm" variant="primary" disabled={!editing?.resume} onClick={() => saveModal(true)}>Approve Email</Button>
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
};
