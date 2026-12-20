import { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, Search, Trash2, Check, LayoutGrid, List, Play, Pencil } from 'lucide-react';
import { api } from '../api';
import type { Task, TaskStatus } from '../types';
import { Btn, Card, Empty, Modal, PriorityBadge, Spinner, StatusBadge, inputCls, inputStyle } from '../components/ui';
import { TaskFormModal, type TaskFormData } from '../components/TaskFormModal';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

const COLUMNS: { key: TaskStatus; label: string }[] = [
  { key: 'backlog', label: 'Backlog' },
  { key: 'todo', label: 'To Do' },
  { key: 'in_progress', label: 'In Progress' },
  { key: 'review', label: 'Review' },
  { key: 'completed', label: 'Completed' },
];
const ALL_STATUSES: TaskStatus[] = ['backlog', 'todo', 'in_progress', 'review', 'completed', 'blocked', 'cancelled'];

function toPayload(d: TaskFormData): Record<string, unknown> {
  return {
    title: d.title, description: d.description || null, priority: d.priority, status: d.status,
    deadline: d.deadline || null, start_date: d.start_date || null,
    estimated_minutes: d.estimated_minutes, category: d.category || null,
    tags: d.tags,
    subtasks: d.subtasks.map((s) => (s.id ? { id: s.id, title: s.title, completed: s.completed } : { title: s.title, completed: s.completed })),
  };
}

