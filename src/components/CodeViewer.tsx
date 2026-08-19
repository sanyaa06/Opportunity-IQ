import React, { useState } from 'react';
import { FileNode } from '../types';
import { Copy, Check, FileCode, Terminal, Lock } from 'lucide-react';

interface CodeViewerProps {
  file: FileNode | null;
}

export const CodeViewer: React.FC<CodeViewerProps> = ({ file }) => {
  const [copied, setCopied] = useState<boolean>(false);

  if (!file || file.type === 'folder') {
    return (
      <div className="h-full flex flex-col items-center justify-center p-8 text-center bg-stone-50 dark:bg-stone-900/40 rounded-xl border border-stone-200 dark:border-stone-800 text-stone-500">
        <FileCode className="w-12 h-12 mb-3 text-stone-400" />
        <h3 className="font-semibold text-stone-700 dark:text-stone-300">Select a File to View</h3>
        <p className="text-xs text-stone-500 max-w-sm mt-1">
          Click any Python module, configuration, requirement, or test stub in the file tree to inspect its scaffolded code and documentation.
        </p>
      </div>
    );
  }

  const handleCopy = () => {
    if (file.content !== undefined) {
      navigator.clipboard.writeText(file.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const lines = (file.content || '').split('\n');

  return (
    <div className="flex flex-col h-full bg-stone-900 text-stone-100 rounded-xl border border-stone-800 overflow-hidden shadow-lg">
      {/* Code Header Bar */}
      <div className="flex items-center justify-between px-4 py-3 bg-stone-950/80 border-b border-stone-800 font-mono text-xs">
        <div className="flex items-center gap-2 overflow-hidden">
          {file.name.includes('git') ? (
            <Lock className="w-4 h-4 text-amber-400 shrink-0" />
          ) : (
            <Terminal className="w-4 h-4 text-blue-400 shrink-0" />
          )}
          <span className="text-stone-300 truncate font-semibold">{file.path}</span>
          {file.language && (
            <span className="bg-stone-800 text-stone-400 px-2 py-0.5 rounded text-[10px] uppercase font-sans tracking-wider">
              {file.language}
            </span>
          )}
        </div>

        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 px-2.5 py-1 text-xs bg-stone-800 hover:bg-stone-700 text-stone-200 rounded transition-colors"
        >
          {copied ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-emerald-400">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>

      {/* Description / Metadata Banner */}
      {file.description && (
        <div className="bg-stone-800/40 px-4 py-2 text-xs text-stone-400 border-b border-stone-800/60 font-sans">
          💡 <span className="font-medium text-stone-300">{file.description}</span>
        </div>
      )}

      {/* Code Content */}
      <div className="flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed">
        {lines.map((line, idx) => (
          <div key={idx} className="flex hover:bg-stone-800/40 py-0.5 rounded">
            <span className="w-10 text-right pr-4 text-stone-600 select-none shrink-0 font-mono">
              {idx + 1}
            </span>
            <span className="whitespace-pre text-stone-200">{line || ' '}</span>
          </div>
        ))}
      </div>
    </div>
  );
};
