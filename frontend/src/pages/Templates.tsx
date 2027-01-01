import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2 } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Input, Modal, PageHeader, SkeletonRows, Textarea } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import { emailsService } from '../services/outreach.service';
import type { EmailTemplateItem } from '../types';

export const TemplatesPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['templates'], queryFn: emailsService.templates });
  const items = q.data || [];

  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<EmailTemplateItem | null>(null);
  const [form, setForm] = useState({ name: '', subject: '', body: '', is_default: false });

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editing) await emailsService.updateTemplate(editing.id, form);
      else await emailsService.createTemplate(form);
      toast.show('Template saved', 'success');
      setOpen(false);
      qc.invalidateQueries({ queryKey: ['templates'] });
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Email Templates"
        subtitle="Reusable outreach templates supporting {company_name}, {hr_name}, {job_role}, {sender_name}, and profile links."
        actions={
          <Button size="sm" variant="primary" onClick={() => { setEditing(null); setForm({ name: '', subject: '', body: '', is_default: false }); setOpen(true); }}>
            <Plus className="h-3.5 w-3.5" /> New Template
          </Button>
        }
      />

      {q.isLoading ? (
        <SkeletonRows rows={3} />
      ) : !items.length ? (
        <EmptyState title="No templates saved yet" description="Create reusable templates for cold outreach, referrals, or follow-ups." />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {items.map((t) => (
            <Card key={t.id} className="space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-sm font-bold text-slate-900 truncate">{t.name}</div>
                  <div className="text-xs text-slate-500 truncate">{t.subject}</div>
                </div>
                {t.is_default && <Badge tone="green">Default</Badge>}
              </div>
              <pre className="whitespace-pre-wrap font-sans text-[11.5px] text-slate-600 bg-slate-50 border border-slate-100 rounded-lg p-2.5 line-clamp-4">{t.body}</pre>
              <div className="flex items-center justify-end gap-1.5">
                <Button size="sm" onClick={() => { setEditing(t); setForm({ name: t.name, subject: t.subject, body: t.body, is_default: t.is_default }); setOpen(true); }}>Edit</Button>
                <Button size="sm" variant="danger" onClick={async () => { if (confirm('Delete template?')) { await emailsService.deleteTemplate(t.id); qc.invalidateQueries({ queryKey: ['templates'] }); } }}>
                  <Trash2 className="h-3 w-3" />
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Edit Template' : 'New Template'} maxWidth="max-w-xl">
        <form onSubmit={save} className="space-y-3">
          <Input label="Template Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <Input label="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required />
          <Textarea label="Body" rows={8} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} required />
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={form.is_default} onChange={(e) => setForm({ ...form, is_default: e.target.checked })} /> Set as default master template
          </label>
          <div className="flex justify-end gap-2">
            <Button onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary">Save Template</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
