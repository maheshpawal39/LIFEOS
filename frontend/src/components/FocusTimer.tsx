import { useCallback, useEffect, useRef, useState } from 'react';
import { Play, Pause, RotateCcw, Square } from 'lucide-react';
import { api } from '../api';
import type { FocusSession, FocusMode, Task } from '../types';
import { ProgressRing } from './charts';
import { Btn, inputCls, inputStyle } from './ui';

const MODES: { key: FocusMode; label: string; mins: number }[] = [
  { key: 'focus', label: 'Pomodoro 25', mins: 25 },
  { key: 'short_break', label: 'Break 5', mins: 5 },
  { key: 'long_focus', label: 'Deep 50', mins: 50 },
  { key: 'long_break', label: 'Long break 10', mins: 10 },
];

function fmt(sec: number): string {
  const s = Math.max(0, Math.ceil(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

export function FocusTimer({
  size = 200, onChanged, showTaskPicker, tasks,
}: {
  size?: number;
  onChanged?: () => void;
  showTaskPicker?: boolean;
  tasks?: Task[];
}) {
  const [mode, setMode] = useState<FocusMode>('focus');
  const [customMins, setCustomMins] = useState('25');
  const [session, setSession] = useState<FocusSession | null>(null);
  const [remaining, setRemaining] = useState(25 * 60);
  const [busy, setBusy] = useState(false);
  const [taskId, setTaskId] = useState<string>('');
  const [error, setError] = useState('');
  const timerRef = useRef<number | null>(null);

  const selectedMins = mode === 'custom' ? Math.max(1, parseInt(customMins || '25', 10) || 25) : (MODES.find((m) => m.key === mode)?.mins ?? 25);
  const totalSeconds = session ? session.duration_seconds : selectedMins * 60;

  const computeRemaining = useCallback((s: FocusSession | null): number => {
    if (!s) return selectedMins * 60;
    if (s.status === 'paused') return Math.max(0, s.duration_seconds - s.elapsed_seconds);
    if (s.ends_at) return Math.max(0, (new Date(s.ends_at).getTime() - Date.now()) / 1000);
    return Math.max(0, s.duration_seconds - s.elapsed_seconds);
  }, [selectedMins]);

  // Tick every 250ms; remaining derived from server ends_at (survives refresh).
  useEffect(() => {
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = window.setInterval(() => {
      setRemaining((prev) => {
        if (!session) return selectedMins * 60;
        const v = computeRemaining(session);
        return v;
      });
    }, 250);
    return () => { if (timerRef.current) window.clearInterval(timerRef.current); };
  }, [session, selectedMins, computeRemaining]);

  useEffect(() => { setRemaining(computeRemaining(session)); }, [session, computeRemaining]);

  // Recover an active session on mount / after completion.
  const recover = useCallback(async () => {
    try {
      const list = await api.listFocus(true);
      const s = Array.isArray(list) ? list[0] : (list as unknown as FocusSession | null);
      setSession(s ?? null);
      if (s) setMode(s.mode);
    } catch { /* backend offline — timer stays idle */ }
  }, []);

  useEffect(() => { void recover(); }, [recover]);

  async function start() {
    setBusy(true); setError('');
    try {
      const s = await api.createFocus({
        mode, duration_seconds: selectedMins * 60,
        task_id: taskId ? parseInt(taskId, 10) : null,
      });
      setSession(s);
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start session');
    } finally { setBusy(false); }
  }

  async function act(fn: () => Promise<FocusSession>) {
    if (!session) return;
    setBusy(true); setError('');
    try { const s = await fn(); setSession(s.status === 'cancelled' || s.status === 'completed' ? null : s); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Action failed'); }
    finally { setBusy(false); }
  }

  const pct = totalSeconds > 0 ? ((totalSeconds - remaining) / totalSeconds) * 100 : 0;
  const isRunning = session?.status === 'running';
  const isPaused = session?.status === 'paused';

  return (
    <div className="flex flex-col items-center gap-4">
      <div className="flex flex-wrap justify-center gap-1.5">
        {MODES.map((m) => (
          <button key={m.key} disabled={!!session} onClick={() => setMode(m.key)}
            className="rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-40"
            style={mode === m.key
              ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
              : { background: 'transparent', color: 'var(--text)', borderColor: 'var(--card-border)' }}>
            {m.label}
          </button>
        ))}
        <button disabled={!!session} onClick={() => setMode('custom')}
          className="rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-40"
          style={mode === 'custom'
            ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
            : { background: 'transparent', color: 'var(--text)', borderColor: 'var(--card-border)' }}>
          Custom
        </button>
        {mode === 'custom' && (
          <span className="inline-flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
            <input type="number" min={1} max={480} value={customMins} disabled={!!session}
              onChange={(e) => setCustomMins(e.target.value)}
              className={`${inputCls} w-16 !py-1`} style={inputStyle} aria-label="Custom minutes" /> min
          </span>
        )}
      </div>

      {showTaskPicker && (
        <select value={taskId} onChange={(e) => setTaskId(e.target.value)} disabled={!!session}
          className={`${inputCls} max-w-xs`} style={inputStyle} aria-label="Linked task (optional)">
          <option value="">No linked task (optional)</option>
          {(tasks ?? []).filter((t) => t.status !== 'completed' && t.status !== 'cancelled').map((t) => (
            <option key={t.id} value={t.id}>{t.title}</option>
          ))}
        </select>
      )}

      <ProgressRing pct={pct} size={size} stroke={size >= 260 ? 16 : 12}>
        <div className="text-4xl sm:text-5xl font-extrabold tabular-nums tracking-tight">{fmt(remaining)}</div>
        <div className="text-xs font-semibold uppercase tracking-widest mt-1" style={{ color: 'var(--text-muted)' }}>
          {isRunning ? 'Focusing' : isPaused ? 'Paused' : mode.replace('_', ' ')}
        </div>
        {session && <div className="text-[11px] mt-0.5 capitalize" style={{ color: 'var(--text-muted)' }}>{session.status}</div>}
      </ProgressRing>

      {error && <p className="text-xs font-medium" role="alert" style={{ color: 'var(--danger)' }}>{error}</p>}

      <div className="flex flex-wrap justify-center gap-2">
        {!session && (
          <Btn onClick={start} disabled={busy}><Play size={15} /> Start</Btn>
        )}
        {isRunning && (
          <>
            <Btn onClick={() => act(() => api.pauseFocus(session!.id))} disabled={busy} variant="ghost"><Pause size={15} /> Pause</Btn>
            <Btn onClick={() => act(() => api.cancelFocus(session!.id))} disabled={busy} variant="ghost"><Square size={15} /> Cancel</Btn>
          </>
        )}
        {isPaused && (
          <>
            <Btn onClick={() => act(() => api.resumeFocus(session!.id))} disabled={busy}><Play size={15} /> Resume</Btn>
            <Btn onClick={() => act(() => api.completeFocus(session!.id))} disabled={busy} variant="soft"><Square size={15} /> Finish</Btn>
            <Btn onClick={() => act(() => api.cancelFocus(session!.id))} disabled={busy} variant="ghost"><RotateCcw size={15} /> Reset</Btn>
          </>
        )}
        {!session && remaining < selectedMins * 60 && (
          <Btn onClick={() => setRemaining(selectedMins * 60)} variant="ghost"><RotateCcw size={15} /> Reset</Btn>
        )}
      </div>
      <p className="text-[11px] text-center" style={{ color: 'var(--text-muted)' }}>
        Timer runs from the server clock — refresh the page and it picks up right where it left off.
      </p>
    </div>
  );
}
