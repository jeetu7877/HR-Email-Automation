import React, { useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Eye, RefreshCw, Star, Trash2, Upload } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Input, PageHeader, SkeletonRows } from '../components/common/UI';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatBytes, formatDate } from '../services/api';
import { resumesService } from '../services/contacts.service';

export const ResumesPage: React.FC = () => {
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const replaceRef = useRef<HTMLInputElement>(null);
  const [replacingId, setReplacingId] = useState<string | null>(null);
  const [label, setLabel] = useState('');
  const [category, setCategory] = useState('General');
  const [setDefault, setSetDefault] = useState(true);

  const q = useQuery({ queryKey: ['resumes'], queryFn: resumesService.list });
  const resumes = q.data || [];

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      await resumesService.upload(f, label || f.name.replace(/\.pdf$/i, ''), category, setDefault);
      setLabel('');
      toast.show('Resume uploaded securely', 'success');
      qc.invalidateQueries({ queryKey: ['resumes'] });
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    } finally {
      e.target.value = '';
    }
  };

  const handleReplaceFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f || !replacingId) return;
    try {
      await resumesService.replace(replacingId, f);
      toast.show('Resume PDF replaced — all contact assignments preserved!', 'success');
      qc.invalidateQueries({ queryKey: ['resumes'] });
      qc.invalidateQueries({ queryKey: ['contacts'] });
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    } finally {
      setReplacingId(null);
      e.target.value = '';
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Resume Library" subtitle="Private encrypted PDF resumes attached individually to outreach emails." />

      <input ref={replaceRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleReplaceFile} />

      <Card className="space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end">
          <Input label="Label" placeholder="e.g. General Resume" value={label} onChange={(e) => setLabel(e.target.value)} />
          <Input label="Category" placeholder="General / Backend / etc." value={category} onChange={(e) => setCategory(e.target.value)} />
          <div className="flex items-center gap-2">
            <label className="text-xs text-slate-600 flex items-center gap-1.5 whitespace-nowrap">
              <input type="checkbox" checked={setDefault} onChange={(e) => setSetDefault(e.target.checked)} /> Default
            </label>
            <input ref={fileRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleUpload} />
            <Button variant="primary" className="flex-1" onClick={() => fileRef.current?.click()}><Upload className="h-3.5 w-3.5" /> Upload PDF</Button>
          </div>
        </div>
      </Card>

      {q.isLoading ? (
        <SkeletonRows rows={3} />
      ) : q.isError ? (
        <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />
      ) : !resumes.length ? (
        <EmptyState title="No resumes uploaded yet" description="Upload a PDF to attach to your personalized outreach emails." />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {resumes.map((r) => (
            <Card key={r.id} className="flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-slate-900 truncate">{r.label}</div>
                    <div className="text-[11px] text-slate-500 truncate">{r.filename}</div>
                  </div>
                  {r.is_default && <Badge tone="green">Default</Badge>}
                </div>
                <div className="mt-2 flex items-center gap-2 flex-wrap text-[11px] text-slate-500">
                  <span>{formatBytes(r.file_size)}</span>
                  <span>•</span>
                  <span>{formatDate(r.uploaded_at)}</span>
                  <span>•</span>
                  <span>{r.assigned_count} assigned</span>
                </div>
              </div>
              <div className="flex items-center gap-1.5 flex-wrap">
                <a href={`/api/resumes/${r.id}/preview`} target="_blank" rel="noreferrer"><Button size="sm"><Eye className="h-3 w-3" /> Preview</Button></a>
                <a href={`/api/resumes/${r.id}/download`}><Button size="sm"><Download className="h-3 w-3" /> Download</Button></a>
                <Button size="sm" onClick={() => { setReplacingId(r.id); replaceRef.current?.click(); }}>
                  <RefreshCw className="h-3 w-3" /> Replace PDF
                </Button>
                {!r.is_default && (
                  <Button size="sm" onClick={async () => { await resumesService.setDefault(r.id); qc.invalidateQueries({ queryKey: ['resumes'] }); }}>
                    <Star className="h-3 w-3" /> Default
                  </Button>
                )}
                <Button size="sm" variant="danger" onClick={async () => { if (confirm('Delete resume?')) { await resumesService.remove(r.id); qc.invalidateQueries({ queryKey: ['resumes'] }); } }}>
                  <Trash2 className="h-3 w-3" />
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
