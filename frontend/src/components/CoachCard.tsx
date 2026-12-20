import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, Play, Check, Sparkles } from 'lucide-react';
import { api } from '../api';
import type { CoachInsight } from '../types';
import { Btn, Card } from './ui';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

const SEV: Record<string, { color: string; Icon: typeof Info }> = {
  warning: { color: 'var(--warning)', Icon: AlertTriangle },
  good: { color: 'var(--success)', Icon: CheckCircle2 },
  info: { color: 'var(--accent)', Icon: Info },
};

export function CoachCard({
  insights, summary, max, notify, goto, bumpRefresh,
}: {
  insights: CoachInsight[];
  summary?: string | null;
  max?: number;
  notify: Notify;
  goto: (view: string) => void;
  bumpRefresh?: () => void;
}) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const list = (insights ?? []).slice(0, max ?? insights?.length ?? 0);
  if (!list.length && !summary) return null;

  async function runAction(ins: CoachInsight) {
    const a = ins.action;
    if (!a || !a.kind || a.kind === 'none') return;
    const key = ins.id ?? `${ins.kind}-${ins.title}`;
    setBusyId(key);
    try {
      if (a.kind === 'start_focus') {
        await api.createFocus({ mode: 'focus', duration_seconds: 1500, task_id: a.task_id ?? null });
        notify('Focus started — 25 min');
        goto('focus');
      } else if (a.kind === 'complete_task') {
        if (a.task_id) {
          const res = await api.completeTask(a.task_id);
          const xp = res.awarded_xp ?? res.xp_awarded;
          notify(xp ? `Completed — +${xp} XP` : 'Completed');
          bumpRefresh?.();
        } else goto('tasks');
      } else if (a.kind.startsWith('claim_') || a.kind === 'open_achievements') {
        goto('achievements');
      } else if (a.kind === 'create_recovery_task') {
        let srcTitle = 'task';
        try {
          if (a.task_id) {
            const tasks = await api.listTasks();
            const found = (tasks ?? []).find((t) => t.id === a.task_id);
            if (found) srcTitle = found.title;
          }
        } catch { /* fallback title */ }
        const d = new Date();
        d.setDate(d.getDate() + 1);
        d.setHours(23, 59, 59, 999);
        await api.createTask({ title: `Recovery: ${srcTitle}`, status: 'todo', priority: 'Medium', deadline: d.toISOString() });
        notify(`Recovery task created for tomorrow`);
        bumpRefresh?.();
      } else if (a.kind === 'open_tasks') {
        goto('tasks');
      } else if (a.kind === 'open_accountability') {
        goto('accountability');
      } else if (a.kind.startsWith('open_')) {
        goto(a.kind.slice('open_'.length));
      } else {
        goto('dashboard');
      }
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Action failed', 'error');
    } finally { setBusyId(null); }
  }

  return (
    <Card>
      <h3 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
        <Sparkles size={15} style={{ color: 'var(--accent)' }} /> Coach
      </h3>
      {summary && (
        <p className="mb-3 text-sm italic leading-snug" style={{ color: 'var(--text-muted)' }}>“{summary}”</p>
      )}
      <ul className="space-y-2.5">
        {list.map((ins, i) => {
          const sev = SEV[ins.severity] ?? SEV.info;
          const Icon = sev.Icon;
          const key = ins.id ?? `${ins.kind}-${i}`;
          const busy = busyId === key;
          const action = ins.action;
          const hasAction = action && action.kind && action.kind !== 'none';
          return (
            <li key={key} className="flex flex-wrap items-center gap-3 rounded-xl px-3 py-2.5" style={{ background: 'var(--accent-soft)' }}>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full" style={{ background: 'var(--card)', color: sev.color }}>
                <Icon size={17} />
              </span>
              <div className="min-w-[160px] flex-1">
                <p className="text-sm font-semibold leading-snug">{ins.title}</p>
                {ins.detail && <p className="text-xs leading-snug" style={{ color: 'var(--text-muted)' }}>{ins.detail}</p>}
              </div>
              {hasAction && (
                <Btn onClick={() => void runAction(ins)} disabled={busy} className="!px-2.5 !py-1.5 !text-xs">
                  {busy ? '…' : action.kind === 'complete_task' ? <><Check size={13} /> {action.label || 'Complete'}</> : action.kind === 'start_focus' ? <><Play size={13} /> {action.label || 'Focus'}</> : action.label}
                </Btn>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
