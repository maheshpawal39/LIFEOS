import { useState } from 'react';
import { Zap, Lock, Mail, User as UserIcon } from 'lucide-react';
import { api, setToken } from '../api';
import { Btn, Card, inputCls, inputStyle } from '../components/ui';

export function AuthView({ onAuth }: { onAuth: () => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(''); setBusy(true);
    try {
      const res = mode === 'register'
        ? await api.register(email.trim(), password, name.trim() || undefined)
        : await api.login(email.trim(), password);
      setToken(res.access_token);
      onAuth();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally { setBusy(false); }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md fade-up">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl text-white"
            style={{ background: 'linear-gradient(135deg, var(--accent), var(--accent-2))', boxShadow: 'var(--glow)' }}>
            <Zap size={26} />
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight">LIFEOS</h1>
          <p className="mt-1 text-sm" style={{ color: 'var(--text-muted)' }}>Gamified discipline, focus &amp; accountability.</p>
        </div>
        <Card>
          <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl p-1" style={{ background: 'var(--accent-soft)' }}>
            {(['login', 'register'] as const).map((m) => (
              <button key={m} onClick={() => { setMode(m); setError(''); }}
                className="rounded-lg py-2 text-sm font-bold capitalize transition"
                style={mode === m ? { background: 'var(--accent)', color: '#fff' } : { color: 'var(--text-muted)' }}>
                {m === 'login' ? 'Sign in' : 'Register'}
              </button>
            ))}
          </div>
          <form onSubmit={submit} className="space-y-3">
            {mode === 'register' && (
              <label className="block">
                <span className="mb-1 block text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Name</span>
                <div className="relative">
                  <UserIcon size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
                  <input value={name} onChange={(e) => setName(e.target.value)} className={`${inputCls} !pl-9`} style={inputStyle} placeholder="Your name" autoComplete="name" />
                </div>
              </label>
            )}
            <label className="block">
              <span className="mb-1 block text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Email</span>
              <div className="relative">
                <Mail size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={`${inputCls} !pl-9`} style={inputStyle} placeholder="you@example.com" autoComplete="email" />
              </div>
            </label>
            <label className="block">
              <span className="mb-1 block text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Password</span>
              <div className="relative">
                <Lock size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
                <input type="password" required minLength={mode === 'register' ? 6 : undefined} value={password} onChange={(e) => setPassword(e.target.value)} className={`${inputCls} !pl-9`} style={inputStyle} placeholder="••••••••" autoComplete={mode === 'register' ? 'new-password' : 'current-password'} />
              </div>
            </label>
            {error && <p className="rounded-lg px-3 py-2 text-sm font-medium" role="alert" style={{ background: 'color-mix(in srgb, var(--danger) 12%, transparent)', color: 'var(--danger)' }}>{error}</p>}
            <Btn type="submit" disabled={busy} className="w-full justify-center !py-2.5">
              {busy ? 'Please wait…' : mode === 'register' ? 'Create account' : 'Sign in'}
            </Btn>
          </form>
          <p className="mt-4 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
            New here? Switch to <button className="font-bold underline" style={{ color: 'var(--accent)' }} onClick={() => setMode('register')}>Register</button> first, then sign in next time.
          </p>
        </Card>
      </div>
    </div>
  );
}
