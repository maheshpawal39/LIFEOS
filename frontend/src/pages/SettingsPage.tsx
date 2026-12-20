import { useEffect, useState } from 'react';
import { Sun, Rocket, Palette, Download, LogOut, Check, Bell } from 'lucide-react';
import { api } from '../api';
import { Btn, Card, Field, inputCls, inputStyle } from '../components/ui';

type Notify = (msg: string, kind?: 'success' | 'error') => void;
export type Theme = 'professional' | 'futuristic';

const ACCENTS = [
  { name: 'Blue', value: '#2563eb', value2: '#0ea5e9' },
  { name: 'Violet', value: '#7c3aed', value2: '#22d3ee' },
  { name: 'Emerald', value: '#059669', value2: '#84cc16' },
  { name: 'Rose', value: '#e11d48', value2: '#f59e0b' },
  { name: 'Amber', value: '#d97706', value2: '#facc15' },
];

function lsGet(k: string, fb: string): string {
  try { return localStorage.getItem(k) ?? fb; } catch { return fb; }
}
function lsSet(k: string, v: string) { try { localStorage.setItem(k, v); } catch { /* ignore */ } }

function NotifToggle({ label, desc, value, onChange }: { label: string; desc: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl px-3 py-2.5" style={{ background: 'var(--accent-soft)' }}>
      <div>
        <p className="text-sm font-semibold">{label}</p>
        <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{desc}</p>
      </div>
      <button type="button" role="switch" aria-checked={value} aria-label={label} onClick={() => onChange(!value)}
        className="relative h-6 w-11 shrink-0 rounded-full transition"
        style={{ background: value ? 'var(--accent)' : 'var(--ring-track)' }}>
        <span className="absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all"
          style={{ left: value ? 'calc(100% - 22px)' : '2px' }} />
      </button>
    </div>
  );
}

