import { useState, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  ClipboardCheck,
  Megaphone,
  Phone,
  MessageSquare,
  Settings,
  GraduationCap,
  Menu,
  X,
  BarChart3,
  UserPlus,
} from 'lucide-react';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/daily-absent', icon: ClipboardCheck, label: 'Daily Absent Checklist' },
  { to: '/campaigns', icon: Megaphone, label: 'Call Campaigns' },
  { to: '/call-logs', icon: Phone, label: 'Call Logs' },
  { to: '/transcripts', icon: MessageSquare, label: 'Transcripts' },
  { to: '/settings', icon: Settings, label: 'Settings' },
  { to: '/reports', icon: BarChart3, label: 'Reports' },
  { to: '/students/add', icon: UserPlus, label: 'Add Student' },
];

const pageTitles: Record<string, string> = {
  '/': 'Dashboard',
  '/daily-absent': 'Daily Absent Checklist',
  '/campaigns': 'Call Campaigns',
  '/call-logs': 'Call Logs',
  '/transcripts': 'Transcripts',
  '/settings': 'Settings',
  '/reports': 'Reports',
  '/students/add': 'Add Student',
};

function SidebarLink({ to, icon: Icon, label, onClick }: { to: string; icon: any; label: string; onClick?: () => void }) {
  return (
    <NavLink
      to={to}
      onClick={onClick}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${
          isActive ? 'bg-white/15 text-white' : 'text-blue-200 hover:bg-white/10 hover:text-white'
        }`
      }
    >
      <Icon className="w-5 h-5 shrink-0" />
      <span>{label}</span>
    </NavLink>
  );
}

export default function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const pageTitle = pageTitles[location.pathname] || 'NEC Attendance';

  const sidebar = (
    <div className="flex flex-col h-full bg-gradient-to-b from-blue-900 via-blue-800 to-blue-900 text-white">
      <div className="flex items-center gap-3 px-5 py-5 border-b border-white/10">
        <div className="p-2 bg-white/10 rounded-xl">
          <GraduationCap className="w-6 h-6 text-blue-300" />
        </div>
        <div>
          <h1 className="text-base font-bold">NEC AI</h1>
          <p className="text-[11px] text-blue-300">Attendance Manager</p>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {navItems.map((item) => (
          <SidebarLink key={item.to} {...item} onClick={() => setMobileOpen(false)} />
        ))}
      </nav>

      <div className="px-5 py-4 border-t border-white/10">
        <p className="text-[11px] text-blue-300">Narasaraopet Engineering College</p>
        <p className="text-[10px] text-blue-400">AI Attendance System v3.0</p>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen bg-gray-50 overflow-hidden">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:shrink-0">{sidebar}</aside>

      {/* Mobile overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-64 h-full z-50 animate-fadeIn">{sidebar}</aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <header className="sticky top-0 z-30 bg-white border-b border-gray-200 h-14 flex items-center justify-between px-4 lg:px-6 shrink-0">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="lg:hidden p-1.5 rounded-lg hover:bg-gray-100">
              <Menu className="w-5 h-5 text-gray-600" />
            </button>
            <h2 className="text-base font-semibold text-gray-800">{pageTitle}</h2>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse" />
            <span className="text-xs font-medium text-emerald-600">System Active</span>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="animate-slideUp">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
