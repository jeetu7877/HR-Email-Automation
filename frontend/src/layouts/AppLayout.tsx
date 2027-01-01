import React, { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { LogOut, Menu, Send, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface NavEntry {
  to: string;
  label: string;
  badgeKey?: 'unread_replies' | 'pending_approvals' | 'followup_drafts';
}

const TOP_NAV: NavEntry[] = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/contacts', label: 'Contacts' },
  { to: '/resumes', label: 'Resumes' },
  { to: '/generator', label: 'AI Generator' },
  { to: '/composer', label: 'Composer' },
  { to: '/approvals', label: 'Approvals', badgeKey: 'pending_approvals' },
  { to: '/campaigns', label: 'Send Center' },
  { to: '/sent-emails', label: 'Sent' },
  { to: '/replies', label: 'Replies', badgeKey: 'unread_replies' },
  { to: '/analytics', label: 'Analytics' },
];

const DRAWER_NAV: NavEntry[] = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/contacts', label: 'HR Contacts' },
  { to: '/resumes', label: 'Resume Manager' },
  { to: '/generator', label: 'AI Generator' },
  { to: '/composer', label: 'Email Composer' },
  { to: '/approvals', label: 'Email Approvals', badgeKey: 'pending_approvals' },
  { to: '/campaigns', label: 'Send Center' },
  { to: '/sent-emails', label: 'Sent Emails' },
  { to: '/replies', label: 'HR Replies', badgeKey: 'unread_replies' },
  { to: '/follow-ups', label: 'Follow-up Drafts', badgeKey: 'followup_drafts' },
  { to: '/templates', label: 'Templates' },
  { to: '/analytics', label: 'Analytics' },
  { to: '/settings', label: 'Profile & Settings' },
];

