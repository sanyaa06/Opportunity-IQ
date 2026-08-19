import React, { useState } from 'react';
import { envVariables } from '../data/projectData';
import { KeyRound, Check, Copy } from 'lucide-react';

export const EnvironmentView: React.FC = () => {
  const [copied, setCopied] = useState<boolean>(false);

  const rawEnvContent = envVariables.map((v) => `# ${v.description}\n${v.key}="${v.defaultValue}"`).join('\n\n');

  const handleCopyEnv = () => {
    navigator.clipboard.writeText(rawEnvContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const categories = Array.from(new Set(envVariables.map((v) => v.category)));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-stone-900 dark:text-stone-100 flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-amber-600" />
            Environment Variables & Secret Template
          </h2>
          <p className="text-xs text-stone-500">
            Defined in <span className="font-mono text-stone-700 dark:text-stone-300">opportunity-iq/.env.example</span>
          </p>
        </div>

        <button
          onClick={handleCopyEnv}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-stone-900 hover:bg-stone-800 text-stone-100 rounded-lg text-xs font-mono transition-colors"
        >
          {copied ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-emerald-400">Copied .env</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5" />
              <span>Copy .env Template</span>
            </>
          )}
        </button>
      </div>

      <div className="space-y-4">
        {categories.map((category) => (
          <div key={category} className="bg-white dark:bg-stone-900 border border-stone-200 dark:border-stone-800 rounded-xl p-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-stone-500 dark:text-stone-400 mb-3 font-sans">
              {category} Configuration
            </h3>

            <div className="space-y-2 font-mono text-xs">
              {envVariables
                .filter((v) => v.category === category)
                .map((v) => (
                  <div
                    key={v.key}
                    className="flex flex-col sm:flex-row sm:items-center justify-between p-2.5 rounded-lg bg-stone-50 dark:bg-stone-800/50 border border-stone-200/60 dark:border-stone-700/60 gap-2"
                  >
                    <div>
                      <span className="font-bold text-stone-800 dark:text-stone-200">{v.key}</span>
                      <span className="text-[11px] text-stone-500 block font-sans">{v.description}</span>
                    </div>

                    <div className="bg-stone-200/70 dark:bg-stone-950 px-2.5 py-1 rounded text-stone-700 dark:text-stone-300 max-w-xs truncate font-mono text-xs">
                      {v.defaultValue}
                    </div>
                  </div>
                ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
