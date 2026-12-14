import { useState, useEffect } from 'react';
import { Search, MessageSquare, User, Clock, GraduationCap } from 'lucide-react';
import { getAllCalls, getTranscript } from '../services/api';
import Modal from '../components/ui/Modal';
import { showToast } from '../components/ui/Toast';

interface TranscriptEntry {
  speaker: string;
  text: string;
  timestamp: string;
}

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

export default function TranscriptsPage() {
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<CallRecord | null>(null);
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [loadingTranscript, setLoadingTranscript] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      const data = await getAllCalls();
      // Filter to only completed calls with transcripts
      const completed = data.filter((c: CallRecord) => c.status === 'completed');
      setCalls(completed);
    } catch {
      showToast('Failed to load transcripts', 'error');
    } finally {
      setLoading(false);
    }
  };

  const openTranscript = async (call: CallRecord) => {
    setSelected(call);
    setLoadingTranscript(true);
    try {
      const data = await getTranscript(call.student_id);
      const msgs = (data.messages || data.transcript || []).map((m: any) => ({
        speaker: m.speaker || m.role || 'unknown',
        text: m.text || m.content || '',
        timestamp: m.timestamp || '',
      }));
      setTranscript(msgs);
    } catch {
      setTranscript([]);
    } finally {
      setLoadingTranscript(false);
    }
  };

  const filtered = calls.filter(c => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      c.student_name?.toLowerCase().includes(q) ||
      c.student_id?.toLowerCase().includes(q) ||
      c.phone?.includes(q)
    );
  });

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-slideUp">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Transcripts</h1>
          <p className="text-gray-500 mt-1">{calls.length} completed conversations</p>
        </div>
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            type="text"
            placeholder="Search student, roll, phone..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="pl-9 pr-4 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500 focus:border-transparent w-72"
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="text-center py-16 bg-white rounded-2xl border border-gray-100">
          <MessageSquare className="w-12 h-12 text-gray-300 mx-auto mb-3" />
          <p className="text-gray-500 font-medium">
            {calls.length === 0 ? 'No completed transcripts yet' : 'No matching transcripts'}
          </p>
          <p className="text-gray-400 text-sm mt-1">
            {calls.length === 0 ? 'Start calling students to generate transcripts' : 'Try adjusting your search'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map(call => (
            <button
              key={call.call_id}
              onClick={() => openTranscript(call)}
              className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 text-left hover:shadow-md transition-shadow"
            >
              <div className="flex items-start justify-between mb-3">
                <div>
                  <h3 className="font-semibold text-gray-900">{call.student_name}</h3>
                  <p className="text-sm text-gray-500">{call.student_id}</p>
                </div>
                <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700">
                  Completed
                </span>
              </div>
              <div className="space-y-1.5 text-sm">
                <div className="flex items-center gap-2 text-gray-600">
                  <User className="w-3.5 h-3.5" />
                  <span>{call.phone}</span>
                </div>
                {call.absence_reason && (
                  <div className="text-amber-700 bg-amber-50 rounded-lg px-2 py-1 text-xs">
                    Reason: {call.absence_reason}
                  </div>
                )}
                {call.started_at && (
                  <div className="flex items-center gap-2 text-gray-400 text-xs">
                    <Clock className="w-3 h-3" />
                    <span>{new Date(call.started_at).toLocaleString()}</span>
                    {call.duration_seconds && <span>• {call.duration_seconds}s</span>}
                  </div>
                )}
              </div>
            </button>
          ))}
        </div>
      )}

      <Modal
        open={!!selected}
        title="Conversation Transcript"
        onClose={() => { setSelected(null); setTranscript([]); }}
        maxWidth="max-w-2xl"
      >
        {selected && (
          <div>
            <div className="bg-gray-50 rounded-xl p-4 mb-4">
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div><span className="text-gray-500">Student:</span> <span className="font-medium">{selected.student_name}</span></div>
                <div><span className="text-gray-500">ID:</span> <span className="font-medium">{selected.student_id}</span></div>
                <div><span className="text-gray-500">Phone:</span> <span className="font-medium">{selected.phone}</span></div>
                <div><span className="text-gray-500">Duration:</span> <span className="font-medium">{selected.duration_seconds || 0}s</span></div>
                {selected.absence_reason && (
                  <div className="col-span-2"><span className="text-gray-500">Reason:</span> <span className="font-medium text-amber-700">{selected.absence_reason}</span></div>
                )}
              </div>
            </div>

            {loadingTranscript ? (
              <div className="text-center py-8">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600 mx-auto"></div>
                <p className="text-gray-400 text-sm mt-2">Loading transcript...</p>
              </div>
            ) : transcript.length > 0 ? (
              <div className="space-y-3 max-h-[50vh] overflow-y-auto">
                {transcript.map((entry, i) => {
                  const isAgent = entry.speaker === 'Agent' || entry.speaker === 'agent';
                  return (
                    <div key={i} className={`flex ${isAgent ? 'justify-start' : 'justify-end'}`}>
                      <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 ${
                        isAgent 
                          ? 'bg-blue-50 text-blue-900 rounded-bl-sm' 
                          : 'bg-green-50 text-green-900 rounded-br-sm'
                      }`}>
                        <div className="flex items-center gap-2 mb-1">
                          <span className={`text-xs font-semibold ${isAgent ? 'text-blue-600' : 'text-green-600'}`}>
                            {isAgent ? '🤖 Agent' : '👤 Parent'}
                          </span>
                          {entry.timestamp && (
                            <span className="text-[10px] text-gray-400">{entry.timestamp}</span>
                          )}
                        </div>
                        <p className="text-sm leading-relaxed">{entry.text}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="text-center py-8 text-gray-400">
                <MessageSquare className="w-8 h-8 mx-auto mb-2" />
                <p>No transcript available</p>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