export function SettingsPage({
  theme, setTheme, onLogout, notify,
}: {
  theme: Theme;
  setTheme: (t: Theme) => void;
  onLogout: () => void;
  notify: Notify;
}) {
  const [accentIdx, setAccentIdx] = useState(() => {
    const i = parseInt(lsGet('lifeos-accent', '0'), 10);
    return Number.isNaN(i) ? 0 : i;
  });
  const [focusMins, setFocusMins] = useState(lsGet('lifeos-default-focus', '25'));
  const [exporting, setExporting] = useState(false);
  // Backend notification settings (Phase 6+7); defaults shown if fetch fails.
  const [quietStart, setQuietStart] = useState('23:00');
  const [quietEnd, setQuietEnd] = useState('07:00');
  const [notifyDeadline, setNotifyDeadline] = useState(true);
  const [notifyChallenge, setNotifyChallenge] = useState(true);
  const [notifyStreak, setNotifyStreak] = useState(true);
  const [notifyMission, setNotifyMission] = useState(true);
  const [savingNotifs, setSavingNotifs] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.getNotificationSettings().then((s) => {
      if (cancelled || !s) return;
      if (s.quiet_start) setQuietStart(s.quiet_start);
      if (s.quiet_end) setQuietEnd(s.quiet_end);
      if (typeof s.notify_deadline_reminders === 'boolean') setNotifyDeadline(s.notify_deadline_reminders);
      if (typeof s.notify_challenge_ready === 'boolean') setNotifyChallenge(s.notify_challenge_ready);
      if (typeof s.notify_streak_risk === 'boolean') setNotifyStreak(s.notify_streak_risk);
      if (typeof s.notify_mission_ready === 'boolean') setNotifyMission(s.notify_mission_ready);
    }).catch(() => { /* fallback defaults already shown */ });
    return () => { cancelled = true; };
  }, []);

  async function saveNotifications() {
    setSavingNotifs(true);
    try {
      const s = await api.putNotificationSettings({
        quiet_start: quietStart, quiet_end: quietEnd,
        notify_deadline_reminders: notifyDeadline,
        notify_challenge_ready: notifyChallenge,
        notify_streak_risk: notifyStreak,
        notify_mission_ready: notifyMission,
      });
      if (s?.quiet_start) setQuietStart(s.quiet_start);
      if (s?.quiet_end) setQuietEnd(s.quiet_end);
      notify('Notification settings saved');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not save notification settings', 'error');
    } finally { setSavingNotifs(false); }
  }

  function applyAccent(idx: number) {
    setAccentIdx(idx);
    lsSet('lifeos-accent', String(idx));
    const a = ACCENTS[idx];
    document.documentElement.style.setProperty('--accent', a.value);
    document.documentElement.style.setProperty('--accent-2', a.value2);
    notify(`${a.name} accent applied`);
  }

  function savePrefs() {
    // MVP-local settings (persisted in this browser).
    lsSet('lifeos-default-focus', focusMins);
    notify('Settings saved');
  }

  async function exportData() {
    setExporting(true);
    try {
      const data = await api.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `lifeos-export-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      notify('Data exported');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Export failed', 'error');
    } finally { setExporting(false); }
  }

  const themeCards: { key: Theme; title: string; desc: string; icon: React.ReactNode; preview: React.CSSProperties }[] = [
    {
      key: 'professional', title: 'Professional', desc: 'Clean light theme — calm slate & blue, strong typography.',
      icon: <Sun size={22} />,
      preview: { background: 'linear-gradient(135deg,#f8fafc,#e2e8f0)', borderColor: '#cbd5e1' },
    },
    {
      key: 'futuristic', title: 'Futuristic', desc: 'Dark navy, violet + electric-blue neon, glass & glow.',
      icon: <Rocket size={22} />,
      preview: { background: 'linear-gradient(135deg,#0a1020,#1e1b4b)', borderColor: '#4338ca' },
    },
  ];

  return (
    <div className="space-y-5 fade-up max-w-3xl">
      <h2 className="text-2xl font-extrabold tracking-tight">Settings</h2>

      <Card>
        <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Theme</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {themeCards.map((t) => {
            const active = theme === t.key;
            return (
              <button key={t.key} onClick={() => setTheme(t.key)}
                className="rounded-2xl border-2 p-4 text-left transition hover:scale-[1.01]"
                style={{
                  ...t.preview,
                  borderColor: active ? 'var(--accent)' : t.preview.borderColor as string,
                  boxShadow: active ? 'var(--glow)' : undefined,
                }}>
                <div className="flex items-center justify-between">
                  <span style={{ color: t.key === 'futuristic' ? '#e8ecff' : '#0f172a' }}>{t.icon}</span>
                  {active && <span className="flex h-6 w-6 items-center justify-center rounded-full text-white" style={{ background: 'var(--accent)' }}><Check size={14} /></span>}
                </div>
                <p className="mt-2 font-bold" style={{ color: t.key === 'futuristic' ? '#e8ecff' : '#0f172a' }}>{t.title}</p>
                <p className="text-xs" style={{ color: t.key === 'futuristic' ? '#9aa7d0' : '#64748b' }}>{t.desc}</p>
              </button>
            );
          })}
        </div>
      </Card>

      <Card>
        <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
          <Palette size={15} style={{ color: 'var(--accent)' }} /> Accent color
        </h3>
        <div className="flex flex-wrap gap-2.5">
          {ACCENTS.map((a, i) => (
            <button key={a.name} onClick={() => applyAccent(i)} aria-label={`${a.name} accent`}
              className="flex h-10 w-10 items-center justify-center rounded-full text-white transition hover:scale-110"
              style={{ background: `linear-gradient(135deg, ${a.value}, ${a.value2})`, boxShadow: accentIdx === i ? '0 0 0 3px var(--card), 0 0 0 5px var(--accent)' : undefined }}>
              {accentIdx === i && <Check size={16} />}
            </button>
          ))}
        </div>
        <p className="mt-2 text-xs" style={{ color: 'var(--text-muted)' }}>Overrides the accent CSS variables for this session &amp; browser.</p>
      </Card>

      <Card>
        <h3 className="mb-1 flex items-center gap-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
          <Bell size={15} style={{ color: 'var(--accent)' }} /> Notifications
        </h3>
        <p className="mb-3 text-xs" style={{ color: 'var(--text-muted)' }}>Saved to your account. Quiet hours suppress reminders during those times.</p>
        <div className="space-y-2.5">
          <NotifToggle label="Deadline reminders" desc="Tasks due within 2 hours" value={notifyDeadline} onChange={setNotifyDeadline} />
          <NotifToggle label="Challenge ready" desc="A daily challenge is ready to claim" value={notifyChallenge} onChange={setNotifyChallenge} />
          <NotifToggle label="Streak at risk" desc="Evening nudge when today has no completion yet" value={notifyStreak} onChange={setNotifyStreak} />
          <NotifToggle label="Mission ready" desc="A weekly mission is ready to claim" value={notifyMission} onChange={setNotifyMission} />
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Field label="Quiet hours from">
            <input type="time" value={quietStart} onChange={(e) => setQuietStart(e.target.value)} className={inputCls} style={inputStyle} />
          </Field>
          <Field label="Quiet hours to">
            <input type="time" value={quietEnd} onChange={(e) => setQuietEnd(e.target.value)} className={inputCls} style={inputStyle} />
          </Field>
        </div>
        <div className="mt-3"><Btn onClick={() => void saveNotifications()} disabled={savingNotifs}>{savingNotifs ? 'Saving…' : 'Save notifications'}</Btn></div>
      </Card>

      <Card>
        <h3 className="mb-3 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Preferences (saved locally — MVP)</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Default focus (min)">
            <input type="number" min="1" max="480" value={focusMins} onChange={(e) => setFocusMins(e.target.value)} className={inputCls} style={inputStyle} />
          </Field>
        </div>
        <div className="mt-3"><Btn onClick={savePrefs}>Save settings</Btn></div>
      </Card>

      <Card>
        <h3 className="mb-2 text-sm font-bold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Data &amp; account</h3>
        <div className="flex flex-wrap gap-2">
          <Btn variant="soft" onClick={exportData} disabled={exporting}><Download size={15} /> {exporting ? 'Exporting…' : 'Export my data (JSON)'}</Btn>
          <Btn variant="danger" onClick={onLogout}><LogOut size={15} /> Log out</Btn>
        </div>
      </Card>
    </div>
  );
}
