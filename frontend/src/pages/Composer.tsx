import React, { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Input, PageHeader, Select, Textarea } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatBytes } from '../services/api';
import { contactsService, resumesService } from '../services/contacts.service';
import { draftsService } from '../services/outreach.service';

export const ComposerPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const contactsQ = useQuery({ queryKey: ['contacts'], queryFn: () => contactsService.list() });
  const resumesQ = useQuery({ queryKey: ['resumes'], queryFn: resumesService.list });

  const unsent = (contactsQ.data?.contacts || []).filter((c) => !c.already_sent);
  const resumes = resumesQ.data || [];

  const [contactId, setContactId] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [resumeId, setResumeId] = useState('');
  const [approved, setApproved] = useState(false);

  useEffect(() => {
    if (!contactId && unsent.length) setContactId(unsent[0].id);
  }, [unsent, contactId]);

  useEffect(() => {
    if (!contactId) return;
    draftsService
      .get(contactId)
      .then((d) => {
        setSubject(d.subject || '');
        setBody(d.body || '');
        setResumeId(d.resume?.id || '');
        setApproved(d.approved);
      })
      .catch((e) => toast.show(extractApiError(e), 'error'));
  }, [contactId]);

  const activeContact = unsent.find((c) => c.id === contactId);

  const save = async (approve: boolean) => {
    if (!contactId) return;
    try {
      await draftsService.save({ contact_id: contactId, subject, body, resume_id: resumeId || null, approve });
      setApproved(approve);
      toast.show(approve ? 'Approved this contact!' : 'Draft saved!', 'success');
      qc.invalidateQueries({ queryKey: ['drafts'] });
      qc.invalidateQueries({ queryKey: ['contacts'] });
    } catch (e) {
      toast.show(extractApiError(e), 'error');
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Email Composer"
        subtitle="Edit and personalize individual outreach emails (never CC/BCC)."
        actions={<Link to="/approvals"><Button size="sm">Review All Approvals</Button></Link>}
      />

      {!unsent.length ? (
        <EmptyState title="No unsent contacts available" description="Add contacts on HR Contacts first." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[300px_minmax(0,1fr)] gap-4 items-start">
          <Card className="space-y-3">
            <Select label="Select HR Contact" value={contactId} onChange={(e) => setContactId(e.target.value)}>
              {unsent.map((c) => (
                <option key={c.id} value={c.id}>{c.company_name} — {c.hr_email}</option>
              ))}
            </Select>
            {activeContact && (
              <div className="text-xs text-slate-600 space-y-1 break-all">
                <div><strong>Company:</strong> {activeContact.company_name}</div>
                <div><strong>To:</strong> {activeContact.hr_email}</div>
                <div className="pt-1"><Badge tone={approved ? 'green' : 'amber'}>{approved ? 'Approved' : 'Draft / Pending'}</Badge></div>
              </div>
            )}
            <Select label="Attached Resume PDF" value={resumeId} onChange={(e) => setResumeId(e.target.value)}>
              <option value="">None (required before approval)</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>{r.filename} ({formatBytes(r.file_size)})</option>
              ))}
            </Select>
            <Button
              variant="dark"
              className="w-full"
              onClick={async () => {
                if (!contactId) return;
                try {
                  const r = await draftsService.generateOne(contactId);
                  setSubject(r.subject);
                  setBody(r.body);
                  toast.show(`Generated (${r.source})`, 'success');
                } catch (e) {
                  toast.show(extractApiError(e), 'error');
                }
              }}
            >
              <Sparkles className="h-3.5 w-3.5" /> Generate Personalized Draft
            </Button>
          </Card>

          <Card className="space-y-3">
            <Input label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
            <Textarea label="Email Body" rows={12} value={body} onChange={(e) => setBody(e.target.value)} />
            <div className="flex flex-wrap justify-end gap-2">
              <Button size="sm" onClick={() => save(false)}>Save Draft</Button>
              <Button size="sm" variant="primary" disabled={!resumeId} onClick={() => save(true)}>Approve This Contact</Button>
            </div>
            <div className="border-t border-dashed border-slate-200 pt-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <span className="text-[11px] text-amber-800">
                <strong>Master template warning:</strong> applying below overwrites all unsent emails with this single text. Use <Link to="/approvals" className="underline font-semibold">Approvals</Link> to keep unique emails.
              </span>
              <Button
                size="sm"
                onClick={async () => {
                  if (!confirm('Overwrite ALL unsent emails with this single master template?')) return;
                  try {
                    const r = await draftsService.applyAll({ source_contact_id: contactId, subject, body, approve_eligible: false });
                    toast.show(`Applied master template to ${r.updated} contact(s)`, 'success');
                    qc.invalidateQueries({ queryKey: ['drafts'] });
                  } catch (e) {
                    toast.show(extractApiError(e), 'error');
                  }
                }}
              >
                Apply Same Template to All
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
};
