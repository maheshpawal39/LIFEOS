import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { Btn, Field, Modal, inputCls, inputStyle } from './ui';
import type { Task, Priority, TaskStatus } from '../types';

export interface TaskFormData {
  title: string; description: string; priority: Priority; status: TaskStatus;
  deadline: string; start_date: string; estimated_minutes: number | null;
  category: string; tags: string[]; subtasks: { id?: number | string; title: string; completed: boolean }[];
}

function toLocalInput(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function TaskFormModal({
  initial, onClose, onSubmit, busy,
}: {
  initial?: Task | null;
  onClose: () => void;
  onSubmit: (data: TaskFormData) => Promise<void>;
  busy?: boolean;
}) {
  const [title, setTitle] = useState(() => {
    if (initial?.title) return initial.title;
    try {
      const draft = localStorage.getItem('lifeos:draft-title') ?? '';
      if (draft) localStorage.removeItem('lifeos:draft-title');
      return draft;
    } catch { return ''; }
  });
  const [description, setDescription] = useState(initial?.description ?? '');
  const [priority, setPriority] = useState<Priority>(initial?.priority ?? 'Medium');
  const [status, setStatus] = useState<TaskStatus>(initial?.status ?? 'todo');
  const [deadline, setDeadline] = useState(toLocalInput(initial?.deadline ?? null));
  const [startDate, setStartDate] = useState(toLocalInput(initial?.start_date ?? null));
  const [est, setEst] = useState(initial?.estimated_minutes ? String(initial.estimated_minutes) : '');
  const [category, setCategory] = useState(initial?.category ?? '');
  const [tags, setTags] = useState((initial?.tags ?? []).join(', '));
  const [subtasks, setSubtasks] = useState<{ id?: number | string; title: string; completed: boolean }[]>(
    (initial?.subtasks ?? []).map((s) => ({ id: s.id, title: s.title, completed: !!s.completed })),
  );
  const [newSub, setNewSub] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) { setError('Title is required.'); return; }
    setError('');
    const toIso = (v: string) => (v ? new Date(v).toISOString() : '');
    await onSubmit({
      title: title.trim(), description, priority, status,
      deadline: toIso(deadline), start_date: toIso(startDate),
      estimated_minutes: est ? parseInt(est, 10) || null : null,
      category: category.trim(),
      tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
      subtasks: subtasks.filter((s) => s.title.trim()),
    });
  }

  return (
    <Modal title={initial ? 'Edit task' : 'New task'} onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-3">
        {error && <p className="rounded-lg px-3 py-2 text-sm font-medium" style={{ background: 'color-mix(in srgb, var(--danger) 12%, transparent)', color: 'var(--danger)' }}>{error}</p>}
        <Field label="Title *">
          <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} className={inputCls} style={inputStyle} placeholder="e.g. Ship MVP landing page" />
        </Field>
        <Field label="Description">
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} className={inputCls} style={inputStyle} placeholder="Details, links, acceptance criteria…" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Priority">
            <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)} className={inputCls} style={inputStyle}>
              {(['Low', 'Medium', 'High', 'Critical'] as Priority[]).map((p) => <option key={p}>{p}</option>)}
            </select>
          </Field>
          <Field label="Status">
            <select value={status} onChange={(e) => setStatus(e.target.value as TaskStatus)} className={inputCls} style={inputStyle}>
              {(['backlog', 'todo', 'in_progress', 'review', 'completed', 'blocked', 'cancelled'] as TaskStatus[]).map((s) => (
                <option key={s} value={s}>{s.replace('_', ' ')}</option>
              ))}
            </select>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Start">
            <input type="datetime-local" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={inputCls} style={inputStyle} />
          </Field>
          <Field label="Deadline">
            <input type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} className={inputCls} style={inputStyle} />
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Estimated minutes">
            <input type="number" min={0} value={est} onChange={(e) => setEst(e.target.value)} className={inputCls} style={inputStyle} placeholder="60" />
          </Field>
          <Field label="Category">
            <input value={category} onChange={(e) => setCategory(e.target.value)} className={inputCls} style={inputStyle} placeholder="Work, Health…" />
          </Field>
        </div>
        <Field label="Tags (comma separated)">
          <input value={tags} onChange={(e) => setTags(e.target.value)} className={inputCls} style={inputStyle} placeholder="urgent, side-project" />
        </Field>

        <div>
          <span className="mb-1 block text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Subtasks</span>
          <ul className="space-y-1.5">
            {subtasks.map((s, i) => (
              <li key={i} className="flex items-center gap-2">
                <input type="checkbox" checked={s.completed}
                  onChange={(e) => setSubtasks(subtasks.map((x, j) => (j === i ? { ...x, completed: e.target.checked } : x)))} />
                <input value={s.title} className={`${inputCls} flex-1 !py-1.5`} style={inputStyle}
                  onChange={(e) => setSubtasks(subtasks.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} />
                <button type="button" aria-label="Remove subtask" className="hover:opacity-70" style={{ color: 'var(--danger)' }}
                  onClick={() => setSubtasks(subtasks.filter((_, j) => j !== i))}><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
          <div className="mt-2 flex gap-2">
            <input value={newSub} onChange={(e) => setNewSub(e.target.value)} className={`${inputCls} flex-1 !py-1.5`} style={inputStyle}
              placeholder="Add a subtask…" onKeyDown={(e) => {
                if (e.key === 'Enter' && newSub.trim()) {
                  e.preventDefault();
                  setSubtasks([...subtasks, { title: newSub.trim(), completed: false }]);
                  setNewSub('');
                }
              }} />
            <Btn type="button" variant="soft" onClick={() => {
              if (newSub.trim()) { setSubtasks([...subtasks, { title: newSub.trim(), completed: false }]); setNewSub(''); }
            }}><Plus size={14} /> Add</Btn>
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Btn variant="ghost" onClick={onClose}>Cancel</Btn>
          <Btn type="submit" disabled={busy}>{busy ? 'Saving…' : initial ? 'Save changes' : 'Create task'}</Btn>
        </div>
      </form>
    </Modal>
  );
}
