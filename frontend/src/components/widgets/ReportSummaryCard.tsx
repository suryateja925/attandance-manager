import type { ReactNode } from 'react';

interface ReportSummaryCardProps {
  label: string;
  value: string | number;
  icon?: any;
  color: string;
  sub?: string;
  children?: ReactNode;
}

export function ReportSummaryCard({ label, value, icon: Icon, color, sub, children }: ReportSummaryCardProps) {
  const isRow = color.includes('row');

  return (
    <div className={`card p-5 ${isRow ? 'col-span-full' : ''}`}>
      {isRow ? (
        <>
          <h3 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide">{label}</h3>
          {children}
        </>
      ) : (
        <div className="flex items-start gap-4">
          {Icon && (
            <div className={`p-3 rounded-xl shrink-0 ${color}`}>
              <Icon className="w-5 h-5 text-white" />
            </div>
          )}
          <div className="min-w-0">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</p>
            <p className="text-2xl font-bold text-gray-900 mt-1 font-mono">{value}</p>
            {sub && <p className="text-xs text-gray-400 mt-0.5">{sub}</p>}
          </div>
        </div>
      )}
    </div>
  );
}
