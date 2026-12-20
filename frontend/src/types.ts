export type Priority = 'Low' | 'Medium' | 'High' | 'Critical';
export type TaskStatus = 'backlog' | 'todo' | 'in_progress' | 'review' | 'completed' | 'blocked' | 'cancelled';
export type FocusMode = 'focus' | 'short_break' | 'long_focus' | 'long_break' | 'custom';

export interface Subtask { id?: number | string; title: string; completed: boolean; }
export interface Task {
  id: number; title: string; description?: string | null;
  priority: Priority; status: TaskStatus;
  deadline: string | null; start_date: string | null;
  estimated_minutes: number | null; actual_minutes: number;
  category: string | null; tags: string[]; recurrence: string | null;
  completed_at: string | null; created_at: string;
  subtasks: Subtask[];
}
export interface FocusSession {
  id: number; task_id: number | null; mode: FocusMode; duration_seconds: number;
  status: 'running' | 'paused' | 'completed' | 'cancelled';
  started_at: string; ends_at: string | null; elapsed_seconds: number; paused_seconds: number; created_at: string;
}
export interface User { id: number; email: string; name: string | null; total_xp?: number; level?: number; }
export interface AuthResponse { access_token: string; token_type: string; user: User; }
export interface Dashboard {
  date: string; total_xp: number; level: number; xp_to_next_level: number; level_progress: number;
  streak_days: number; productivity_score: number;
  today: { total: number; done: number };
  focus_minutes_today: number; active_focus_session: FocusSession | null;
  upcoming_deadlines: Task[]; overdue: Task[]; notifications_unread: number;
  weekly: { date: string; completed: number; planned: number; focus_minutes: number }[];
  achievements: Achievement[];
}
export interface Achievement { key: string; name: string; description: string; unlocked: boolean; icon_name?: string | null; }
export interface Analytics {
  weekly: { date: string; completed: number; planned: number; focus_minutes: number }[];
  category: { done: number; total: number; by_category: Record<string, { done: number; total: number }> };
  focus_by_hour: Record<string, number>;
  heatmap: { date: string; count: number }[];
  totals: { tasks_completed: number; focus_minutes: number; missed_deadlines: number; completion_rate: number };
}
export interface Goal { id: number; title: string; kind: string; target: number; unit: string; progress: number; }
export interface Habit { id: number; title: string; frequency: string; done_today?: boolean; current_streak?: number; }
export interface Rule { id: number; task_id: number; rule_type: string; xp_amount: number; grace_minutes: number; challenge_text: string | null; enabled: boolean; }
export interface Consequence { id: number; rule_id: number; task_id: number; rule_type: string; triggered_at: string; status: 'pending' | 'acknowledged'; message: string; xp_deducted: number; }
export interface NotificationItem { id: number; title?: string; message: string; is_read?: boolean; read?: boolean; created_at?: string; }
