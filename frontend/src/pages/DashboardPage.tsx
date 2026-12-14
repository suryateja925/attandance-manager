import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  Users, UserX, PhoneCall, Clock, AlertTriangle,
  PhoneOff, PhoneMissed, CheckCircle, TrendingUp,
  Download, Phone,
} from 'lucide-react';
import { getDashboardStats, getReports, exportResults } from '../services/api';
import { showToast } from '../components/ui/Toast';

interface BackendStats {
  total_students: number;
  total_absent_today: number;
  calls_pending: number;
  calls_initiated: number;
  calls_completed: number;
  calls_failed: number;
  calls_no_answer: number;
  calls_busy: number;
  confirmed_reasons: number;
}

function StatCard({ label, value, icon: Icon, color, sub }: { label: string; value: string | number; icon: any; color: string; sub?: string }) {
  return (
    <div className="card p-5 flex items-start gap-4">
      <div className={`p-3 rounded-xl ${color}`}>
        <Icon className="w-5 h-5 text-white" />
      </div>
      <div>
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</p>
        <p className="text-2xl font-bold text-gray-900 mt-1">{value}</p>
        {sub && <p className="text-xs text-gray-400 mt-0.5">{sub}</p>}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<BackendStats | null>(null);
  const [reasonBreakdown, setReasonBreakdown] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);

  const fetchData = useCallback(async () => {
    try {
      const [s, r] = await Promise.allSettled([getDashboardStats(), getReports()]);
      if (s.status === 'fulfilled') setStats(s.value as unknown as BackendStats);
      if (r.status === 'fulfilled' && r.value?.reason_breakdown) setReasonBreakdown(r.value.reason_breakdown);
    } catch (e) {
      console.error('Dashboard fetch error:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000);
    return () => clearInterval(interval);
  }, [fetchData]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-pulse text-gray-400">Loading dashboard...</div>
      </div>
    );
  }

  const total = stats?.total_students || 0;
  const absent = stats?.total_absent_today || 0;
  const present = total - absent;
  const attendancePct = total > 0 ? Math.round((present / total) * 100) : 0;
  const completed = stats?.calls_completed || 0;
  const pending = stats?.calls_pending || 0;
  const failed = stats?.calls_failed || 0;
  const busy = stats?.calls_busy || 0;
  const noAnswer = stats?.calls_no_answer || 0;
  const reasons = stats?.confirmed_reasons || 0;

  const reasonData = Object.entries(reasonBreakdown).map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-6 animate-slideUp">
      {/* Welcome banner */}
      <div className="bg-gradient-to-r from-blue-600 to-blue-800 rounded-2xl p-6 text-white flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">NEC Attendance Dashboard</h1>
          <p className="text-blue-200 text-sm mt-1">Real-time overview of today's attendance calling</p>
        </div>
        <div className="flex gap-2">
          <Link to="/daily-absent" className="btn bg-white/20 text-white hover:bg-white/30 text-sm">
            Daily Attendance
          </Link>
          <button
            onClick={() => { exportResults(); showToast('Exporting results...', 'info'); }}
            className="btn bg-white/20 text-white hover:bg-white/30 text-sm flex items-center gap-1.5"
          >
            <Download className="w-4 h-4" /> Export CSV
          </button>
        </div>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Students" value={total} icon={Users} color="bg-blue-600" />
        <StatCard label="Present Today" value={present} icon={CheckCircle} color="bg-green-600" sub={`${attendancePct}% attendance`} />
        <StatCard label="Absent Today" value={absent} icon={UserX} color="bg-red-600" />
        <StatCard label="Calls Completed" value={completed} icon={PhoneCall} color="bg-emerald-600" />
        <StatCard label="Calls Pending" value={pending} icon={Clock} color="bg-amber-500" />
        <StatCard label="Failed" value={failed} icon={AlertTriangle} color="bg-red-600" />
        <StatCard label="Busy" value={busy} icon={PhoneOff} color="bg-orange-500" />
        <StatCard label="No Answer" value={noAnswer} icon={PhoneMissed} color="bg-yellow-500" />
      </div>

      {/* Campaign Summary */}
      {stats && (
        <div className="card p-6">
          <h3 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide">Call Campaign Summary</h3>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-center">
            <div>
              <p className="text-2xl font-bold text-gray-900">{total}</p>
              <p className="text-xs text-gray-500">Total</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-emerald-600">{completed}</p>
              <p className="text-xs text-gray-500">Completed</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-amber-500">{pending}</p>
              <p className="text-xs text-gray-500">Pending</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-red-600">{failed + busy + noAnswer}</p>
              <p className="text-xs text-gray-500">Failed / Busy / No Answer</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-blue-600">{reasons}</p>
              <p className="text-xs text-gray-500">Reasons Collected</p>
            </div>
          </div>
          {total > 0 && (
            <div className="mt-4">
              <div className="flex justify-between text-xs text-gray-500 mb-1">
                <span>{completed} / {total} Calls Completed</span>
                <span>{Math.round((completed / total) * 100)}%</span>
              </div>
              <div className="w-full bg-gray-100 rounded-full h-2.5">
                <div
                  className="bg-emerald-500 h-2.5 rounded-full transition-all"
                  style={{ width: `${(completed / total) * 100}%` }}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* Quick Actions */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Link to="/daily-absent" className="card p-5 hover:shadow-md transition-shadow text-center">
          <UserX className="w-8 h-8 text-red-500 mx-auto mb-2" />
          <h4 className="font-semibold text-gray-900">Mark Absent Students</h4>
          <p className="text-xs text-gray-500 mt-1">Select today's absent students</p>
        </Link>
        <Link to="/campaigns" className="card p-5 hover:shadow-md transition-shadow text-center">
          <Phone className="w-8 h-8 text-blue-500 mx-auto mb-2" />
          <h4 className="font-semibold text-gray-900">View Campaigns</h4>
          <p className="text-xs text-gray-500 mt-1">Manage call campaigns</p>
        </Link>
        <Link to="/call-logs" className="card p-5 hover:shadow-md transition-shadow text-center">
          <TrendingUp className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
          <h4 className="font-semibold text-gray-900">Call Logs</h4>
          <p className="text-xs text-gray-500 mt-1">View all call records</p>
        </Link>
      </div>

      {/* Reason Breakdown */}
      {reasonData.length > 0 && (
        <div className="card p-6">
          <h3 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide">Reasons Collected</h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {reasonData.map(({ name, value }) => (
              <div key={name} className="bg-gray-50 rounded-xl p-3 text-center">
                <p className="text-lg font-bold text-gray-900">{value}</p>
                <p className="text-xs text-gray-500">{name}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
