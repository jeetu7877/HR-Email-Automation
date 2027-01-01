import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Card, EmptyState, ErrorState, PageHeader, SkeletonRows } from '../components/common/UI';
import { extractApiError } from '../services/api';
import { analyticsService } from '../services/outreach.service';

const COLORS = ['#4F46E5', '#10B981', '#F59E0B', '#EF4444', '#6366F1'];

export const AnalyticsPage: React.FC = () => {
  const q = useQuery({ queryKey: ['analytics'], queryFn: analyticsService.overview });
  if (q.isLoading) return <div className="space-y-4"><PageHeader title="Analytics" /><SkeletonRows rows={6} /></div>;
  if (q.isError) return <ErrorState message={extractApiError(q.error)} onRetry={() => q.refetch()} />;

  const { totals, daily, companies, reply_categories } = q.data;

  return (
    <div className="space-y-4">
      <PageHeader title="Outreach Analytics" subtitle="Actual delivery, failure, reply, and follow-up statistics from your database." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          ['Emails Sent', totals.sent, `${totals.success_rate}% delivery rate`],
          ['Failed Emails', totals.failed, `${totals.total_contacts} total contacts`],
          ['HR Replies', totals.replies, `${totals.reply_rate}% response rate`],
          ['Active Follow-ups', totals.followups_created, 'Saved in Gmail Drafts'],
        ].map(([label, val, sub]) => (
          <Card key={String(label)}>
            <div className="text-[11px] font-medium text-slate-500">{label}</div>
            <div className="text-2xl font-extrabold text-slate-900 mt-1">{val}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{sub}</div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <h2 className="text-sm font-bold text-slate-900 mb-3">Daily Activity</h2>
          {daily.length ? (
            <div className="h-64">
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
            <EmptyState title="No delivery data yet" />
          )}
        </Card>

        <Card>
          <h2 className="text-sm font-bold text-slate-900 mb-3">Reply Categories</h2>
          {reply_categories.length ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={reply_categories} dataKey="count" nameKey="category" outerRadius={80} label>
                    {reply_categories.map((_: unknown, idx: number) => (
                      <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No replies classified yet" />
          )}
        </Card>
      </div>

      <Card>
        <h2 className="text-sm font-bold text-slate-900 mb-3">Top Companies</h2>
        {companies.length ? (
          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr><th className="p-2.5">Company</th><th className="p-2.5">Sent</th><th className="p-2.5">Failed</th><th className="p-2.5">Replies</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {companies.map((c: { company: string; sent: number; failed: number; replies: number }) => (
                  <tr key={c.company}>
                    <td className="p-2.5 font-semibold text-slate-900">{c.company}</td>
                    <td className="p-2.5">{c.sent}</td>
                    <td className="p-2.5 text-red-600">{c.failed}</td>
                    <td className="p-2.5 text-emerald-700 font-semibold">{c.replies}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No company statistics yet" />
        )}
      </Card>
    </div>
  );
};
