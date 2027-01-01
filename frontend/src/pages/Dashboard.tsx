import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertCircle, CheckCircle2, Clock, Mail, MessageSquare, Send, Users } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, SkeletonRows } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { analyticsService } from '../services/outreach.service';
import { extractApiError, formatDateTime } from '../services/api';

export const DashboardPage: React.FC = () => {
  const { session } = useAuth();
  const dashQ = useQuery({ queryKey: ['dashboard'], queryFn: analyticsService.dashboard });
  const anaQ = useQuery({ queryKey: ['analytics'], queryFn: analyticsService.overview });

  if (dashQ.isLoading) {
    return (
      <div className="space-y-4">
        <PageHeader title="Dashboard" subtitle="Loading your live outreach metrics…" />
        <SkeletonRows rows={6} />
      </div>
    );
  }
  if (dashQ.isError) return <ErrorState message={extractApiError(dashQ.error)} onRetry={() => dashQ.refetch()} />;

  const { stats, recent_emails, recent_replies, pending_followups } = dashQ.data;
  const daily = anaQ.data?.daily || [];

  const kpis = [
    { label: 'Total Sent', val: stats.sent, sub: `${stats.success_rate}% delivery ok`, icon: Send, tone: 'text-indigo-600 bg-indigo-50' },
    { label: 'HR Replies', val: stats.replies, sub: `${stats.unread_replies} unread • ${stats.reply_rate}% rate`, icon: MessageSquare, tone: 'text-emerald-600 bg-emerald-50' },
    { label: 'Follow-up Drafts', val: stats.followup_drafts, sub: 'Ready in Gmail Drafts', icon: Clock, tone: 'text-amber-600 bg-amber-50' },
    { label: 'Failed Emails', val: stats.failed, sub: `${stats.pending} pending contacts`, icon: AlertCircle, tone: 'text-red-600 bg-red-50' },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title={`Welcome back${session?.profile.full_name ? `, ${session.profile.full_name.split(' ')[0]}` : ''}`}
        subtitle="Real-time metrics across your outreach campaigns, Gmail replies, and follow-up drafts."
        actions={
          <>
            <Link to="/contacts"><Button size="sm"><Users className="h-3.5 w-3.5" /> Contacts</Button></Link>
            <Link to="/campaigns"><Button size="sm" variant="primary"><Send className="h-3.5 w-3.5" /> Send Center</Button></Link>
          </>
        }
      />

      {!session?.gmail.connected && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-center justify-between gap-3 flex-wrap">
          <span><strong>Connect Gmail</strong> to send personalized emails, detect replies, and create follow-up drafts.</span>
          <Link to="/settings"><Button size="sm" variant="dark">Connect Gmail</Button></Link>
        </div>
      )}

      {stats.unread_replies > 0 && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900 flex items-center justify-between gap-3 flex-wrap">
          <span><strong>{stats.unread_replies} unread HR repl{stats.unread_replies === 1 ? 'y' : 'ies'}</strong> waiting in your inbox tracker.</span>
          <Link to="/replies"><Button size="sm" variant="primary">View Replies</Button></Link>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="flex items-center gap-3 p-3.5">
              <div className={`h-9 w-9 rounded-lg flex items-center justify-center shrink-0 ${k.tone}`}>
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <div className="text-xl font-extrabold text-slate-900 leading-none">{k.val}</div>
                <div className="text-[11.5px] font-medium text-slate-500 mt-1 truncate">{k.label}</div>
                <div className="text-[10.5px] text-slate-400 mt-0.5 truncate">{k.sub}</div>
              </div>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900">Sending Activity</h2>
            <Link to="/analytics" className="text-xs font-semibold text-indigo-600 hover:underline">Full Analytics</Link>
          </div>
          {daily.length ? (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={daily}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="sent" name="Sent" fill="#4F46E5" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="failed" name="Failed" fill="#EF4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No sending activity yet" description="Launch your first approved campaign to see delivery trends." />
          )}
        </Card>

        <Card>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900">Pending Follow-ups</h2>
            <Link to="/follow-ups" className="text-xs font-semibold text-indigo-600 hover:underline">Manage</Link>
          </div>
          {pending_followups.length ? (
            <div className="space-y-2">
              {pending_followups.map((f: any) => (
                <div key={f.id} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <div className="text-xs font-semibold text-slate-900 truncate">{f.company_name}</div>
                  <div className="text-[11px] text-slate-500 truncate">{f.hr_email}</div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="All caught up" description="No follow-up drafts waiting right now." />
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5"><Mail className="h-4 w-4 text-slate-400" /> Recent Sent Emails</h2>
            <Link to="/sent-emails" className="text-xs font-semibold text-indigo-600 hover:underline">View all</Link>
          </div>
          {recent_emails.length ? (
            <div className="divide-y divide-slate-100">
              {recent_emails.map((h: any) => (
                <div key={h.id} className="py-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-900 truncate">{h.company_name}</div>
                    <div className="text-[11px] text-slate-500 truncate">{h.recipient_email}</div>
                  </div>
                  <div className="text-right shrink-0">
                    <Badge tone={h.status === 'Sent' ? 'green' : 'red'}>{h.status}</Badge>
                    <div className="text-[10px] text-slate-400 mt-0.5">{formatDateTime(h.sent_at)}</div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No emails sent yet" />
          )}
        </Card>

        <Card>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4 text-emerald-500" /> Recent HR Replies</h2>
            <Link to="/replies" className="text-xs font-semibold text-indigo-600 hover:underline">Open inbox</Link>
          </div>
          {recent_replies.length ? (
            <div className="divide-y divide-slate-100">
              {recent_replies.map((r: any) => (
                <div key={r.id} className="py-2 flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-900 truncate">{r.company_name}</div>
                    <div className="text-[11px] text-slate-500 line-clamp-1">{r.summary || r.hr_email}</div>
                  </div>
                  <Badge tone={r.category === 'Interview Scheduled' ? 'green' : r.is_read ? 'neutral' : 'indigo'}>{r.category}</Badge>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No replies synced yet" description="Replies appear automatically when recruiters respond." />
          )}
        </Card>
      </div>
    </div>
  );
};
