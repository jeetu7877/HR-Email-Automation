import React, { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  CheckSquare,
  ChevronDown,
  Clock,
  FileText,
  LayoutDashboard,
  LayoutTemplate,
  LogOut,
  Mail,
  Menu,
  MessageSquareText,
  PenSquare,
  Rocket,
  Send,
  Settings,
  Sparkles,
  User,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

type BadgeKey = 'unread_replies' | 'pending_approvals' | 'followup_drafts';

interface NavEntry {
  to: string;
  label: string;
  desc?: string;
  icon?: React.ComponentType<{ className?: string }>;
  badgeKey?: BadgeKey;
}

interface MegaGroup {
  title: string;
  headerBg: string;
  borderColor: string;
  items: NavEntry[];
}

const TOP_NAV: NavEntry[] = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/contacts', label: 'Contacts' },
  { to: '/resumes', label: 'Resumes' },
  { to: '/composer', label: 'Composer' },
  { to: '/approvals', label: 'Approvals', badgeKey: 'pending_approvals' },
  { to: '/campaigns', label: 'Send Center' },
  { to: '/replies', label: 'Replies', badgeKey: 'unread_replies' },
];

const MEGA_GROUPS: MegaGroup[] = [
  {
    title: 'Workspace & Data',
    headerBg: 'bg-[#0B5E86]',
    borderColor: 'border-[#0B5E86]/40',
    items: [
      { to: '/dashboard', label: 'Dashboard', desc: 'KPIs & recent activity', icon: LayoutDashboard },
      { to: '/contacts', label: 'HR Contacts', desc: 'Import, assign PDFs & filter', icon: Users },
      { to: '/resumes', label: 'Resume Manager', desc: 'Encrypted PDF library', icon: FileText },
      { to: '/analytics', label: 'Email Analytics', desc: 'Delivery & reply rates', icon: BarChart3 },
    ],
  },
  {
    title: 'AI & Composing',
    headerBg: 'bg-[#005B63]',
    borderColor: 'border-[#005B63]/40',
    items: [
      { to: '/generator', label: 'AI Generator', desc: 'Company-wise unique drafts', icon: Sparkles },
      { to: '/composer', label: 'Email Composer', desc: 'Edit individual HR emails', icon: PenSquare },
      { to: '/templates', label: 'Email Templates', desc: 'Reusable outreach blueprints', icon: LayoutTemplate },
    ],
  },
  {
    title: 'Outreach & Tracking',
    headerBg: 'bg-[#1D4ED8]',
    borderColor: 'border-[#1D4ED8]/35',
    items: [
      { to: '/approvals', label: 'Email Approvals', desc: 'Review before sending', icon: CheckSquare, badgeKey: 'pending_approvals' },
      { to: '/campaigns', label: 'Send Center', desc: 'Safe batch dispatching', icon: Rocket },
      { to: '/sent-emails', label: 'Sent Emails', desc: 'Delivery log & history', icon: Send },
      { to: '/replies', label: 'HR Replies', desc: 'Synced inbox responses', icon: MessageSquareText, badgeKey: 'unread_replies' },
      { to: '/follow-ups', label: 'Follow-up Drafts', desc: '5+ day unreplied reminders', icon: Clock, badgeKey: 'followup_drafts' },
    ],
  },
  {
    title: 'Account & Integrations',
    headerBg: 'bg-[#4338CA]',
    borderColor: 'border-[#4338CA]/35',
    items: [
      { to: '/gmail', label: 'Gmail Integration', desc: 'OAuth 2.0 & sync controls', icon: Mail },
      { to: '/profile', label: 'Profile Settings', desc: 'Name, college & links', icon: User },
      { to: '/settings', label: 'Account Settings', desc: 'Limits, password & security', icon: Settings },
    ],
  },
];

const MEGA_ONLY_PATHS = new Set([
  '/generator',
  '/templates',
  '/sent-emails',
  '/follow-ups',
  '/analytics',
  '/gmail',
  '/profile',
]);