export function TasksPage({ notify, bumpRefresh, goto }: { notify: Notify; bumpRefresh: () => void; goto?: (view: string) => void }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [view, setView] = useState<'kanban' | 'list'>('kanban');
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Task | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<Task | null>(null);
  const [busy, setBusy] = useState(false);
  const [dragId, setDragId] = useState<number | null>(null);
  const [dragOverCol, setDragOverCol] = useState<TaskStatus | null>(null);

  const load = useCallback(async () => {
    setError('');
    try {
      const [all] = await Promise.all([api.listTasks()]);
      setTasks(all);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load tasks');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  // Global quick-add "More options" bridge (lifeos:new-task + lifeos:draft-title).
  useEffect(() => {
    const h = () => setCreateOpen(true);
    window.addEventListener('lifeos:new-task', h);
    return () => window.removeEventListener('lifeos:new-task', h);
  }, []);

  const visible = useMemo(() => tasks.filter((t) => {
    if (statusFilter !== 'all' && t.status !== statusFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const hay = `${t.title} ${t.description ?? ''} ${t.category ?? ''} ${(t.tags ?? []).join(' ')}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }), [tasks, search, statusFilter]);

  async function handleCreate(data: TaskFormData) {
    setBusy(true);
    try {
      await api.createTask(toPayload(data));
      setCreateOpen(false);
      notify('Task created');
      void load(); bumpRefresh();
    } catch (e) { notify(e instanceof Error ? e.message : 'Create failed', 'error'); throw e; }
    finally { setBusy(false); }
  }

  async function handleEdit(data: TaskFormData) {
    if (!editing) return;
    setBusy(true);
    try {
      await api.updateTask(editing.id, toPayload(data));
      setEditing(null);
      notify('Task updated');
      void load(); bumpRefresh();
    } catch (e) { notify(e instanceof Error ? e.message : 'Update failed', 'error'); throw e; }
    finally { setBusy(false); }
  }

  async function moveTask(task: Task, status: TaskStatus) {
    if (task.status === status) return;
    setTasks((ts) => ts.map((t) => (t.id === task.id ? { ...t, status } : t)));
    try {
      if (status === 'completed') await api.completeTask(task.id);
      else await api.updateTask(task.id, { status });
      notify(`Moved to ${status.replace('_', ' ')}`);
      void load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Move failed', 'error');
      void load();
    }
  }

  async function completeTask(task: Task) {
    try {
      const res = await api.completeTask(task.id);
      const xp = res.awarded_xp ?? res.xp_awarded;
      notify(xp ? `Completed — +${xp} XP` : 'Completed');
      void load(); bumpRefresh();
    } catch (e) { notify(e instanceof Error ? e.message : 'Complete failed', 'error'); }
  }

  async function startFocusTask(task: Task) {
    try {
      await api.createFocus({ mode: 'focus', duration_seconds: 1500, task_id: task.id });
      notify(`Focus started — “${task.title}” (25 min)`);
      goto?.('focus');
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not start focus', 'error'); }
  }

  async function doDelete() {
    if (!confirmDelete) return;
    setBusy(true);
    try {
      await api.deleteTask(confirmDelete.id);
      setConfirmDelete(null);
      notify('Task deleted');
      void load(); bumpRefresh();
    } catch (e) { notify(e instanceof Error ? e.message : 'Delete failed', 'error'); }
    finally { setBusy(false); }
  }

  function taskCard(t: Task, draggable: boolean) {
    const overdue = t.deadline && new Date(t.deadline).getTime() < Date.now() && t.status !== 'completed' && t.status !== 'cancelled';
    const subs = t.subtasks ?? [];
    const subsDone = subs.filter((s) => s.completed).length;
    return (
      <article key={t.id}
        draggable={draggable}
        onDragStart={(e) => { setDragId(t.id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(t.id)); }}
        onDragEnd={() => { setDragId(null); setDragOverCol(null); }}
        onClick={() => setEditing(t)}
        className="cursor-pointer rounded-xl border p-3 transition hover:shadow-md active:scale-[0.99]"
        style={{
          background: 'var(--card)', borderColor: overdue ? 'color-mix(in srgb, var(--danger) 55%, transparent)' : 'var(--card-border)',
          opacity: dragId === t.id ? 0.45 : 1,
        }}>
        <div className="flex items-start gap-2">
          <p className="flex-1 text-sm font-semibold leading-snug">{t.title}</p>
          <PriorityBadge p={t.priority} />
        </div>
        {t.description && <p className="mt-1 line-clamp-2 text-xs" style={{ color: 'var(--text-muted)' }}>{t.description}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-muted)' }}>
          {t.category && <span className="rounded-full px-2 py-0.5 font-semibold" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>{t.category}</span>}
          {t.deadline && (
            <span style={overdue ? { color: 'var(--danger)', fontWeight: 700 } : undefined}>
              {overdue ? '⚠ ' : ''}{new Date(t.deadline).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
            </span>
          )}
          {t.estimated_minutes ? <span>~{t.estimated_minutes}m</span> : null}
          {subs.length > 0 && <span>{subsDone}/{subs.length} subtasks</span>}
        </div>
        <div className="mt-2.5 flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
          {t.status !== 'completed' && t.status !== 'cancelled' && (
            <button onClick={() => completeTask(t)} aria-label="Complete task" title="Complete task"
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-bold text-white transition hover:opacity-90"
              style={{ background: 'var(--success)' }}><Check size={12} /> Complete</button>
          )}
          {t.status !== 'completed' && t.status !== 'cancelled' && (
            <button onClick={() => void startFocusTask(t)} aria-label="Start focus" title="Start focus (25 min)"
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-bold transition hover:opacity-80"
              style={{ color: 'var(--accent)', background: 'var(--accent-soft)' }}><Play size={12} /> Focus</button>
          )}
          <button onClick={() => setEditing(t)} aria-label="Edit task" title="Edit task"
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-bold transition hover:opacity-80"
            style={{ color: 'var(--text-muted)', background: 'color-mix(in srgb, var(--text-muted) 10%, transparent)' }}><Pencil size={12} /> Edit</button>
          <button onClick={() => setConfirmDelete(t)} aria-label="Delete task" title="Delete task"
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-bold transition hover:opacity-80"
            style={{ color: 'var(--danger)', background: 'color-mix(in srgb, var(--danger) 10%, transparent)' }}><Trash2 size={12} /> Delete</button>
        </div>
      </article>
    );
  }

  if (loading) return <Spinner label="Loading tasks…" />;

  return (
    <div className="space-y-4 fade-up">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-2xl font-extrabold tracking-tight">Tasks</h2>
        <span className="text-sm" style={{ color: 'var(--text-muted)' }}>{visible.length} shown</span>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search tasks…" className={`${inputCls} !w-52 !pl-9`} style={inputStyle} />
          </div>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className={inputCls} style={{ ...inputStyle, width: 'auto' }} aria-label="Status filter">
            <option value="all">All statuses</option>
            {ALL_STATUSES.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
          </select>
          <div className="flex rounded-lg border p-0.5" style={{ borderColor: 'var(--card-border)' }}>
            <button onClick={() => setView('kanban')} aria-label="Kanban view" className="rounded-md px-2.5 py-1.5"
              style={view === 'kanban' ? { background: 'var(--accent)', color: '#fff' } : { color: 'var(--text-muted)' }}><LayoutGrid size={15} /></button>
            <button onClick={() => setView('list')} aria-label="List view" className="rounded-md px-2.5 py-1.5"
              style={view === 'list' ? { background: 'var(--accent)', color: '#fff' } : { color: 'var(--text-muted)' }}><List size={15} /></button>
          </div>
          <Btn onClick={() => setCreateOpen(true)}><Plus size={15} /> New Task</Btn>
        </div>
      </div>

      {error && <p className="rounded-lg px-3 py-2 text-sm font-medium" role="alert" style={{ background: 'color-mix(in srgb, var(--danger) 12%, transparent)', color: 'var(--danger)' }}>{error} — is the backend running at {api.base}?</p>}

      {view === 'kanban' ? (
        <div className="flex gap-4 overflow-x-auto pb-3">
          {COLUMNS.map((col) => {
            const colTasks = visible.filter((t) => t.status === col.key);
            return (
              <section key={col.key} className="w-72 shrink-0"
                onDragOver={(e) => { e.preventDefault(); setDragOverCol(col.key); }}
                onDragLeave={() => setDragOverCol(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  const id = parseInt(e.dataTransfer.getData('text/plain') || String(dragId ?? ''), 10);
                  const task = tasks.find((t) => t.id === id);
                  if (task) void moveTask(task, col.key);
                  setDragOverCol(null); setDragId(null);
                }}>
                <header className="mb-2 flex items-center justify-between px-1">
                  <h3 className="text-sm font-bold">{col.label}</h3>
                  <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>{colTasks.length}</span>
                </header>
                <div className="min-h-[120px] space-y-2.5 rounded-2xl p-2 transition"
                  style={{
                    background: dragOverCol === col.key ? 'color-mix(in srgb, var(--accent) 10%, transparent)' : 'color-mix(in srgb, var(--card) 55%, transparent)',
                    border: `1px dashed ${dragOverCol === col.key ? 'var(--accent)' : 'var(--card-border)'}`,
                  }}>
                  {colTasks.length === 0
                    ? <p className="py-6 text-center text-xs" style={{ color: 'var(--text-muted)' }}>Drop tasks here</p>
                    : colTasks.map((t) => taskCard(t, true))}
                </div>
              </section>
            );
          })}
        </div>
      ) : (
        <Card>
          {visible.length === 0 ? <Empty text="No tasks match. Create one with + New Task." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr style={{ color: 'var(--text-muted)' }}>
                    <th className="pb-2 pr-3 font-semibold">Title</th><th className="pb-2 pr-3 font-semibold">Status</th>
                    <th className="pb-2 pr-3 font-semibold">Priority</th><th className="pb-2 font-semibold">Deadline</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((t) => (
                    <tr key={t.id} className="cursor-pointer border-t hover:opacity-80" style={{ borderColor: 'var(--card-border)' }} onClick={() => setEditing(t)}>
                      <td className="py-2.5 pr-3 font-medium">{t.title}</td>
                      <td className="py-2.5 pr-3"><StatusBadge s={t.status} /></td>
                      <td className="py-2.5 pr-3"><PriorityBadge p={t.priority} /></td>
                      <td className="py-2.5" style={{ color: 'var(--text-muted)' }}>{t.deadline ? new Date(t.deadline).toLocaleString() : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {createOpen && <TaskFormModal onClose={() => setCreateOpen(false)} onSubmit={handleCreate} busy={busy} />}
      {editing && <TaskFormModal initial={editing} onClose={() => setEditing(null)} onSubmit={handleEdit} busy={busy} />}
      {confirmDelete && (
        <Modal title="Delete task?" onClose={() => setConfirmDelete(null)}>
          <p className="text-sm" style={{ color: 'var(--text-muted)' }}>
            “{confirmDelete.title}” will be permanently deleted. This cannot be undone.
          </p>
          <div className="mt-4 flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setConfirmDelete(null)}>Cancel</Btn>
            <Btn variant="danger" onClick={doDelete} disabled={busy}>{busy ? 'Deleting…' : 'Delete'}</Btn>
          </div>
        </Modal>
      )}
    </div>
  );
}
