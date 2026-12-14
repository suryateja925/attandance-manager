import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ChevronRight, ArrowLeft, Search, CheckSquare, Square,
  Phone, UserX, Loader2,
} from 'lucide-react';
import { getMasterBranches, getMasterYears, getMasterStudents, markAbsent, unmarkAbsent, getAbsentStatus, createCampaign } from '../services/api';
import type { MasterBranchInfo, MasterYearInfo, StudentMaster } from '../types';
import { showToast } from '../components/ui/Toast';

type Step = 'branch' | 'year' | 'students';

export default function DailyAbsentChecklistPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>('branch');
  const [branches, setBranches] = useState<MasterBranchInfo[]>([]);
  const [years, setYears] = useState<MasterYearInfo[]>([]);
  const [students, setStudents] = useState<StudentMaster[]>([]);
  const [absentIds, setAbsentIds] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  const [selBranch, setSelBranch] = useState('');
  const [selYear, setSelYear] = useState('');

  const today = new Date().toISOString().split('T')[0];

  // Step 1: Load branches
  useEffect(() => {
    if (step !== 'branch') return;
    setLoading(true);
    getMasterBranches()
      .then(setBranches)
      .catch(() => showToast('Failed to load branches', 'error'))
      .finally(() => setLoading(false));
  }, [step]);

  const selectBranch = async (branch: string) => {
    setSelBranch(branch);
    setStep('year');
    setLoading(true);
    try {
      const y = await getMasterYears(branch);
      setYears(y);
    } catch {
      showToast('Failed to load years', 'error');
    } finally {
      setLoading(false);
    }
  };

  const selectYear = async (year: string) => {
    setSelYear(year);
    setStep('students');
    setLoading(true);
    setSelected(new Set());
    try {
      const [s, abs] = await Promise.all([
        getMasterStudents({ branch: selBranch, year }),
        getAbsentStatus(today),
      ]);
      setStudents(s);
      setAbsentIds(new Set(abs.absent_student_ids));
    } catch {
      showToast('Failed to load students', 'error');
    } finally {
      setLoading(false);
    }
  };

  const filteredStudents = students.filter((s) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      s.student_name.toLowerCase().includes(q) ||
      s.roll_number.toLowerCase().includes(q) ||
      s.parent_name.toLowerCase().includes(q) ||
      s.parent_phone.includes(q)
    );
  });

  const toggleStudent = (id: string) => {
    if (absentIds.has(id)) return;
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = () => {
    const selectable = filteredStudents.filter((s) => !absentIds.has(s.id));
    if (selected.size === selectable.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(selectable.map((s) => s.id)));
    }
  };

  const handleMarkAbsent = async () => {
    if (!selected.size) return;
    setActionLoading(true);
    try {
      await markAbsent(Array.from(selected), today);
      setAbsentIds((prev) => new Set([...prev, ...selected]));
      setSelected(new Set());
      showToast(`Marked ${selected.size} students as absent`, 'success');
    } catch {
      showToast('Failed to mark absent', 'error');
    } finally {
      setActionLoading(false);
    }
  };

  const handleUnmark = async (studentId: string) => {
    setActionLoading(true);
    try {
      await unmarkAbsent([studentId], today);
      setAbsentIds((prev) => {
        const next = new Set(prev);
        next.delete(studentId);
        return next;
      });
      showToast('Student unlisted (marked present)', 'success');
    } catch {
      showToast('Failed to unlist student', 'error');
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreateCampaign = async () => {
    const absentStudentIds = students.filter((s) => absentIds.has(s.id)).map((s) => s.id);
    if (!absentStudentIds.length) return;
    setActionLoading(true);
    try {
      const campaign = await createCampaign({
        name: `${selBranch} ${selYear} — ${today}`,
        student_ids: absentStudentIds,
        branch: selBranch,
        year: selYear,
        date: today,
      });
      showToast('Campaign created!', 'success');
      navigate('/campaigns');
    } catch {
      showToast('Failed to create campaign', 'error');
    } finally {
      setActionLoading(false);
    }
  };

  const goBack = () => {
    if (step === 'students') { setStep('year'); setSelected(new Set()); setSearch(''); }
    else if (step === 'year') { setStep('branch'); setYears([]); }
  };

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-gray-500">
        {step !== 'branch' && (
          <button onClick={goBack} className="flex items-center gap-1 text-blue-600 hover:underline">
            <ArrowLeft className="w-4 h-4" /> Back
          </button>
        )}
        {step !== 'branch' && (
          <>
            <ChevronRight className="w-3 h-3" />
            <span className="font-medium text-gray-900">{selBranch}</span>
          </>
        )}
        {step === 'students' && (
          <>
            <ChevronRight className="w-3 h-3" />
            <span className="font-medium text-gray-900">{selYear}</span>
          </>
        )}
      </div>

      {/* Step 1: Branch Selection */}
      {step === 'branch' && (
        <div>
          <h3 className="text-lg font-semibold text-gray-900 mb-1">Daily Absent Checklist</h3>
          <p className="text-sm text-gray-500 mb-6">Select a branch to get started</p>
          {loading ? (
            <div className="flex items-center justify-center h-40"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>
          ) : branches.length === 0 ? (
            <div className="card p-12 text-center text-gray-400">No branches found. Upload master data in Settings first.</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {branches.map((b) => (
                <button key={b.branch} onClick={() => selectBranch(b.branch)} className="card p-6 text-left hover:shadow-md transition-shadow">
                  <h4 className="text-lg font-bold text-gray-900">{b.branch}</h4>
                  <p className="text-sm text-gray-500 mt-1">{b.total} students</p>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Step 2: Year Selection */}
      {step === 'year' && (
        <div>
          <h3 className="text-lg font-semibold text-gray-900 mb-1">Select Year — {selBranch}</h3>
          <p className="text-sm text-gray-500 mb-6">Choose a year to see students</p>
          {loading ? (
            <div className="flex items-center justify-center h-40"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {years.map((y) => (
                <button key={y.year} onClick={() => selectYear(y.year)} className="card p-6 text-left hover:shadow-md transition-shadow">
                  <h4 className="text-lg font-bold text-gray-900">{y.year}</h4>
                  <p className="text-sm text-gray-500 mt-1">{y.total} students</p>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Step 3: Student Checkboxes */}
      {step === 'students' && (
        <div>
          <h3 className="text-lg font-semibold text-gray-900 mb-1">{selBranch} → {selYear}</h3>
          <p className="text-sm text-gray-500 mb-4">{students.length} students · {absentIds.size} already absent</p>

          {absentIds.size > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 mb-4 text-sm text-amber-800">
              {absentIds.size} student(s) already marked absent today.
            </div>
          )}

          {/* Search */}
          <div className="relative mb-4">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              placeholder="Search by roll number, name, parent, phone..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="input w-full pl-10"
            />
          </div>

          {/* Select All */}
          <label className="flex items-center gap-2 text-sm text-gray-600 mb-3 cursor-pointer">
            <button onClick={toggleAll} className="text-blue-600">
              {selected.size === filteredStudents.filter((s) => !absentIds.has(s.id)).length && filteredStudents.length > 0
                ? <CheckSquare className="w-5 h-5" />
                : <Square className="w-5 h-5" />}
            </button>
            Select All ({filteredStudents.filter((s) => !absentIds.has(s.id)).length})
          </label>

          {/* Student Table */}
          {loading ? (
            <div className="flex items-center justify-center h-40"><Loader2 className="w-6 h-6 animate-spin text-blue-500" /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-gray-200 text-left text-xs font-medium text-gray-500 uppercase">
                    <th className="pb-3 pl-2 w-10"></th>
                    <th className="pb-3">Roll No</th>
                    <th className="pb-3">Name</th>
                    <th className="pb-3">Parent</th>
                    <th className="pb-3">Phone</th>
                    <th className="pb-3">Attendance</th>
                    <th className="pb-3">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStudents.map((s) => {
                    const isAbsent = absentIds.has(s.id);
                    const isSelected = selected.has(s.id);
                    return (
                      <tr
                        key={s.id}
                        className={`border-b border-gray-50 transition-colors ${
                          isAbsent ? 'bg-amber-50/50' : isSelected ? 'bg-blue-50' : 'hover:bg-gray-50'
                        }`}
                      >
                        <td className="py-3 pl-2">
                          <button
                            onClick={() => toggleStudent(s.id)}
                            disabled={isAbsent}
                            className={isAbsent ? 'opacity-50 cursor-not-allowed' : ''}
                          >
                            {isSelected ? <CheckSquare className="w-5 h-5 text-blue-600" /> : <Square className="w-5 h-5 text-gray-400" />}
                          </button>
                        </td>
                        <td className="py-3">
                          <span className="badge bg-blue-100 text-blue-700">{s.roll_number}</span>
                        </td>
                        <td className="py-3 font-medium text-gray-900">{s.student_name}</td>
                        <td className="py-3 text-gray-600">{s.parent_name}</td>
                        <td className="py-3 font-mono text-sm text-gray-700">{s.parent_phone}</td>
                        <td className="py-3">
                          <span className={`font-semibold ${s.attendance_percentage < 75 ? 'text-red-600' : 'text-gray-900'}`}>
                            {s.attendance_percentage}%
                          </span>
                        </td>
                        <td className="py-3">
                          {isAbsent ? (
                            <div className="flex items-center gap-2">
                              <span className="badge bg-amber-100 text-amber-700">Absent</span>
                              <button
                                onClick={() => handleUnmark(s.id)}
                                disabled={actionLoading}
                                className="text-xs text-red-600 hover:text-red-800 underline disabled:opacity-50"
                                title="Unlist this student (mark as present)"
                              >
                                Unlist
                              </button>
                            </div>
                          ) : isSelected ? (
                            <span className="badge bg-blue-100 text-blue-700">Selected</span>
                          ) : (
                            <span className="badge bg-green-100 text-green-700">Present</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Sticky Footer */}
          <div className="sticky bottom-0 bg-white border-t border-gray-200 mt-4 px-4 py-3 flex flex-wrap items-center gap-4 rounded-b-2xl shadow-[0_-4px_12px_rgba(0,0,0,0.05)]">
            <div className="flex gap-4 text-sm text-gray-600">
              <span>Total: <strong>{students.length}</strong></span>
              <span className="text-green-600">Present: <strong>{students.length - absentIds.size}</strong></span>
              <span className="text-amber-600">Absent: <strong>{absentIds.size}</strong></span>
              <span className="text-blue-600">Selected: <strong>{selected.size}</strong></span>
            </div>
            <div className="flex-1" />
            <button
              onClick={handleMarkAbsent}
              disabled={!selected.size || actionLoading}
              className="btn bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm px-4 py-2"
            >
              {actionLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserX className="w-4 h-4" />}
              Mark {selected.size} as Absent
            </button>
            <button
              onClick={handleCreateCampaign}
              disabled={!absentIds.size || actionLoading}
              className="btn bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm px-4 py-2"
            >
              {actionLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Phone className="w-4 h-4" />}
              Create Call Campaign ({absentIds.size})
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
