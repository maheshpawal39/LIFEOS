import { useCallback, useEffect, useRef, useState } from 'react';
import {
  LayoutDashboard, ListTodo, CalendarDays, Timer, Target, ShieldCheck, BarChart3,
  Trophy, Settings as SettingsIcon, Bell, Sun, Rocket, LogOut, Menu, X, Zap, CheckCircle2, AlertTriangle, Plus,
} from 'lucide-react';
import { api, getToken, setToken, LEVELUP_EVENT } from './api';
import type { User } from './types';
import { AuthView } from './pages/AuthView';
import { DashboardPage } from './pages/Dashboard';
import { TasksPage } from './pages/TasksPage';
import { FocusPage } from './pages/FocusPage';
import { CalendarPage } from './pages/CalendarPage';
import { GoalsHabitsPage } from './pages/GoalsHabits';
import { AccountabilityPage } from './pages/Accountability';
import { AnalyticsPage } from './pages/Analytics';
import { AchievementsPage } from './pages/Achievements';
import { SettingsPage, type Theme } from './pages/SettingsPage';
import { TaskFormModal, type TaskFormData } from './components/TaskFormModal';
import { LevelUpModal, type LevelUpDetail } from './components/LevelUpModal';
import { Btn, Card, Empty, Modal } from './components/ui';
import { QuickAddModal } from './components/QuickAddModal';

type Page = 'dashboard' | 'tasks' | 'calendar' | 'focus' | 'goals' | 'accountability' | 'analytics' | 'achievements' | 'settings';

const NAV: { key: Page; label: string; icon: React.ReactNode }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={18} /> },
  { key: 'tasks', label: 'Tasks', icon: <ListTodo size={18} /> },
  { key: 'calendar', label: 'Calendar', icon: <CalendarDays size={18} /> },
  { key: 'focus', label: 'Focus', icon: <Timer size={18} /> },
  { key: 'goals', label: 'Goals & Habits', icon: <Target size={18} /> },
  { key: 'accountability', label: 'Accountability', icon: <ShieldCheck size={18} /> },
  { key: 'analytics', label: 'Analytics', icon: <BarChart3 size={18} /> },
  { key: 'achievements', label: 'Challenges & Rewards', icon: <Trophy size={18} /> },
  { key: 'settings', label: 'Settings', icon: <SettingsIcon size={18} /> },
];

interface Toast { id: number; msg: string; kind: 'success' | 'error'; }

function readLs(key: string): string {
  try { return localStorage.getItem(key) ?? ''; } catch { return ''; }
}

/** Decorative avatar ring for an equipped frame reward (lifeos-frame). */
function frameStyle(frame: string): React.CSSProperties {
  switch (frame) {
    case 'frame_bronze': return { border: '3px solid #d97706', boxShadow: '0 0 0 2px rgba(217,119,6,0.35)' };
    case 'frame_violet': return { border: '3px solid #8b5cf6', boxShadow: '0 0 10px rgba(139,92,246,0.55)' };
    case 'frame_gold': return { border: '3px solid #eab308', boxShadow: '0 0 10px rgba(234,179,8,0.6)' };
    default: return {};
  }
}

function initialTheme(): Theme {
  try { return localStorage.getItem('lifeos-theme') === 'futuristic' ? 'futuristic' : 'professional'; }
  catch { return 'professional'; }
}

