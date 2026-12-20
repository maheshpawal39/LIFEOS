import { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, Zap, Trash2, Play } from 'lucide-react';
import { api } from '../api';
import type { Consequence, Rule, Task } from '../types';
import { Btn, Card, Empty, Field, Spinner, inputCls, inputStyle } from '../components/ui';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

const RULE_TYPES = ['xp_deduction', 'reflection', 'recovery_task', 'focus_session', 'personal_challenge'] as const;

export function AccountabilityPage({ notify }: { notify: Notify }) {
  const [rules, setRules] = useState<Rule[]>([]);
  const [consequences, setConsequences] = useState<Consequence[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [form, setForm] = useState({ task_id: '', rule_type: 'xp_deduction' as string, xp_amount: '20', grace_minutes: '60', challenge_text: '' });
  const [ackNote, setAckNote] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    try {
      const [r, c, t] = await Promise.all([api.listRules(), api.listConsequences(), api.listTasks()]);
      setRules(Array.isArray(r) ? r : []);
      setConsequences(Array.isArray(c) ? c : []);
      setTasks(Array.isArray(t) ? t : []);
    } catch { /* offline */ } finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const taskTitle = (id: number) => tasks.find((t) => t.id === id)?.title ?? `Task #${id}`;
  const overdueTasks = tasks.filter((t) => t.deadline && new Date(t.deadline).getTime() < Date.now() && t.status !== 'completed' && t.status !== 'cancelled');

  async function createRule(e: React.FormEvent) {
    e.preventDefault();
    if (!form.task_id) { notify('Pick a task first', 'error'); return; }
    setBusy(true);
    try {
      await api.createRule({
        task_id: parseInt(form.task_id, 10), rule_type: form.rule_type,
        xp_amount: parseInt(form.xp_amount, 10) || 0,
        grace_minutes: parseInt(form.grace_minutes, 10) || 0,
        challenge_text: form.challenge_text.trim() || null, enabled: true,
      });
      setForm({ task_id: '', rule_type: 'xp_deduction', xp_amount: '20', grace_minutes: '60', challenge_text: '' });
      notify('Accountability rule created');
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
    finally { setBusy(false); }
  }

  async function toggleRule(r: Rule) {
    try {
      await api.updateRule(r.id, { enabled: !r.enabled });
      setRules((rs) => rs.map((x) => (x.id === r.id ? { ...x, enabled: !x.enabled } : x)));
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  async function deleteRule(id: number) {
    try { await api.deleteRule(id); notify('Rule deleted'); void load(); }
    catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  async function evaluate() {
    setEvaluating(true);
    try {
      const res = await api.evaluate();
      const n = res.triggered?.length ?? 0;
      notify(n > 0 ? `${n} consequence(s) triggered — see log below` : `Checked ${res.checked_tasks ?? 0} tasks — nothing triggered`);
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Evaluation failed', 'error'); }
    finally { setEvaluating(false); }
  }

  async function acknowledge(c: Consequence) {
    try {
      await api.acknowledge(c.id, ackNote[c.id] ?? '');
      notify('Acknowledged');
      void load();
    } catch (err) { notify(err instanceof Error ? err.message : 'Failed', 'error'); }
  }

  if (loading) return <Spinner label="Loading accountability…" />;

  return (
    <div className="space-y-5 fade-up">
      <h2 className="text-2xl font-extrabold tracking-tight">Accountability</h2>

      <Card>
        <div className="flex items-start gap-3">
          <ShieldCheck size={22} style={{ color: 'var(--accent)' }} className="mt-0.5 shrink-0" />
          <div className="text-sm leading-relaxed" style={{ color: 'var(--text-muted)' }}>
            <p className="font-bold" style={{ color: 'var(--text)' }}>You set the stakes — never the system.</p>
            <p className="mt-1">
              Consequences here are <strong>only what you configure</strong>: XP deductions, a short reflection, a recovery
              task or focus session, or a personal challenge you wrote yourself. There are <strong>no financial penalties,
              no physical punishment, and no automatic charges</strong> — ever. Every rule has a grace period and can be
              paused or deleted at any time. Rescheduled or cancelled tasks are never punished.
            </p>
          </div>
        </div>
        {overdueTasks.length > 0 && (
          <p className="mt-3 rounded-lg px-3 py-2 text-sm font-semibold" style={{ background: 'color-mix(in srgb, var(--danger) 12%, transparent)', color: 'var(--danger)' }}>
            ⚠ {overdueTasks.length} overdue task{overdueTasks.length === 1 ? '' : 's'}: {overdueTasks.map((t) => t.title).join(', ')}
          </p>
        )}
        <div className="mt-3">
          <Btn onClick={evaluate} disabled={evaluating}><Play size={14} /> {evaluating ? 'Evaluating…' : 'Evaluate now'}</Btn>
          <span className="ml-2 text-xs" style={{ color: 'var(--text-muted)' }}>Runs the checker immediately (it also runs automatically with dashboard &amp; analytics).</span>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="space-y-4">
          <Card>
            <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Create rule</h3>
            <form onSubmit={createRule} className="space-y-3">
              <Field label="Task">
                <select value={form.task_id} onChange={(e) => setForm({ ...form, task_id: e.target.value })} className={inputCls} style={inputStyle} required>
                  <option value="">Select a task…</option>
                  {tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
                </select>
              </Field>
              <Field label="Consequence type">
                <select value={form.rule_type} onChange={(e) => setForm({ ...form, rule_type: e.target.value })} className={inputCls} style={inputStyle}>
                  {RULE_TYPES.map((t) => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
                </select>
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="XP amount"><input type="number" min="0" value={form.xp_amount} onChange={(e) => setForm({ ...form, xp_amount: e.target.value })} className={inputCls} style={inputStyle} /></Field>
                <Field label="Grace (minutes)"><input type="number" min="0" value={form.grace_minutes} onChange={(e) => setForm({ ...form, grace_minutes: e.target.value })} className={inputCls} style={inputStyle} /></Field>
              </div>
              <Field label="Challenge text (for personal challenge)">
                <input value={form.challenge_text} onChange={(e) => setForm({ ...form, challenge_text: e.target.value })} className={inputCls} style={inputStyle} placeholder="e.g. No games until this is done" />
              </Field>
              <Btn type="submit" disabled={busy} className="w-full justify-center">{busy ? 'Creating…' : 'Create rule'}</Btn>
            </form>
          </Card>

          <Card>
            <h3 className="mb-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Your rules</h3>
            {rules.length === 0 ? <Empty text="No rules yet. Add one above to hold yourself accountable." /> : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr style={{ color: 'var(--text-muted)' }}>
                      <th className="pb-2 pr-2 font-semibold">Task</th><th className="pb-2 pr-2 font-semibold">Type</th>
                      <th className="pb-2 pr-2 font-semibold">XP</th><th className="pb-2 pr-2 font-semibold">Grace</th><th className="pb-2 font-semibold">On</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rules.map((r) => (
                      <tr key={r.id} className="border-t" style={{ borderColor: 'var(--card-border)' }}>
                        <td className="py-2 pr-2 font-medium">{taskTitle(r.task_id)}</td>
                        <td className="py-2 pr-2 capitalize">{r.rule_type.replace(/_/g, ' ')}</td>
                        <td className="py-2 pr-2">{r.xp_amount}</td>
                        <td className="py-2 pr-2">{r.grace_minutes}m</td>
                        <td className="py-2">
                          <span className="inline-flex items-center gap-2">
                            <button role="switch" aria-checked={r.enabled} aria-label="Toggle rule"
                              onClick={() => void toggleRule(r)}
                              className="relative h-6 w-11 rounded-full transition"
                              style={{ background: r.enabled ? 'var(--accent)' : 'var(--ring-track)' }}>
                              <span className="absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all"
                                style={{ left: r.enabled ? 22 : 2 }} />
                            </button>
                            <button onClick={() => void deleteRule(r.id)} aria-label="Delete rule" className="hover:opacity-70" style={{ color: 'var(--danger)' }}><Trash2 size={14} /></button>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <Card>
          <h3 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            <Zap size={15} style={{ color: 'var(--accent)' }} /> Consequence log
          </h3>
          {consequences.length === 0 ? <Empty text="No consequences triggered yet. 🎉 Keep hitting deadlines." /> : (
            <ul className="space-y-3">
              {consequences.map((c) => (
                <li key={c.id} className="rounded-xl border p-3" style={{ borderColor: c.status === 'pending' ? 'color-mix(in srgb, var(--warning) 45%, transparent)' : 'var(--card-border)', background: 'var(--accent-soft)' }}>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold">{c.message}</p>
                      <p className="mt-0.5 text-xs" style={{ color: 'var(--text-muted)' }}>
                        {taskTitle(c.task_id)} · {c.rule_type.replace(/_/g, ' ')} · {new Date(c.triggered_at).toLocaleString()}
                        {c.xp_deducted ? ` · −${c.xp_deducted} XP` : ''}
                      </p>
                    </div>
                    <span className="rounded-full px-2 py-0.5 text-[11px] font-bold capitalize"
                      style={c.status === 'pending'
                        ? { background: 'color-mix(in srgb, var(--warning) 18%, transparent)', color: 'var(--warning)' }
                        : { background: 'color-mix(in srgb, var(--success) 14%, transparent)', color: 'var(--success)' }}>
                      {c.status}
                    </span>
                  </div>
                  {c.status === 'pending' && c.rule_type === 'reflection' && (
                    <div className="mt-2.5 flex gap-2">
                      <input value={ackNote[c.id] ?? ''} onChange={(e) => setAckNote((n) => ({ ...n, [c.id]: e.target.value }))}
                        className={`${inputCls} flex-1 !py-1.5`} style={inputStyle} placeholder="Your reflection (optional)…" />
                      <Btn onClick={() => void acknowledge(c)}>Acknowledge</Btn>
                    </div>
                  )}
                  {c.status === 'pending' && c.rule_type !== 'reflection' && (
                    <div className="mt-2.5"><Btn variant="soft" onClick={() => void acknowledge(c)}>Acknowledge</Btn></div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
