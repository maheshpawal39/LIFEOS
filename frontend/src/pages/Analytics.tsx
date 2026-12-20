import { useCallback, useEffect, useState } from 'react';
import { BarChart3, Clock3, CheckCircle2, AlertTriangle, Flame, TrendingUp, TrendingDown, Hourglass, Crosshair } from 'lucide-react';
import { api } from '../api';
import type { Analytics as AnalyticsData, CoachInsightsResponse } from '../types';
import { Card, Empty, Spinner } from '../components/ui';
import { Donut, HeatmapGrid, WeeklyBars } from '../components/charts';
import { CoachCard } from '../components/CoachCard';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

export function AnalyticsPage({ notify, goto, bumpRefresh }: { notify?: Notify; goto?: (view: string) => void; bumpRefresh?: () => void } = {}) {
  const noopNotify: Notify = () => { /* no toast host */ };
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [coach, setCoach] = useState<CoachInsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try { setData(await api.analytics()); }
    catch (e) { setError(e instanceof Error ? e.message : 'Failed to load analytics'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    let cancelled = false;
    api.getCoachInsights().then((c) => { if (!cancelled) setCoach(c); }).catch(() => { if (!cancelled) setCoach(null); });
    return () => { cancelled = true; };
  }, []);

  if (loading) return <Spinner label="Loading analytics…" />;
  if (error || !data) {
    return <Card className="text-center"><p className="font-semibold" style={{ color: 'var(--danger)' }}>{error || 'No data'} — is the backend running?</p></Card>;
  }

  const hours = Array.from({ length: 24 }, (_, h) => data.focus_by_hour[String(h)] ?? data.focus_by_hour[String(h).padStart(2, '0')] ?? 0);
  const maxHour = Math.max(1, ...hours);
  const peakHour = hours.indexOf(maxHour);
  const { totals } = data;

  const statCards = [
    { label: 'Completion rate', value: `${Math.round((totals.completion_rate ?? 0) <= 1 ? (totals.completion_rate ?? 0) * 100 : totals.completion_rate)}%`, icon: <CheckCircle2 size={16} style={{ color: 'var(--success)' }} /> },
    { label: 'Tasks completed', value: String(totals.tasks_completed), icon: <BarChart3 size={16} style={{ color: 'var(--accent)' }} /> },
    { label: 'Focus minutes', value: String(totals.focus_minutes), icon: <Clock3 size={16} style={{ color: 'var(--accent)' }} /> },
    { label: 'Missed deadlines', value: String(totals.missed_deadlines), icon: <AlertTriangle size={16} style={{ color: 'var(--danger)' }} /> },
  ];

  return (
    <div className="space-y-5 fade-up">
      <h2 className="text-2xl font-extrabold tracking-tight">Analytics</h2>

      <div className="grid gap-4 sm:grid-cols-3">
        <Card className="!p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            {data.week_over_week?.delta_pct != null && data.week_over_week.delta_pct < 0
              ? <TrendingDown size={15} style={{ color: 'var(--danger)' }} />
              : <TrendingUp size={15} style={{ color: 'var(--success)' }} />} Week over week
          </div>
          {data.week_over_week ? (
            <>
              <div className="mt-1.5 text-2xl font-extrabold">
                {data.week_over_week.delta_pct == null ? '—' : (
                  <span style={{ color: data.week_over_week.delta_pct < 0 ? 'var(--danger)' : 'var(--success)' }}>
                    {data.week_over_week.delta_pct > 0 ? '▲' : data.week_over_week.delta_pct < 0 ? '▼' : '■'} {Math.abs(data.week_over_week.delta_pct)}%
                  </span>
                )}
              </div>
              <p className="text-xs" style={{ color: 'var(--text-muted)' }}>This week {data.week_over_week.this_completed} vs last week {data.week_over_week.last_completed}</p>
            </>
          ) : <div className="mt-1.5 text-2xl font-extrabold" style={{ color: 'var(--text-muted)' }}>—</div>}
        </Card>
        <Card className="!p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            <Hourglass size={15} style={{ color: 'var(--accent)' }} /> Best hour
          </div>
          {data.best_hour ? (
            <>
              <div className="mt-1.5 text-2xl font-extrabold">{String(data.best_hour.hour).padStart(2, '0')}:00</div>
              <p className="text-xs" style={{ color: 'var(--text-muted)' }}>{data.best_hour.minutes} focus minutes in last 30 days</p>
            </>
          ) : <div className="mt-1.5 text-2xl font-extrabold" style={{ color: 'var(--text-muted)' }}>—</div>}
        </Card>
        <Card className="!p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            <Crosshair size={15} style={{ color: 'var(--accent)' }} /> Estimate accuracy
          </div>
          {data.estimate_accuracy_pct != null ? (
            <>
              <div className="mt-1.5 text-2xl font-extrabold">{data.estimate_accuracy_pct}%</div>
              <p className="text-xs" style={{ color: 'var(--text-muted)' }}>Actual vs estimated time on completed tasks</p>
            </>
          ) : <div className="mt-1.5 text-2xl font-extrabold" style={{ color: 'var(--text-muted)' }}>—</div>}
        </Card>
      </div>

      {coach && coach.insights.length > 0 && (
        <CoachCard insights={coach.insights} summary={coach.summary} max={3} notify={notify ?? noopNotify} goto={goto ?? (() => { /* no nav host */ })} bumpRefresh={bumpRefresh} />
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {statCards.map((s) => (
          <Card key={s.label} className="!p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>{s.icon} {s.label}</div>
            <div className="mt-1.5 text-2xl font-extrabold">{s.value}</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Weekly — completed vs planned</h3>
          <WeeklyBars data={data.weekly} height={160} />
        </Card>
        <Card>
          <h3 className="mb-1 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Focus by hour</h3>
          <p className="mb-3 flex items-center gap-1.5 text-sm font-semibold" style={{ color: 'var(--accent)' }}>
            <Flame size={14} /> Most productive: {String(peakHour).padStart(2, '0')}:00
            <span className="font-normal" style={{ color: 'var(--text-muted)' }}>({hours[peakHour]} min)</span>
          </p>
          <div className="flex h-32 items-end gap-[3px]">
            {hours.map((v, h) => (
              <div key={h} title={`${String(h).padStart(2, '0')}:00 — ${v} min`}
                className="flex-1 rounded-t transition-all duration-500"
                style={{
                  height: `${(v / maxHour) * 100}%`, minHeight: v > 0 ? 4 : 1,
                  background: h === peakHour ? 'linear-gradient(180deg, var(--accent-2), var(--accent))' : 'var(--ring-track)',
                }} />
            ))}
          </div>
          <div className="mt-1 flex justify-between text-[10px]" style={{ color: 'var(--text-muted)' }}><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>23:00</span></div>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Tasks by category</h3>
          {Object.keys(data.category.by_category ?? {}).length === 0
            ? <Empty text="No category data yet." />
            : <Donut byCategory={data.category.by_category} />}
        </Card>
        <Card>
          <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Activity heatmap</h3>
          <HeatmapGrid data={data.heatmap ?? []} />
        </Card>
      </div>
    </div>
  );
}