export const AppLayout: React.FC = () => {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [megaOpen, setMegaOpen] = useState(false);
  const headerRef = useRef<HTMLElement>(null);
  const closeTimerRef = useRef<number | null>(null);

  const totalMegaBadges =
    (session?.badges.followup_drafts || 0) +
    (session?.badges.unread_replies || 0) +
    (session?.badges.pending_approvals || 0);

  const isMegaRouteActive = MEGA_ONLY_PATHS.has(location.pathname);

  const cancelCloseTimer = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  };

  const scheduleClose = () => {
    cancelCloseTimer();
    closeTimerRef.current = window.setTimeout(() => setMegaOpen(false), 140);
  };

  useEffect(() => {
    setMegaOpen(false);
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    document.body.style.overflow = drawerOpen ? 'hidden' : '';
    return () => {
      document.body.style.overflow = '';
    };
  }, [drawerOpen]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMegaOpen(false);
        setDrawerOpen(false);
      }
    };
    const onClickOutside = (e: MouseEvent) => {
      if (headerRef.current && !headerRef.current.contains(e.target as Node)) {
        setMegaOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    document.addEventListener('mousedown', onClickOutside);
    return () => {
      cancelCloseTimer();
      window.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('mousedown', onClickOutside);
    };
  }, []);

  const handleLogout = async () => {
    setMegaOpen(false);
    setDrawerOpen(false);
    await logout();
    navigate('/login');
  };

  const gmail = session?.gmail;

  return (
    <div className="min-h-screen flex flex-col bg-white text-slate-900 overflow-x-clip">
      {/* Fixed Pure-White Horizontal Top Navbar + Categorized Mega-Menu */}
      <header
        ref={headerRef}
        className="fixed top-0 left-0 right-0 z-40 h-14 bg-white border-b border-slate-200 shadow-[0_1px_3px_rgba(15,23,42,0.04)]"
        onMouseLeave={scheduleClose}
      >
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

          {/* Center: Single-Line Horizontal Navigation + All Features Mega-Menu Trigger */}
          <nav className="hidden lg:flex items-center gap-0.5 flex-nowrap min-w-0">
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

            {/* Mega-Menu Dropdown Trigger (shows all sections including footer links) */}
            <button
              type="button"
              onClick={() => setMegaOpen((prev) => !prev)}
              onMouseEnter={() => {
                cancelCloseTimer();
                setMegaOpen(true);
              }}
              aria-expanded={megaOpen}
              aria-haspopup="menu"
              className={`px-2.5 py-1.5 rounded-md text-[12px] whitespace-nowrap shrink-0 inline-flex items-center gap-1 transition ${
                megaOpen || isMegaRouteActive
                  ? 'bg-[#0B5E86] text-white font-semibold shadow-sm'
                  : 'text-slate-700 font-medium hover:bg-[#EEF2FF] hover:text-[#5638F5]'
              }`}
            >
              <span>All Features</span>
              {totalMegaBadges > 0 && !megaOpen && (
                <span className="h-1.5 w-1.5 rounded-full bg-amber-400 shrink-0" />
              )}
              <ChevronDown className={`h-3.5 w-3.5 transition-transform duration-150 ${megaOpen ? 'rotate-180' : ''}`} />
            </button>
          </nav>

          {/* Right: Gmail Pill + Profile + Settings (Desktop) / Hamburger (Mobile) */}
          <div className="flex items-center gap-1.5 shrink-0">
            <Link
              to="/gmail"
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
              to="/profile"
              className="hidden xl:inline-flex h-7 px-2.5 items-center justify-center rounded-md border border-slate-200 bg-white text-[11.5px] font-semibold text-slate-800 hover:bg-slate-50 whitespace-nowrap"
            >
              Profile
            </Link>
            <Link
              to="/settings"
              className="hidden xl:inline-flex h-7 px-2.5 items-center justify-center rounded-md border border-slate-200 bg-white text-[11.5px] font-semibold text-slate-800 hover:bg-slate-50 whitespace-nowrap"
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

        {/* Desktop Categorized Boxed Mega-Menu Dropdown Panel */}
        {megaOpen && (
          <div
            onMouseEnter={cancelCloseTimer}
            onMouseLeave={scheduleClose}
            className="hidden lg:block absolute left-0 right-0 top-full max-h-[calc(100vh-3.5rem)] overflow-y-auto bg-white border-b border-slate-200 shadow-[0_18px_40px_rgba(15,23,42,0.14)]"
            role="menu"
          >
            <div className="max-w-[1320px] mx-auto px-5 py-5">
              <div className="grid grid-cols-4 gap-4 items-start">
                {MEGA_GROUPS.map((group) => (
                  <div
                    key={group.title}
                    className={`rounded-xl border ${group.borderColor} bg-white overflow-hidden shadow-[0_1px_3px_rgba(15,23,42,0.04)]`}
                  >
                    <div className={`${group.headerBg} px-3.5 py-2 text-[11px] font-bold uppercase tracking-wider text-white`}>
                      {group.title}
                    </div>
                    <div className="divide-y divide-slate-100">
                      {group.items.map((item) => {
                        const Icon = item.icon;
                        const badge = item.badgeKey ? session?.badges[item.badgeKey] || 0 : 0;
                        return (
                          <NavLink
                            key={item.to}
                            to={item.to}
                            onClick={() => setMegaOpen(false)}
                            className={({ isActive }) =>
                              `flex items-start justify-between gap-2 px-3.5 py-2.5 transition ${
                                isActive
                                  ? 'bg-[#EEF2FF] text-[#4338CA]'
                                  : 'text-slate-700 hover:bg-slate-50 hover:text-[#0B5E86]'
                              }`
                            }
                          >
                            <div className="flex items-start gap-2.5 min-w-0">
                              {Icon && <Icon className="h-4 w-4 shrink-0 mt-0.5 opacity-80" />}
                              <div className="min-w-0">
                                <div className="text-[12.5px] font-semibold leading-snug truncate">{item.label}</div>
                                {item.desc && (
                                  <div className="text-[10.5px] text-slate-500 leading-tight mt-0.5">{item.desc}</div>
                                )}
                              </div>
                            </div>
                            {badge > 0 && (
                              <span className="shrink-0 mt-0.5 px-1.5 py-px text-[9.5px] font-bold rounded-full bg-red-50 text-red-700 border border-red-200 leading-tight">
                                {badge}
                              </span>
                            )}
                          </NavLink>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11.5px] text-slate-500">
                <span>
                  Signed in as <strong className="text-slate-800">{session?.user.email}</strong> &middot; Plan:{' '}
                  <strong className="text-slate-800">{session?.plan.name}</strong>
                </span>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-red-200 bg-red-50 text-red-700 text-[11px] font-semibold hover:bg-red-100"
                >
                  <LogOut className="h-3 w-3" /> Logout
                </button>
              </div>
            </div>
          </div>
        )}
      </header>

      {/* Mobile / Tablet Categorized Slide-In Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex justify-end">
          <div className="fixed inset-0 bg-slate-900/45" onClick={() => setDrawerOpen(false)} />
          <aside className="relative w-[300px] max-w-[88vw] bg-white text-slate-900 h-full flex flex-col z-10 shadow-2xl p-3.5 overflow-y-auto">
            <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-200">
              <div className="flex items-center gap-2">
                <div
                  className="h-7 w-7 rounded-md flex items-center justify-center text-white shrink-0"
                  style={{ background: 'linear-gradient(135deg, #003B3B 0%, #079B91 45%, #5638F5 100%)' }}
                >
                  <Send className="h-3.5 w-3.5" />
                </div>
                <span className="text-sm font-extrabold text-slate-900">HR Connect AI</span>
              </div>
              <button
                onClick={() => setDrawerOpen(false)}
                className="h-8 w-8 inline-flex items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700"
                aria-label="Close menu"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-3">
              {MEGA_GROUPS.map((group) => (
                <div key={group.title} className={`rounded-xl border ${group.borderColor} overflow-hidden`}>
                  <div className={`${group.headerBg} px-3 py-1.5 text-[10.5px] font-bold uppercase tracking-wider text-white`}>
                    {group.title}
                  </div>
                  <div className="divide-y divide-slate-100">
                    {group.items.map((item) => {
                      const Icon = item.icon;
                      const badge = item.badgeKey ? session?.badges[item.badgeKey] || 0 : 0;
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          onClick={() => setDrawerOpen(false)}
                          className={({ isActive }) =>
                            `flex items-center justify-between gap-2 px-3 py-2 text-[12.5px] font-medium ${
                              isActive
                                ? 'bg-[#EEF2FF] text-[#4338CA] font-semibold'
                                : 'text-slate-700 hover:bg-slate-50'
                            }`
                          }
                        >
                          <span className="inline-flex items-center gap-2 min-w-0">
                            {Icon && <Icon className="h-3.5 w-3.5 shrink-0 opacity-80" />}
                            <span className="truncate">{item.label}</span>
                          </span>
                          {badge > 0 && (
                            <span className="px-1.5 py-px text-[9.5px] font-bold rounded-full bg-red-50 text-red-700 border border-red-200">
                              {badge}
                            </span>
                          )}
                        </NavLink>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
            <div className="pt-3 mt-3 border-t border-slate-200 space-y-2">
              <div className="text-[11px] text-slate-500 break-all">{session?.user.email}</div>
              <button
                onClick={handleLogout}
                className="w-full h-8 rounded-lg bg-red-50 text-red-700 border border-red-200 text-xs font-semibold inline-flex items-center justify-center gap-1.5"
              >
                <LogOut className="h-3.5 w-3.5" /> Logout
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Full-Width Pure White Main Content (offset for fixed 56px navbar) */}
      <main className="flex-1 w-full max-w-[1400px] mx-auto px-3 sm:px-5 pt-[72px] sm:pt-[76px] pb-4 sm:pb-5 space-y-4 min-w-0 bg-white">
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
                <Link to="/gmail" className="hover:text-white hover:underline w-fit">Gmail Integration</Link>
                <Link to="/profile" className="hover:text-white hover:underline w-fit">Profile Settings</Link>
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
