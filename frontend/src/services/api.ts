const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`API ${res.status}: ${body || res.statusText}`);
  }
  return res.json();
}

async function requestSafe<T>(path: string, defaultValue: T, options?: RequestInit): Promise<T> {
  try {
    return await request<T>(path, options);
  } catch {
    return defaultValue;
  }
}

// ── Health ──────────────────────────────────────────────────────────────────
export const getHealth = () => request<{ status: string; service?: string; dry_run?: boolean }>('/health');

// ── Master Data ─────────────────────────────────────────────────────────────
import type { StudentMaster, MasterBranchInfo, MasterYearInfo } from '../types';

export const uploadMasterCsv = async (file: File) => {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/master/upload`, { method: 'POST', body: fd });
  return res.json() as Promise<{ success: boolean; message: string; total_students: number; warnings: string[] }>;
};
export const uploadMasterData = uploadMasterCsv;

export const getMasterStudents = (params?: { search?: string; branch?: string; year?: string }) => {
  const q = new URLSearchParams();
  if (params?.search) q.set('search', params.search);
  if (params?.branch) q.set('branch', params.branch);
  if (params?.year) q.set('year', params.year);
  const qs = q.toString();
  return requestSafe<StudentMaster[]>(`/master/students${qs ? `?${qs}` : ''}`, []);
};

export const getMasterStudent = (id: string) => request<StudentMaster>(`/master/students/${id}`);
export const getMasterBranches = () => requestSafe<MasterBranchInfo[]>('/master/branches', []);
export const getMasterYears = (branch: string) => requestSafe<MasterYearInfo[]>(`/master/years?branch=${encodeURIComponent(branch)}`, []);

// ── Attendance ──────────────────────────────────────────────────────────────
export const uploadAttendanceCsv = async (file: File) => {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/attendance/upload-csv`, { method: 'POST', body: fd });
  return res.json();
};

export const submitAttendance = (students: { roll_number: string; status: string }[], date?: string) =>
  request<{ success: boolean; message: string; present_count: number; absent_count: number; absent_student_ids: string[]; date: string }>(
    '/attendance/submit',
    { method: 'POST', body: JSON.stringify({ students, date }) }
  );

// ── Create Student (application form) ───────────────────────────────────────
export interface CreateStudentPayload {
  roll_number: string;
  name: string;
  department?: string;
  year?: string;
  section?: string;
  gender?: string;
  attendance_percentage?: number | null;
  parent_name: string;
  parent_phone: string;
  mark_absent_today?: boolean;
}

export const createStudent = (payload: CreateStudentPayload) =>
  request<{ success: boolean; message: string; student: Record<string, unknown> }>(
    '/students',
    { method: 'POST', body: JSON.stringify(payload) }
  );

// ── Absent ──────────────────────────────────────────────────────────────
import type { DailyAbsentRecord } from '../types';

export const matchAbsent = (roll_numbers: string[], branch?: string, year?: string) =>
  request<{ matched: string[]; not_found: string[]; wrong_branch: string[] }>(
    '/absent/match',
    { method: 'POST', body: JSON.stringify({ roll_numbers, branch, year }) }
  );export const markAbsent = (student_ids: string[], date?: string) =>
  request<{ success: boolean; message: string; count: number }>('/absent/mark',
    { method: 'POST', body: JSON.stringify({ student_ids, date }) }
  );

export const unmarkAbsent = (student_ids: string[], date?: string) =>
  request<{ success: boolean; message: string; count: number }>('/absent/unmark',
    { method: 'POST', body: JSON.stringify({ student_ids, date }) }
  );

export const getAbsentList = (params?: { date?: string; branch?: string; year?: string }) => {
  const q = new URLSearchParams();
  if (params?.date) q.set('date', params.date);
  if (params?.branch) q.set('branch', params.branch);
  if (params?.year) q.set('year', params.year);
  const qs = q.toString();
  return requestSafe<DailyAbsentRecord[]>(`/absent/list${qs ? `?${qs}` : ''}`, []);
};

export const getAbsentDates = () => requestSafe<string[]>('/absent/dates', []);

export const getAbsentStatus = (date?: string) =>
  requestSafe<{ date: string; absent_student_ids: string[] }>(
    `/absent/status${date ? `?date=${date}` : ''}`,
    { date: new Date().toISOString().split('T')[0], absent_student_ids: [] }
  );

// ── Calls ───────────────────────────────────────────────────────────────────
export const startCall = (studentId: string, campaignId?: string, date?: string) =>
  request<Record<string, unknown>>(
    '/calls/start',
    { method: 'POST', body: JSON.stringify({ student_id: studentId, campaign_id: campaignId, date }) }
  );

// Recall: re-dial a student even if a previous call exists (busy/no-answer/
// completed-with-recall-request). Increments the attempt counter.
export const recallStudent = (studentId: string) =>
  request<{ success: boolean; message: string; call_id?: string; attempt?: number }>(
    `/calls/recall/${studentId}`,
    { method: 'POST' }
  );

// Reset test data: wipes test calls/transcripts/reasons and today's test campaigns.
export const resetTestData = (opts?: { students?: string[]; keep_students?: boolean; all_dates?: boolean }) =>
  request<{ success: boolean; message: string; deleted: Record<string, number> }>(
    '/test-data/reset',
    { method: 'POST', body: JSON.stringify(opts || {}) }
  );

export const getTranscript = (studentId: string) =>
  requestSafe<{ student_id: string; call_id?: string; status?: string; absence_reason?: string; transcript: { speaker: string; text: string; timestamp?: string }[]; messages: { speaker: string; text: string; timestamp?: string }[] }>(
    `/students/${studentId}/transcript`,
    { student_id: studentId, transcript: [], messages: [] }
  );

