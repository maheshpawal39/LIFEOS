import { createPortal } from 'react-dom';
import { Sparkles, Trophy, Zap } from 'lucide-react';
import { ProgressRing } from './charts';
import { Btn } from './ui';

export interface LevelUpDetail {
  level?: number;
  awarded_xp?: number;
  total_xp?: number;
}

/**
 * Level-up celebration modal. App.tsx listens for the `lifeos-levelup`
 * window event dispatched centrally by api.ts (any response with
 * `leveled_up:true`) and renders this with the event detail.
 * Sparkle/pop animations live in index.css (.levelup-*) and are
 * automatically neutralised under prefers-reduced-motion.
 */
export function LevelUpModal({ detail, onClose }: { detail: LevelUpDetail; onClose: () => void }) {
  const level = detail.level ?? 1;
  // Portal to <body> so ancestor transforms (page fade-up) can't trap `fixed`.
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4 overflow-y-auto"
      style={{ background: 'rgba(2,6,23,0.6)', backdropFilter: 'blur(6px)' }} onClick={onClose}
      role="dialog" aria-modal="true" aria-label={`Level ${level} reached`}>
      <div className="glass-card levelup-pop relative w-full max-w-sm overflow-hidden p-6 text-center shadow-2xl sm:p-8"
        onClick={(e) => e.stopPropagation()}>
        <Sparkles size={22} className="levelup-sparkle" style={{ top: 14, left: 18, color: 'var(--accent)', position: 'absolute', animationDelay: '0s' }} />
        <Sparkles size={18} className="levelup-sparkle" style={{ top: 22, right: 22, color: 'var(--accent-2)', position: 'absolute', animationDelay: '0.25s' }} />
        <Sparkles size={16} className="levelup-sparkle" style={{ bottom: 70, left: 26, color: 'var(--warning)', position: 'absolute', animationDelay: '0.5s' }} />
        <Sparkles size={20} className="levelup-sparkle" style={{ bottom: 86, right: 16, color: 'var(--accent)', position: 'absolute', animationDelay: '0.75s' }} />

        <div className="mb-1 flex items-center justify-center gap-1.5 text-xs font-extrabold uppercase tracking-[0.25em]"
          style={{ color: 'var(--accent)' }}>
          <Trophy size={15} /> Level Up
        </div>
        <div className="my-4 flex justify-center">
          <ProgressRing pct={100} size={150} stroke={12}>
            <div className="text-[11px] font-bold uppercase tracking-widest" style={{ color: 'var(--text-muted)' }}>Level</div>
            <div className="text-6xl font-extrabold leading-none" style={{
              background: 'linear-gradient(135deg, var(--accent), var(--accent-2))',
              WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
            }}>{level}</div>
          </ProgressRing>
        </div>
        <p className="text-lg font-extrabold">You reached Level {level}!</p>
        <p className="mt-1 text-sm" style={{ color: 'var(--text-muted)' }}>
          Keep the streak alive — new challenges, missions and rewards await in the Game Hub.
        </p>
        {(detail.awarded_xp ?? 0) > 0 && (
          <p className="mt-3 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-extrabold text-white"
            style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}>
            <Zap size={15} /> +{detail.awarded_xp} XP
          </p>
        )}
        <div className="mt-6">
          <Btn onClick={onClose} className="w-full justify-center !py-2.5 text-base">Awesome</Btn>
        </div>
      </div>
    </div>,
    document.body,
  );
}
