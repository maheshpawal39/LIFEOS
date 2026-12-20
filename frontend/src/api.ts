import type {
  AuthResponse, Task, FocusSession, Dashboard, Analytics, Goal, Habit, Rule,
  Consequence, NotificationItem, User,
} from './types';

const BASE: string = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8000';

export function getToken(): string | null {
  try { return localStorage.getItem('lifeos-token'); } catch { return null; }
}
export function setToken(t: string | null): void {
  try {
    if (t) localStorage.setItem('lifeos-token', t);
    else localStorage.removeItem('lifeos-token');
  } catch { /* ignore */ }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers: { ...headers, ...(init.headers as Record<string, string> | undefined) } });
  } catch {
    throw new Error(`Cannot reach server at ${BASE}. Is the backend running?`);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`);
  }
  return data as T;
}

const get = <T>(p: string) => request<T>(p);
const post = <T>(p: string, body?: unknown) =>
  request<T>(p, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });
const put = <T>(p: string, body: unknown) =>
  request<T>(p, { method: 'PUT', body: JSON.stringify(body) });
const del = <T>(p: string) => request<T>(p, { method: 'DELETE' });

export const api = {
  base: BASE,
  register: (email: string, password: string, name?: string) => post<AuthResponse>('/auth/register', { email, password, ...(name ? { name } : {}) }),
  login: (email: string, password: string) => post<AuthResponse>('/auth/login', { email, password }),
  me: () => get<User>('/auth/me'),

  listTasks: (status?: string, q?: string) => {
    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (q) params.set('q', q);
    const qs = params.toString();
    return get<Task[]>(`/tasks${qs ? `?${qs}` : ''}`);
  },
  createTask: (body: Record<string, unknown>) => post<Task>('/tasks', body),
  updateTask: (id: number, body: Record<string, unknown>) => put<Task>(`/tasks/${id}`, body),
  deleteTask: (id: number) => del<void>(`/tasks/${id}`),
  completeTask: (id: number) => post<Task & { xp_awarded?: number; awarded_xp?: number; total_xp?: number; level?: number }>(`/tasks/${id}/complete`),
  uncompleteTask: (id: number) => post<Task & { xp_awarded?: number; awarded_xp?: number; total_xp?: number; level?: number }>(`/tasks/${id}/uncomplete`),

  createFocus: (body: { mode: string; duration_seconds: number; task_id?: number | null }) => post<FocusSession>('/focus-sessions', body),
  pauseFocus: (id: number) => post<FocusSession>(`/focus-sessions/${id}/pause`),
  resumeFocus: (id: number) => post<FocusSession>(`/focus-sessions/${id}/resume`),
  completeFocus: (id: number) => post<FocusSession>(`/focus-sessions/${id}/complete`),
  cancelFocus: (id: number) => post<FocusSession>(`/focus-sessions/${id}/cancel`),
  listFocus: (active?: boolean) => get<FocusSession[]>(active ? '/focus-sessions?active=true' : '/focus-sessions'),

  dashboard: () => get<Dashboard>('/dashboard'),
  analytics: () => get<Analytics>('/analytics'),
  notifications: (unread?: boolean) => get<NotificationItem[]>(unread ? '/notifications?unread=true' : '/notifications'),
  markNotificationRead: (id: number) => post<void>(`/notifications/${id}/read`),
  markAllRead: () => post<void>('/notifications/read-all'),
  exportData: () => get<Record<string, unknown>>('/export'),

  listGoals: () => get<Goal[]>('/goals'),
  createGoal: (body: Record<string, unknown>) => post<Goal>('/goals', body),
  updateGoal: (id: number, body: Record<string, unknown>) => put<Goal>(`/goals/${id}`, body),
  deleteGoal: (id: number) => del<void>(`/goals/${id}`),
  addGoalProgress: (id: number, amount: number) => post<Goal>(`/goals/${id}/progress`, { amount }),

  listHabits: () => get<Habit[]>('/habits'),
  createHabit: (body: Record<string, unknown>) => post<Habit>('/habits', body),
  deleteHabit: (id: number) => del<void>(`/habits/${id}`),
  logHabit: (id: number) => post<Habit>(`/habits/${id}/log`),

  listRules: () => get<Rule[]>('/accountability/rules'),
  createRule: (body: Record<string, unknown>) => post<Rule>('/accountability/rules', body),
  updateRule: (id: number, body: Record<string, unknown>) => put<Rule>(`/accountability/rules/${id}`, body),
  deleteRule: (id: number) => del<void>(`/accountability/rules/${id}`),
  evaluate: () => post<{ triggered: Consequence[]; checked_tasks: number }>('/accountability/evaluate'),
  listConsequences: () => get<Consequence[]>('/accountability/consequences'),
  acknowledge: (id: number, note?: string) => post<Consequence>(`/accountability/consequences/${id}/acknowledge`, { note: note ?? '' }),
};
