import { useCallback, useEffect, useState } from 'react';
import { History, NotebookPen, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { FocusSession, Task } from '../types';
import { Btn, Card, Empty, Spinner, inputCls, inputStyle } from '../components/ui';
import { FocusTimer } from '../components/FocusTimer';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

const LS_KEY = 'lifeos-distraction-notes';

interface LocalNote { text: string; at: string; }

function loadNotes(): LocalNote[] {
  try { return JSON.parse(localStorage.getItem(LS_KEY) ?? '[]') as LocalNote[]; } catch { return []; }
}

export function FocusPage({ notify }: { notify: Notify }) {
  const [history, setHistory] = useState<FocusSession[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [note, setNote] = useState('');
  // MVP-local: distraction notes are kept only in this browser (localStorage),
  // not yet synced to the backend — by design for this milestone.
  const [notes, setNotes] = useState<LocalNote[]>(() => loadNotes());

  const load = useCallback(async () => {
    try {
      const [h, t] = await Promise.all([api.listFocus(false), api.listTasks()]);
      setHistory(Array.isArray(h) ? h : []);
      setTasks(t);
    } catch {
      setHistory([]);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  function saveNote() {
    if (!note.trim()) return;
    const next = [{ text: note.trim(), at: new Date().toISOString() }, ...notes].slice(0, 50);
    setNotes(next);
    try { localStorage.setItem(LS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
    setNote('');
    notify('Note saved locally');
  }

  function removeNote(i: number) {
    const next = notes.filter((_, j) => j !== i);
    setNotes(next);
    try { localStorage.setItem(LS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  }

  const fmtDur = (s: number) => `${Math.floor(s / 60)}m ${s % 60}s`;

  return (
    <div className="space-y-5 fade-up">
      <h2 className="text-2xl font-extrabold tracking-tight">Focus</h2>
      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <FocusTimer size={280} showTaskPicker tasks={tasks} onChanged={() => void load()} />
        </Card>
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
              <NotebookPen size={15} style={{ color: 'var(--accent)' }} /> Distraction log
            </h3>
            <p className="mb-2 text-xs" style={{ color: 'var(--text-muted)' }}>
              Jot down interruptions to spot patterns. Saved on this device only (MVP-local).
            </p>
            <div className="flex gap-2">
              <input value={note} onChange={(e) => setNote(e.target.value)} className={`${inputCls} flex-1`} style={inputStyle}
                placeholder="e.g. Phone buzzed — checked messages" onKeyDown={(e) => { if (e.key === 'Enter') saveNote(); }} />
              <Btn onClick={saveNote} disabled={!note.trim()}>Log</Btn>
            </div>
            {notes.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {notes.slice(0, 8).map((n, i) => (
                  <li key={i} className="flex items-center gap-2 text-sm">
                    <span className="flex-1">{n.text}</span>
                    <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      {new Date(n.at).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}
                    </span>
                    <button onClick={() => removeNote(i)} aria-label="Remove note" className="hover:opacity-70" style={{ color: 'var(--danger)' }}><Trash2 size={13} /></button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
              <History size={15} style={{ color: 'var(--accent)' }} /> Session history
            </h3>
            {loading ? <Spinner label="Loading sessions…" /> : history.length === 0 ? (
              <Empty text="No sessions yet. Start your first focus block above." />
            ) : (
              <ul className="max-h-80 space-y-2 overflow-y-auto pr-1">
                {history.slice(0, 20).map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm" style={{ background: 'var(--accent-soft)' }}>
                    <div>
                      <span className="font-semibold capitalize">{s.mode.replace('_', ' ')}</span>
                      <span className="ml-2 text-xs" style={{ color: 'var(--text-muted)' }}>
                        {new Date(s.created_at).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-xs font-bold capitalize">{s.status}</span>
                      <span className="block text-[11px]" style={{ color: 'var(--text-muted)' }}>{fmtDur(s.elapsed_seconds)} / {fmtDur(s.duration_seconds)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
