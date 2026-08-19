import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../lib/api';

type JobDetail = {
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
  posted_at?: string | null;
  eligibility_result: Record<string, unknown> | null;
  fit_result: Record<string, unknown> | null;
  evaluation_json: Record<string, unknown> | null;
};

type RagChunk = {
  section: string;
  similarityScore: string;
  chunkText: string;
};

const emptyJob: JobDetail = {
  id: '',
  title: '',
  company: '',
  location: null,
  status: '',
  priority: null,
  overall_decision: null,
  canonical_url: '',
  application_url: null,
  salary_min: null,
  salary_max: null,
  salary_currency: null,
  evaluated_at: null,
  applied_at: null,
  archived_at: null,
  posted_at: null,
  eligibility_result: null,
  fit_result: null,
  evaluation_json: null,
};

const formatDate = (value: string | null | undefined) => {
  if (!value) {
    return 'Unavailable';
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString();
};

const normalizeValue = (value: unknown) => {
  if (typeof value === 'number') {
    return `${value}`;
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No';
  }
  if (typeof value === 'string') {
    return value;
  }
  return 'Unavailable';
};

const extractFitScore = (fitPayload: Record<string, unknown> | null) => {
  if (!fitPayload) {
    return 'Unavailable';
  }

  const possibleKeys = ['fit_score', 'score', 'fitScore', 'confidence_score'];
  for (const key of possibleKeys) {
    const value = fitPayload[key];
    if (value !== undefined && value !== null && value !== '') {
      return normalizeValue(value);
    }
  }

  if ('technical_alignment' in fitPayload && typeof fitPayload.technical_alignment === 'object') {
    const techAlignment = fitPayload.technical_alignment as Record<string, unknown>;
    if (typeof techAlignment.quality === 'number') {
      return `${techAlignment.quality}`;
    }
  }

  return 'Unavailable';
};

const extractEligibilitySummary = (eligibilityPayload: Record<string, unknown> | null) => {
  if (!eligibilityPayload) {
    return 'Unavailable';
  }

  const isEligible = eligibilityPayload.is_eligible;
  const passRate = eligibilityPayload.pass_rate;
  if (isEligible !== undefined) {
    const passRateText = passRate !== undefined && passRate !== null ? ` (pass rate ${normalizeValue(passRate)})` : '';
    return `${normalizeValue(isEligible)}${passRateText}`;
  }

  return normalizeValue(eligibilityPayload.reasoning_summary ?? eligibilityPayload.summary ?? eligibilityPayload.decision);
};

const collectChunkEntries = (payload: unknown): RagChunk[] => {
  const chunks: RagChunk[] = [];

  const addChunk = (candidate: Record<string, unknown>) => {
    const section = normalizeValue(candidate.section ?? candidate.section_name ?? candidate.category ?? 'Unknown');
    const chunkText = normalizeValue(candidate.text ?? candidate.chunk_text ?? candidate.content ?? candidate.chunkText ?? '');
    const similarityScore = normalizeValue(
      candidate.similarity_score ?? candidate.similarityScore ?? candidate.score ?? candidate.match_score ?? candidate.score_value,
    );

    if (chunkText !== 'Unavailable' || section !== 'Unavailable') {
      chunks.push({ section, similarityScore, chunkText });
    }
  };

  const traverse = (value: unknown) => {
    if (Array.isArray(value)) {
      value.forEach((entry) => traverse(entry));
      return;
    }

    if (value && typeof value === 'object') {
      const record = value as Record<string, unknown>;
      const hasChunkShape =
        'section' in record ||
        'text' in record ||
        'chunk_text' in record ||
        'content' in record ||
        'chunkText' in record ||
        'similarity_score' in record ||
        'similarityScore' in record;

      if (hasChunkShape) {
        addChunk(record);
      }

      Object.values(record).forEach((entry) => traverse(entry));
    }
  };

  traverse(payload);
  return chunks;
};

export default function JobDetailsPage() {
  const { jobId } = useParams();
  const [job, setJob] = useState<JobDetail>(emptyJob);
  const [isLoading, setIsLoading] = useState(true);
  const [isActionLoading, setIsActionLoading] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadJob = useCallback(async () => {
    if (!jobId) {
      setError('Missing job identifier in the route.');
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const response = await api.get<JobDetail>(`/jobs/${jobId}`);
      setJob(response.data);
    } catch (loadError: unknown) {
      const message =
        loadError instanceof Error
          ? loadError.message
          : 'The job details endpoint returned an error.';
      setError(message);
    } finally {
      setIsLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    void loadJob();
  }, [loadJob]);

  const ragChunks = useMemo(() => collectChunkEntries(job.evaluation_json), [job.evaluation_json]);

  const handleAction = async (action: 'applied' | 'dismiss') => {
    if (!jobId) {
      return;
    }

    setIsActionLoading(true);
    setActionMessage(null);
    setError(null);

    try {
      const endpoint = action === 'applied' ? `/jobs/${jobId}/applied` : `/jobs/${jobId}/archive`;
      const response = await api.patch<JobDetail>(endpoint);
      setJob((currentJob) => ({ ...currentJob, ...response.data }));
      setActionMessage(action === 'applied' ? 'Job marked as applied.' : 'Job dismissed and archived.');
    } catch (actionError: unknown) {
      const message =
        actionError instanceof Error
          ? actionError.message
          : 'The requested action could not be completed.';
      setError(message);
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleRefresh = async () => {
    await loadJob();
    setActionMessage('Evaluation refreshed from the current job details endpoint.');
  };

  return (
    <section className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">Job Details</h2>
            <p className="mt-1 text-sm text-slate-600">Live record from the existing job lookup API.</p>
          </div>
          <Link
            to="/jobs"
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-400 hover:bg-slate-50"
          >
            Back to jobs
          </Link>
        </div>

        {isLoading ? (
          <div className="mt-6 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-800">
            Loading job details…
          </div>
        ) : null}

        {error ? (
          <div className="mt-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        ) : null}

        {actionMessage ? (
          <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {actionMessage}
          </div>
        ) : null}

        {!isLoading && !error ? (
          <div className="mt-6 space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex flex-wrap items-center gap-3">
                <span className="rounded-full bg-slate-900 px-3 py-1 text-xs font-semibold uppercase tracking-[0.2em] text-white">
                  {job.status}
                </span>
                <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
                  {job.priority ?? 'Priority unavailable'}
                </span>
                <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
                  {job.overall_decision ?? 'Decision unavailable'}
                </span>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={isActionLoading}
                  onClick={() => void handleAction('applied')}
                  className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-emerald-300"
                >
                  {isActionLoading ? 'Updating…' : 'Mark Applied'}
                </button>
                <button
                  type="button"
                  disabled={isActionLoading}
                  onClick={() => void handleAction('dismiss')}
                  className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-rose-300"
                >
                  Dismiss
                </button>
                <button
                  type="button"
                  disabled={isActionLoading}
                  onClick={() => void handleRefresh()}
                  className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Refresh Evaluation
                </button>
              </div>
            </div>

            <section className="rounded-2xl border border-slate-200 p-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Job Information</h3>
              <dl className="mt-4 grid gap-4 md:grid-cols-2 text-sm text-slate-700">
                <div>
                  <dt className="font-medium text-slate-900">Title</dt>
                  <dd>{job.title}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Company</dt>
                  <dd>{job.company}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Location</dt>
                  <dd>{job.location ?? 'Unavailable'}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Posted Date</dt>
                  <dd>{formatDate(job.posted_at ?? job.evaluated_at)}</dd>
                </div>
              </dl>
            </section>

            <section className="rounded-2xl border border-slate-200 p-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Evaluation</h3>
              <dl className="mt-4 grid gap-4 md:grid-cols-2 text-sm text-slate-700">
                <div>
                  <dt className="font-medium text-slate-900">Eligibility</dt>
                  <dd>{extractEligibilitySummary(job.eligibility_result)}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Fit Score</dt>
                  <dd>{extractFitScore(job.fit_result)}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Priority</dt>
                  <dd>{job.priority ?? 'Unavailable'}</dd>
                </div>
                <div>
                  <dt className="font-medium text-slate-900">Overall Decision</dt>
                  <dd>{job.overall_decision ?? 'Unavailable'}</dd>
                </div>
              </dl>
            </section>

            <section className="rounded-2xl border border-slate-200 p-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">RAG</h3>
              <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Section</th>
                      <th className="px-4 py-3 font-semibold">Similarity Score</th>
                      <th className="px-4 py-3 font-semibold">Chunk Text</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {ragChunks.length ? (
                      ragChunks.map((chunk, index) => (
                        <tr key={`${chunk.section}-${index}`}>
                          <td className="px-4 py-3 font-medium text-slate-900">{chunk.section}</td>
                          <td className="px-4 py-3 text-slate-700">{chunk.similarityScore}</td>
                          <td className="px-4 py-3 text-slate-700">{chunk.chunkText}</td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={3} className="px-4 py-6 text-center text-slate-500">
                          No RAG retrieval chunks were exposed in the current job details payload.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        ) : null}
      </div>
    </section>
  );
}
