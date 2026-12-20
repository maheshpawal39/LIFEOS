import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { api } from '../api';
import type { Task } from '../types';
import { Card, Empty, PriorityBadge, Spinner } from '../components/ui';

function dayKey(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function todayKey(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

export function CalendarPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [cursor, setCursor] = useState(() => {
    const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1);
  });
  const [selected, setSelected] = useState<string>(todayKey());

  const load = useCallback(async () => {
    try { setTasks(await api.listTasks()); } catch { setTasks([]); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const byDay = useMemo(() => {
    const m = new Map<string, Task[]>();
    for (const t of tasks) {
      const k = dayKey(t.deadline ?? t.start_date);
      if (!k) continue;
      if (!m.has(k)) m.set(k, []);
      m.get(k)!.push(t);
    }
    return m;
  }, [tasks]);

  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const firstDow = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const cells: (string | null)[] = [
    ...Array.from({ length: firstDow }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => {
      const pad = (n: number) => String(n).padStart(2, '0');
      return `${year}-${pad(month + 1)}-${pad(i + 1)}`;
    }),
  ];
  const selectedTasks = byDay.get(selected) ?? [];
  const isToday = (k: string) => k === todayKey();

  if (loading) return <Spinner label="Loading calendar…" />;

  return (
    <div className="space-y-5 fade-up">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-extrabold tracking-tight">Calendar</h2>
        <div className="flex items-center gap-2">
          <button aria-label="Previous month" className="rounded-lg border p-2 transition hover:opacity-80"
            style={{ borderColor: 'var(--card-border)' }}
            onClick={() => setCursor(new Date(year, month - 1, 1))}><ChevronLeft size={16} /></button>
          <span className="min-w-[150px] text-center text-sm font-bold">
            {cursor.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}
          </span>
          <button aria-label="Next month" className="rounded-lg border p-2 transition hover:opacity-80"
            style={{ borderColor: 'var(--card-border)' }}
            onClick={() => setCursor(new Date(year, month + 1, 1))}><ChevronRight size={16} /></button>
          <button onClick={() => { const d = new Date(); setCursor(new Date(d.getFullYear(), d.getMonth(), 1)); setSelected(todayKey()); }}
            className="rounded-lg px-3 py-2 text-xs font-bold text-white transition hover:opacity-90" style={{ background: 'var(--accent)' }}>Today</button>
        </div>
      </div>

      <Card className="!p-3 sm:!p-5">
        <div className="grid grid-cols-7 gap-1 text-center">
          {WEEKDAYS.map((d) => (
            <div key={d} className="py-1 text-[11px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>{d}</div>
          ))}
          {cells.map((k, i) => {
            if (!k) return <div key={i} />;
            const dayTasks = byDay.get(k) ?? [];
            const sel = k === selected;
            return (
              <button key={k} onClick={() => setSelected(k)}
                className="flex min-h-[64px] sm:min-h-[84px] flex-col items-start rounded-xl border p-1.5 text-left transition hover:scale-[1.02]"
                style={{
                  borderColor: sel ? 'var(--accent)' : 'transparent',
                  background: sel ? 'var(--accent-soft)' : isToday(k) ? 'color-mix(in srgb, var(--accent) 8%, transparent)' : 'transparent',
                  boxShadow: isToday(k) && !sel ? 'inset 0 0 0 1px var(--card-border)' : undefined,
                }}>
                <span className="text-sm font-bold" style={isToday(k) ? { color: 'var(--accent)' } : undefined}>
                  {parseInt(k.slice(8, 10), 10)}
                </span>
                {dayTasks.length > 0 && (
                  <span className="mt-auto flex items-center gap-1">
                    <span className="h-1.5 w-1.5 rounded-full" style={{ background: 'var(--accent)' }} />
                    <span className="hidden sm:inline text-[10px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                      {dayTasks[0].title.length > 14 ? `${dayTasks[0].title.slice(0, 14)}…` : dayTasks[0].title}
                    </span>
                    {dayTasks.length > 1 && <span className="text-[10px] font-bold" style={{ color: 'var(--accent)' }}>+{dayTasks.length - 1}</span>}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </Card>

      <Card>
        <h3 className="mb-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
          {new Date(selected + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}
          <span className="ml-2" style={{ color: 'var(--accent)' }}>· {selectedTasks.length} task{selectedTasks.length === 1 ? '' : 's'}</span>
        </h3>
        {selectedTasks.length === 0 ? <Empty text="No tasks due this day." /> : (
          <ul className="divide-y" style={{ borderColor: 'var(--card-border)' }}>
            {selectedTasks.map((t) => (
              <li key={t.id} className="flex items-center gap-3 py-2.5">
                <span className="flex-1 text-sm font-medium">{t.title}</span>
                <span className="text-xs capitalize" style={{ color: 'var(--text-muted)' }}>{t.status.replace('_', ' ')}</span>
                <PriorityBadge p={t.priority} />
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
