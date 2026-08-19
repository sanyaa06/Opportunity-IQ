import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { api } from '../lib/api';

type JobRecord = {
  id: string;
  title: string;
  company: string;
  location: string | null;
  status: string;
  priority: string | null;
  overall_decision: string | null;
  canonical_url: string;
  application_url: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  evaluated_at: string | null;
  applied_at: string | null;
  archived_at: string | null;
};

type JobsResponse = {
  items: JobRecord[];
  page: number;
  limit: number;
  total: number;
};

type PipelineRunResponse = {
  status: 'completed';
  message: string;
  fetched: number;
  normalized: number;
  deduplicated: number;
  inserted: number;
  updated: number;
  evaluated: number;
  deferred: number;
  failed: number;
};

type PipelineNotice = {
  message: string;
  variant: 'success' | 'error' | 'info';
};

const defaultQuery = {
  search: '',
  company: '',
  location: '',
  status: 'ACTIVE',
  priority: '',
  sort: 'priority_tier',
  order: 'asc',
};

const statusOptions = ['ACTIVE', 'APPLIED', 'ARCHIVED', 'NEW'];
const priorityOptions = ['P0', 'P1', 'P2', 'P3', 'SKIP'];

export default function JobsPage() {
  const navigate = useNavigate();
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState(defaultQuery);
  const [pipelineRunning, setPipelineRunning] = useState(false);
  const [pipelineNotice, setPipelineNotice] = useState<PipelineNotice | null>(null);
  const [refreshVersion, setRefreshVersion] = useState(0);

  const distinctCompanies = useMemo(() => {
    const companies: string[] = jobs
      .map((job) => job.company)
      .filter((value): value is string => Boolean(value));
    return Array.from(new Set(companies)).sort((a: string, b: string) => a.localeCompare(b));
  }, [jobs]);

  const distinctLocations = useMemo(() => {
    const locations: string[] = jobs
      .map((job) => job.location)
      .filter((value): value is string => Boolean(value));
    return Array.from(new Set(locations)).sort((a: string, b: string) => a.localeCompare(b));
  }, [jobs]);

  useEffect(() => {
    const loadJobs = async () => {
      setIsLoading(true);
      setError(null);

      try {
        const response = await api.get<JobsResponse>('/jobs', {
          params: {
            status: query.status,
            company: query.company || undefined,
            location: query.location || undefined,
            priority: query.priority || undefined,
            search: query.search || undefined,
            sort: query.sort || undefined,
            order: query.order,
            page,
            limit,
          },
        });

        const payload = response.data;
        setJobs(payload.items ?? []);
        setTotal(payload.total ?? 0);
      } catch (loadError: unknown) {
        const message =
          loadError instanceof Error
            ? loadError.message
            : 'Could not load the jobs list from the existing API.';
        setError(message);
        setJobs([]);
        setTotal(0);
      } finally {
        setIsLoading(false);
      }
    };

    void loadJobs();
  }, [page, limit, query, refreshVersion]);

  useEffect(() => {
    const loadPipelineStatus = async () => {
      try {
        const response = await api.get<{ is_running: boolean }>('/pipeline/status');
        setPipelineRunning(response.data.is_running);
      } catch {
        // The trigger remains available if the optional development status check fails.
      }
    };

    void loadPipelineStatus();
    const intervalId = window.setInterval(() => void loadPipelineStatus(), 5000);
    return () => window.clearInterval(intervalId);
  }, []);

  const handlePipelineRun = async () => {
    setPipelineRunning(true);
    setPipelineNotice(null);
    try {
      const response = await api.post<PipelineRunResponse>('/pipeline/run', undefined, {
        timeout: 0,
      });
      const result = response.data;
      const evaluationMessage =
        result.evaluated > 0 ? ` ${result.evaluated} job${result.evaluated === 1 ? '' : 's'} evaluated.` : '';
      setPipelineNotice({
        message: `${result.message}${evaluationMessage}`,
        variant: 'success',
      });
      setRefreshVersion((current) => current + 1);
    } catch (runError: unknown) {
      if (axios.isAxiosError(runError) && runError.response?.status === 409) {
        setPipelineNotice({
          message: 'A job fetch/evaluation run is already in progress.',
          variant: 'info',
        });
        return;
      }
      setPipelineNotice({
        message: 'Failed to fetch and evaluate jobs. Your existing jobs are unchanged.',
        variant: 'error',
      });
    } finally {
      try {
        const statusResponse = await api.get<{ is_running: boolean }>('/pipeline/status');
        setPipelineRunning(statusResponse.data.is_running);
      } catch {
        setPipelineRunning(false);
      }
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const handleSearchChange = (value: string) => {
    setPage(1);
    setQuery((current) => ({ ...current, search: value }));
  };

  const handleFilterChange = (field: keyof typeof defaultQuery, value: string) => {
    setPage(1);
    setQuery((current) => ({ ...current, [field]: value }));
  };

  const handleSortChange = (sortField: string, direction: 'asc' | 'desc') => {
    setPage(1);
    setQuery((current) => ({ ...current, sort: sortField, order: direction }));
  };

  const toggleSort = (sortField: string, initialDirection: 'asc' | 'desc') => {
    const direction =
      query.sort === sortField
        ? query.order === 'asc' ? 'desc' : 'asc'
        : initialDirection;
    handleSortChange(sortField, direction);
  };

  return (
    <section className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">Jobs by Priority</h2>
            <p className="mt-1 text-sm text-slate-600">
              Browse persisted job evaluations for the current candidate, highest priority first.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => void handlePipelineRun()}
              disabled={pipelineRunning}
              className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {pipelineRunning ? 'Fetching & Evaluating...' : 'Fetch & Evaluate Jobs'}
            </button>
            <div className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold uppercase tracking-[0.2em] text-slate-600">
              {total} records
            </div>
          </div>
        </div>

        {pipelineNotice ? (
          <div
            className={`mt-4 rounded-xl border px-4 py-3 text-sm ${
              pipelineNotice.variant === 'success'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : pipelineNotice.variant === 'info'
                  ? 'border-blue-200 bg-blue-50 text-blue-800'
                  : 'border-rose-200 bg-rose-50 text-rose-700'
            }`}
          >
            {pipelineNotice.message}
          </div>
        ) : null}

        <div className="mt-6 grid gap-3 lg:grid-cols-6">
          <label className="lg:col-span-2">
            <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Search</span>
            <input
              value={query.search}
              onChange={(event) => handleSearchChange(event.target.value)}
              placeholder="Search title/company/location"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
            />
          </label>

          <label>
            <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Company</span>
            <select
              value={query.company}
              onChange={(event) => handleFilterChange('company', event.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
            >
              <option value="">All companies</option>
              {distinctCompanies.map((company) => (
                <option key={company} value={company}>
                  {company}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Location</span>
            <select
              value={query.location}
              onChange={(event) => handleFilterChange('location', event.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
            >
              <option value="">All locations</option>
              {distinctLocations.map((location) => (
                <option key={location} value={location}>
                  {location}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Status</span>
            <select
              value={query.status}
              onChange={(event) => handleFilterChange('status', event.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
            >
              {statusOptions.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Priority</span>
            <select
              value={query.priority}
              onChange={(event) => handleFilterChange('priority', event.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
            >
              <option value="">All priorities</option>
              {priorityOptions.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => toggleSort('company', 'asc')}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-700"
          >
            Company: {query.sort === 'company' && query.order === 'desc' ? 'Z → A' : 'A → Z'}
          </button>
          <button
            type="button"
            onClick={() => toggleSort('priority_tier', 'asc')}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-700"
          >
            Priority: {query.sort === 'priority_tier' && query.order === 'desc' ? 'Low → High' : 'High → Low'}
          </button>
          <button
            type="button"
            onClick={() => toggleSort('posted_date', 'desc')}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-700"
          >
            Date: {query.sort === 'posted_date' && query.order === 'asc' ? 'Oldest → Newest' : 'Newest → Oldest'}
          </button>
        </div>

        {isLoading ? (
          <div className="mt-6 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-800">
            Loading jobs…
          </div>
        ) : null}

        {error ? (
          <div className="mt-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        ) : null}

        {!isLoading && !error ? (
          <div className="mt-6 overflow-hidden rounded-2xl border border-slate-200">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Company</th>
                    <th className="px-4 py-3 font-semibold">Title</th>
                    <th className="px-4 py-3 font-semibold">Location</th>
                    <th className="px-4 py-3 font-semibold">Priority</th>
                    <th className="px-4 py-3 font-semibold">Decision</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {jobs.map((job) => (
                    <tr
                      key={job.id}
                      className="cursor-pointer transition hover:bg-slate-50"
                      onClick={() => navigate(`/jobs/${job.id}`)}
                    >
                      <td className="px-4 py-3 font-medium text-slate-900">{job.company}</td>
                      <td className="px-4 py-3 text-slate-700">{job.title}</td>
                      <td className="px-4 py-3 text-slate-700">{job.location ?? '—'}</td>
                      <td className="px-4 py-3 text-slate-700">{job.priority ?? '—'}</td>
                      <td className="px-4 py-3 text-slate-700">{job.overall_decision ?? '—'}</td>
                      <td className="px-4 py-3 text-slate-700">{job.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
              <div>
                Showing {jobs.length} of {total} jobs
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  disabled={page === 1}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Prev
                </button>
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Page {page} of {totalPages}
                </span>
                <button
                  type="button"
                  onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
                  disabled={page >= totalPages}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