export default function App() {
  const [token, setTokenState] = useState<string | null>(() => getToken());
  const [user, setUser] = useState<User | null>(null);
  const [page, setPage] = useState<Page>('dashboard');
  const [theme, setThemeState] = useState<Theme>(initialTheme);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [unread, setUnread] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<{ id: number; message: string; created_at?: string }[]>([]);
  const [newTaskOpen, setNewTaskOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [levelUp, setLevelUp] = useState<LevelUpDetail | null>(null);
  const [equippedTitle, setEquippedTitle] = useState<string>(() => readLs('lifeos-title'));
  const [equippedFrame, setEquippedFrame] = useState<string>(() => readLs('lifeos-frame'));
  const [quickOpen, setQuickOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [claimableCount, setClaimableCount] = useState(0);
  const toastId = useRef(0);

  const notify = useCallback((msg: string, kind: 'success' | 'error' = 'success') => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-3), { id, msg, kind }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);

  const bumpRefresh = useCallback(() => setRefreshSignal((n) => n + 1), []);

  // Level-up celebration: api.ts dispatches `lifeos-levelup` whenever any
  // XP-awarding response carries leveled_up:true. Persisted in lifeos-level.
  useEffect(() => {
    const handler = (e: Event) => {
      const detail = ((e as CustomEvent<LevelUpDetail>).detail ?? {}) as LevelUpDetail;
      if (typeof detail.level === 'number') {
        try { localStorage.setItem('lifeos-level', String(detail.level)); } catch { /* ignore */ }
      }
      setLevelUp({ level: detail.level, awarded_xp: detail.awarded_xp, total_xp: detail.total_xp });
    };
    window.addEventListener(LEVELUP_EVENT, handler);
    return () => window.removeEventListener(LEVELUP_EVENT, handler);
  }, []);

  // Re-read equipped cosmetics + refetch XP/level whenever pages bump refresh
  // (Game Hub equip/claim, task/focus completions), so sidebar/topbar stay fresh.
  useEffect(() => {
    setEquippedTitle(readLs('lifeos-title'));
    setEquippedFrame(readLs('lifeos-frame'));
    if (!token || refreshSignal === 0) return;
    let cancelled = false;
    api.me().then((me) => { if (!cancelled) setUser(me); }).catch(() => { /* keep last user */ });
    return () => { cancelled = true; };
  }, [refreshSignal, token]);

  // Theme → <html data-theme> + localStorage.
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem('lifeos-theme', theme); } catch { /* ignore */ }
  }, [theme]);

  // Session check.
  useEffect(() => {
    if (!token) { setUser(null); return; }
    let cancelled = false;
    (async () => {
      try {
        const me = await api.me();
        if (!cancelled) setUser(me);
      } catch {
        if (!cancelled) { setToken(null); setTokenState(null); }
      }
    })();
    return () => { cancelled = true; };
  }, [token]);

  // Unread count (also refreshed when dashboard refreshes).
  const loadUnread = useCallback(async () => {
    if (!getToken()) return;
    try {
      const list = await api.notifications(true);
      setUnread(Array.isArray(list) ? list.length : 0);
      setNotifications(Array.isArray(list) ? list : []);
    } catch { /* keep last count */ }
  }, []);
  useEffect(() => { void loadUnread(); }, [loadUnread, refreshSignal, page]);

  // Claimable badge (best-effort lightweight dashboard fetch; 404/old backend = no badge).
  useEffect(() => {
    if (!token) { setClaimableCount(0); return; }
    let cancelled = false;
    api.dashboard().then((d) => { if (!cancelled && typeof d?.claimable_count === 'number') setClaimableCount(d.claimable_count); })
      .catch(() => { if (!cancelled) setClaimableCount(0); });
    return () => { cancelled = true; };
  }, [token, refreshSignal, page]);

  // Keyboard (Phase 6+7 low-time): Ctrl/Cmd+K toggle quick add; "n" quick add (not typing);
  // "?" shortcuts help (not typing); Esc handled by modals themselves.
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') {
        if (!getToken()) return;
        e.preventDefault();
        setQuickOpen((o) => !o);
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable);
      if (typing) return;
      if ((e.key === 'n' || e.key === 'N') && getToken()) {
        e.preventDefault();
        setQuickOpen(true);
      } else if (e.key === '?' && getToken()) {
        e.preventDefault();
        setShortcutsOpen(true);
      }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);

  function logout() {
    setToken(null);
    setTokenState(null);
    setUser(null);
    setPage('dashboard');
  }

  async function markAllRead() {
    try { await api.markAllRead(); } catch { /* best effort */ }
    setUnread(0);
    setNotifications([]);
    setNotifOpen(false);
    notify('All notifications marked read');
  }

  async function createTaskGlobal(data: TaskFormData) {
    setCreating(true);
    try {
      await api.createTask({
        title: data.title, description: data.description || null, priority: data.priority, status: data.status,
        deadline: data.deadline || null, start_date: data.start_date || null,
        estimated_minutes: data.estimated_minutes, category: data.category || null, tags: data.tags,
        subtasks: data.subtasks.map((s) => ({ title: s.title, completed: s.completed })),
      });
      setNewTaskOpen(false);
      notify('Task created');
      bumpRefresh();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Create failed', 'error');
      throw e;
    } finally { setCreating(false); }
  }

  if (!token) {
    return (
      <>
        <AuthView onAuth={() => setTokenState(getToken())} />
        <ToastStack toasts={toasts} dismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
      </>
    );
  }

  return (
    <div className="flex min-h-screen">
      {/* Sidebar (desktop) */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r p-4 lg:flex"
        style={{ background: 'var(--sidebar-bg)', borderColor: 'var(--card-border)', backdropFilter: 'blur(14px)' }}>
        <SidebarNav page={page} go={(p) => setPage(p)} user={user} equippedTitle={equippedTitle} claimableCount={claimableCount} />
      </aside>

      {/* Mobile drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" style={{ background: 'rgba(2,6,23,0.55)' }} onClick={() => setSidebarOpen(false)}>
          <aside className="h-full w-64 border-r p-4" style={{ background: 'var(--sidebar-bg)', borderColor: 'var(--card-border)' }}
            onClick={(e) => e.stopPropagation()}>
            <div className="mb-3 flex items-center justify-between">
              <span className="font-extrabold tracking-tight">LIFEOS</span>
              <button onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={18} /></button>
            </div>
            <SidebarNav page={page} go={(p) => { setPage(p); setSidebarOpen(false); }} user={user} equippedTitle={equippedTitle} claimableCount={claimableCount} />
          </aside>
        </div>
      )}

      <div className="min-w-0 flex-1">
        <TopBar
          theme={theme} setTheme={setThemeState} unread={unread} user={user} equippedTitle={equippedTitle} equippedFrame={equippedFrame}
          onMenu={() => setSidebarOpen(true)}
          onBell={() => { setNotifOpen((o) => !o); void loadUnread(); }}
          onLogout={logout}
        />

        {/* Mobile horizontal nav */}
        <nav className="flex gap-1.5 overflow-x-auto px-4 py-2 lg:hidden" aria-label="Main">
          {NAV.map((n) => (
            <button key={n.key} onClick={() => setPage(n.key)}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold transition"
              style={page === n.key
                ? { background: 'var(--accent)', color: '#fff' }
                : { background: 'var(--accent-soft)', color: 'var(--text-muted)' }}>
              {n.icon} {n.label}
              {n.key === 'achievements' && claimableCount > 0 && (
                <span className="flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-extrabold text-white"
                  style={{ background: 'var(--danger)' }}>{claimableCount > 99 ? '99+' : claimableCount}</span>
              )}
            </button>
          ))}
        </nav>

        {/* Notifications dropdown */}
        {notifOpen && (
          <div className="relative z-30 mx-4 lg:mx-6">
            <Card className="absolute right-0 top-2 w-[min(92vw,380px)] !p-3 shadow-xl">
              <div className="mb-2 flex items-center justify-between px-1">
                <h3 className="text-sm font-bold">Notifications</h3>
                <button onClick={markAllRead} className="text-xs font-bold" style={{ color: 'var(--accent)' }}>Mark all read</button>
              </div>
              {notifications.length === 0 ? <Empty text="You're all caught up." /> : (
                <ul className="max-h-72 space-y-1 overflow-y-auto">
                  {notifications.map((n) => (
                    <li key={n.id} className="rounded-lg px-2.5 py-2 text-sm" style={{ background: 'var(--accent-soft)' }}>
                      <p>{n.message}</p>
                      {n.created_at && <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{new Date(n.created_at).toLocaleString()}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-6">
          {page === 'dashboard' && (
            <DashboardPage onNavigate={setPage} onNewTask={() => setNewTaskOpen(true)} notify={notify} refreshSignal={refreshSignal} bumpRefresh={bumpRefresh} />
          )}
          {page === 'tasks' && <TasksPage notify={notify} bumpRefresh={bumpRefresh} goto={(p) => setPage(p as Page)} />}
          {page === 'calendar' && <CalendarPage />}
          {page === 'focus' && <FocusPage notify={notify} />}
          {page === 'goals' && <GoalsHabitsPage notify={notify} />}
          {page === 'accountability' && <AccountabilityPage notify={notify} />}
          {page === 'analytics' && <AnalyticsPage notify={notify} goto={(p) => setPage(p as Page)} bumpRefresh={bumpRefresh} />}
          {page === 'achievements' && <AchievementsPage notify={notify} bumpRefresh={bumpRefresh} />}
          {page === 'settings' && (
            <SettingsPage theme={theme} setTheme={setThemeState} onLogout={logout} notify={notify} />
          )}
        </main>
      </div>

      {/* Global quick add (authed only; below modal z-50 so it never covers dialogs) */}
      <button onClick={() => setQuickOpen(true)} aria-label="Quick add task" title="Quick add task (N or Ctrl+K)"
        className="fixed bottom-5 right-5 z-40 flex h-14 w-14 items-center justify-center rounded-full text-white shadow-xl transition hover:scale-105 active:scale-95"
        style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}>
        <Plus size={26} />
      </button>
      {quickOpen && (
        <QuickAddModal
          onClose={() => setQuickOpen(false)}
          notify={notify}
          bumpRefresh={bumpRefresh}
          onMoreOptions={(title) => {
            try { if (title) localStorage.setItem('lifeos:draft-title', title); } catch { /* ignore */ }
            setQuickOpen(false);
            setPage('tasks');
            window.setTimeout(() => window.dispatchEvent(new Event('lifeos:new-task')), 60);
          }}
        />
      )}
      {shortcutsOpen && <ShortcutsModal onClose={() => setShortcutsOpen(false)} />}
      {newTaskOpen && (
        <TaskFormModal onClose={() => setNewTaskOpen(false)} onSubmit={createTaskGlobal} busy={creating} />
      )}
      <ToastStack toasts={toasts} dismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
      {levelUp && <LevelUpModal detail={levelUp} onClose={() => setLevelUp(null)} />}
    </div>
  );
}

function ShortcutsModal({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);
  const rows: [string, string][] = [
    ['N', 'Quick add task'],
    ['Ctrl / Cmd + K', 'Toggle quick add'],
    ['Esc', 'Close dialog'],
    ['?', 'Show these shortcuts'],
  ];
  return (
    <Modal title="Keyboard shortcuts" onClose={onClose}>
      <ul className="space-y-2.5">
        {rows.map(([k, desc]) => (
          <li key={k} className="flex items-center justify-between gap-3 text-sm">
            <span style={{ color: 'var(--text-muted)' }}>{desc}</span>
            <kbd className="rounded-md px-2 py-1 text-xs font-extrabold" style={{ background: 'var(--accent-soft)', color: 'var(--accent)', border: '1px solid var(--card-border)' }}>{k}</kbd>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex justify-end"><Btn onClick={onClose}>Done</Btn></div>
    </Modal>
  );
}

function SidebarNav({ page, go, user, equippedTitle, claimableCount = 0 }: { page: Page; go: (p: Page) => void; user: User | null; equippedTitle: string; claimableCount?: number }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 px-1 pb-5">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl text-white"
          style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}><Zap size={18} /></span>
        <span className="text-lg font-extrabold tracking-tight">LIFEOS</span>
      </div>
      <nav className="space-y-1" aria-label="Main">
        {NAV.map((n) => {
          const active = page === n.key;
          return (
            <button key={n.key} onClick={() => go(n.key)}
              className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-semibold transition hover:opacity-80"
              style={active
                ? { background: 'var(--nav-active-bg)', color: 'var(--nav-active-text)' }
                : { color: 'var(--text-muted)' }}>
              {n.icon} <span className="flex-1 text-left">{n.label}</span>
              {n.key === 'achievements' && claimableCount > 0 && (
                <span className="flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[10px] font-extrabold text-white"
                  style={{ background: 'var(--danger)' }}>{claimableCount > 99 ? '99+' : claimableCount}</span>
              )}
            </button>
          );
        })}
      </nav>
      <div className="mt-auto rounded-xl p-3 text-xs leading-relaxed" style={{ background: 'var(--accent-soft)', color: 'var(--text-muted)' }}>
        <p className="font-bold" style={{ color: 'var(--text)' }}>{user?.name ?? user?.email ?? 'Signed in'}</p>
        {equippedTitle && (
          <p className="truncate text-[11px] font-extrabold uppercase tracking-wide" style={{ color: 'var(--accent)' }} title={equippedTitle}>{equippedTitle}</p>
        )}
        {user && <p>{user.total_xp ?? 0} XP · Level {user.level ?? 1}</p>}
        <p className="mt-1">Press <kbd className="rounded px-1 font-bold" style={{ background: 'var(--card)', border: '1px solid var(--card-border)' }}>N</kbd> anywhere for a new task.</p>
      </div>
    </div>
  );
}

function TopBar({
  theme, setTheme, unread, user, equippedTitle, equippedFrame, onMenu, onBell, onLogout,
}: {
  theme: Theme; setTheme: (t: Theme) => void; unread: number; user: User | null;
  equippedTitle: string; equippedFrame: string;
  onMenu: () => void; onBell: () => void; onLogout: () => void;
}) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const pad = (n: number) => String(n).padStart(2, '0');
  const time = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  const dateLine = now.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
  const initials = (user?.name ?? user?.email ?? 'U').split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((s) => s[0]?.toUpperCase()).join('') || 'U';

  return (
    <header className="sticky top-0 z-30 border-b backdrop-blur-xl"
      style={{ background: 'var(--sidebar-bg)', borderColor: 'var(--card-border)' }}>
      <div className="mx-auto flex h-16 w-full max-w-7xl items-center gap-3 px-4 sm:px-6">
        <button onClick={onMenu} aria-label="Open menu" className="rounded-lg p-2 lg:hidden"><Menu size={20} /></button>
        <span className="flex items-center gap-2 lg:hidden">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg text-white" style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))' }}><Zap size={16} /></span>
          <span className="font-extrabold tracking-tight">LIFEOS</span>
        </span>
        <div className="hidden sm:block">
          <div className="text-lg font-extrabold tabular-nums leading-none tracking-tight">{time}</div>
          <div className="text-[11px] font-semibold" style={{ color: 'var(--text-muted)' }}>{dateLine}</div>
        </div>
        <div className="ml-auto flex items-center gap-1.5 sm:gap-2.5">
          <button onClick={() => setTheme(theme === 'professional' ? 'futuristic' : 'professional')}
            aria-label={`Switch to ${theme === 'professional' ? 'futuristic' : 'professional'} theme`} title="Toggle theme"
            className="rounded-full border p-2 transition hover:opacity-80"
            style={{ borderColor: 'var(--card-border)', color: 'var(--text)' }}>
            {theme === 'professional' ? <Rocket size={17} /> : <Sun size={17} />}
          </button>
          <button onClick={onBell} aria-label="Notifications" className="relative rounded-full border p-2 transition hover:opacity-80"
            style={{ borderColor: 'var(--card-border)', color: 'var(--text)' }}>
            <Bell size={17} />
            {unread > 0 && (
              <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[10px] font-extrabold text-white"
                style={{ background: 'var(--danger)' }}>{unread > 99 ? '99+' : unread}</span>
            )}
          </button>
          <span className="hidden md:block text-right leading-tight">
            <span className="block max-w-[160px] truncate text-sm font-bold">{user?.name ?? user?.email ?? 'Account'}</span>
            {equippedTitle ? (
              <span className="block max-w-[160px] truncate text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--accent)' }} title={user?.email ?? ''}>{equippedTitle}</span>
            ) : (
              <span className="block text-[11px]" style={{ color: 'var(--text-muted)' }}>{user?.email ?? ''}</span>
            )}
          </span>
          <span className="flex h-9 w-9 items-center justify-center rounded-full text-sm font-extrabold text-white"
            style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', ...frameStyle(equippedFrame) }}
            title={user?.email ?? ''}>{initials}</span>
          <button onClick={onLogout} aria-label="Log out" title="Log out" className="rounded-full border p-2 transition hover:opacity-80"
            style={{ borderColor: 'var(--card-border)', color: 'var(--text)' }}><LogOut size={17} /></button>
        </div>
      </div>
    </header>
  );
}

function ToastStack({ toasts, dismiss }: { toasts: Toast[]; dismiss: (id: number) => void }) {
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(92vw,360px)] flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} role="status"
          className="toast-in pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-sm font-medium shadow-lg"
          style={{
            background: 'var(--card)', borderColor: 'var(--card-border)', color: 'var(--text)',
            backdropFilter: 'blur(12px)',
          }}>
          {t.kind === 'success'
            ? <CheckCircle2 size={17} className="mt-0.5 shrink-0" style={{ color: 'var(--success)' }} />
            : <AlertTriangle size={17} className="mt-0.5 shrink-0" style={{ color: 'var(--danger)' }} />}
          <span className="flex-1 leading-snug">{t.msg}</span>
          <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="shrink-0 opacity-60 hover:opacity-100">×</button>
        </div>
      ))}
    </div>
  );
}
