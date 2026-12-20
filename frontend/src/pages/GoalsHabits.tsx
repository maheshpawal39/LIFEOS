import { useCallback, useEffect, useState } from 'react';
import { Target, Repeat, Plus, Check, Flame, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { Goal, Habit } from '../types';
import { Btn, Card, Empty, Field, Spinner, inputCls, inputStyle } from '../components/ui';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

export function GoalsHabitsPage({ notify }: { notify: Notify }) {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [habits, setHabits] = useState<Habit[]>([]);
  const [loading, setLoading] = useState(true);
  const [goalForm, setGoalForm] = useState({ title: '', kind: 'daily', target: '', unit: '' });
  const [habitForm, setHabitForm] = useState({ title: '', frequency: 'daily' });
  const [progressInput, setProgressInput] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [g, h] = await Promise.all([api.listGoals(), api.listHabits()]);
      setGoals(Array.isArray(g) ? g : []);
      setHabits(Array.isArray(h) ? h : []);
    } catch { /* offline */ } finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function createGoal(e: React.FormEvent) {
    e.preventDefault();
    if (!goalForm.title.trim() || !goalForm.target) return;
    setBusy(true);
    try {
      await api.createGoal({
        title: goalForm.title.trim(), kind: goalForm.kind,
        target: parseFloat(goalForm.target), unit: goalForm.unit.trim() || 'units',
      });
      setGoalForm({ title: '', kind: 'daily', target: '', unit: '' });
      notify('Goal created');
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
    finally { setBusy(false); }
  }

  async function addProgress(id: number) {
    const amt = parseFloat(progressInput[id] ?? '');
    if (!amt || Number.isNaN(amt)) { notify('Enter a number to add', 'error'); return; }
    try {
      await api.addGoalProgress(id, amt);
      setProgressInput((p) => ({ ...p, [id]: '' }));
      notify('Progress added');
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  async function removeGoal(id: number) {
    try { await api.deleteGoal(id); notify('Goal removed'); void load(); }
    catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  async function createHabit(e: React.FormEvent) {
    e.preventDefault();
    if (!habitForm.title.trim()) return;
    setBusy(true);
    try {
      await api.createHabit({ title: habitForm.title.trim(), frequency: habitForm.frequency });
      setHabitForm({ title: '', frequency: 'daily' });
      notify('Habit created');
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
    finally { setBusy(false); }
  }

  async function logHabit(h: Habit) {
    try {
      await api.logHabit(h.id);
      notify(`“${h.title}” done today ✓`);
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  async function removeHabit(id: number) {
    try { await api.deleteHabit(id); notify('Habit removed'); void load(); }
    catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  if (loading) return <Spinner label="Loading goals & habits…" />;

  return (
    <div className="space-y-5 fade-up">
      <h2 className="text-2xl font-extrabold tracking-tight">Goals &amp; Habits</h2>
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="space-y-4">
          <Card>
            <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
              <Target size={15} style={{ color: 'var(--accent)' }} /> New goal
            </h3>
            <form onSubmit={createGoal} className="grid grid-cols-2 gap-3">
              <div className="col-span-2"><Field label="Title"><input value={goalForm.title} onChange={(e) => setGoalForm({ ...goalForm, title: e.target.value })} className={inputCls} style={inputStyle} placeholder="Run 100 km this month" required /></Field></div>
              <Field label="Kind">
                <select value={goalForm.kind} onChange={(e) => setGoalForm({ ...goalForm, kind: e.target.value })} className={inputCls} style={inputStyle}>
                  {['daily', 'weekly', 'monthly', 'long_term'].map((k) => <option key={k} value={k}>{k.replace('_', ' ')}</option>)}
                </select>
              </Field>
              <Field label="Target"><input type="number" step="any" min="0" value={goalForm.target} onChange={(e) => setGoalForm({ ...goalForm, target: e.target.value })} className={inputCls} style={inputStyle} placeholder="100" required /></Field>
              <Field label="Unit"><input value={goalForm.unit} onChange={(e) => setGoalForm({ ...goalForm, unit: e.target.value })} className={inputCls} style={inputStyle} placeholder="km / pages / sessions" /></Field>
              <div className="flex items-end"><Btn type="submit" disabled={busy} className="w-full justify-center"><Plus size={14} /> Add goal</Btn></div>
            </form>
          </Card>

          {goals.length === 0 ? <Card><Empty text="No goals yet. Create your first one above." /></Card> : goals.map((g) => {
            const pct = g.target > 0 ? Math.min(100, (g.progress / g.target) * 100) : 0;
            return (
              <Card key={g.id}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold">{g.title}</p>
                    <p className="text-xs capitalize" style={{ color: 'var(--text-muted)' }}>{g.kind.replace('_', ' ')} · {g.progress} / {g.target} {g.unit}</p>
                  </div>
                  <button onClick={() => removeGoal(g.id)} aria-label="Remove goal" className="hover:opacity-70" style={{ color: 'var(--danger)' }}><Trash2 size={15} /></button>
                </div>
                <div className="mt-2 h-2.5 overflow-hidden rounded-full" style={{ background: 'var(--ring-track)' }}>
                  <div className="h-full rounded-full transition-all duration-500" style={{ width: `${pct}%`, background: 'linear-gradient(90deg, var(--accent), var(--accent-2))' }} />
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <input type="number" step="any" value={progressInput[g.id] ?? ''} placeholder="Add progress…"
                    onChange={(e) => setProgressInput((p) => ({ ...p, [g.id]: e.target.value }))}
                    className={`${inputCls} !w-36 !py-1.5`} style={inputStyle}
                    onKeyDown={(e) => { if (e.key === 'Enter') void addProgress(g.id); }} />
                  <Btn variant="soft" onClick={() => void addProgress(g.id)}>+ Add progress</Btn>
                  <span className="ml-auto text-xs font-bold" style={{ color: 'var(--accent)' }}>{Math.round(pct)}%</span>
                </div>
              </Card>
            );
          })}
        </div>

        <div className="space-y-4">
          <Card>
            <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
              <Repeat size={15} style={{ color: 'var(--accent)' }} /> New habit
            </h3>
            <form onSubmit={createHabit} className="grid grid-cols-2 gap-3">
              <Field label="Title"><input value={habitForm.title} onChange={(e) => setHabitForm({ ...habitForm, title: e.target.value })} className={inputCls} style={inputStyle} placeholder="Morning workout" required /></Field>
              <Field label="Frequency">
                <select value={habitForm.frequency} onChange={(e) => setHabitForm({ ...habitForm, frequency: e.target.value })} className={inputCls} style={inputStyle}>
                  {['daily', 'weekly'].map((f) => <option key={f}>{f}</option>)}
                </select>
              </Field>
              <div className="col-span-2"><Btn type="submit" disabled={busy} className="w-full justify-center"><Plus size={14} /> Add habit</Btn></div>
            </form>
          </Card>

          {habits.length === 0 ? <Card><Empty text="No habits yet. Add one to start a streak." /></Card> : (
            <Card>
              <ul className="divide-y" style={{ borderColor: 'var(--card-border)' }}>
                {habits.map((h) => (
                  <li key={h.id} className="flex items-center gap-3 py-3">
                    <div className="flex-1">
                      <p className="text-sm font-semibold">{h.title}</p>
                      <p className="flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                        <Flame size={12} style={{ color: 'var(--warning)' }} /> {h.current_streak ?? 0} day streak · {h.frequency}
                      </p>
                    </div>
                    {h.done_today ? (
                      <span className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-bold" style={{ background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
                        <Check size={13} /> Done today
                      </span>
                    ) : (
                      <button onClick={() => void logHabit(h)} className="rounded-lg px-3 py-1.5 text-xs font-bold text-white transition hover:opacity-90" style={{ background: 'var(--accent)' }}>
                        Done today
                      </button>
                    )}
                    <button onClick={() => void removeHabit(h.id)} aria-label="Remove habit" className="hover:opacity-70" style={{ color: 'var(--danger)' }}><Trash2 size={14} /></button>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
