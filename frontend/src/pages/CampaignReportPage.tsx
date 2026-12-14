import { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, Phone, Loader2, Eye, X, RefreshCw, RotateCcw, Hourglass } from 'lucide-react';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts';
import { getCampaignReport, startCall, recallStudent, pollCampaignStudent, subscribeCampaignEvents } from '../services/api';
import type { CampaignReport as CampaignReportType, CampaignStudentReport } from '../types';
import { showToast } from '../components/ui/Toast';

const COLORS = ['#10B981', '#EF4444', '#F59E0B', '#F97316', '#6B7280', '#8B5CF6'];

const statusBadge: Record<string, string> = {
  completed: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  busy: 'bg-amber-100 text-amber-700',
  no_answer: 'bg-orange-100 text-orange-700',
  not_called: 'bg-gray-100 text-gray-700',
  retrying: 'bg-purple-100 text-purple-700',
  calling: 'bg-blue-100 text-blue-700',
  initiated: 'bg-blue-100 text-blue-700',
  ringing: 'bg-blue-100 text-blue-700',
  answered: 'bg-blue-100 text-blue-700',
  rejected: 'bg-red-100 text-red-700',
  cancelled: 'bg-gray-100 text-gray-700',
};

const TERMINAL_FAILED = new Set(['failed', 'busy', 'no_answer', 'rejected', 'cancelled']);
const ACTIVE = new Set(['initiated', 'ringing', 'answered', 'calling', 'pending', 'in_progress']);

function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return '—';
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function formatTs(ts?: string | null): string {
  if (!ts) return '';
  try {
    return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return '';
  }
}

