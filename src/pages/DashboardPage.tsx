import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api';

type DashboardStats = {
  active_jobs: number;
  applied_jobs: number;
  archived_jobs: number;
  high_priority: number;
  last_scheduler_run?: string | null;
};

type Toast = {
  id: string;
  message: string;
  variant: 'info' | 'success' | 'error';
};

const initialStats: DashboardStats = {
  active_jobs: 0,
  applied_jobs: 0,
  archived_jobs: 0,
  high_priority: 0,
  last_scheduler_run: null,
};

const metricCards: Array<{
  label: string;
  value: number;
  tone: string;
}> = [
  { label: 'Active Jobs', value: 0, tone: 'text-sky-700 bg-sky-50' },
  { label: 'Applied Jobs', value: 0, tone: 'text-emerald-700 bg-emerald-50' },
  { label: 'Archived Jobs', value: 0, tone: 'text-amber-700 bg-amber-50' },
  { label: 'High Priority Jobs', value: 0, tone: 'text-rose-700 bg-rose-50' },
];

function ToastMessage({ toast }: { toast: Toast }) {
  const colors = {
    info: 'bg-slate-900 text-white',
    success: 'bg-emerald-600 text-white',
    error: 'bg-rose-600 text-white',
  } as const;

  return (
    <div className={`rounded-2xl px-4 py-3 shadow-xl ${colors[toast.variant]}`}>
      <p className="text-sm leading-5">{toast.message}</p>
    </div>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats>(initialStats);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);

  const showToast = (message: string, variant: Toast['variant'] = 'info') => {
    const id = String(Date.now());
    setToast({ id, message, variant });
    window.setTimeout(() => {
      setToast((current) => (current?.id === id ? null : current));
    }, 3500);
  };

  const loadDashboardStats = async () => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await api.get('/dashboard');
      const payload = response.data as DashboardStats;

      setStats({
        active_jobs: payload.active_jobs ?? 0,
        applied_jobs: payload.applied_jobs ?? 0,
        archived_jobs: payload.archived_jobs ?? 0,
        high_priority: payload.high_priority ?? 0,
        last_scheduler_run: payload.last_scheduler_run ?? 'Not exposed by current dashboard API',
      });
      showToast('Dashboard metrics loaded successfully.', 'success');
    } catch (loadError: unknown) {
      const message =
        loadError instanceof Error
          ? loadError.message
          : 'Could not load dashboard statistics.';
      setError(message);
      showToast('Failed to load dashboard metrics.', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    void loadDashboardStats();
  }, []);

  const cards = useMemo(
    () => [
      { label: 'Active Jobs', value: stats.active_jobs, tone: 'text-sky-700 bg-sky-50' },
      { label: 'Applied Jobs', value: stats.applied_jobs, tone: 'text-emerald-700 bg-emerald-50' },
      { label: 'Archived Jobs', value: stats.archived_jobs, tone: 'text-amber-700 bg-amber-50' },
      { label: 'High Priority Jobs', value: stats.high_priority, tone: 'text-rose-700 bg-rose-50' },
    ],
    [stats],
  );

  const isEmpty = !isLoading && !error && cards.every((card) => card.value === 0);

  return (
    <section className="space-y-6">
      <div className="relative rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        {toast ? (
          <div className="pointer-events-none absolute right-6 top-6 z-20"> 
            <ToastMessage toast={toast} />
          </div>
        ) : null}

        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="text-2xl font-semibold text-slate-900">Dashboard</h2>
            <p className="mt-2 max-w-2xl text-sm text-slate-600">
              Live job summary from the existing dashboard backend route. The page is designed for developer use with low visual noise and clear state feedback.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => void loadDashboardStats()}
              disabled={isLoading}
              className="rounded-xl border border-slate-300 bg-slate-100 px-4 py-2 text-sm font-semibold text-slate-800 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isLoading ? 'Refreshing…' : 'Refresh metrics'}
            </button>
          </div>
        </div>

        {error ? (
          <div className="mt-6 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            <div className="font-semibold">Unable to load dashboard data.</div>
            <p className="mt-1">{error}</p>
          </div>
        ) : null}

        {isLoading ? (
          <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => (
              <div key={index} className="animate-pulse rounded-2xl border border-slate-200 bg-slate-100 p-5">
                <div className="h-3 w-28 rounded-full bg-slate-200" />
                <div className="mt-6 h-12 w-3/4 rounded-2xl bg-slate-200" />
              </div>
            ))}
          </div>
        ) : null}

        {!isLoading && !error ? (
          <>
            {isEmpty ? (
              <div className="mt-6 rounded-2xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
                <strong className="font-semibold">No dashboard data available yet.</strong>{' '}
                The job ingestion pipeline may not have produced metrics yet, or the backend is returning zeros.
              </div>
            ) : null}

            <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              {cards.map((card) => (
                <article key={card.label} className="rounded-3xl border border-slate-200 bg-slate-50 p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
                  <div className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${card.tone}`}>
                    {card.label}
                  </div>
                  <div className="mt-5 text-4xl font-semibold tracking-tight text-slate-900">{card.value}</div>
                </article>
              ))}
            </div>

            <div className="mt-6 rounded-3xl border border-slate-200 bg-slate-50 p-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Last Scheduler Run</div>
                  <div className="mt-2 text-sm text-slate-700">
                    {stats.last_scheduler_run ?? 'Unavailable from current dashboard API response'}
                  </div>
                </div>
                <div className="text-sm text-slate-500">
                  {isEmpty ? 'No activity yet.' : 'Metrics reflect the latest successful dashboard response.'}
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </section>
  );
}
