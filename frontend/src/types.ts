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
/** Response shape of every XP-awarding endpoint (Phase 5 spec). */
export interface AwardResponse {
  awarded_xp: number; total_xp: number; level: number; leveled_up: boolean;
  already_claimed?: boolean;
}
export interface AuthResponse { access_token: string; token_type: string; user: User; }
export interface NextTaskInfo { task: Task | null; reason: string; }
export interface Dashboard {
  date: string; total_xp: number; level: number; xp_to_next_level: number; level_progress: number;
  streak_days: number; productivity_score: number;
  today: { total: number; done: number };
  focus_minutes_today: number; active_focus_session: FocusSession | null;
  upcoming_deadlines: Task[]; overdue: Task[]; notifications_unread: number;
  weekly: { date: string; completed: number; planned: number; focus_minutes: number }[];
  achievements: Achievement[];
  claimable_count?: number;
  streak_at_risk?: boolean;
  next_task?: NextTaskInfo | null;
}
export interface Achievement {
  key: string; name: string; description: string; unlocked: boolean;
  xp_reward?: number; claimed?: boolean;
  icon?: string | null; icon_name?: string | null;
}
export interface Challenge {
  key: string; title: string; metric?: string; target: number; progress: number;
  completed: boolean; claimed: boolean; xp_reward: number;
}
export interface ChallengesResponse { date: string; challenges: Challenge[]; }
export interface Mission {
  key: string; title: string; metric?: string; target: number; progress: number;
  completed: boolean; claimed: boolean; xp_reward: number;
}
export interface MissionsResponse { week_start: string; week_end: string; missions: Mission[]; }
export interface Records {
  current_streak: number; best_streak: number; total_xp: number; level: number;
  total_tasks_completed: number; total_focus_minutes: number;
  best_day: { date: string; tasks_completed: number } | null;
  max_focus_day: { date: string; minutes: number } | null;
  perfect_days: number;
  last_30_days: { date: string; productive: boolean }[];
}
export interface StreakFreeze { id: number; source: string; earned_at: string; used_for_date: string | null; }
export interface StreakFreezesResponse { available: number; freezes: StreakFreeze[]; }
export interface Reward {
  key: string; title: string; kind: 'title' | 'frame'; unlock_level: number;
  unlocked: boolean; owned: boolean;
}
export interface RewardsResponse { rewards: Reward[]; }
export interface Analytics {
  weekly: { date: string; completed: number; planned: number; focus_minutes: number }[];
  category: { done: number; total: number; by_category: Record<string, { done: number; total: number }> };
  focus_by_hour: Record<string, number>;
  heatmap: { date: string; count: number }[];
  totals: { tasks_completed: number; focus_minutes: number; missed_deadlines: number; completion_rate: number };
  week_over_week?: { this_completed: number; last_completed: number; delta_pct: number | null } | null;
  best_hour?: { hour: number; minutes: number } | null;
  estimate_accuracy_pct?: number | null;
  completed_today?: number | null;
}
export interface NotificationSettings {
  quiet_start: string; quiet_end: string;
  notify_deadline_reminders: boolean; notify_challenge_ready: boolean;
  notify_streak_risk: boolean; notify_mission_ready: boolean;
  last_seen_level?: number;
}
export interface CoachAction {
  label: string; kind: string;
  task_id?: number | null; challenge_key?: string | null;
  mission_key?: string | null; achievement_key?: string | null;
}
export interface CoachInsight {
  id?: string; kind: string; title: string; detail?: string;
  severity: 'warning' | 'good' | 'info' | string;
  action?: CoachAction | null;
}
export interface CoachInsightsResponse {
  insights: CoachInsight[];
  summary: string | null;
  generated_by: string;
  next_task?: NextTaskInfo | null;
}
export interface Goal { id: number; title: string; kind: string; target: number; unit: string; progress: number; }
export interface Habit { id: number; title: string; frequency: string; done_today?: boolean; current_streak?: number; }
export interface Rule { id: number; task_id: number; rule_type: string; xp_amount: number; grace_minutes: number; challenge_text: string | null; enabled: boolean; }
export interface Consequence { id: number; rule_id: number; task_id: number; rule_type: string; triggered_at: string; status: 'pending' | 'acknowledged'; message: string; xp_deducted: number; }
export interface NotificationItem { id: number; title?: string; message: string; is_read?: boolean; read?: boolean; created_at?: string; }
