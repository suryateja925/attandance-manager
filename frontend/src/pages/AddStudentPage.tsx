import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { UserPlus, Loader2, ArrowLeft, CheckCircle2 } from 'lucide-react';
import { createStudent } from '../services/api';
import { showToast } from '../components/ui/Toast';

const inputCls = 'input w-full';
const labelCls = 'block text-xs font-medium text-gray-600 mb-1';

const emptyForm = {
  roll_number: '',
  name: '',
  department: '',
  year: '',
  section: '',
  gender: '',
  attendance_percentage: '',
  parent_name: '',
  parent_phone: '',
  mark_absent_today: true,
};

export default function AddStudentPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState(emptyForm);
  const [submitting, setSubmitting] = useState(false);
  const [created, setCreated] = useState<string | null>(null);
  const [error, setError] = useState('');

  const set = (k: keyof typeof emptyForm, v: string | boolean) =>
    setForm((f) => ({ ...f, [k]: v }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (!form.roll_number.trim() || !form.name.trim() || !form.parent_name.trim() || !form.parent_phone.trim()) {
      setError('Roll number, student name, parent name and parent phone are required.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await createStudent({
        roll_number: form.roll_number.trim(),
        name: form.name.trim(),
        department: form.department.trim(),
        year: form.year.trim(),
        section: form.section.trim(),
        gender: form.gender,
        attendance_percentage: form.attendance_percentage ? Number(form.attendance_percentage) : null,
        parent_name: form.parent_name.trim(),
        parent_phone: form.parent_phone.trim(),
        mark_absent_today: form.mark_absent_today,
      });
      setCreated(res.message);
      showToast(res.message, 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to add student';
      setError(msg.includes('409') ? 'That roll number already exists.' : msg);
      showToast('Failed to add student', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const addAnother = () => {
    setForm({ ...emptyForm, department: form.department, year: form.year, section: form.section });
    setCreated(null);
  };

  if (created) {
    return (
      <div className="max-w-xl mx-auto card p-10 text-center">
        <CheckCircle2 className="w-14 h-14 text-green-500 mx-auto mb-4" />
        <h3 className="text-lg font-bold text-gray-900">Student added successfully</h3>
        <p className="text-sm text-gray-500 mt-2">{created}</p>
        <p className="text-xs text-gray-400 mt-1">
          They now appear in the students list{form.mark_absent_today ? ' and are marked absent today — ready to be called.' : '.'}
        </p>
        <div className="flex items-center justify-center gap-3 mt-6">
          <button onClick={addAnother} className="btn btn-primary text-sm">Add Another Student</button>
          <Link to="/daily-absent" className="btn bg-gray-100 text-gray-700 hover:bg-gray-200 text-sm">
            Go to Daily Absent
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-4">
      <button onClick={() => navigate(-1)} className="flex items-center gap-1 text-sm text-blue-600 hover:underline">
        <ArrowLeft className="w-4 h-4" /> Back
      </button>

      <div className="card p-6">
        <div className="flex items-center gap-3 mb-5">
          <div className="p-2.5 bg-blue-50 rounded-xl">
            <UserPlus className="w-6 h-6 text-blue-600" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-gray-900">Add Student</h3>
            <p className="text-sm text-gray-500">Fill the application form — the student is added to the list immediately.</p>
          </div>
        </div>

        {error && (
          <div className="mb-4 px-4 py-3 rounded-lg bg-red-50 text-red-700 text-sm">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Roll Number *</label>
              <input className={inputCls} placeholder="e.g. 24471A1205" value={form.roll_number} onChange={(e) => set('roll_number', e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Student Name *</label>
              <input className={inputCls} placeholder="Full name" value={form.name} onChange={(e) => set('name', e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Department / Branch</label>
              <input className={inputCls} placeholder="e.g. CSE" value={form.department} onChange={(e) => set('department', e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Year</label>
                <select className={inputCls} value={form.year} onChange={(e) => set('year', e.target.value)}>
                  <option value="">Select</option>
                  {['1st', '2nd', '3rd', '4th'].map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </div>
              <div>
                <label className={labelCls}>Section</label>
                <select className={inputCls} value={form.section} onChange={(e) => set('section', e.target.value)}>
                  <option value="">Select</option>
                  {['A', 'B', 'C'].map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
            </div>
            <div>
              <label className={labelCls}>Gender</label>
              <select className={inputCls} value={form.gender} onChange={(e) => set('gender', e.target.value)}>
                <option value="">Select</option>
                <option value="M">Male</option>
                <option value="F">Female</option>
              </select>
            </div>
            <div>
              <label className={labelCls}>Attendance %</label>
              <input className={inputCls} type="number" min="0" max="100" placeholder="e.g. 82" value={form.attendance_percentage} onChange={(e) => set('attendance_percentage', e.target.value)} />
            </div>
          </div>

          <div className="border-t border-gray-100 pt-4">
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Parent / Guardian Details</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Parent Name *</label>
                <input className={inputCls} placeholder="Parent / guardian full name" value={form.parent_name} onChange={(e) => set('parent_name', e.target.value)} />
              </div>
              <div>
                <label className={labelCls}>Parent Phone *</label>
                <input className={inputCls} placeholder="10-digit mobile, e.g. 9381202530" value={form.parent_phone} onChange={(e) => set('parent_phone', e.target.value)} />
                <p className="text-[11px] text-gray-400 mt-1">Stored as +91XXXXXXXXXX. This is the number the AI calls.</p>
              </div>
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
            <input
              type="checkbox"
              checked={form.mark_absent_today}
              onChange={(e) => set('mark_absent_today', e.target.checked)}
              className="w-4 h-4 rounded border-gray-300 text-blue-600"
            />
            Mark absent for today (makes the student callable right away)
          </label>

          <div className="flex items-center gap-3 pt-2">
            <button type="submit" disabled={submitting} className="btn btn-primary inline-flex items-center gap-2">
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4" />}
              {submitting ? 'Adding…' : 'Add Student'}
            </button>
            <button type="button" onClick={() => setForm(emptyForm)} className="btn bg-gray-100 text-gray-700 hover:bg-gray-200 text-sm">
              Clear
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