export default function CampaignReportPage() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<CampaignReportType | null>(null);
  const [loading, setLoading] = useState(true);
  const [modalStudent, setModalStudent] = useState<CampaignStudentReport | null>(null);
  const [pollingRows, setPollingRows] = useState<Set<string>>(new Set());
  const [recallingRows, setRecallingRows] = useState<Set<string>>(new Set());
  const reportRef = useRef<CampaignReportType | null>(null);
  reportRef.current = report;

  const fetchReport = useCallback(async () => {
    if (!id) return;
    try {
      const data = await getCampaignReport(id);
      setReport(data);
    } catch {
      showToast('Failed to load report', 'error');
    } finally {
      setLoading(false);
    }
  }, [id]);

  // Targeted refresh: force-poll ONE student's latest call via Sarvam and patch
  // just that row. Used the moment a call completes so the transcript + reason
  // appear without waiting for the 5s interval or a manual refresh.
  const refreshStudentRow = useCallback(async (studentDbId: string) => {
    if (!id || !studentDbId) return;
    setPollingRows((prev) => new Set(prev).add(studentDbId));
    try {
      const row = await pollCampaignStudent(id, studentDbId);
      setReport((prev) => {
        if (!prev) return prev;
        const students = prev.students.map((s) =>
          s.id === studentDbId || s.roll_number === row.roll_number
            ? {
                ...s,
                call_status: row.status || s.call_status,
                reason: row.reason || s.reason,
                reason_category: row.reason_category || s.reason_category,
                transcript: row.transcript || s.transcript,
                messages: row.messages?.length ? row.messages : s.messages,
                call_duration: row.duration_seconds ?? s.call_duration,
              }
            : s
        );
        const reasons_collected = students.filter((s) => s.reason).length;
        return { ...prev, students, reasons_collected };
      });
    } catch {
      // Row refresh is best-effort; the 5s interval will catch up.
    } finally {
      setPollingRows((prev) => {
        const next = new Set(prev);
        next.delete(studentDbId);
        return next;
      });
    }
  }, [id]);

  // ── Real-time: SSE stream + fallback per-student polling ──────────────────
  // SSE pushes call_completed the moment the webhook fires; on receipt we
  // immediately poll that student's row for fresh transcript/reason. Rows in
  // an active (non-terminal) state are also polled on a 4s cadence so status
  // flips (initiated → completed) surface without a page refresh.
  useEffect(() => {
    if (!id) return;
    const stopSse = subscribeCampaignEvents(id, (type, data) => {
      if (type === 'call_completed' || type === 'call_status') {
        const sid = (data.student_db_id as string) || '';
        if (sid) refreshStudentRow(sid);
      }
    });

    const pollInterval = setInterval(() => {
      const students = reportRef.current?.students || [];
      for (const s of students) {
        if (ACTIVE.has(s.call_status)) {
          refreshStudentRow(s.id);
        }
      }
    }, 4000);

    return () => {
      stopSse();
      clearInterval(pollInterval);
    };
  }, [id, refreshStudentRow]);

  useEffect(() => {
    fetchReport();
    const interval = setInterval(fetchReport, 5000);
    return () => clearInterval(interval);
  }, [fetchReport]);

  const handleCall = async (studentId: string) => {
    try {
      await startCall(studentId, id);
      showToast('Call started', 'success');
      fetchReport();
    } catch {
      showToast('Failed to start call', 'error');
    }
  };

  const handleRecall = async (studentId: string, rollNumber: string) => {
    setRecallingRows((prev) => new Set(prev).add(studentId));
    try {
      const res = await recallStudent(rollNumber);
      showToast(res.message || 'Recall initiated', 'success');
      await fetchReport();
    } catch {
      showToast('Failed to recall', 'error');
    } finally {
      setRecallingRows((prev) => {
        const next = new Set(prev);
        next.delete(studentId);
        return next;
      });
    }
  };

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>;
  }

  if (!report) {
    return <div className="card p-12 text-center text-gray-500">Campaign not found</div>;
  }

  const { campaign, students } = report;
  const totalN = report.total_students || campaign.total_students || 0;
  const completedN = students.filter(s => s.call_status === 'completed').length;
  const activeN = students.filter(s => ACTIVE.has(s.call_status)).length;
  const retryN = students.filter(s => TERMINAL_FAILED.has(s.call_status)).length;
  const notCalledN = students.filter(s => s.call_status === 'not_called').length;
  const pct = totalN > 0 ? Math.round((completedN / totalN) * 100) : 0;

  const reasonData = Object.entries(
    students.reduce<Record<string, number>>((acc, s) => {
      if (s.reason) {
        const cat = s.reason_category || 'Other';
        acc[cat] = (acc[cat] || 0) + 1;
      }
      return acc;
    }, {})
  ).map(([name, value]) => ({ name, value }));

  // ── Per-row display helpers (real data only — no fabricated values) ────────
  const reasonDisplay = (s: CampaignStudentReport) => {
    if (TERMINAL_FAILED.has(s.call_status)) {
      return <span className="text-gray-400">Not Available</span>;
    }
    if (s.call_status === 'not_called') {
      return <span className="text-gray-400">—</span>;
    }
    if (ACTIVE.has(s.call_status)) {
      return <span className="text-blue-500 animate-pulse">Extracting...</span>;
    }
    if (s.call_status === 'completed' && !s.reason) {
      // Completed but no reason captured yet — show PENDING with a Recall option
      return (
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-flex items-center gap-1 text-amber-600">
            <Hourglass className="w-3.5 h-3.5" /> Pending
          </span>
          <button
            onClick={() => handleRecall(s.id, s.roll_number)}
            disabled={recallingRows.has(s.id)}
            className="text-[11px] text-blue-600 hover:underline inline-flex items-center gap-0.5"
            title="Call again to collect the reason"
          >
            {recallingRows.has(s.id) ? <Loader2 className="w-3 h-3 animate-spin" /> : <RotateCcw className="w-3 h-3" />} Recall
          </button>
        </span>
      );
    }
    return (
      <div className="max-w-[220px]">
        <div className="text-sm text-gray-800">{s.reason}</div>
        {s.reason_category && (
          <div className="text-xs text-gray-500 mt-0.5">Category: {s.reason_category}</div>
        )}
      </div>
    );
  };

  const transcriptDisplay = (s: CampaignStudentReport) => {
    if (TERMINAL_FAILED.has(s.call_status)) {
      return <span className="text-gray-400">Not Available</span>;
    }
    if (s.call_status === 'not_called') {
      return <span className="text-gray-400">—</span>;
    }
    if (ACTIVE.has(s.call_status)) {
      return <span className="text-blue-500 animate-pulse">Calling...</span>;
    }
    if (s.call_status === 'completed' && !s.transcript) {
      return <span className="text-blue-500 animate-pulse">Transcript processing...</span>;
    }
    if (!s.transcript) {
      return <span className="text-gray-400">—</span>;
    }
    return (
      <button
        onClick={() => setModalStudent(s)}
        className="btn bg-blue-50 text-blue-700 hover:bg-blue-100 text-xs px-3 py-1.5 inline-flex items-center gap-1"
      >
        <Eye className="w-3 h-3" /> View Transcript
      </button>
    );
  };

  return (
    <div className="space-y-6">
      <Link to="/campaigns" className="flex items-center gap-1 text-sm text-blue-600 hover:underline">
        <ArrowLeft className="w-4 h-4" /> Back to Campaigns
      </Link>

      <div className="card p-6">
        <h3 className="text-lg font-bold text-gray-900">{campaign.name}</h3>
        <p className="text-sm text-gray-500 mt-1">
          {campaign.branch} · {campaign.year} · {new Date(campaign.date).toLocaleDateString()}
        </p>
        <div className="flex items-center gap-3 mt-2">
          <span className={`badge ${statusBadge[campaign.status] || 'bg-gray-100 text-gray-700'}`}>{campaign.status}</span>
          <span className="text-sm text-gray-600">{pct}% complete</span>
          <span className="text-xs text-gray-400">
            {completedN} completed · {activeN} calling · {retryN} failed · {notCalledN} waiting
          </span>
        </div>
        {/* Live segmented progress bar: green=completed, blue pulsing=calling,
            red=failed, gray=not called. Updates in real time from row states. */}
        <div className="flex w-full h-3 rounded-full overflow-hidden bg-gray-100 mt-3">
          {completedN > 0 && (
            <div className="bg-green-500 transition-all duration-500" style={{ width: `${(completedN / totalN) * 100}%` }} />
          )}
          {activeN > 0 && (
            <div className="bg-blue-500 animate-pulse transition-all duration-500" style={{ width: `${(activeN / totalN) * 100}%` }} />
          )}
          {retryN > 0 && (
            <div className="bg-red-400 transition-all duration-500" style={{ width: `${(retryN / totalN) * 100}%` }} />
          )}
          {notCalledN > 0 && (
            <div className="bg-gray-200 transition-all duration-500" style={{ width: `${(notCalledN / totalN) * 100}%` }} />
          )}
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-4">
        {[
          { label: 'Total', value: report.total_students, color: 'text-gray-900' },
          { label: 'Completed', value: students.filter(s => s.call_status === 'completed').length, color: 'text-green-600' },
          { label: 'Failed', value: students.filter(s => TERMINAL_FAILED.has(s.call_status)).length, color: 'text-red-600' },
          { label: 'Busy', value: report.busy, color: 'text-amber-600' },
          { label: 'No Answer', value: report.no_answer, color: 'text-orange-600' },
          { label: 'Reasons', value: report.reasons_collected, color: 'text-purple-600' },
        ].map((s) => (
          <div key={s.label} className="card p-4 text-center">
            <p className="text-xs text-gray-500 uppercase">{s.label}</p>
            <p className={`text-2xl font-bold mt-1 ${s.color}`}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Reason Chart */}
      {reasonData.length > 0 && (
        <div className="card p-5">
          <h4 className="text-sm font-semibold text-gray-700 mb-4">Reason Breakdown</h4>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={reasonData} cx="50%" cy="50%" outerRadius={70} dataKey="value" label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}>
                {reasonData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Student Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-medium text-gray-500 uppercase">
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Parent</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">Attendance</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Attempts</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Transcript</th>
                <th className="px-4 py-3">Duration</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {students.map((s) => (
                <tr key={s.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900">{s.student_name}</div>
                    <div className="text-xs text-gray-500">{s.roll_number}</div>
                  </td>
                  <td className="px-4 py-3 text-gray-600">{s.parent_name}</td>
                  <td className="px-4 py-3 font-mono text-sm">{s.parent_phone}</td>
                  <td className="px-4 py-3">
                    <span className={`font-semibold ${s.attendance_percentage < 75 ? 'text-red-600' : ''}`}>
                      {s.attendance_percentage}%
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`badge ${statusBadge[s.call_status] || 'bg-gray-100 text-gray-700'}`}>
                      {pollingRows.has(s.id) ? (
                        <span className="inline-flex items-center gap-1">
                          <RefreshCw className="w-3 h-3 animate-spin" /> updating
                        </span>
                      ) : s.call_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm text-gray-600">{s.attempt_count || '—'}</td>
                  <td className="px-4 py-3">{reasonDisplay(s)}</td>
                  <td className="px-4 py-3">{transcriptDisplay(s)}</td>
                  <td className="px-4 py-3 text-sm text-gray-600">
                    {formatDuration(s.call_duration)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1.5">
                      {['not_called'].includes(s.call_status) && (
                        <button
                          onClick={() => handleCall(s.roll_number)}
                          className="btn bg-blue-600 text-white hover:bg-blue-700 text-xs px-3 py-1.5"
                        >
                          <Phone className="w-3 h-3" /> Call
                        </button>
                      )}
                      {(TERMINAL_FAILED.has(s.call_status) || (s.call_status === 'completed' && !s.reason)) && (
                        <button
                          onClick={() => handleRecall(s.id, s.roll_number)}
                          disabled={recallingRows.has(s.id)}
                          className="btn bg-amber-500 text-white hover:bg-amber-600 text-xs px-3 py-1.5 inline-flex items-center gap-1"
                          title={TERMINAL_FAILED.has(s.call_status) ? 'Call again (busy / no answer)' : 'Call again to collect the reason'}
                        >
                          {recallingRows.has(s.id)
                            ? <Loader2 className="w-3 h-3 animate-spin" />
                            : <RotateCcw className="w-3 h-3" />}
                          Recall
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Transcript Modal */}
      {modalStudent && (
        <TranscriptModal
          student={modalStudent}
          onClose={() => setModalStudent(null)}
          onRefresh={async () => {
            await refreshStudentRow(modalStudent.id);
            const updated = reportRef.current?.students.find(s => s.id === modalStudent.id);
            if (updated) setModalStudent(updated);
          }}
        />
      )}
    </div>
  );
}

// ── View Transcript modal ─────────────────────────────────────────────────────

function TranscriptModal({ student, onClose, onRefresh }: {
  student: CampaignStudentReport;
  onClose: () => void;
  onRefresh: () => Promise<void>;
}) {
  const [refreshing, setRefreshing] = useState(false);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const messages = student.messages || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
      <div className="bg-white rounded-lg shadow-xl w-full max-w-2xl max-h-[85vh] flex flex-col" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <h4 className="text-base font-semibold text-gray-900">CALL TRANSCRIPT</h4>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="px-5 py-4 border-b border-gray-100 text-sm">
          <div className="font-medium text-gray-900">{student.student_name}</div>
          <div className="text-gray-500">Parent: {student.parent_name}</div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-1 mt-3">
            <div>
              <span className="text-gray-500">Call Status: </span>
              <span className={`badge ${statusBadge[student.call_status] || 'bg-gray-100 text-gray-700'}`}>{student.call_status}</span>
            </div>
            <div>
              <span className="text-gray-500">Duration: </span>
              <span className="text-gray-800">{formatDuration(student.call_duration)}</span>
            </div>
            <div>
              <span className="text-gray-500">Reason: </span>
              <span className="text-gray-800">{student.reason || 'Not Available'}</span>
            </div>
            <div>
              <span className="text-gray-500">Category: </span>
              <span className="text-gray-800">{student.reason_category || '—'}</span>
            </div>
          </div>
        </div>

        <div className="px-5 py-3 border-b border-gray-100">
          <h5 className="text-xs font-semibold text-gray-500 uppercase tracking-wide">CONVERSATION</h5>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
          {messages.length === 0 ? (
            <div className="text-center py-8">
              <p className="text-gray-500 text-sm">No conversation messages yet.</p>
              {student.call_status === 'completed' && (
                <button
                  onClick={handleRefresh}
                  disabled={refreshing}
                  className="btn bg-blue-600 text-white hover:bg-blue-700 text-xs px-3 py-1.5 mt-3 inline-flex items-center gap-1"
                >
                  {refreshing ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                  Fetch from Sarvam
                </button>
              )}
            </div>
          ) : (
            messages.map((m, i) => {
              const isAgent = (m.role || '').toLowerCase() === 'agent' || (m.role || '').toLowerCase() === 'assistant';
              const speaker = isAgent ? 'AGENT' : 'PARENT';
              return (
                <div key={i} className={`flex ${isAgent ? 'justify-start' : 'justify-end'}`}>
                  <div className={`max-w-[80%] rounded-lg px-3 py-2 ${isAgent ? 'bg-blue-50 text-blue-900' : 'bg-gray-100 text-gray-800'}`}>
                    <div className="text-[10px] uppercase tracking-wide opacity-60 mb-0.5">
                      {formatTs(m.timestamp)} {speaker}
                    </div>
                    <div className="text-sm whitespace-pre-wrap">{m.content}</div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
