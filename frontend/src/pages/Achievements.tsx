import { useCallback, useEffect, useState } from 'react';
import {
  Trophy, Lock, CheckCircle2, Zap, Flame, Target, Clock3, Star, Medal, Crown, Sparkles,
  Swords, Flag, Gift, Snowflake, Timer, Gem, Check, ShieldCheck,
} from 'lucide-react';
import { api } from '../api';
import type {
  Achievement, AwardResponse, Challenge, Dashboard, Mission, Records, Reward, StreakFreezesResponse,
} from '../types';
import { Btn, Card, Empty, Spinner } from '../components/ui';
import { ProgressRing } from '../components/charts';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

const ICONS: Record<string, React.ReactNode> = {
  first_task: <CheckCircle2 size={26} />,
  five_tasks: <Star size={26} />,
  thirty_tasks: <Star size={26} />,
  hundred_xp: <Medal size={26} />,
  daily_goal: <Target size={26} />,
  seven_streak: <Flame size={26} />,
  focus_60: <Clock3 size={26} />,
  focus_600: <Clock3 size={26} />,
  focus_1500: <Clock3 size={26} />,
  no_miss_week: <Crown size={26} />,
  level_5: <Crown size={26} />,
  perfect_day: <Sparkles size={26} />,
};

function readLs(key: string): string {
  try { return localStorage.getItem(key) ?? ''; } catch { return ''; }
}
function writeLs(key: string, value: string): void {
  try { localStorage.setItem(key, value); } catch { /* ignore */ }
}
function yesterdayStr(): string {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function fmtDay(s: string | null | undefined): string {
  if (!s) return '—';
  const d = new Date(`${s.slice(0, 10)}T00:00:00`);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
}
function pctOf(progress: number, target: number): number {
  if (!target || target <= 0) return 0;
  return Math.max(0, Math.min(100, (progress / target) * 100));
}

interface QuestLike { key: string; title: string; target: number; progress: number; completed: boolean; claimed: boolean; xp_reward: number; }

function ProgressBar({ progress, target, height = 8 }: { progress: number; target: number; height?: number }) {
  return (
    <div className="w-full overflow-hidden rounded-full" style={{ height, background: 'var(--ring-track)' }}>
      <div className="h-full rounded-full transition-all duration-700"
        style={{ width: `${pctOf(progress, target)}%`, background: 'linear-gradient(90deg, var(--accent), var(--accent-2))' }} />
    </div>
  );
}

function QuestCard({ item, busy, onClaim }: { item: QuestLike; busy: boolean; onClaim: () => void }) {
  const done = item.completed || pctOf(item.progress, item.target) >= 100;
  return (
    <Card className={item.claimed ? 'opacity-80' : ''}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-bold leading-snug">{item.title}</p>
        <span className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-extrabold text-white"
          style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))' }}>
          <Zap size={11} /> +{item.xp_reward} XP
        </span>
      </div>
      <div className="mt-3">
        <ProgressBar progress={item.progress} target={item.target} />
        <div className="mt-1.5 flex items-center justify-between text-[11px] font-semibold" style={{ color: 'var(--text-muted)' }}>
          <span>{item.progress}/{item.target}</span>
          <span>{Math.round(pctOf(item.progress, item.target))}%</span>
        </div>
      </div>
      <div className="mt-3">
        {item.claimed ? (
          <span className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-bold"
            style={{ background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
            <Check size={15} /> Claimed +{item.xp_reward} XP
          </span>
        ) : done ? (
          <Btn onClick={onClaim} disabled={busy} className={`claim-ready w-full justify-center`}>
            {busy ? 'Claiming…' : <>Claim +{item.xp_reward} XP</>}
          </Btn>
        ) : (
          <Btn variant="ghost" disabled className="w-full justify-center">
            <Lock size={13} /> {item.progress}/{item.target}
          </Btn>
        )}
      </div>
    </Card>
  );
}

function SectionHead({ icon, title, sub }: { icon: React.ReactNode; title: string; sub?: string }) {
  return (
    <div className="mb-3">
      <h3 className="flex items-center gap-2 text-base font-extrabold tracking-tight">
        <span style={{ color: 'var(--accent)' }}>{icon}</span> {title}
      </h3>
      {sub && <p className="mt-0.5 text-xs" style={{ color: 'var(--text-muted)' }}>{sub}</p>}
    </div>
  );
}

export function AchievementsPage({ notify, bumpRefresh }: { notify?: Notify; bumpRefresh?: () => void } = {}) {
  const toast: Notify = notify ?? (() => undefined);
  const bump: () => void = bumpRefresh ?? (() => undefined);

  const [dash, setDash] = useState<Dashboard | null>(null);
  const [challenges, setChallenges] = useState<Challenge[] | null>(null);
  const [challengesDate, setChallengesDate] = useState('');
  const [missions, setMissions] = useState<Mission[] | null>(null);
  const [weekStart, setWeekStart] = useState('');
  const [weekEnd, setWeekEnd] = useState('');
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  const [rewards, setRewards] = useState<Reward[] | null>(null);
  const [records, setRecords] = useState<Records | null>(null);
  const [freezes, setFreezes] = useState<StreakFreezesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [confirmFreeze, setConfirmFreeze] = useState(false);
  const [equippedTitle, setEquippedTitle] = useState<string>(() => readLs('lifeos-title'));
  const [equippedFrame, setEquippedFrame] = useState<string>(() => readLs('lifeos-frame'));

  const load = useCallback(async () => {
    const results = await Promise.allSettled([
      api.dashboard(),
      api.getChallenges(),
      api.getMissions(),
      api.getAchievements(),
      api.getRewards(),
      api.getRecords(),
      api.getStreakFreezes(),
    ]);
    const ok = <T,>(r: PromiseSettledResult<T>): T | undefined => (r.status === 'fulfilled' ? r.value : undefined);

    const d = ok(results[0]);
    if (d) setDash(d);

    const c = ok(results[1]);
    setChallenges(c?.challenges ?? null);
    setChallengesDate(c?.date ?? '');

    const m = ok(results[2]);
    setMissions(m?.missions ?? null);
    setWeekStart(m?.week_start ?? '');
    setWeekEnd(m?.week_end ?? '');

    const a = ok(results[3]);
    setAchievements(Array.isArray(a) && a.length > 0 ? a : (d?.achievements ?? a ?? []));

    const rw = ok(results[4]);
    setRewards(rw?.rewards ?? null);

    setRecords(ok(results[5]) ?? null);
    setFreezes(ok(results[6]) ?? null);
    setEquippedTitle(readLs('lifeos-title'));
    setEquippedFrame(readLs('lifeos-frame'));
    setLoading(false);
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function claimXp(busy: string, fn: () => Promise<AwardResponse>, label: string) {
    setBusyKey(busy);
    try {
      const res = await fn();
      if (res?.already_claimed) toast('Already claimed — no extra XP awarded');
      else if (res?.awarded_xp) toast(`+${res.awarded_xp} XP — ${label}`);
      else toast(label);
      bump();
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Claim failed', 'error');
    } finally { setBusyKey(null); }
  }

  async function claimReward(r: Reward) {
    setBusyKey(`reward:${r.key}`);
    try {
      const res = await api.claimReward(r.key);
      toast(res?.owned ? `“${r.title}” is yours` : `Reward claimed: ${r.title}`);
      bump();
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Could not claim reward', 'error');
    } finally { setBusyKey(null); }
  }

  function equipTitle(r: Reward) {
    writeLs('lifeos-title', r.title);
    setEquippedTitle(r.title);
    bump();
    toast(`Title equipped: ${r.title}`);
  }
  function equipFrame(r: Reward) {
    writeLs('lifeos-frame', r.key);
    setEquippedFrame(r.key);
    bump();
    toast(`Frame equipped: ${r.title}`);
  }

  async function applyFreeze() {
    const date = yesterdayStr();
    setBusyKey('freeze');
    try {
      await api.applyStreakFreeze(date);
      toast(`Streak freeze applied for ${fmtDay(date)} — streak saved`);
      setConfirmFreeze(false);
      bump();
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Could not apply streak freeze', 'error');
    } finally { setBusyKey(null); }
  }

  if (loading) return <Spinner label="Loading Game Hub…" />;

  const level = dash?.level ?? records?.level ?? 1;
  const totalXp = dash?.total_xp ?? records?.total_xp ?? 0;
  const xpToNext = dash?.xp_to_next_level;
  const levelPct = dash ? Math.max(0, Math.min(100, (dash.level_progress ?? 0) <= 1 ? (dash.level_progress ?? 0) * 100 : dash.level_progress)) : 0;
  const streak = dash?.streak_days ?? records?.current_streak ?? 0;
  const unlockedCount = achievements.filter((a) => a.unlocked).length;
  const claimedCount = achievements.filter((a) => a.claimed).length;

  // Yesterday productivity — exact date match first, then second-to-last
  // entry of the ascending 30-day history (today is last).
  const yStr = yesterdayStr();
  const last30 = records?.last_30_days ?? [];
  const yEntry = last30.find((d) => d.date === yStr) ?? (last30.length >= 2 ? last30[last30.length - 2] : undefined);
  const yesterdayProductive: boolean | null = yEntry ? !!yEntry.productive : null;
  const freezeAvailable = freezes?.available ?? 0;
  const canApplyFreeze = freezeAvailable > 0 && yesterdayProductive === false;

  const recordCards: { icon: React.ReactNode; label: string; value: string; sub?: string }[] = [
    { icon: <Flame size={17} style={{ color: 'var(--warning)' }} />, label: 'Best streak', value: records ? `${records.best_streak} days` : '—' },
    { icon: <Zap size={17} style={{ color: 'var(--accent)' }} />, label: 'Current streak', value: records ? `${records.current_streak} days` : '—' },
    {
      icon: <CheckCircle2 size={17} style={{ color: 'var(--success)' }} />, label: 'Best day',
      value: records?.best_day ? `${records.best_day.tasks_completed} tasks` : '—',
      sub: records?.best_day ? fmtDay(records.best_day.date) : undefined,
    },
    {
      icon: <Clock3 size={17} style={{ color: 'var(--accent)' }} />, label: 'Max focus day',
      value: records?.max_focus_day ? `${records.max_focus_day.minutes} min` : '—',
      sub: records?.max_focus_day ? fmtDay(records.max_focus_day.date) : undefined,
    },
    { icon: <Timer size={17} style={{ color: 'var(--accent-2)' }} />, label: 'Total focus', value: records ? `${records.total_focus_minutes} min` : '—' },
    { icon: <Trophy size={17} style={{ color: 'var(--warning)' }} />, label: 'Perfect days', value: records ? String(records.perfect_days) : '—' },
  ];

  return (
    <div className="space-y-6 fade-up">
      <div>
        <h2 className="text-2xl font-extrabold tracking-tight">Game Hub</h2>
        <p className="text-sm" style={{ color: 'var(--text-muted)' }}>Challenges, missions, achievements and rewards — earn XP, keep the streak.</p>
      </div>

      {/* Level hero */}
      <Card className="overflow-hidden !p-0">
        <div className="flex flex-col items-center gap-6 p-6 text-white sm:flex-row"
          style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))' }}>
          <ProgressRing pct={levelPct} size={132} stroke={11} color="#ffffff">
            <div className="text-[10px] font-bold uppercase tracking-widest opacity-90">Level</div>
            <div className="text-4xl font-extrabold leading-none">{level}</div>
          </ProgressRing>
          <div className="flex-1 text-center sm:text-left">
            {equippedTitle && (
              <span className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-black/25 px-3 py-1 text-xs font-extrabold uppercase tracking-wide">
                <Crown size={13} /> {equippedTitle}
              </span>
            )}
            <div className="text-4xl font-extrabold">{totalXp} XP</div>
            <div className="mt-3 h-3 overflow-hidden rounded-full bg-black/25">
              <div className="h-full rounded-full bg-white transition-all duration-700" style={{ width: `${levelPct}%` }} />
            </div>
            <p className="mt-1.5 text-xs font-semibold opacity-90">
              {xpToNext !== undefined ? `${xpToNext} XP to level ${level + 1} · ` : ''}
              {claimedCount}/{achievements.length} achievements claimed · {unlockedCount} unlocked
            </p>
          </div>
          <div className="flex items-center gap-1.5 rounded-full bg-black/25 px-3 py-1.5 text-sm font-bold shrink-0">
            <Flame size={15} /> {streak}-day streak
          </div>
        </div>
      </Card>

      {/* Daily challenges */}
      <section>
        <SectionHead icon={<Swords size={18} />} title="Daily Challenges"
          sub={challengesDate ? `Today · ${fmtDay(challengesDate)} — refreshes daily` : 'Today — refreshes daily'} />
        {!challenges || challenges.length === 0 ? (
          <Card><Empty text="Challenges coming… complete tasks and focus to light them up." /></Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {challenges.map((ch) => (
              <QuestCard key={ch.key} item={ch} busy={busyKey === `challenge:${ch.key}`}
                onClaim={() => void claimXp(`challenge:${ch.key}`, () => api.claimChallenge(ch.key), `Challenge claimed: ${ch.title}`)} />
            ))}
          </div>
        )}
      </section>

      {/* Weekly missions */}
      <section>
        <SectionHead icon={<Flag size={18} />} title="Weekly Missions"
          sub={weekStart ? `${fmtDay(weekStart)} — ${fmtDay(weekEnd)}` : 'This week (Mon–Sun)'} />
        {!missions || missions.length === 0 ? (
          <Card><Empty text="Missions coming… weekly goals will appear here." /></Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {missions.map((mi) => (
              <QuestCard key={mi.key} item={mi} busy={busyKey === `mission:${mi.key}`}
                onClaim={() => void claimXp(`mission:${mi.key}`, () => api.claimMission(mi.key), `Mission claimed: ${mi.title}`)} />
            ))}
          </div>
        )}
      </section>

      {/* Achievements */}
      <section>
        <SectionHead icon={<Trophy size={18} />} title="Achievements"
          sub={`${claimedCount} claimed · ${unlockedCount} unlocked`} />
        {achievements.length === 0 ? (
          <Card><Empty text="Achievements coming… complete tasks to unlock your first badge." /></Card>
        ) : (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {achievements.map((b) => {
              const busy = busyKey === `achievement:${b.key}`;
              return (
                <Card key={b.key} className={`text-center transition ${b.unlocked || b.claimed ? '' : 'opacity-60'}`}>
                  <div className="mx-auto mb-2 flex h-16 w-16 items-center justify-center rounded-full"
                    style={b.unlocked || b.claimed
                      ? { background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', color: '#fff', boxShadow: 'var(--glow)' }
                      : { background: 'var(--ring-track)', color: 'var(--text-muted)' }}>
                    {b.unlocked || b.claimed ? (ICONS[b.key] ?? <Sparkles size={26} />) : <Lock size={24} />}
                  </div>
                  <p className="text-sm font-bold">{b.name}</p>
                  <p className="mt-0.5 text-xs leading-snug" style={{ color: 'var(--text-muted)' }}>{b.description}</p>
                  {typeof b.xp_reward === 'number' && b.xp_reward > 0 && (
                    <p className="mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-extrabold"
                      style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
                      <Zap size={11} /> +{b.xp_reward} XP
                    </p>
                  )}
                  <div className="mt-2.5">
                    {b.claimed ? (
                      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold"
                        style={{ background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
                        <Check size={12} /> Claimed
                      </span>
                    ) : b.unlocked ? (
                      <Btn onClick={() => void claimXp(`achievement:${b.key}`, () => api.claimAchievement(b.key), `Achievement claimed: ${b.name}`)}
                        disabled={busy} className="claim-ready !px-3 !py-1.5 !text-xs">
                        {busy ? 'Claiming…' : <>Claim{b.xp_reward ? ` +${b.xp_reward} XP` : ''}</>}
                      </Btn>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold"
                        style={{ background: 'var(--ring-track)', color: 'var(--text-muted)' }}>
                        <Lock size={11} /> Locked
                      </span>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Rewards */}
      <section>
        <SectionHead icon={<Gift size={18} />} title="Rewards"
          sub="Titles and frames unlock as you level up — equip a title to show it in the sidebar and topbar." />
        {!rewards || rewards.length === 0 ? (
          <Card><Empty text="Rewards coming… level up to unlock titles and frames." /></Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {rewards.map((r) => {
              const busy = busyKey === `reward:${r.key}`;
              const isEquipped = r.kind === 'title' ? equippedTitle === r.title : equippedFrame === r.key;
              return (
                <Card key={r.key} className={!r.unlocked ? 'opacity-70' : ''}>
                  <div className="flex items-start justify-between gap-2">
                    <span className="flex h-11 w-11 items-center justify-center rounded-full"
                      style={r.unlocked
                        ? { background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', color: '#fff', boxShadow: 'var(--glow)' }
                        : { background: 'var(--ring-track)', color: 'var(--text-muted)' }}>
                      {r.kind === 'title' ? <Crown size={20} /> : <Gem size={20} />}
                    </span>
                    <span className="rounded-full px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide"
                      style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
                      {r.kind === 'title' ? 'Title' : 'Frame'}
                    </span>
                  </div>
                  <p className="mt-2.5 text-sm font-bold">{r.title}</p>
                  <p className="mt-0.5 flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                    {r.unlocked
                      ? (r.owned ? 'Owned forever' : 'Unlocked — yours to claim')
                      : <><Lock size={11} /> Level {r.unlock_level}</>}
                  </p>
                  <div className="mt-3">
                    {!r.unlocked ? (
                      <Btn variant="ghost" disabled className="w-full justify-center"><Lock size={13} /> Level {r.unlock_level}</Btn>
                    ) : !r.owned ? (
                      <Btn onClick={() => void claimReward(r)} disabled={busy} className="w-full justify-center">
                        {busy ? 'Claiming…' : 'Claim'}
                      </Btn>
                    ) : isEquipped ? (
                      <span className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-bold"
                        style={{ background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
                        <Check size={15} /> Equipped
                      </span>
                    ) : (
                      <Btn variant="soft" onClick={() => (r.kind === 'title' ? equipTitle(r) : equipFrame(r))} className="w-full justify-center">
                        Equip
                      </Btn>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Personal records */}
      <section>
        <SectionHead icon={<Timer size={18} />} title="Personal Records"
          sub={records ? `${records.total_tasks_completed} tasks completed all-time · ${records.total_xp} XP total` : undefined} />
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          {recordCards.map((rc) => (
            <Card key={rc.label} className="!p-4">
              <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                {rc.icon} {rc.label}
              </div>
              <div className="mt-1.5 text-xl font-extrabold">{rc.value}</div>
              {rc.sub && <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{rc.sub}</div>}
            </Card>
          ))}
        </div>
      </section>

      {/* Streak freeze */}
      <section>
        <SectionHead icon={<Snowflake size={18} />} title="Streak Freeze"
          sub="A freeze covers a missed day so your streak survives it." />
        <Card>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <div className="flex items-center gap-3">
              <span className="flex h-12 w-12 items-center justify-center rounded-full text-white shrink-0"
                style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}>
                <Snowflake size={22} />
              </span>
              <div>
                <div className="text-2xl font-extrabold leading-none">
                  {freezes ? freezeAvailable : '—'} <span className="text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>available</span>
                </div>
                <p className="mt-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                  Earn one by claiming the 7-day streak achievement.
                </p>
              </div>
            </div>
            <div className="sm:ml-auto sm:text-right">
              {!freezes ? (
                <p className="text-sm" style={{ color: 'var(--text-muted)' }}>Freeze status unavailable right now.</p>
              ) : freezeAvailable <= 0 ? (
                <p className="inline-flex items-center gap-1.5 text-sm font-semibold" style={{ color: 'var(--text-muted)' }}>
                  <ShieldCheck size={15} /> No freezes available yet
                </p>
              ) : yesterdayProductive === true ? (
                <p className="inline-flex items-center gap-1.5 text-sm font-semibold" style={{ color: 'var(--success)' }}>
                  <CheckCircle2 size={15} /> Yesterday already counted as productive
                </p>
              ) : yesterdayProductive === null ? (
                <p className="text-sm" style={{ color: 'var(--text-muted)' }}>Couldn&apos;t verify yesterday in your history.</p>
              ) : confirmFreeze ? (
                <div className="rounded-xl p-3 text-left" style={{ background: 'var(--accent-soft)' }}>
                  <p className="text-sm font-semibold">Apply a freeze to {fmtDay(yStr)}?</p>
                  <p className="mt-0.5 text-xs" style={{ color: 'var(--text-muted)' }}>This spends 1 freeze and marks yesterday as productive.</p>
                  <div className="mt-2.5 flex gap-2">
                    <Btn onClick={() => void applyFreeze()} disabled={busyKey === 'freeze'}>
                      {busyKey === 'freeze' ? 'Applying…' : 'Apply freeze'}
                    </Btn>
                    <Btn variant="ghost" onClick={() => setConfirmFreeze(false)} disabled={busyKey === 'freeze'}>Cancel</Btn>
                  </div>
                </div>
              ) : (
                <Btn onClick={() => setConfirmFreeze(true)} disabled={!canApplyFreeze}>
                  <Snowflake size={15} /> Apply to yesterday
                </Btn>
              )}
            </div>
          </div>

          {last30.length > 0 && (
            <div className="mt-4 border-t pt-3" style={{ borderColor: 'var(--card-border)' }}>
              <p className="mb-2 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Last 30 days</p>
              <div className="flex flex-wrap gap-1">
                {last30.map((d) => (
                  <span key={d.date} title={`${fmtDay(d.date)} — ${d.productive ? 'productive' : 'missed'}`}
                    className="h-3 w-3 rounded-[3px] transition hover:scale-125"
                    style={{ background: d.productive ? 'var(--success)' : 'var(--ring-track)' }} />
                ))}
              </div>
            </div>
          )}
          {freezes && freezes.freezes.length > 0 && (
            <ul className="mt-3 space-y-1 text-xs" style={{ color: 'var(--text-muted)' }}>
              {freezes.freezes.slice(0, 5).map((f) => (
                <li key={f.id} className="flex flex-wrap gap-x-2">
                  <span className="font-semibold" style={{ color: 'var(--text)' }}>{f.source}</span>
                  <span>earned {fmtDay(f.earned_at)}</span>
                  {f.used_for_date && <span>· used for {fmtDay(f.used_for_date)}</span>}
                  {!f.used_for_date && <span>· available</span>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>
    </div>
  );
}
