import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Flame, Zap, Target, Clock3, Plus, Play, CalendarClock, AlertTriangle, CheckCircle2, Snowflake, Swords, Lock, Check, Sparkles, Trophy } from 'lucide-react';
import { api } from '../api';
import type { Challenge, CoachInsightsResponse, Dashboard as DashData, Task } from '../types';
import { CoachCard } from '../components/CoachCard';
import { Btn, Card, Empty, Spinner, PriorityBadge, inputCls, inputStyle } from '../components/ui';
import { ProgressRing, WeeklyBars } from '../components/charts';
import { FocusTimer } from '../components/FocusTimer';

type Notify = (msg: string, kind?: 'success' | 'error') => void;
type Page = 'dashboard' | 'tasks' | 'calendar' | 'focus' | 'goals' | 'accountability' | 'analytics' | 'achievements' | 'settings';

function todayStr(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function DashboardPage({
  onNavigate, onNewTask, notify, refreshSignal, bumpRefresh,
}: {
  onNavigate: (p: Page) => void;
  onNewTask: () => void;
  notify: Notify;
  refreshSignal: number;
  bumpRefresh?: () => void;
}) {
  const [data, setData] = useState<DashData | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [justDone, setJustDone] = useState<Set<number>>(new Set());
  const [challenges, setChallenges] = useState<Challenge[] | null>(null);
  const [claimingKey, setClaimingKey] = useState<string | null>(null);
  const [freezeCount, setFreezeCount] = useState<number | null>(null);
  const [quickTitle, setQuickTitle] = useState('');
  const [quickBusy, setQuickBusy] = useState(false);
  const [coach, setCoach] = useState<CoachInsightsResponse | null>(null);
  const [nextBusy, setNextBusy] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try {
      const [d, t] = await Promise.all([api.dashboard(), api.listTasks()]);
      setData(d);
      setTasks(t);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load dashboard');
    } finally { setLoading(false); }
    // Gamification v2 extras are best-effort: a 404 there must not break the dashboard.
    const [cr, fr, co] = await Promise.allSettled([api.getChallenges(), api.getStreakFreezes(), api.getCoachInsights()]);
    setChallenges(cr.status === 'fulfilled' ? (cr.value?.challenges ?? null) : null);
    setFreezeCount(fr.status === 'fulfilled' && typeof fr.value?.available === 'number' ? fr.value.available : null);
    setCoach(co.status === 'fulfilled' ? co.value : null);
  }, []);

  useEffect(() => { void load(); }, [load, refreshSignal]);

  async function toggleComplete(task: Task) {
    try {
      const res = await api.completeTask(task.id);
      setJustDone((s) => new Set(s).add(task.id));
      setTasks((ts) => ts.map((t) => (t.id === task.id ? { ...t, status: 'completed' as const } : t)));
      const xp = res.awarded_xp ?? res.xp_awarded;
      notify(xp ? `Completed “${task.title}” — +${xp} XP` : `Completed “${task.title}”`);
      bumpRefresh?.();
      void load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not complete task', 'error');
    }
  }

  async function startFocus(task: Task) {
    setNextBusy(true);
    try {
      await api.createFocus({ mode: 'focus', duration_seconds: 1500, task_id: task.id });
      notify(`Focus started — “${task.title}” (25 min)`);
      onNavigate('focus');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not start focus', 'error');
    } finally { setNextBusy(false); }
  }

  async function claimChallenge(ch: Challenge) {
    setClaimingKey(ch.key);
    try {
      const res = await api.claimChallenge(ch.key);
      if (res?.already_claimed) notify('Challenge already claimed');
      else notify(res?.awarded_xp ? `+${res.awarded_xp} XP — ${ch.title}` : `Challenge claimed: ${ch.title}`);
      bumpRefresh?.();
      void load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not claim challenge', 'error');
    } finally { setClaimingKey(null); }
  }

  async function quickAdd(e: FormEvent) {
    e.preventDefault();
    const title = quickTitle.trim();
    if (!title || quickBusy) return;
    const endOfDay = new Date();
    endOfDay.setHours(23, 59, 59, 999);
    setQuickBusy(true);
    try {
      const created = await api.createTask({
        title, priority: 'Medium', status: 'todo', deadline: endOfDay.toISOString(),
      });
      setQuickTitle('');
      if (created?.id) setTasks((ts) => [created, ...ts.filter((t) => t.id !== created.id)]);
      notify(`Added “${title}” for today`);
      bumpRefresh?.();
      void load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not add task', 'error');
    } finally { setQuickBusy(false); }
  }

  if (loading) return <Spinner label="Loading your dashboard…" />;
  if (error || !data) {
    return (
      <Card className="text-center">
        <p className="font-semibold" style={{ color: 'var(--danger)' }}>{error || 'No data'}</p>
        <p className="mt-1 text-sm" style={{ color: 'var(--text-muted)' }}>Make sure the backend is running at {api.base}.</p>
        <button onClick={load} className="mt-3 font-bold underline" style={{ color: 'var(--accent)' }}>Retry</button>
      </Card>
    );
  }

  const todayId = todayStr();
  const todaysTasks = tasks.filter((t) => {
    if (t.status === 'cancelled') return false;
    const day = (t.deadline ?? t.start_date ?? '').slice(0, 10);
    return day === todayId || (t.deadline && new Date(t.deadline).getTime() < Date.now() && t.status !== 'completed');
  });
  const levelPct = Math.max(0, Math.min(100, (data.level_progress ?? 0) <= 1 ? (data.level_progress ?? 0) * 100 : data.level_progress));
  const prodPct = Math.max(0, Math.min(100, data.productivity_score ?? 0));

  return (
    <div className="space-y-5 fade-up">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight">Dashboard</h2>
          <p className="text-sm" style={{ color: 'var(--text-muted)' }}>
            {new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })} — let&apos;s make today count.
          </p>
        </div>
        {data.overdue.length > 0 && (
          <button onClick={() => onNavigate('accountability')}
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold"
            style={{ background: 'color-mix(in srgb, var(--danger) 14%, transparent)', color: 'var(--danger)', border: '1px solid color-mix(in srgb, var(--danger) 40%, transparent)' }}>
            <AlertTriangle size={13} /> {data.overdue.length} overdue — check accountability
          </button>
        )}
      </div>

      {data.streak_at_risk && data.next_task?.task && (
        <div className="flex flex-wrap items-center gap-3 rounded-2xl border px-4 py-3"
          style={{ background: 'color-mix(in srgb, var(--warning) 14%, transparent)', borderColor: 'color-mix(in srgb, var(--warning) 45%, transparent)' }}>
          <Flame size={20} style={{ color: 'var(--warning)' }} />
          <p className="flex-1 text-sm font-semibold">Streak at risk — complete one task today to keep your streak</p>
          <Btn onClick={() => void toggleComplete(data.next_task!.task!)} disabled={nextBusy}>Complete next task</Btn>
        </div>
      )}

      {(data.claimable_count ?? 0) > 0 && (
        <button onClick={() => onNavigate('achievements')}
          className="claim-ready flex w-full flex-wrap items-center gap-3 rounded-2xl px-4 py-3 text-left text-white transition hover:opacity-95"
          style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))' }}>
          <Trophy size={20} />
          <span className="flex-1 text-sm font-bold">{data.claimable_count} reward{data.claimable_count === 1 ? '' : 's'} ready to claim</span>
          <span className="text-xs font-extrabold">Claim →</span>
        </button>
      )}

      {data.next_task && (
        data.next_task.task ? (
          <Card>
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-[180px] flex-1">
                <p className="flex flex-wrap items-center gap-2 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                  <Sparkles size={13} style={{ color: 'var(--accent)' }} /> Next best task
                  <span className="rounded-full px-2 py-0.5 text-[10px] font-extrabold" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>{data.next_task.reason}</span>
                  <PriorityBadge p={data.next_task.task.priority} />
                </p>
                <p className="mt-1.5 text-lg font-extrabold leading-snug">{data.next_task.task.title}</p>
                <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  {data.next_task.task.deadline ? `Due ${new Date(data.next_task.task.deadline).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}` : 'No deadline'}
                </p>
              </div>
              <div className="flex gap-2">
                <Btn onClick={() => void startFocus(data.next_task!.task!)} disabled={nextBusy}><Play size={15} /> Focus</Btn>
                <Btn variant="soft" onClick={() => void toggleComplete(data.next_task!.task!)} disabled={nextBusy}>✓ Complete</Btn>
              </div>
            </div>
          </Card>
        ) : (
          <Card className="!py-3">
            <p className="text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>All clear — no pending tasks 🎉</p>
          </Card>
        )
      )}

      {coach && coach.insights.length > 0 && (
        <CoachCard insights={coach.insights} summary={coach.summary} max={2} notify={notify} goto={(v) => onNavigate(v as Page)} bumpRefresh={bumpRefresh} />
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            <Clock3 size={15} style={{ color: 'var(--accent)' }} /> Focus Timer
          </h3>
          <FocusTimer size={190} onChanged={load} tasks={tasks} />
        </Card>

        <div className="grid gap-5 sm:grid-cols-2 lg:col-span-2">
          <Card className="flex flex-col items-center justify-center text-center">
            <h3 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide self-start" style={{ color: 'var(--text-muted)' }}>
              <Target size={15} style={{ color: 'var(--accent)' }} /> Productivity Score
            </h3>
            <ProgressRing pct={prodPct} size={150} stroke={13}>
              <div className="text-3xl font-extrabold">{Math.round(prodPct)}%</div>
              <div className="text-[11px] font-semibold" style={{ color: 'var(--text-muted)' }}>today</div>
            </ProgressRing>
            <p className="mt-2 text-xs" style={{ color: 'var(--text-muted)' }}>
              {data.today.done}/{data.today.total} tasks done today
            </p>
          </Card>

          <Card>
            <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
              <Zap size={15} style={{ color: 'var(--accent)' }} /> XP &amp; Level
            </h3>
            <div className="flex items-baseline gap-2">
              <span className="text-4xl font-extrabold">{data.total_xp}</span>
              <span className="text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>XP · Level {data.level}</span>
            </div>
            <div className="mt-3 h-2.5 overflow-hidden rounded-full" style={{ background: 'var(--ring-track)' }}>
              <div className="h-full rounded-full transition-all duration-700"
                style={{ width: `${levelPct}%`, background: 'linear-gradient(90deg, var(--accent), var(--accent-2))' }} />
            </div>
            <p className="mt-2 text-xs" style={{ color: 'var(--text-muted)' }}>
              {data.xp_to_next_level} XP to level {data.level + 1}
            </p>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div className="rounded-xl p-3" style={{ background: 'var(--accent-soft)' }}>
                <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                  <Flame size={14} style={{ color: 'var(--warning)' }} /> Streak
                </div>
                <div className="mt-1 text-2xl font-extrabold">{data.streak_days} <span className="text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>days</span></div>
                {freezeCount !== null && (
                  <button onClick={() => onNavigate('achievements')} title="Streak freezes available — open the Game Hub"
                    className="mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold transition hover:opacity-80"
                    style={{ background: 'color-mix(in srgb, var(--accent) 12%, transparent)', color: 'var(--accent)' }}>
                    <Snowflake size={11} /> {freezeCount} freeze{freezeCount === 1 ? '' : 's'}
                  </button>
                )}
              </div>
              <div className="rounded-xl p-3" style={{ background: 'var(--accent-soft)' }}>
                <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                  <Clock3 size={14} style={{ color: 'var(--accent)' }} /> Focus today
                </div>
                <div className="mt-1 text-2xl font-extrabold">{data.focus_minutes_today} <span className="text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>min</span></div>
              </div>
            </div>
          </Card>

          <Card className="sm:col-span-2">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Today&apos;s Tasks</h3>
              <button onClick={() => onNavigate('tasks')} className="text-xs font-bold" style={{ color: 'var(--accent)' }}>View all →</button>
            </div>
            <form onSubmit={quickAdd} className="mb-3 flex gap-2">
              <input value={quickTitle} onChange={(e) => setQuickTitle(e.target.value)} disabled={quickBusy}
                placeholder="Quick add a task for today…  (Enter)" className={`${inputCls} flex-1`} style={inputStyle}
                aria-label="Quick add a task for today" />
              <Btn type="submit" disabled={quickBusy || !quickTitle.trim()}><Plus size={15} /> {quickBusy ? 'Adding…' : 'Add'}</Btn>
            </form>
            {todaysTasks.length === 0 ? (
              <Empty text="Nothing due today. Add a task with (+ New Task) or press N." />
            ) : (
              <ul className="divide-y" style={{ borderColor: 'var(--card-border)' }}>
                {todaysTasks.slice(0, 8).map((t) => {
                  const done = t.status === 'completed' || justDone.has(t.id);
                  const overdue = !done && t.deadline && new Date(t.deadline).getTime() < Date.now();
                  return (
                    <li key={t.id} className="flex items-center gap-3 py-2.5">
                      <input type="checkbox" checked={done} disabled={done}
                        onChange={() => toggleComplete(t)} className="h-4.5 w-4.5 shrink-0 cursor-pointer"
                        style={{ width: 18, height: 18 }} aria-label={`Complete ${t.title}`} />
                      <span className={`flex-1 text-sm font-medium ${done ? 'strike-anim' : ''}`}
                        style={done ? { color: 'var(--text-muted)' } : overdue ? { color: 'var(--danger)' } : undefined}>
                        {t.title}
                      </span>
                      <PriorityBadge p={t.priority} />
                      {overdue && <span className="text-[11px] font-bold" style={{ color: 'var(--danger)' }}>overdue</span>}
                      {done && <CheckCircle2 size={16} style={{ color: 'var(--success)' }} />}
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          <Card className="sm:col-span-2">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                <Swords size={15} style={{ color: 'var(--accent)' }} /> Today&apos;s Challenges
              </h3>
              <button onClick={() => onNavigate('achievements')} className="text-xs font-bold" style={{ color: 'var(--accent)' }}>Game Hub →</button>
            </div>
            {!challenges || challenges.length === 0 ? (
              <Empty text="Challenges coming… progress updates as you complete tasks today." />
            ) : (
              <ul className="divide-y" style={{ borderColor: 'var(--card-border)' }}>
                {challenges.slice(0, 3).map((ch) => {
                  const done = ch.completed || (ch.target > 0 && ch.progress >= ch.target);
                  const pct = ch.target > 0 ? Math.max(0, Math.min(100, (ch.progress / ch.target) * 100)) : 0;
                  const busy = claimingKey === ch.key;
                  return (
                    <li key={ch.key} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5">
                      <div className="min-w-[150px] flex-1">
                        <p className="text-sm font-semibold leading-snug">{ch.title}</p>
                        <div className="mt-1.5 h-2 w-full max-w-[240px] overflow-hidden rounded-full" style={{ background: 'var(--ring-track)' }}>
                          <div className="h-full rounded-full transition-all duration-700"
                            style={{ width: `${pct}%`, background: 'linear-gradient(90deg, var(--accent), var(--accent-2))' }} />
                        </div>
                      </div>
                      <span className="text-xs font-semibold tabular-nums" style={{ color: 'var(--text-muted)' }}>{ch.progress}/{ch.target}</span>
                      <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-extrabold"
                        style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
                        <Zap size={11} /> +{ch.xp_reward} XP
                      </span>
                      {ch.claimed ? (
                        <span className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-bold"
                          style={{ background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
                          <Check size={13} /> Claimed
                        </span>
                      ) : done ? (
                        <Btn onClick={() => void claimChallenge(ch)} disabled={busy} className="claim-ready !px-2.5 !py-1.5 !text-xs">
                          {busy ? 'Claiming…' : 'Claim'}
                        </Btn>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold" style={{ color: 'var(--text-muted)' }}>
                          <Lock size={12} /> In progress
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            <CalendarClock size={15} style={{ color: 'var(--accent)' }} /> Upcoming Deadlines
          </h3>
          {data.upcoming_deadlines.length === 0 ? <Empty text="No upcoming deadlines." /> : (
            <ul className="space-y-2.5">
              {data.upcoming_deadlines.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{t.title}</p>
                    <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                      {t.deadline ? new Date(t.deadline).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'No deadline'}
                    </p>
                  </div>
                  <PriorityBadge p={t.priority} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="lg:col-span-1">
          <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>This Week</h3>
          <WeeklyBars data={data.weekly} />
        </Card>

        <Card>
          <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Quick Actions</h3>
          <div className="flex flex-col gap-2">
            <button onClick={onNewTask}
              className="flex items-center gap-2 rounded-xl px-4 py-3 text-sm font-bold text-white transition hover:opacity-90 active:scale-[0.99]"
              style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}>
              <Plus size={16} /> New Task <kbd className="ml-auto rounded px-1.5 py-0.5 text-[10px] font-bold" style={{ background: 'rgba(255,255,255,0.25)' }}>N</kbd>
            </button>
            <button onClick={() => onNavigate('focus')}
              className="flex items-center gap-2 rounded-xl border px-4 py-3 text-sm font-bold transition hover:opacity-80 active:scale-[0.99]"
              style={{ borderColor: 'var(--card-border)', color: 'var(--text)' }}>
              <Play size={16} style={{ color: 'var(--accent)' }} /> Start Focus
            </button>
            <button onClick={() => onNavigate('analytics')}
              className="flex items-center gap-2 rounded-xl border px-4 py-3 text-sm font-bold transition hover:opacity-80 active:scale-[0.99]"
              style={{ borderColor: 'var(--card-border)', color: 'var(--text)' }}>
              <Target size={16} style={{ color: 'var(--accent)' }} /> View Analytics
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
}
