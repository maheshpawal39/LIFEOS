import React from 'react';

/** Circular progress ring (SVG). */
export function ProgressRing({
  pct, size = 150, stroke = 12, color, children,
}: { pct: number; size?: number; stroke?: number; color?: string; children?: React.ReactNode }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, pct));
  const col = color ?? 'var(--accent)';
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90 neon-ring">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} style={{ stroke: 'var(--ring-track)' }} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c - (clamped / 100) * c}
          style={{ stroke: col, transition: 'stroke-dashoffset 0.4s ease' }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-3">{children}</div>
    </div>
  );
}

export interface WeekPoint { date: string; completed: number; planned: number; focus_minutes?: number; }

export function WeeklyBars({ data, height = 140 }: { data: WeekPoint[]; height?: number }) {
  const max = Math.max(1, ...data.map((d) => Math.max(d.completed, d.planned)));
  return (
    <div>
      <div className="flex items-end gap-2 sm:gap-3" style={{ height }}>
        {data.map((d, i) => (
          <div key={i} className="flex flex-1 flex-col items-center justify-end gap-1 h-full">
            <div className="flex items-end gap-1 w-full justify-center h-full">
              <div title={`Planned: ${d.planned}`} className="w-3 sm:w-4 rounded-t-md transition-all duration-500"
                style={{ height: `${(d.planned / max) * 100}%`, minHeight: d.planned > 0 ? 4 : 0, background: 'var(--ring-track)' }} />
              <div title={`Completed: ${d.completed}`} className="w-3 sm:w-4 rounded-t-md transition-all duration-500"
                style={{ height: `${(d.completed / max) * 100}%`, minHeight: d.completed > 0 ? 4 : 0, background: 'var(--accent)' }} />
            </div>
            <div className="text-[10px] font-semibold" style={{ color: 'var(--text-muted)' }}>
              {new Date(d.date + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'narrow' })}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2 flex gap-4 text-[11px]" style={{ color: 'var(--text-muted)' }}>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: 'var(--accent)' }} /> Completed</span>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: 'var(--ring-track)' }} /> Planned</span>
      </div>
    </div>
  );
}

const DONUT_COLORS = ['#2563eb', '#7c3aed', '#06b6d4', '#16a34a', '#d97706', '#db2777', '#64748b', '#0d9488'];

export function Donut({ byCategory, size = 180 }: { byCategory: Record<string, { done: number; total: number }>; size?: number }) {
  const entries = Object.entries(byCategory);
  const total = entries.reduce((s, [, v]) => s + v.total, 0);
  if (total === 0) return <div className="text-sm py-6 text-center" style={{ color: 'var(--text-muted)' }}>No tasks yet.</div>;
  const r = 70; const c = 2 * Math.PI * r;
  let acc = 0;
  return (
    <div className="flex flex-col sm:flex-row items-center gap-5">
      <svg width={size} height={size} viewBox="0 0 180 180" className="-rotate-90 shrink-0">
        <circle cx="90" cy="90" r={r} fill="none" strokeWidth="22" style={{ stroke: 'var(--ring-track)' }} />
        {entries.map(([name, v], i) => {
          const frac = v.total / total;
          const dash = frac * c;
          const el = (
            <circle key={name} cx="90" cy="90" r={r} fill="none" strokeWidth="22"
              stroke={DONUT_COLORS[i % DONUT_COLORS.length]}
              strokeDasharray={`${Math.max(0, dash - 2)} ${c - dash + 2}`}
              strokeDashoffset={-acc * c} />
          );
          acc += frac;
          return el;
        })}
      </svg>
      <ul className="space-y-1.5 text-sm w-full">
        {entries.map(([name, v], i) => (
          <li key={name} className="flex items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: DONUT_COLORS[i % DONUT_COLORS.length] }} />
              {name || 'Uncategorized'}
            </span>
            <span style={{ color: 'var(--text-muted)' }}>{v.done}/{v.total}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function HeatmapGrid({ data }: { data: { date: string; count: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  const colorFor = (n: number) => {
    if (n === 0) return 'var(--ring-track)';
    const a = 0.25 + (n / max) * 0.75;
    return `color-mix(in srgb, var(--accent) ${Math.round(a * 100)}%, transparent)`;
  };
  return (
    <div>
      <div className="flex flex-wrap gap-1">
        {data.map((d, i) => (
          <div key={i} title={`${d.date}: ${d.count}`}
            className="h-3.5 w-3.5 rounded-[3px] transition hover:scale-125"
            style={{ background: colorFor(d.count) }} />
        ))}
      </div>
      <div className="mt-2 flex items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-muted)' }}>
        Less
        {[0, 1, 2, 3].map((k) => (
          <span key={k} className="h-3 w-3 rounded-[3px]" style={{ background: colorFor(Math.round((max * (k + 1)) / 4)) }} />
        ))}
        More · last 84 days
      </div>
    </div>
  );
}
