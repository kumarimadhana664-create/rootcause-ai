import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  Bot,
  ChevronLeft,
  ChevronRight,
  Clock,
  FlaskConical,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  RefreshCw,
  Settings,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import type { AuthUser } from '../types/api';
import { ConnectionIndicator } from '../components/motion';

const NAV_ITEMS = [
  { to: '/', label: 'Command Center', icon: LayoutDashboard },
  { to: '/incidents', label: 'Incident Center', icon: ShieldAlert },
  { to: '/agents', label: 'Agent Intelligence', icon: Bot },
  { to: '/traces', label: 'Live Trace', icon: Clock },
  { to: '/metrics', label: 'Metrics Explorer', icon: Activity },
  { to: '/simulation', label: 'Simulation Lab', icon: FlaskConical },
  { to: '/copilot', label: 'RootCause Copilot', icon: Sparkles },
  { to: '/history', label: 'Knowledge & History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell({
  user,
  connected,
  lastUpdated,
  onRefresh,
  onLogout,
}: {
  user: AuthUser;
  connected: boolean;
  lastUpdated: string | null;
  onRefresh: () => void;
  onLogout: () => void;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const renderLinks = (isMobile = false) => (
    <nav className="flex-1 space-y-1 px-2 py-3">
      {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
        const active = to === '/' ? location.pathname === '/' : location.pathname.startsWith(to);
        return (
          <NavLink
            key={to}
            to={to}
            onClick={() => isMobile && setMobileOpen(false)}
            className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
              active ? 'text-[#F8FAFC]' : 'text-[#94A3B8] hover:bg-[#182131]/80 hover:text-[#F8FAFC]'
            }`}
          >
            {active && (
              <motion.span
                layoutId={isMobile ? 'mobile-active-nav' : 'desktop-active-nav'}
                transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                className="absolute inset-0 rounded-xl border border-[#8B5CF6]/40 bg-[#8B5CF6]/15"
              />
            )}
            <Icon className={`relative h-4 w-4 shrink-0 ${active ? 'text-[#A78BFA]' : ''}`} />
            {(!collapsed || isMobile) && <span className="relative truncate">{label}</span>}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="rc-ambient-bg flex min-h-screen text-[#F8FAFC]">
      {/* Desktop Collapsible Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 72 : 244 }}
        transition={{ duration: 0.22, ease: 'easeInOut' }}
        className="hidden md:flex shrink-0 flex-col border-r border-[#263247] bg-[#111827]/95 backdrop-blur-md"
      >
        <div className="flex h-16 items-center justify-between border-b border-[#263247] px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-xs font-bold text-white">
              RC
            </div>
            {!collapsed && (
              <div className="truncate">
                <div className="text-sm font-bold tracking-tight">ROOTCAUSE AI</div>
                <div className="text-[10px] font-medium text-[#06B6D4]">READ-ONLY · v2.0</div>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((c) => !c)}
            aria-label="Toggle sidebar"
            className="rounded-lg border border-[#263247] p-1 text-[#94A3B8] hover:bg-[#182131] hover:text-[#F8FAFC]"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {renderLinks(false)}

        <div className="border-t border-[#263247] p-3">
          {!collapsed && (
            <div className="mb-2 rounded-xl border border-[#263247] bg-[#182131]/70 px-3 py-2">
              <div className="truncate text-xs font-semibold text-[#F8FAFC]">{user.full_name}</div>
              <div className="truncate text-[11px] text-[#94A3B8]">{user.email}</div>
              <span className="mt-1 inline-block rounded-full bg-[#8B5CF6]/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-[#A78BFA]">
                {user.role}
              </span>
            </div>
          )}
          <button
            onClick={onLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-[#263247] bg-[#182131] px-3 py-2 text-xs font-medium text-[#CBD5E1] hover:border-[#EF4444]/40 hover:text-[#EF4444]"
          >
            <LogOut className="h-3.5 w-3.5" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </motion.aside>

      {/* Mobile Slide-In Sidebar */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm md:hidden"
            />
            <motion.aside
              initial={{ x: -260 }}
              animate={{ x: 0 }}
              exit={{ x: -260 }}
              transition={{ duration: 0.22, ease: 'easeOut' }}
              className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-[#263247] bg-[#111827] md:hidden"
            >
              <div className="flex h-16 items-center justify-between border-b border-[#263247] px-4">
                <span className="text-sm font-bold">ROOTCAUSE AI</span>
                <button onClick={() => setMobileOpen(false)} className="rounded-lg p-1 text-[#94A3B8]">
                  <X className="h-5 w-5" />
                </button>
              </div>
              {renderLinks(true)}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-[#263247] bg-[#0B0F19]/85 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-lg border border-[#263247] p-2 text-[#CBD5E1] md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="hidden rounded-full border border-[#10B981]/35 bg-[#10B981]/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#10B981] sm:inline-flex">
              READ-ONLY · NO EXECUTION
            </span>
            <ConnectionIndicator connected={connected} />
          </div>
          <div className="flex items-center gap-3">
            {lastUpdated && (
              <span className="hidden text-xs text-[#94A3B8] sm:inline">
                Updated {new Date(lastUpdated).toLocaleTimeString()}
              </span>
            )}
            <button
              onClick={onRefresh}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#263247] bg-[#182131] px-3 py-1.5 text-xs font-medium text-[#F8FAFC] hover:border-[#8B5CF6]/50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
