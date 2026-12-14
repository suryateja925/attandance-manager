import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { Megaphone, Play, Square, FileText, Loader2, RotateCcw } from 'lucide-react';
import { getCampaigns, startCampaign, stopCampaign, resetTestData } from '../services/api';
import type { Campaign } from '../types';
import { showToast } from '../components/ui/Toast';

const statusColors: Record<string, string> = {
  draft: 'bg-gray-100 text-gray-700',
  running: 'bg-blue-100 text-blue-700',
  paused: 'bg-amber-100 text-amber-700',
  completed: 'bg-green-100 text-green-700',
  stopped: 'bg-red-100 text-red-700',
};

export default function CampaignsPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchCampaigns = useCallback(async () => {
    try {
      const data = await getCampaigns();
      setCampaigns(data);
    } catch {
      showToast('Failed to load campaigns', 'error');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCampaigns();
    const interval = setInterval(fetchCampaigns, 5000);
    return () => clearInterval(interval);
  }, [fetchCampaigns]);

  const handleStart = async (id: string) => {
    try {
      await startCampaign(id);
      showToast('Campaign started!', 'success');
      fetchCampaigns();
    } catch {
      showToast('Failed to start campaign', 'error');
    }
  };

  const handleStop = async (id: string) => {
    try {
      await stopCampaign(id);
      showToast('Campaign stopped', 'success');
      fetchCampaigns();
    } catch {
      showToast('Failed to stop campaign', 'error');
    }
  };

  const [resetting, setResetting] = useState(false);
  const handleResetTestData = async () => {
    if (!window.confirm('Reset test data?\n\nThis deletes all test students\' calls, transcripts, reasons and today\'s test campaigns. The test students themselves are kept.')) return;
    setResetting(true);
    try {
      const res = await resetTestData({ keep_students: true });
      showToast(`Test data reset: ${res.deleted.calls} calls, ${res.deleted.campaigns} campaigns cleared`, 'success');
      fetchCampaigns();
    } catch {
      showToast('Failed to reset test data', 'error');
    } finally {
      setResetting(false);
    }
  };

  // Group by branch → year
  const grouped = campaigns.reduce<Record<string, Record<string, Campaign[]>>>((acc, c) => {
    const b = c.branch || 'Unknown';
    const y = c.year || 'Unknown';
    if (!acc[b]) acc[b] = {};
    if (!acc[b][y]) acc[b][y] = [];
    acc[b][y].push(c);
    return acc;
  }, {});

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold text-gray-900">Call Campaigns</h3>
          <p className="text-sm text-gray-500">{campaigns.length} campaign(s)</p>
        </div>
        <button
          onClick={handleResetTestData}
          disabled={resetting}
          className="btn bg-gray-100 text-gray-700 hover:bg-gray-200 text-xs px-3 py-2 inline-flex items-center gap-1.5"
          title="Delete test calls, transcripts, reasons and today's test campaigns"
        >
          {resetting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5" />}
          Reset Test Data
        </button>
      </div>

      {campaigns.length === 0 ? (
        <div className="card p-12 text-center">
          <Megaphone className="w-12 h-12 text-gray-300 mx-auto mb-3" />
          <p className="text-gray-500">No campaigns yet</p>
          <Link to="/daily-absent" className="btn btn-primary text-sm mt-4 inline-flex">Go to Daily Attendance</Link>
        </div>
      ) : (
        Object.entries(grouped).map(([branch, years]) => (
          <div key={branch}>
            <h4 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-3">{branch}</h4>
            {Object.entries(years).map(([year, items]) => (
              <div key={year} className="mb-4">
                <p className="text-xs text-gray-500 mb-2">{year}</p>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {items.map((c) => {
                    const pct = c.total_students > 0 ? Math.round((c.completed / c.total_students) * 100) : 0;
                    const created = c.created_at ? new Date(c.created_at).toLocaleString() : `${c.date || ''} ${c.branch || ''}`.trim();
                    return (
                      <div key={c.id} className="card p-5">
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <h5 className="font-semibold text-gray-900">{c.name}</h5>
                            <p className="text-xs text-gray-500 mt-0.5">{created || '—'}</p>
                          </div>
                          <span className={`badge ${statusColors[c.status] || 'bg-gray-100 text-gray-700'}`}>{c.status}</span>
                        </div>

                        <div className="grid grid-cols-5 gap-2 text-center text-xs mb-3">
                          <div><span className="block text-lg font-bold text-gray-900">{c.total_students}</span>Total</div>
                          <div><span className="block text-lg font-bold text-green-600">{c.completed}</span>Done</div>
                          <div><span className="block text-lg font-bold text-blue-600">{c.in_progress}</span>Active</div>
                          <div><span className="block text-lg font-bold text-amber-600">{c.pending + c.retrying}</span>Pending</div>
                          <div><span className="block text-lg font-bold text-red-600">{c.failed}</span>Failed</div>
                        </div>

                        {/* Progress bar */}
                        <div className="w-full bg-gray-100 rounded-full h-2 mb-4">
                          <div className="bg-blue-600 h-2 rounded-full transition-all" style={{ width: `${pct}%` }} />
                        </div>

                        <div className="flex items-center gap-2">
                          {c.status === 'draft' || c.status === 'paused' ? (
                            <button onClick={() => handleStart(c.id)} className="btn bg-emerald-600 text-white hover:bg-emerald-700 text-xs px-3 py-1.5">
                              <Play className="w-3 h-3" /> Start
                            </button>
                          ) : null}
                          {c.status === 'running' ? (
                            <button onClick={() => handleStop(c.id)} className="btn bg-red-600 text-white hover:bg-red-700 text-xs px-3 py-1.5">
                              <Square className="w-3 h-3" /> Stop
                            </button>
                          ) : null}
                          <Link
                            to={`/campaigns/${c.id}/report`}
                            className="btn bg-gray-100 text-gray-700 hover:bg-gray-200 text-xs px-3 py-1.5"
                          >
                            <FileText className="w-3 h-3" /> Report
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        ))
      )}
    </div>
  );
}
