import { useState, useEffect, useCallback } from 'react';
import { X, CheckCircle, AlertTriangle, Info, AlertCircle } from 'lucide-react';

type ToastType = 'success' | 'error' | 'warning' | 'info';

interface ToastItem {
  id: number;
  type: ToastType;
  message: string;
}

let _nextId = 0;
let _listeners: ((items: ToastItem[]) => void) | null = null;
let _items: ToastItem[] = [];

function notify() {
  _listeners?.([..._items]);
}

export function showToast(message: string, type: ToastType = 'info') {
  const id = ++_nextId;
  _items = [..._items, { id, type, message }];
  notify();
  setTimeout(() => {
    _items = _items.filter((t) => t.id !== id);
    notify();
  }, 4000);
}

const icons = {
  success: CheckCircle,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
};

const colors = {
  success: 'bg-emerald-50 border-emerald-200 text-emerald-800',
  error: 'bg-red-50 border-red-200 text-red-800',
  warning: 'bg-amber-50 border-amber-200 text-amber-800',
  info: 'bg-blue-50 border-blue-200 text-blue-800',
};

export default function ToastContainer() {
  const [items, setItems] = useState<ToastItem[]>([]);

  useEffect(() => {
    _listeners = setItems;
    return () => { _listeners = null; };
  }, []);

  const dismiss = useCallback((id: number) => {
    _items = _items.filter((t) => t.id !== id);
    notify();
  }, []);

  if (!items.length) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
      {items.map((t) => {
        const Icon = icons[t.type];
        return (
          <div
            key={t.id}
            className={`animate-slideUp flex items-start gap-3 border rounded-xl px-4 py-3 shadow-lg ${colors[t.type]}`}
          >
            <Icon className="w-5 h-5 mt-0.5 shrink-0" />
            <p className="text-sm flex-1">{t.message}</p>
            <button onClick={() => dismiss(t.id)} className="shrink-0 hover:opacity-70">
              <X className="w-4 h-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
