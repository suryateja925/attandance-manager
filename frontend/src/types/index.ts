export interface StudentMaster {
  id: string;
  roll_number: string;
  student_name: string;
  branch: string;
  year: string;
  parent_name: string;
  parent_phone: string;
  alt_phone?: string;
  attendance_percentage: number;
  section?: string;
  department?: string;
  email?: string;
}

export interface DailyAbsentRecord {
  id: string;
  student_id: string;
  roll_number: string;
  date: string;
  status: string;
  call_status: string;
  attempt_count: number;
  reason?: string;
  reason_category?: string;
  reason_confidence?: number;
  transcript?: string;
  call_time?: string;
  call_duration?: number;
  last_call_status?: string;
  campaign_id?: string;
  // Enriched from master
  student_name: string;
  parent_name: string;
  parent_phone: string;
  alt_phone?: string;
  branch: string;
  year: string;
  section?: string;
  attendance_percentage: number;
}

export interface Campaign {
  id: string;
  name: string;
  created_at: string;
  status: 'draft' | 'running' | 'paused' | 'completed' | 'stopped';
  branch: string;
  year: string;
  date: string;
  total_students: number;
  completed: number;
  pending: number;
  in_progress: number;
  retrying: number;
  failed: number;
}

export interface CampaignReport {
  campaign: Campaign;
  total_students: number;
  completed: number;
  failed: number;
  busy: number;
  no_answer: number;
  in_progress?: number;
  not_called: number;
  retrying: number;
  pending_reason?: number;
  reasons_collected: number;
  reason_breakdown: Record<string, number>;
  total_duration: number;
  avg_duration: number;
  students: CampaignStudentReport[];
}

export interface CampaignStudentReport {
  id: string;
  roll_number: string;
  student_name: string;
  parent_name: string;
  parent_phone: string;
  department: string;
  year: string;
  attendance_percentage: number;
  call_status: string;
  attempt_count: number;
  reason?: string;
  reason_category?: string;
  reason_pending?: boolean;
  call_duration?: number;
  call_time?: string;
  transcript?: string;
  messages?: { role: string; content: string; timestamp?: string | null }[];
}

export interface TranscriptModalState {
  student: CampaignStudentReport;
}

export interface DashboardStats {
  total_students: number;
  present_today: number;
  today_absent: number;
  overall_attendance: number;
  total_branches: number;
  active_campaigns: number;
  calls_completed: number;
  calls_pending: number;
  calls_in_progress: number;
  calls_failed: number;
  calls_busy: number;
  calls_no_answer: number;
  calls_retrying: number;
  reasons_collected: number;
  reason_breakdown: Record<string, number>;
  status_counts: Record<string, number>;
  campaign_summary: Campaign[];
}

export interface BranchStats {
  branch: string;
  total_students: number;
  present: number;
  absent: number;
  attendance: number;
  years: YearStats[];
}

export interface YearStats {
  year: string;
  total_students: number;
  present: number;
  absent: number;
  attendance: number;
}

export interface AppSettings {
  max_call_attempts: number;
  retry_delay_busy: number;
  retry_delay_no_answer: number;
  retry_delay_failed: number;
  call_delay_between: number;
  attendance_threshold: number;
  agent_language: string;
  calling_hours_start: string;
  calling_hours_end: string;
}

export interface MasterBranchInfo {
  branch: string;
  total: number;
}

export interface MasterYearInfo {
  year: string;
  total: number;
}

export interface TranscriptEntry {
  speaker: 'Agent' | 'Parent' | string;
  text: string;
  timestamp?: string;
}

export interface ReportData {
  total_students: number;
  absent_today: number;
  calls_completed: number;
  calls_failed: number;
  calls_busy: number;
  calls_no_answer: number;
  reasons_collected: number;
  reason_breakdown: Record<string, number>;
}
