import React, { useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Plus, Trash2, Upload } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, Select, SkeletonRows, Textarea } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import { contactsService, resumesService } from '../services/contacts.service';
import type { HRContact } from '../types';

const emptyForm = {
  company_name: '',
  hr_name: '',
  hr_email: '',
  company_website: '',
  job_role: '',
  job_description: '',
  notes: '',
  resume_id: '',
};

export const ContactsPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [selected, setSelected] = useState<string[]>([]);
  const [assignResId, setAssignResId] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<HRContact | null>(null);
  const [form, setForm] = useState(emptyForm);

  const contactsQ = useQuery({
    queryKey: ['contacts', q, statusFilter],
    queryFn: () => contactsService.list({ q, status_filter: statusFilter }),
  });
  const resumesQ = useQuery({ queryKey: ['resumes'], queryFn: resumesService.list });

  const contacts = contactsQ.data?.contacts || [];
  const resumes = resumesQ.data || [];

  const allChecked = useMemo(() => contacts.length > 0 && selected.length === contacts.length, [contacts.length, selected.length]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['contacts'] });
    qc.invalidateQueries({ queryKey: ['dashboard'] });
  };

  const openAdd = () => {
    setEditing(null);
    setForm(emptyForm);
    setModalOpen(true);
  };
  const openEdit = (c: HRContact) => {
    setEditing(c);
    setForm({
      company_name: c.company_name,
      hr_name: c.hr_name,
      hr_email: c.hr_email,
      company_website: c.company_website,
      job_role: c.job_role,
      job_description: c.job_description,
      notes: c.notes,
      resume_id: c.resume_id || '',
    });
    setModalOpen(true);
  };

  const saveContact = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload = { ...form, resume_id: form.resume_id || null };
      if (editing) {
        await contactsService.update(editing.id, payload);
        toast.show('Contact updated', 'success');
      } else {
        await contactsService.create(payload);
        toast.show('Contact added', 'success');
      }
      setModalOpen(false);
      invalidate();
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const r = await contactsService.importFile(f);
      toast.show(`Imported ${r.added ?? r.imported ?? 0} contact(s)`, 'success');
      invalidate();
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    } finally {
      e.target.value = '';
    }
  };

  const bulkDel = async () => {
    if (!selected.length || !confirm(`Delete ${selected.length} selected contact(s)?`)) return;
    try {
      await contactsService.bulkDelete(selected);
      setSelected([]);
      toast.show('Deleted selected contacts', 'success');
      invalidate();
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    }
  };

  const delAll = async () => {
    if (!confirm('Delete ALL HR contacts? Sent email history stays protected.')) return;
    try {
      await contactsService.deleteAll();
      setSelected([]);
      toast.show('All contacts deleted', 'success');
      invalidate();
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    }
  };

  const bulkAssign = async () => {
    if (!selected.length || !assignResId) return toast.show('Select contacts and a resume first', 'error');
    try {
      await contactsService.bulkAssignResume(selected, assignResId, false);
      toast.show('Resume assigned to selected contacts', 'success');
      invalidate();
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    }
  };

  const tone = (st: string) => (st === 'Sent' || st === 'Approved' || st === 'HR Replied' ? 'green' : st === 'Failed' ? 'red' : 'amber');

  return (
    <div className="space-y-4">
      <PageHeader
        title="HR Contacts"
        subtitle="Manage companies, recruiters, CSV/Excel/PDF imports, and attached resume PDFs."
        actions={
          <>
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls,.pdf" className="hidden" onChange={handleImport} />
            <Button size="sm" onClick={() => fileRef.current?.click()}><Upload className="h-3.5 w-3.5" /> Import</Button>
            <a href={contactsService.exportUrl()}><Button size="sm"><Download className="h-3.5 w-3.5" /> Export</Button></a>
            <Button size="sm" variant="primary" onClick={openAdd}><Plus className="h-3.5 w-3.5" /> Add Contact</Button>
          </>
        }
      />

      <Card className="space-y-3">
        <div className="flex flex-col sm:flex-row gap-2 sm:items-center sm:justify-between">
          <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {['All', 'Pending', 'Draft', 'Approved', 'Sent', 'HR Replied', 'Failed'].map((st) => (
              <Button key={st} size="sm" variant={statusFilter === st ? 'primary' : 'default'} onClick={() => setStatusFilter(st)}>
                {st}
              </Button>
            ))}
          </div>
          <div className="w-full sm:w-64">
            <Input placeholder="Search company or email…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </div>

        <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-slate-600"><strong>{selected.length}</strong> selected</span>
            <select
              value={assignResId}
              onChange={(e) => setAssignResId(e.target.value)}
              className="h-7 rounded-md border border-slate-200 bg-white text-[11.5px] px-2"
            >
              <option value="">Assign resume…</option>
              {resumes.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}
            </select>
            <Button size="sm" onClick={bulkAssign}>Assign</Button>
          </div>
          <div className="flex items-center gap-1.5">
            {selected.length > 0 && <Button size="sm" variant="danger" onClick={bulkDel}><Trash2 className="h-3 w-3" /> Delete Selected</Button>}
            {contacts.length > 0 && <Button size="sm" variant="danger" onClick={delAll}>Delete All</Button>}
          </div>
        </div>

        {contactsQ.isLoading ? (
          <SkeletonRows rows={6} />
        ) : contactsQ.isError ? (
          <ErrorState message={extractApiError(contactsQ.error)} onRetry={() => contactsQ.refetch()} />
        ) : !contacts.length ? (
          <EmptyState title="No contacts found" description="Add manually or import CSV, Excel, or PDF lists." action={<Button variant="primary" size="sm" onClick={openAdd}>Add First Contact</Button>} />
        ) : (
          <>
            {/* Desktop Table */}
            <div className="hidden md:block overflow-x-auto border border-slate-200 rounded-lg">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="p-2.5 w-8"><input type="checkbox" checked={allChecked} onChange={(e) => setSelected(e.target.checked ? contacts.map((c) => c.id) : [])} /></th>
                    <th className="p-2.5">Company</th>
                    <th className="p-2.5">HR Email</th>
                    <th className="p-2.5">Resume</th>
                    <th className="p-2.5">Status</th>
                    <th className="p-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {contacts.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50/70">
                      <td className="p-2.5">
                        <input
                          type="checkbox"
                          checked={selected.includes(c.id)}
                          onChange={(e) => setSelected((p) => (e.target.checked ? [...p, c.id] : p.filter((x) => x !== c.id)))}
                        />
                      </td>
                      <td className="p-2.5 font-semibold text-slate-900">
                        {c.company_name}
                        {c.job_role && <div className="text-[11px] font-normal text-slate-500">{c.job_role}</div>}
                      </td>
                      <td className="p-2.5 text-slate-600">{c.hr_email}</td>
                      <td className="p-2.5">{c.resume_filename ? <Badge tone="indigo">{c.resume_filename}</Badge> : <Badge tone="red">Missing</Badge>}</td>
                      <td className="p-2.5"><Badge tone={tone(c.status)}>{c.status}</Badge></td>
                      <td className="p-2.5 text-right space-x-1.5 whitespace-nowrap">
                        <Button size="sm" onClick={() => openEdit(c)}>Edit</Button>
                        <Button size="sm" variant="danger" onClick={async () => { if (confirm('Delete contact?')) { await contactsService.remove(c.id); invalidate(); } }}>Delete</Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile Cards */}
            <div className="md:hidden space-y-2">
              {contacts.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-200 p-3 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2 min-w-0">
                      <input
                        type="checkbox"
                        className="mt-1"
                        checked={selected.includes(c.id)}
                        onChange={(e) => setSelected((p) => (e.target.checked ? [...p, c.id] : p.filter((x) => x !== c.id)))}
                      />
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-slate-900 break-words">{c.company_name}</div>
                        <div className="text-[11px] text-slate-500 break-all">{c.hr_email}</div>
                      </div>
                    </div>
                    <Badge tone={tone(c.status)}>{c.status}</Badge>
                  </div>
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    {c.resume_filename ? <Badge tone="indigo">{c.resume_filename}</Badge> : <Badge tone="red">No PDF</Badge>}
                    <div className="flex items-center gap-1.5">
                      <Button size="sm" onClick={() => openEdit(c)}>Edit</Button>
                      <Button size="sm" variant="danger" onClick={async () => { if (confirm('Delete contact?')) { await contactsService.remove(c.id); invalidate(); } }}>Delete</Button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </Card>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit HR Contact' : 'Add HR Contact'}>
        <form onSubmit={saveContact} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Company Name *" value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} required />
            <Input label="HR Email *" type="email" value={form.hr_email} onChange={(e) => setForm({ ...form, hr_email: e.target.value })} required />
            <Input label="HR Name" value={form.hr_name} onChange={(e) => setForm({ ...form, hr_name: e.target.value })} />
            <Input label="Target Role / Context" value={form.job_role} onChange={(e) => setForm({ ...form, job_role: e.target.value })} />
            <Input label="Company Website" value={form.company_website} onChange={(e) => setForm({ ...form, company_website: e.target.value })} placeholder="https://…" />
            <Select label="Assigned Resume PDF" value={form.resume_id} onChange={(e) => setForm({ ...form, resume_id: e.target.value })}>
              <option value="">Default / None</option>
              {resumes.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}
            </Select>
          </div>
          <Textarea label="Context / Notes for Personalization" rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary">{editing ? 'Save Changes' : 'Add Contact'}</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
