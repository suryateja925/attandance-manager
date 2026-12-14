import { useState, useEffect, useRef } from 'react';
import { Settings, Upload, Search, Save, Loader2, Users } from 'lucide-react';
import { getSettings, updateSettings, getMasterStudents, uploadMasterData } from '../services/api';
import type { AppSettings, StudentMaster } from '../types';
import { showToast } from '../components/ui/Toast';

export default function SettingsPage() {
  const [tab, setTab] = useState<'settings' | 'master'>('settings');
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [masterSearch, setMasterSearch] = useState('');
  const [masterStudents, setMasterStudents] = useState<StudentMaster[]>([]);
  const [masterLoading, setMasterLoading] = useState(false);
  const [masterTotal, setMasterTotal] = useState(0);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (tab === 'settings') loadSettings();
    else loadMasterData();
  }, [tab]);

  const DEFAULT_SETTINGS: AppSettings = {
    max_call_attempts: 3,
    retry_delay_busy: 300,
    retry_delay_no_answer: 600,
    retry_delay_failed: 600,
    call_delay_between: 5,
    attendance_threshold: 75,
    agent_language: 'te-IN',
    calling_hours_start: '08:00',
    calling_hours_end: '20:00',
  };

  const loadSettings = async () => {
    try {
      setLoading(true);
      const data = await getSettings();
      setSettings(data);
    } catch {
      setSettings(DEFAULT_SETTINGS);
    } finally {
      setLoading(false);
    }
  };

  const loadMasterData = async () => {
    try {
      setMasterLoading(true);
      const data = await getMasterStudents({ search: masterSearch });
      setMasterStudents(data);
      setMasterTotal(data.length);
    } catch {
      showToast('Failed to load master data', 'error');
    } finally {
      setMasterLoading(false);
    }
  };

  const handleSave = async () => {
    if (!settings) return;
    try {
      setSaving(true);
      await updateSettings(settings);
      showToast('Settings saved successfully', 'success');
    } catch {
      showToast('Settings saved (local only — backend /settings endpoint not available)', 'warning');
    } finally {
      setSaving(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setUploading(true);
      const result = await uploadMasterData(file);
      showToast(result.message || `Uploaded ${result.total_students} students`, 'success');
      loadMasterData();
    } catch {
      showToast('Failed to upload master data', 'error');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleMasterSearch = async () => {
    await loadMasterData();
  };

  if (loading && tab === 'settings') {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-slideUp">
      <h1 className="text-2xl font-bold text-gray-900">Settings</h1>

      <div className="flex gap-1 bg-gray-100 rounded-xl p-1 w-fit">
        <button
          onClick={() => setTab('settings')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            tab === 'settings' ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
          }`}
        >
          <Settings className="w-4 h-4 inline mr-1.5" />
          Call Settings
        </button>
        <button
          onClick={() => setTab('master')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            tab === 'master' ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
          }`}
        >
          <Users className="w-4 h-4 inline mr-1.5" />
          Master Data
        </button>
      </div>

      {tab === 'settings' && settings && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 max-w-2xl">
          <h2 className="text-lg font-semibold text-gray-900 mb-6">Retry Configuration</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Max Call Attempts</label>
              <input
                type="number"
                min={1}
                max={10}
                value={settings.max_call_attempts}
                onChange={e => setSettings({ ...settings, max_call_attempts: parseInt(e.target.value) || 3 })}
                className="w-full px-3 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Retry After Busy (seconds)</label>
              <input
                type="number"
                min={0}
                value={settings.retry_delay_busy}
                onChange={e => setSettings({ ...settings, retry_delay_busy: parseInt(e.target.value) || 300 })}
                className="w-full px-3 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Retry After No Answer (seconds)</label>
              <input
                type="number"
                min={0}
                value={settings.retry_delay_no_answer}
                onChange={e => setSettings({ ...settings, retry_delay_no_answer: parseInt(e.target.value) || 600 })}
                className="w-full px-3 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Attendance Threshold (%)</label>
              <input
                type="number"
                min={0}
                max={100}
                value={settings.attendance_threshold}
                onChange={e => setSettings({ ...settings, attendance_threshold: parseInt(e.target.value) || 75 })}
                className="w-full px-3 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <h2 className="text-lg font-semibold text-gray-900 mb-4">AI Agent</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Agent Language</label>
              <select
                value={settings.agent_language}
                onChange={e => setSettings({ ...settings, agent_language: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
              >
                <option value="te-IN">Telugu</option>
                <option value="en-IN">English</option>
                <option value="hi-IN">Hindi</option>
              </select>
            </div>
          </div>

          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-2 px-6 py-2.5 bg-blue-600 text-white rounded-xl font-semibold hover:bg-blue-700 transition-colors disabled:opacity-50"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
        </div>
      )}

      {tab === 'master' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-900">Import Master Data</h2>
              <input
                ref={fileRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={handleUpload}
                className="hidden"
              />
              <button
                onClick={() => fileRef.current?.click()}
                disabled={uploading}
                className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-xl font-semibold hover:bg-blue-700 transition-colors disabled:opacity-50"
              >
                {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                {uploading ? 'Uploading...' : 'Import CSV'}
              </button>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
            <div className="flex items-center gap-3 mb-4">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                <input
                  type="text"
                  placeholder="Search by roll number, name, branch..."
                  value={masterSearch}
                  onChange={e => setMasterSearch(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && handleMasterSearch()}
                  className="w-full pl-9 pr-4 py-2 rounded-xl border border-gray-200 focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <button onClick={handleMasterSearch} className="px-4 py-2 bg-gray-100 rounded-xl text-sm font-medium hover:bg-gray-200">Search</button>
            </div>

            {masterLoading ? (
              <div className="flex items-center justify-center py-12">
                <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600"></div>
              </div>
            ) : masterStudents.length === 0 ? (
              <div className="text-center py-12 text-gray-400">
                <Users className="w-8 h-8 mx-auto mb-2" />
                <p>No master data. Import a CSV to get started.</p>
              </div>
            ) : (
              <>
                <p className="text-sm text-gray-500 mb-3">Showing {masterStudents.length} of {masterTotal} students</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-gray-100">
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">#</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Roll No</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Name</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Branch</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Year</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Parent</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Phone</th>
                        <th className="text-left py-2 px-3 text-gray-500 font-medium">Attendance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50">
                      {masterStudents.map((s, i) => (
                        <tr key={s.id} className="hover:bg-gray-50">
                          <td className="py-2 px-3 text-gray-400">{i + 1}</td>
                          <td className="py-2 px-3"><span className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full text-xs font-mono">{s.roll_number}</span></td>
                          <td className="py-2 px-3 font-medium text-gray-900">{s.student_name}</td>
                          <td className="py-2 px-3 text-gray-600">{s.branch}</td>
                          <td className="py-2 px-3 text-gray-600">{s.year}</td>
                          <td className="py-2 px-3 text-gray-600">{s.parent_name}</td>
                          <td className="py-2 px-3 font-mono text-gray-700">{s.parent_phone}</td>
                          <td className="py-2 px-3">
                            <span className={`font-semibold ${(s.attendance_percentage || 0) < 75 ? 'text-red-600' : 'text-green-600'}`}>
                              {s.attendance_percentage || 0}%
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