export const AppLayout: React.FC = () => {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const gmail = session?.gmail;

  return (
    <div className="min-h-screen flex flex-col bg-white text-slate-900 overflow-x-hidden">
      {/* Sticky Pure-White Horizontal Top Navbar */}
      <header className="sticky top-0 z-40 h-14 bg-white border-b border-slate-200 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        <div className="max-w-[1440px] h-full mx-auto px-3 sm:px-5 flex items-center justify-between gap-3">
          {/* Left: Brand Logo */}
          <Link to="/dashboard" className="flex items-center gap-2 shrink-0 min-w-0">
            <div
              className="h-8 w-8 rounded-lg flex items-center justify-center text-white shrink-0"
              style={{ background: 'linear-gradient(135deg, #003B3B 0%, #079B91 45%, #5638F5 100%)' }}
            >
              <Send className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="text-[14px] font-extrabold leading-tight tracking-tight text-slate-900 truncate">
                HR Connect AI
              </div>
              <div className="hidden xl:block text-[9.5px] font-medium text-slate-500 leading-tight whitespace-nowrap">
                Multi-User Outreach SaaS
              </div>
            </div>
          </Link>

          {/* Center: Single-Line Horizontal Navigation */}
          <nav className="hidden lg:flex items-center gap-0.5 flex-nowrap overflow-x-auto no-scrollbar min-w-0">
            {TOP_NAV.map((item) => {
              const badge = item.badgeKey ? session?.badges[item.badgeKey] || 0 : 0;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `px-2.5 py-1.5 rounded-md text-[12px] font-medium whitespace-nowrap shrink-0 inline-flex items-center gap-1 transition ${
                      isActive
                        ? 'bg-[#EEF2FF] text-[#5638F5] font-semibold'
                        : 'text-slate-700 hover:bg-[#EEF2FF] hover:text-[#5638F5]'
                    }`
                  }
                >
                  <span>{item.label}</span>
                  {badge > 0 && (
                    <span className="px-1.5 py-px text-[9.5px] font-bold rounded-full bg-red-50 text-red-700 border border-red-200 leading-tight">
                      {badge}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </nav>

          {/* Right: Gmail Pill + Profile + Settings (Desktop) / Hamburger (Mobile) */}
          <div className="flex items-center gap-1.5 shrink-0">
            <Link
              to="/settings"
              className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border whitespace-nowrap ${
                gmail?.connected
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-amber-50 text-amber-800 border-amber-200'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${gmail?.connected ? 'bg-emerald-500' : 'bg-amber-500'}`} />
              {gmail?.connected ? 'Gmail Connected' : 'Connect Gmail'}
            </Link>
            <Link
              to="/settings"
              className="hidden lg:inline-flex h-7 px-2.5 items-center justify-center rounded-md border border-slate-200 bg-white text-[11.5px] font-semibold text-slate-800 hover:bg-slate-50 whitespace-nowrap"
            >
              Profile
            </Link>
            <Link
              to="/settings"
              className="hidden lg:inline-flex h-7 px-2.5 items-center justify-center rounded-md border border-slate-200 bg-white text-[11.5px] font-semibold text-slate-800 hover:bg-slate-50 whitespace-nowrap"
            >
              Settings
            </Link>
            <button
              onClick={() => setDrawerOpen(true)}
              className="lg:hidden h-8 w-8 inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile / Tablet Slide-In Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex justify-end">
          <div className="fixed inset-0 bg-slate-900/45" onClick={() => setDrawerOpen(false)} />
          <aside className="relative w-[270px] max-w-[85vw] bg-[#002F35] text-white h-full flex flex-col z-10 shadow-2xl p-3.5 overflow-y-auto">
            <div className="flex items-center justify-between pb-3 mb-2 border-b border-white/15">
              <span className="text-sm font-bold">HR Connect AI</span>
              <button
                onClick={() => setDrawerOpen(false)}
                className="h-8 w-8 inline-flex items-center justify-center rounded-lg bg-white/10 text-white"
                aria-label="Close menu"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-1">
              {DRAWER_NAV.map((item) => {
                const badge = item.badgeKey ? session?.badges[item.badgeKey] || 0 : 0;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setDrawerOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center justify-between px-3 py-2 rounded-lg text-[13px] font-medium ${
                        isActive ? 'bg-[#079B91] text-white font-semibold' : 'text-[#E2F1F0] hover:bg-[#075B5B]'
                      }`
                    }
                  >
                    <span>{item.label}</span>
                    {badge > 0 && (
                      <span className="px-1.5 py-px text-[10px] font-bold rounded-full bg-white/20 text-white">
                        {badge}
                      </span>
                    )}
                  </NavLink>
                );
              })}
            </div>
            <div className="pt-3 mt-3 border-t border-white/15 space-y-2">
              <div className="text-[11px] text-[#A7C7C5] break-all">{session?.user.email}</div>
              <button
                onClick={handleLogout}
                className="w-full h-8 rounded-lg bg-red-500/20 text-red-200 border border-red-400/30 text-xs font-semibold inline-flex items-center justify-center gap-1.5"
              >
                <LogOut className="h-3.5 w-3.5" /> Logout
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Full-Width Pure White Main Content */}
      <main className="flex-1 w-full max-w-[1400px] mx-auto px-3 sm:px-5 py-4 sm:py-5 space-y-4 min-w-0 bg-white">
        <Outlet />
      </main>

      {/* Dark Navy Website Footer (Normal Document Flow) */}
      <footer className="bg-[#0F172A] text-slate-300 mt-auto">
        <div className="max-w-[1400px] mx-auto px-4 sm:px-6 pt-7 pb-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
            <div>
              <div className="text-sm font-extrabold text-white mb-1.5">HR Connect AI</div>
              <p className="text-xs text-slate-400 leading-relaxed max-w-xs">
                Multi-tenant HR outreach SaaS. Every user gets isolated PostgreSQL storage, encrypted PDF resumes, and their own Gmail OAuth 2.0 connection.
              </p>
            </div>
            <div>
              <h4 className="text-xs font-bold text-white mb-2">Platform</h4>
              <div className="flex flex-col gap-1 text-xs text-indigo-300">
                <Link to="/dashboard" className="hover:text-white hover:underline w-fit">Dashboard</Link>
                <Link to="/contacts" className="hover:text-white hover:underline w-fit">HR Contacts</Link>
                <Link to="/composer" className="hover:text-white hover:underline w-fit">Email Composer</Link>
                <Link to="/follow-ups" className="hover:text-white hover:underline w-fit">Follow-up Drafts</Link>
                <Link to="/sent-emails" className="hover:text-white hover:underline w-fit">Sent Emails</Link>
              </div>
            </div>
            <div>
              <h4 className="text-xs font-bold text-white mb-2">Account</h4>
              <div className="flex flex-col gap-1 text-xs text-indigo-300">
                <Link to="/settings" className="hover:text-white hover:underline w-fit">Gmail Integration</Link>
                <Link to="/templates" className="hover:text-white hover:underline w-fit">Email Templates</Link>
                <Link to="/settings" className="hover:text-white hover:underline w-fit">Account Settings</Link>
                <button onClick={handleLogout} className="text-left text-indigo-300 hover:text-white hover:underline w-fit">
                  Logout
                </button>
              </div>
            </div>
          </div>
          <div className="border-t border-slate-800 mt-5 pt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
            <span>&copy; 2027 HR Connect AI. All rights reserved.</span>
            <span>Plan: {session?.plan.name}</span>
          </div>
        </div>
      </footer>
    </div>
  );
};
