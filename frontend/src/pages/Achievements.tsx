import { useCallback, useEffect, useState } from 'react';
import {
  Trophy, Lock, CheckCircle2, Zap, Flame, Target, Clock3, Star, Medal, Crown, Sparkles,
} from 'lucide-react';
import { api } from '../api';
import type { Achievement, Dashboard } from '../types';
import { Card, Empty, Spinner } from '../components/ui';

const ICONS: Record<string, React.ReactNode> = {
  first_task: <CheckCircle2 size={26} />,
  five_tasks: <Star size={26} />,
  daily_goal: <Target size={26} />,
  seven_streak: <Flame size={26} />,
  hundred_xp: <Medal size={26} />,
  focus_60: <Clock3 size={26} />,
  focus_600: <Clock3 size={26} />,
  no_miss_week: <Crown size={26} />,
};

export function AchievementsPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try { setData(await api.dashboard()); }
    catch (e) { setError(e instanceof Error ? e.message : 'Failed to load'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  if (loading) return <Spinner label="Loading achievements…" />;
  if (error || !data) return <Card className="text-center"><p className="font-semibold" style={{ color: 'var(--danger)' }}>{error || 'No data'} — is the backend running?</p></Card>;

  // NOTE (MVP): badges are display-only. XP for achievements is not auto-awarded by the backend.
  const badges: Achievement[] = data.achievements ?? [];
  const unlocked = badges.filter((b) => b.unlocked).length;
  const levelPct = Math.max(0, Math.min(100, (data.level_progress ?? 0) <= 1 ? (data.level_progress ?? 0) * 100 : data.level_progress));

  return (
    <div className="space-y-5 fade-up">
      <h2 className="text-2xl font-extrabold tracking-tight">Achievements</h2>

      <Card className="overflow-hidden !p-0">
        <div className="flex flex-col sm:flex-row items-center gap-6 p-6 text-white"
          style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))' }}>
          <div className="flex h-24 w-24 shrink-0 items-center justify-center rounded-full border-4 border-white/40 bg-white/15">
            <Trophy size={42} />
          </div>
          <div className="text-center sm:text-left flex-1">
            <div className="flex items-center justify-center sm:justify-start gap-2 text-sm font-bold uppercase tracking-widest opacity-90">
              <Zap size={15} /> Level {data.level}
            </div>
            <div className="mt-1 text-4xl font-extrabold">{data.total_xp} XP</div>
            <div className="mt-3 h-3 overflow-hidden rounded-full bg-black/25">
              <div className="h-full rounded-full bg-white transition-all duration-700" style={{ width: `${levelPct}%` }} />
            </div>
            <p className="mt-1.5 text-xs font-semibold opacity-90">
              {data.xp_to_next_level} XP to level {data.level + 1} · {unlocked}/{badges.length} badges unlocked
            </p>
          </div>
          <div className="flex items-center gap-1.5 rounded-full bg-black/25 px-3 py-1.5 text-sm font-bold">
            <Flame size={15} /> {data.streak_days}-day streak
          </div>
        </div>
      </Card>

      {badges.length === 0 ? <Card><Empty text="No badges defined yet." /></Card> : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {badges.map((b) => (
            <Card key={b.key} className={`text-center transition ${b.unlocked ? '' : 'opacity-60'}`}>
              <div className="mx-auto mb-2 flex h-16 w-16 items-center justify-center rounded-full"
                style={b.unlocked
                  ? { background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', color: '#fff', boxShadow: 'var(--glow)' }
                  : { background: 'var(--ring-track)', color: 'var(--text-muted)' }}>
                {b.unlocked ? (ICONS[b.key] ?? <Sparkles size={26} />) : <Lock size={24} />}
              </div>
              <p className="text-sm font-bold">{b.name}</p>
              <p className="mt-0.5 text-xs leading-snug" style={{ color: 'var(--text-muted)' }}>{b.description}</p>
              <p className="mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold"
                style={b.unlocked
                  ? { background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }
                  : { background: 'var(--ring-track)', color: 'var(--text-muted)' }}>
                {b.unlocked ? <><CheckCircle2 size={11} /> Unlocked</> : 'Locked'}
              </p>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
