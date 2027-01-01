import React, { useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Badge, Button, Card, EmptyState, ErrorState, Input, PageHeader, SkeletonRows } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError, formatBytes } from '../services/api';
import { resumesService } from '../services/contacts.service';

export const ResumesPage: React.FC = () => {
  const { session } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const replaceRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [replacingId, setReplacingId] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [label, setLabel] = useState('');
  const [category, setCategory] = useState('General');
  const [setDefault, setSetDefault] = useState(false);
  const [uploading, setUploading] = useState(false);

  const q = useQuery({ queryKey: ['resumes'], queryFn: resumesService.list });
  const resumes = q.data || [];

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return toast.show('Please choose a PDF file first', 'error');
    setUploading(true);
    try {
      await resumesService.upload(selectedFile, label || selectedFile.name.replace(/\.pdf$/i, ''), category, setDefault);
      setLabel('');
      setCategory('General');
      setSelectedFile(null);
      setSetDefault(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
      toast.show('Resume uploaded securely', 'success');
      qc.invalidateQueries({ queryKey: ['resumes'] });
    } catch (err) {
      toast.show(extractApiError(err), 'error');
    } finally {
      setUploading(false);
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
      <PageHeader
        title="Resume Manager"
        subtitle={`Private Fernet-encrypted PDF vault. Zero public permanent URLs (${session?.plan.name || 'Free'} limit: ${session?.plan.max_resumes ?? 3}).`}
      />

      <input ref={replaceRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleReplaceFile} />

      <Card>
        <h2 className="text-[14.5px] font-bold text-slate-900 mb-3">Upload New Resume PDF</h2>
        <form onSubmit={handleUpload} className="space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            <Input
              label="Label"
              placeholder="e.g. Full Stack Resume"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
            <Input
              label="Category / Role"
              placeholder="General"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            />
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[11.5px] font-semibold text-slate-700">PDF File (max 20 MB)</label>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="w-full h-9 px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-700 file:mr-2 file:py-0.5 file:px-2 file:rounded file:border file:border-slate-300 file:bg-slate-50 file:text-[11px] file:font-medium file:text-slate-700"
              />
            </div>
          </div>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
            <label className="text-xs text-slate-700 flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={setDefault} onChange={(e) => setSetDefault(e.target.checked)} />
              Set as default resume for new contacts
            </label>
            <Button type="submit" variant="primary" disabled={uploading} className="bg-[#5638F5] hover:bg-[#492CE0]">
              {uploading ? 'Uploading…' : 'Upload Encrypted PDF'}
            </Button>
          </div>
        </form>
      </Card>

      <Card className="space-y-3">
        <h2 className="text-[14.5px] font-bold text-slate-900">Your Private Resumes</h2>
        {q.isLoading ? (
          <SkeletonRows rows={3} />
        ) : q.isError ? (
          <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />
        ) : !resumes.length ? (
          <EmptyState title="No resumes uploaded yet" description="Upload a PDF above to attach to your personalized outreach emails." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {resumes.map((r) => (
              <div key={r.id} className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[13px] font-bold text-slate-900 truncate">{r.label}</div>
                    <div className="text-[11.5px] text-slate-500 mt-0.5 truncate">
                      {r.filename} &bull; {formatBytes(r.file_size)}
                    </div>
                  </div>
                  {r.is_default && <Badge tone="green">Default</Badge>}
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <a href={`/api/resumes/${r.id}/preview`} target="_blank" rel="noreferrer"><Button size="sm">Preview</Button></a>
                  <a href={`/api/resumes/${r.id}/download`}><Button size="sm">Download</Button></a>
                  <Button size="sm" onClick={() => { setReplacingId(r.id); replaceRef.current?.click(); }}>Replace PDF</Button>
                  {!r.is_default && (
                    <Button size="sm" onClick={async () => { await resumesService.setDefault(r.id); qc.invalidateQueries({ queryKey: ['resumes'] }); }}>
                      Set Default
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={async () => {
                      if (confirm('Delete resume?')) {
                        await resumesService.remove(r.id);
                        qc.invalidateQueries({ queryKey: ['resumes'] });
                      }
                    }}
                  >
                    Delete
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
