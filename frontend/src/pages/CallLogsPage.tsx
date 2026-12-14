import { useState, useEffect, useCallback } from 'react';
import { Search, MessageSquare, Loader2 } from 'lucide-react';
import { getAllCalls, getTranscript } from '../services/api';
import Modal from '../components/ui/Modal';
import { showToast } from '../components/ui/Toast';

interface CallRecord {
  call_id: string;
  student_id: string;
  student_name: string;
  phone: string;
  status: string;
  attempt: number;
  absence_reason: string | null;
  started_at: string | null;
  duration_seconds: number | null;
  created_at: string;
}

interface TranscriptEntry {
  speaker: string;
  text: string;
  timestamp?: string;
}

const statusBadge: Record<string, string> = {
  completed: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  busy: 'bg-amber-100 text-amber-700',
  no_answer: 'bg-orange-100 text-orange-700',
  not_called: 'bg-gray-100 text-gray-700',
  initiated: 'bg-blue-100 text-blue-700',
  pending: 'bg-gray-100 text-gray-700',
  ringing: 'bg-purple-100 text-purple-700',
  answered: 'bg-blue-100 text-blue-700',
};

const statusFilters = ['All', 'completed', 'failed', 'busy', 'no_answer', 'initiated', 'pending'];

export default function CallLogsPage() {
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [transcriptModal, setTranscriptModal] = useState<{ call: CallRecord; transcript: TranscriptEntry[] } | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const data = await getAllCalls();
      setCalls(data);
    } catch {
      showToast('Failed to load call logs', 'error');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const filtered = calls.filter((c) => {
    const matchSearch = !search || [c.student_name, c.student_id, c.phone]
      .some((v) => v?.toLowerCase().includes(search.toLowerCase()));
    const matchStatus = statusFilter === 'All' || c.status === statusFilter;
    return matchSearch && matchStatus;
  });

  const viewTranscript = async (call: CallRecord) => {
    try {
      const data = await getTranscript(call.student_id);
      const transcript = (data.messages || data.transcript || []).map((m: any) => ({
        speaker: m.speaker || m.role || 'unknown',
        text: m.text || m.content || '',
        timestamp: m.timestamp,
      }));
      setTranscriptModal({ call, transcript });
    } catch {
      showToast('No transcript available for this call', 'info');
    }
  };

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-lg font-semibold text-gray-900">Call Logs</h3>
        <p className="text-sm text-gray-500">{calls.length} call(s) recorded</p>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            type="text"
            placeholder="Search by student name, roll number, phone..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="input w-full pl-10"
          />
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input">
          {statusFilters.map((s) => (
            <option key={s} value={s}>{s === 'All' ? 'All Statuses' : s.replace('_', ' ')}</option>
          ))}
        </select>
      </div>

      {/* Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-medium text-gray-500 uppercase">
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Attempt</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Duration</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {filtered.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-12 text-center text-gray-400">No call logs found</td></tr>
              ) : filtered.map((c) => (
                <tr key={c.call_id} className="hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900">{c.student_name}</div>
                    <div className="text-xs text-gray-500">{c.student_id}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-sm">{c.phone}</td>
                  <td className="px-4 py-3">
                    <span className={`badge ${statusBadge[c.status] || 'bg-gray-100 text-gray-700'}`}>
                      {c.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm">{c.attempt}</td>
                  <td className="px-4 py-3 text-sm text-gray-600 max-w-[180px] truncate">
                    {c.absence_reason || <span className="text-gray-400">—</span>}
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-500">
                    {c.started_at ? new Date(c.started_at).toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3 text-sm text-gray-600">
                    {c.duration_seconds ? `${c.duration_seconds}s` : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {c.status === 'completed' && (
                      <button
                        onClick={() => viewTranscript(c)}
                        className="btn bg-gray-100 text-gray-700 hover:bg-gray-200 text-xs px-3 py-1.5"
                      >
                        <MessageSquare className="w-3 h-3" /> Transcript
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Transcript Modal */}
      <Modal
        open={!!transcriptModal}
        title="Conversation Transcript"
        onClose={() => setTranscriptModal(null)}
        maxWidth="max-w-lg"
      >
        {transcriptModal && (
          <div>
            <div className="bg-gray-50 rounded-xl p-4 mb-4">
              <p className="text-sm"><strong>Student:</strong> {transcriptModal.call.student_name}</p>
              <p className="text-sm"><strong>ID:</strong> {transcriptModal.call.student_id}</p>
              <p className="text-sm"><strong>Duration:</strong> {transcriptModal.call.duration_seconds || '—'}s</p>
              {transcriptModal.call.absence_reason && (
                <p className="text-sm"><strong>Reason:</strong> {transcriptModal.call.absence_reason}</p>
              )}
            </div>
            <div className="space-y-3">
              {transcriptModal.transcript.length === 0 ? (
                <p className="text-gray-400 text-sm text-center py-4">No transcript available</p>
              ) : transcriptModal.transcript.map((entry, i) => {
                const isAgent = entry.speaker.toLowerCase().includes('agent');
                return (
                  <div key={i} className={`flex ${isAgent ? 'justify-start' : 'justify-end'}`}>
                    <div className={`max-w-[80%] px-4 py-2.5 rounded-2xl text-sm ${
                      isAgent
                        ? 'bg-blue-50 text-blue-900 rounded-bl'
                        : 'bg-green-50 text-green-900 rounded-br'
                    }`}>
                      <p className="text-[10px] font-semibold uppercase mb-1 opacity-60">{entry.speaker}</p>
                      <p>{entry.text}</p>
                      {entry.timestamp && <p className="text-[10px] opacity-50 mt-1">{entry.timestamp}</p>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
