import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../api';
import { Btn, Modal, inputCls, inputStyle } from './ui';

type Notify = (msg: string, kind?: 'success' | 'error') => void;

export function QuickAddModal({
  onClose, notify, bumpRefresh, onMoreOptions,
}: {
  onClose: () => void;
  notify: Notify;
  bumpRefresh?: () => void;
  onMoreOptions?: (title: string) => void;
}) {
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const t = title.trim();
    if (!t || busy) return;
    const endOfDay = new Date();
    endOfDay.setHours(23, 59, 59, 999);
    setBusy(true);
    try {
      await api.createTask({ title: t, priority: 'Medium', status: 'todo', deadline: endOfDay.toISOString() });
      notify(`Added “${t}” for today`);
      bumpRefresh?.();
      onClose();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not add task', 'error');
    } finally { setBusy(false); }
  }

  return (
    <Modal title="Quick add task" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} disabled={busy}
          placeholder="What needs doing?  (Enter to add)" className={inputCls} style={inputStyle}
          aria-label="Task title" />
        <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>Enter to add · Esc to close · Ctrl+K</p>
        <div className="flex flex-wrap justify-end gap-2">
          {onMoreOptions && (
            <Btn variant="ghost" onClick={() => onMoreOptions(title.trim())}>More options</Btn>
          )}
          <Btn variant="ghost" onClick={onClose}>Cancel</Btn>
          <Btn type="submit" disabled={busy || !title.trim()}>{busy ? 'Adding…' : 'Add task'}</Btn>
        </div>
      </form>
    </Modal>
  );
}
