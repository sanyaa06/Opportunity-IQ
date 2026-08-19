import React from 'react';
import { ArrowRight, Bot, Database, HardDrive, Layers, Search, ShieldCheck } from 'lucide-react';

export const ArchitectureView: React.FC = () => {
  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-stone-900 via-indigo-950 to-stone-900 text-white p-6 rounded-2xl border border-stone-800 shadow-sm">
        <h2 className="text-xl font-bold flex items-center gap-2">
          <Layers className="w-5 h-5 text-indigo-400" />
          Opportunity IQ Multi-Agent Architecture
        </h2>
        <p className="text-stone-300 text-sm mt-1 max-w-3xl">
          Modular, scalable end-to-end job application system designed to ingest ATS job descriptions, vectorize candidate profile chunks in Qdrant, perform multi-agent reasoning, and record structured application state in PostgreSQL.
        </p>
      </div>

      {/* Interactive Flow Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* Stage 1: Ingestion */}
        <div className="bg-white dark:bg-stone-900 p-5 rounded-xl border border-stone-200 dark:border-stone-800 shadow-sm flex flex-col">
          <div className="flex items-center gap-2 font-semibold text-stone-900 dark:text-stone-100 mb-3 text-sm">
            <span className="w-6 h-6 rounded-full bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300 flex items-center justify-center text-xs font-bold">
              1
            </span>
            ATS Ingestion
          </div>
          <p className="text-xs text-stone-500 mb-4 flex-1">
            Adapters fetch and clean job specs from job boards & URLs.
          </p>
          <div className="space-y-2">
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300">
              ingestion/greenhouse.py
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300">
              ingestion/lever.py
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300">
              ingestion/linkedin.py
            </div>
          </div>
        </div>

        {/* Stage 2: RAG Pipeline */}
        <div className="bg-white dark:bg-stone-900 p-5 rounded-xl border border-stone-200 dark:border-stone-800 shadow-sm flex flex-col">
          <div className="flex items-center gap-2 font-semibold text-stone-900 dark:text-stone-100 mb-3 text-sm">
            <span className="w-6 h-6 rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300 flex items-center justify-center text-xs font-bold">
              2
            </span>
            RAG Context Engine
          </div>
          <p className="text-xs text-stone-500 mb-4 flex-1">
            Chunks candidate profile and retrieves relevant experience snippets.
          </p>
          <div className="space-y-2">
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300 flex items-center justify-between">
              <span>rag/chunking.py</span>
              <Search className="w-3.5 h-3.5 text-emerald-500" />
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300 flex items-center justify-between">
              <span>rag/embeddings.py</span>
              <Database className="w-3.5 h-3.5 text-cyan-500" />
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300 flex items-center justify-between">
              <span>rag/retrieval.py</span>
              <span className="text-[10px] text-emerald-600 font-bold">Qdrant</span>
            </div>
          </div>
        </div>

        {/* Stage 3: Multi-Agent Reasoning */}
        <div className="bg-white dark:bg-stone-900 p-5 rounded-xl border border-stone-200 dark:border-stone-800 shadow-sm flex flex-col">
          <div className="flex items-center gap-2 font-semibold text-stone-900 dark:text-stone-100 mb-3 text-sm">
            <span className="w-6 h-6 rounded-full bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300 flex items-center justify-center text-xs font-bold">
              3
            </span>
            Agent Suite
          </div>
          <p className="text-xs text-stone-500 mb-4 flex-1">
            Evaluates eligibility, alignment fit, and calculates ROI priority tier.
          </p>
          <div className="space-y-2">
            <div className="p-2 rounded bg-purple-50 dark:bg-purple-950/40 border border-purple-200/60 dark:border-purple-800/60 text-xs font-mono text-purple-900 dark:text-purple-200 flex items-center justify-between">
              <span>agents/eligibility.py</span>
              <ShieldCheck className="w-3.5 h-3.5 text-purple-600" />
            </div>
            <div className="p-2 rounded bg-purple-50 dark:bg-purple-950/40 border border-purple-200/60 dark:border-purple-800/60 text-xs font-mono text-purple-900 dark:text-purple-200 flex items-center justify-between">
              <span>agents/fit.py</span>
              <Bot className="w-3.5 h-3.5 text-purple-600" />
            </div>
            <div className="p-2 rounded bg-purple-50 dark:bg-purple-950/40 border border-purple-200/60 dark:border-purple-800/60 text-xs font-mono text-purple-900 dark:text-purple-200 flex items-center justify-between">
              <span>agents/priority.py</span>
              <span className="text-[10px] bg-purple-200 dark:bg-purple-800 text-purple-900 dark:text-purple-100 px-1 rounded">P0-P2</span>
            </div>
          </div>
        </div>

        {/* Stage 4: Storage & Caching */}
        <div className="bg-white dark:bg-stone-900 p-5 rounded-xl border border-stone-200 dark:border-stone-800 shadow-sm flex flex-col">
          <div className="flex items-center gap-2 font-semibold text-stone-900 dark:text-stone-100 mb-3 text-sm">
            <span className="w-6 h-6 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300 flex items-center justify-center text-xs font-bold">
              4
            </span>
            Persistence & Cache
          </div>
          <p className="text-xs text-stone-500 mb-4 flex-1">
            Persists evaluations to Postgres and caches sessions in Redis.
          </p>
          <div className="space-y-2">
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300 flex items-center justify-between">
              <span>storage/db.py</span>
              <Database className="w-3.5 h-3.5 text-blue-500" />
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300 flex items-center justify-between">
              <span>storage/cache.py</span>
              <HardDrive className="w-3.5 h-3.5 text-red-500" />
            </div>
            <div className="p-2 rounded bg-stone-50 dark:bg-stone-800/60 border border-stone-200/60 dark:border-stone-700/60 text-xs font-mono text-stone-700 dark:text-stone-300">
              storage/repositories.py
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