export const getCallAttempts = (studentId: string) =>
  requestSafe<{ student_id: string; attempts: any[] }>(`/students/${studentId}/attempts`, { student_id: studentId, attempts: [] });

interface CallRecord {
  call_id: string;
  student_id: string;
  student_name: string;
  phone: string;
  status: string;
  attempt: number;
  absence_reason: string | null;
  reason_confirmed: boolean;
  started_at: string | null;
  ended_at: string | null;
  duration_seconds: number | null;
  created_at: string;
}

export const getCallLogs = async (params?: { call_status?: string }) => {
  const data = await requestSafe<{ total: number; calls: CallRecord[] }>('/calls', { total: 0, calls: [] });
  let calls = data.calls || [];
  if (params?.call_status && params.call_status !== 'all') {
    calls = calls.filter(c => c.status === params.call_status);
  }
  return calls.map(c => ({
    id: c.call_id,
    student_id: c.student_id,
    student_name: c.student_name,
    parent_name: '',
    parent_phone: c.phone,
    roll_number: c.student_id,
    date: c.created_at?.split('T')[0] || '',
    status: c.status,
    call_status: c.status,
    attempt_count: c.attempt,
    reason: c.absence_reason || null,
    reason_category: null,
    reason_confidence: null,
    transcript: null,
    call_time: c.started_at,
    call_duration: c.duration_seconds,
    last_call_status: c.status,
    campaign_id: null,
    branch: '',
    year: '',
    section: null,
    attendance_percentage: null,
  } as unknown as DailyAbsentRecord));
};

// Get all calls as raw data (for Call Logs page)
export const getAllCalls = async () => {
  const data = await requestSafe<{ total: number; calls: CallRecord[] }>('/calls?limit=500', { total: 0, calls: [] });
  return data.calls || [];
};

// ── Campaigns ───────────────────────────────────────────────────────────────
import type { Campaign, CampaignReport } from '../types';

export const createCampaign = (data: { name: string; student_ids: string[]; branch: string; year: string; date: string }) =>
  request<Campaign>('/campaigns', { method: 'POST', body: JSON.stringify(data) });

export const getCampaigns = () => requestSafe<Campaign[]>('/campaigns', []);
export const getCampaign = (id: string) => requestSafe<Campaign>(`/campaigns/${id}`, null as unknown as Campaign);

export const startCampaign = (id: string) =>
  request<{ success: boolean; message: string; campaign: Campaign }>(
    `/campaigns/${id}/start`, { method: 'POST' }
  );

export const stopCampaign = (id: string) =>
  request<{ success: boolean; message: string }>(
    `/campaigns/${id}/stop`, { method: 'POST' }
  );

export const getCampaignReport = (id: string) => request<CampaignReport>(`/campaigns/${id}/report`);

// Force-poll a single student's latest call via Sarvam; returns the updated row
// (status, reason, reason_category, transcript, messages).
export const pollCampaignStudent = (campaignId: string, studentId: string) =>
  requestSafe<{
    student_id: string;
    roll_number?: string;
    student_name?: string;
    status: string;
    reason: string;
    reason_category: string;
    transcript: string;
    messages: { role: string; content: string; timestamp?: string | null }[];
    duration_seconds?: number | null;
  }>(
    `/campaigns/${campaignId}/poll-student/${studentId}`,
    { student_id: studentId, status: 'unknown', reason: '', reason_category: '', transcript: '', messages: [] },
    { method: 'POST' }
  );

// Subscribe to campaign-scoped SSE events. Returns a cleanup function.
// Reused by CampaignReportPage so student rows update the moment a call completes.
export const subscribeCampaignEvents = (
  campaignId: string,
  onEvent: (type: string, data: Record<string, unknown>) => void
): (() => void) => {
  const es = new EventSource(`${API_BASE}/campaigns/${campaignId}/events`);
  es.onmessage = (ev) => {
    try {
      const parsed = JSON.parse(ev.data) as { type?: string; data?: Record<string, unknown> };
      onEvent(parsed.type || 'message', parsed.data || {});
    } catch {
      // ignore malformed frames
    }
  };
  es.onerror = () => {
    // EventSource auto-reconnects; nothing to do here
  };
  return () => es.close();
};

// ── Dashboard ───────────────────────────────────────────────────────────────
import type { DashboardStats, BranchStats, ReportData } from '../types';

export const getDashboardStats = (date?: string) =>
  request<DashboardStats>(`/dashboard/stats${date ? `?date=${date}` : ''}`);

export const getBranchStats = (date?: string) =>
  requestSafe<BranchStats[]>(`/dashboard/branches${date ? `?date=${date}` : ''}`, []);

export const getReports = (date?: string) =>
  requestSafe<ReportData>(`/reports${date ? `?date=${date}` : ''}`, { reason_breakdown: {} } as ReportData);

// ── Export ──────────────────────────────────────────────────────────────────
export const exportResults = (date?: string) => {
  const q = date ? `?date=${date}` : '';
  window.open(`${API_BASE}/export/csv${q}`, '_blank');
};

// ── Settings ────────────────────────────────────────────────────────────────
import type { AppSettings } from '../types';

export const getSettings = () => requestSafe<AppSettings>('/settings', {
  max_call_attempts: 3, retry_delay_busy: 300, retry_delay_no_answer: 600,
  retry_delay_failed: 600, call_delay_between: 5, attendance_threshold: 75,
  agent_language: 'te-IN', calling_hours_start: '08:00', calling_hours_end: '20:00',
});
export const updateSettings = (settings: Partial<AppSettings>) =>
  request<AppSettings>('/settings', { method: 'PUT', body: JSON.stringify(settings) });
