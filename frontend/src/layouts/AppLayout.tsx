import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  CheckSquare,
  Clock,
  FileText,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Send,
  Settings,
  Sparkles,
  Users,
  X,
  FileStack,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface NavEntry {
  to: string;
  label: string;
  icon: React.ElementType;
  badgeKey?: 'unread_replies' | 'pending_approvals' | 'followup_drafts';
}

const NAV_GROUPS: Array<{ title: string; items: NavEntry[] }> = [
  {
    title: 'Overview',
    items: [{ to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard }],
  },
  {
    title: 'Outreach',
    items: [
      { to: '/contacts', label: 'HR Contacts', icon: Users },
      { to: '/resumes', label: 'Resumes', icon: FileText },
      { to: '/generator', label: 'AI Generator', icon: Sparkles },
      { to: '/composer', label: 'Composer', icon: Mail },
      { to: '/approvals', label: 'Approvals', icon: CheckSquare, badgeKey: 'pending_approvals' },
      { to: '/campaigns', label: 'Campaigns', icon: Send },
      { to: '/sent-emails', label: 'Sent Emails', icon: Mail },
    ],
  },
  {
    title: 'Conversations',
    items: [
      { to: '/replies', label: 'HR Replies', icon: MessageSquare, badgeKey: 'unread_replies' },
      { to: '/follow-ups', label: 'Follow-up Drafts', icon: Clock, badgeKey: 'followup_drafts' },
      { to: '/templates', label: 'Templates', icon: FileStack },
    ],
  },
  {
    title: 'System',
    items: [
      { to: '/analytics', label: 'Analytics', icon: BarChart3 },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

export const AppLayout: React.FC = () => {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const renderNav = (onClickItem?: () => void, isCollapsed = false) => (
    <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
      {NAV_GROUPS.map((group) => (
        <div key={group.title}>
          {!isCollapsed && (
            <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              {group.title}
            </div>
          )}
          <div className="space-y-0.5">
            {group.items.map((item) => {
              const Icon = item.icon;
              const badge = item.badgeKey ? session?.badges[item.badgeKey] || 0 : 0;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={onClickItem}
                  title={isCollapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[12.5px] font-medium transition ${
                      isActive
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {!isCollapsed && <span className="truncate flex-1">{item.label}</span>}
                  {!isCollapsed && badge > 0 && (
                    <span className="px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-white/15 text-white">
                      {badge}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  const gmail = session?.gmail;

  return (
    <div className="min-h-screen flex bg-white text-slate-900">
      {/* Desktop Dark Navy Sidebar */}
      <aside
        className={`hidden lg:flex flex-col shrink-0 bg-navy-900 text-white border-r border-slate-800 sticky top-0 h-screen transition-all duration-150 ${
          collapsed ? 'w-[64px]' : 'w-[228px]'
        }`}
      >
        <div className="h-14 flex items-center justify-between px-3 border-b border-slate-800">
          <div className="flex items-center gap-2 min-w-0">
            <div className="h-8 w-8 rounded-lg bg-indigo-600 flex items-center justify-center shrink-0">
              <Send className="h-4 w-4 text-white" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="text-[13.5px] font-bold leading-none truncate">HR Connect AI</div>
                <div className="text-[10px] text-slate-400 mt-0.5 truncate">Outreach SaaS</div>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((v) => !v)}
            className="h-7 w-7 inline-flex items-center justify-center rounded-md text-slate-400 hover:bg-slate-800 hover:text-white shrink-0"
            aria-label="Toggle sidebar"
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        {renderNav(undefined, collapsed)}

        <div className="p-2.5 border-t border-slate-800 space-y-2">
          {!collapsed && (
            <NavLink
              to="/settings"
              className="flex items-center gap-2 rounded-lg bg-slate-800/80 px-2.5 py-2 text-[11px] hover:bg-slate-800"
            >
              <span className={`h-2 w-2 rounded-full shrink-0 ${gmail?.connected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              <span className="truncate text-slate-200">{gmail?.connected ? gmail.email : 'Connect Gmail'}</span>
            </NavLink>
          )}
          <div className="flex items-center justify-between gap-2 px-1">
            {!collapsed && (
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white truncate">
                  {session?.profile.full_name || session?.user.email.split('@')[0]}
                </div>
                <div className="text-[10px] text-slate-400 truncate">{session?.plan.name}</div>
              </div>
            )}
            <button
              onClick={handleLogout}
              title="Logout"
              aria-label="Logout"
              className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-red-400 shrink-0"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Slide-Out Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setDrawerOpen(false)} />
          <aside className="relative w-[264px] max-w-[84vw] bg-navy-900 text-white h-full flex flex-col z-10 shadow-2xl">
            <div className="h-14 flex items-center justify-between px-3 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <div className="h-7 w-7 rounded-lg bg-indigo-600 flex items-center justify-center">
                  <Send className="h-3.5 w-3.5 text-white" />
                </div>
                <span className="text-sm font-bold">HR Connect AI</span>
              </div>
              <button onClick={() => setDrawerOpen(false)} className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-slate-300 hover:bg-slate-800" aria-label="Close menu">
                <X className="h-4 w-4" />
              </button>
            </div>
            {renderNav(() => setDrawerOpen(false), false)}
            <div className="p-3 border-t border-slate-800 space-y-2">
              <div className="text-[11px] text-slate-400 truncate">{session?.user.email}</div>
              <button onClick={handleLogout} className="w-full h-9 rounded-lg bg-red-600/20 text-red-300 border border-red-500/30 text-xs font-semibold flex items-center justify-center gap-1.5">
                <LogOut className="h-3.5 w-3.5" /> Logout
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Area (Pure White) */}
      <div className="flex-1 min-w-0 flex flex-col bg-white">
        {/* Compact Mobile / Tablet Top Header */}
        <header className="lg:hidden sticky top-0 z-30 h-13 bg-white border-b border-slate-200 px-3 py-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <div className="h-7 w-7 rounded-lg bg-indigo-600 flex items-center justify-center shrink-0">
              <Send className="h-3.5 w-3.5 text-white" />
            </div>
            <span className="text-sm font-bold text-slate-900 truncate">HR Connect AI</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className={`h-2.5 w-2.5 rounded-full ${gmail?.connected ? 'bg-emerald-500' : 'bg-amber-400'}`} title={gmail?.connected ? `Connected: ${gmail.email}` : 'Gmail not connected'} />
            <button onClick={() => setDrawerOpen(true)} className="h-9 w-9 inline-flex items-center justify-center rounded-lg border border-slate-200 text-slate-700" aria-label="Open menu">
              <Menu className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="flex-1 w-full max-w-[1360px] mx-auto px-3 sm:px-5 py-4 sm:py-5 space-y-4 min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
