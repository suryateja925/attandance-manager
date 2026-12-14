import type { ReactNode } from 'react';

interface ReasonAlert {
  reason: string;
  count: number;
  appeared: number;
}

const reportColours = ['bg-red-500', 'bg-amber-500', 'bg-emerald-500', 'bg-blue-500', 'bg-purple-500', 'bg-pink-500', 'bg-teal-500'];

interface FloatingAlertGroupProps {
  reasons: ReasonAlert[];
  children?: ReactNode;
}

export function FloatingAlertGroup({ reasons }: FloatingAlertGroupProps) {
  const maxCount = Math.max(...reasons.map(r => r.count), 1);

  return (
    <div className="card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              <th className="px-5 py-3.5 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Reason</th>
            </tr>
            {reasons.map((reasonAlert, index) => (
              <tr key={index} className="transition-colors hover:bg-gray-50">
                <td className="py-4 px-5">
                  <div className="flex items-start gap-4">
                    <div className="flex-shrink-0 flex self-start">
                      <div className="w-2.5 h-2.5 rounded-full align-middle" style={{ background: reportColours[index % reportColours.length].replace('bg-', '#') === '#500' ? '#ef4444' : reportColours[index % reportColours.length].replace('bg-', '').replace('500', '50') }}>
                      </div>
                    </div>
                    <div className="flex items-start gap-3">
                      <div className="flex flex-wrap items-center gap-2 bg-white rounded-xl">
                        <div className="w-14 h-14 rounded-lg overflow-hidden shrink-0">
                          {/* Convert Tailwind bg class to inline style */}
                          <div className="h-full" style={{ backgroundColor: reasonAlert.count > 0 ? ['#ef4444','#f59e0b','#10b981','#3b82f6','#8b5cf6','#ec4899','#14b8a6'][index % 7] : '#f3f4f6' }}>
                          </div>
                        </div>
                        <div className="flex flex-col">
                          <span className="text-sm font-medium text-gray-900">{reasonAlert.reason}</span>
                          <span className="text-xs font-medium text-gray-500">{reasonAlert.count} occurrences</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </td>
              </tr>
            ))}
          </thead>
        </table>
      </div>
    </div>
  );
}
