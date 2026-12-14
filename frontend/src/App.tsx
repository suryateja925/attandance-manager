import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/layout/Layout';
import ToastContainer from './components/ui/Toast';

const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const DailyAbsentChecklistPage = lazy(() => import('./pages/DailyAbsentChecklistPage'));
const CampaignsPage = lazy(() => import('./pages/CampaignsPage'));
const CampaignReportPage = lazy(() => import('./pages/CampaignReportPage'));
const CallLogsPage = lazy(() => import('./pages/CallLogsPage'));
const TranscriptsPage = lazy(() => import('./pages/TranscriptsPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));
const ReportsPage = lazy(() => import('./pages/ReportsPage'));
const AddStudentPage = lazy(() => import('./pages/AddStudentPage'));

function Loading() {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Suspense fallback={<Loading />}><DashboardPage /></Suspense>} />
          <Route path="/daily-absent" element={<Suspense fallback={<Loading />}><DailyAbsentChecklistPage /></Suspense>} />
          <Route path="/campaigns" element={<Suspense fallback={<Loading />}><CampaignsPage /></Suspense>} />
          <Route path="/campaigns/:id/report" element={<Suspense fallback={<Loading />}><CampaignReportPage /></Suspense>} />
          <Route path="/call-logs" element={<Suspense fallback={<Loading />}><CallLogsPage /></Suspense>} />
          <Route path="/transcripts" element={<Suspense fallback={<Loading />}><TranscriptsPage /></Suspense>} />
          <Route path="/reports" element={<Suspense fallback={<Loading />}><ReportsPage /></Suspense>} />
          <Route path="/students/add" element={<Suspense fallback={<Loading />}><AddStudentPage /></Suspense>} />
          <Route path="/settings" element={<Suspense fallback={<Loading />}><SettingsPage /></Suspense>} />
        </Route>
      </Routes>
      <ToastContainer />
    </BrowserRouter>
  );
}
