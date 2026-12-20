import React from 'react';
import { createPortal } from 'react-dom';

export function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <div className={`glass-card p-5 ${className}`}>{children}</div>;
}

export function Btn({
  children, onClick, variant = 'primary', className = '', disabled, type = 'button',
}: {
  children: React.ReactNode; onClick?: () => void; variant?: 'primary' | 'ghost' | 'danger' | 'soft';
  className?: string; disabled?: boolean; type?: 'button' | 'submit';
}) {
  const styles: Record<string, string> = {
    primary: 'text-white shadow-sm hover:opacity-90 active:scale-[0.98]',
    ghost: 'border hover:opacity-80 active:scale-[0.98]',
    danger: 'text-white hover:opacity-90 active:scale-[0.98]',
    soft: 'hover:opacity-85 active:scale-[0.98]',
  };
  const bg: Record<string, React.CSSProperties> = {
    primary: { background: 'var(--accent)', borderColor: 'var(--accent)' },
    ghost: { background: 'transparent', borderColor: 'var(--card-border)', color: 'var(--text)' },
    danger: { background: 'var(--danger)', borderColor: 'var(--danger)' },
    soft: { background: 'var(--accent-soft)', color: 'var(--accent)', borderColor: 'transparent' },
  };
  return (
    <button
      type={type} disabled={disabled} onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-sm font-semibold transition disabled:opacity-50 disabled:pointer-events-none ${styles[variant]} ${className}`}
      style={bg[variant]}
    >{children}</button>
  );
}

export const inputCls =
  'w-full rounded-lg border px-3 py-2 text-sm outline-none transition focus:ring-2 focus:ring-[var(--accent)]/30';
export const inputStyle: React.CSSProperties = {
  background: 'var(--input-bg)', borderColor: 'var(--input-border)', color: 'var(--text)',
};

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>{label}</span>
      {children}
    </label>
  );
}

const priorityColors: Record<string, string> = {
  Low: '#64748b', Medium: '#2563eb', High: '#d97706', Critical: '#dc2626',
};
export function PriorityBadge({ p }: { p: string }) {
  const c = priorityColors[p] ?? '#64748b';
  return (
    <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-bold"
      style={{ background: `${c}1f`, color: c, border: `1px solid ${c}55` }}>{p}</span>
  );
}

export function StatusBadge({ s }: { s: string }) {
  const map: Record<string, string> = {
    backlog: '#94a3b8', todo: '#2563eb', in_progress: '#7c3aed', review: '#d97706',
    completed: '#16a34a', blocked: '#dc2626', cancelled: '#64748b',
  };
  const c = map[s] ?? '#64748b';
  const label = s.replace('_', ' ');
  return (
    <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-bold capitalize"
      style={{ background: `${c}1f`, color: c, border: `1px solid ${c}55` }}>{label}</span>
  );
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-t-transparent" style={{ borderColor: 'var(--accent)', borderTopColor: 'transparent' }} />
      {label}
    </div>
  );
}

export function Empty({ text }: { text: string }) {
  return (
    <div className="py-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>{text}</div>
  );
}

export function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean;
}) {
  // Portal to <body>: page ancestors use `fade-up` animations whose final
  // transform traps `fixed` positioning (modal clipped under the topbar).
  // Outer scrolls naturally so tall forms keep their top reachable.
  return createPortal(
    <div className="fixed inset-0 z-50 overflow-y-auto p-3 sm:p-4"
      style={{ background: 'rgba(2,6,23,0.55)', backdropFilter: 'blur(4px)' }} onClick={onClose}>
      <div className={`glass-card fade-up mx-auto w-full ${wide ? 'max-w-2xl' : 'max-w-md'} my-4 sm:my-8 p-5 sm:p-6`} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-base font-bold">{title}</h3>
          <button onClick={onClose} aria-label="Close"
            className="rounded-lg px-2 py-1 text-lg leading-none hover:opacity-70" style={{ color: 'var(--text-muted)' }}>×</button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}
