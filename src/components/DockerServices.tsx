import React from 'react';
import { dockerServices } from '../data/projectData';
import { Container, Server, CheckCircle2, HardDrive } from 'lucide-react';

export const DockerServices: React.FC = () => {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-stone-900 dark:text-stone-100 flex items-center gap-2">
            <Container className="w-5 h-5 text-cyan-600" />
            Docker Compose Infrastructure Topology
          </h2>
          <p className="text-xs text-stone-500">
            Defined in <span className="font-mono text-stone-700 dark:text-stone-300">opportunity-iq/docker-compose.yml</span>
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {dockerServices.map((service) => (
          <div
            key={service.name}
            className="bg-white dark:bg-stone-900 border border-stone-200 dark:border-stone-800 rounded-xl p-5 shadow-sm space-y-3"
          >
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-bold text-stone-900 dark:text-stone-100 text-sm flex items-center gap-2">
                  <Server className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
                  {service.name}
                </h3>
                <span className="font-mono text-xs text-stone-500">{service.containerName}</span>
              </div>
              <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 font-medium">
                <CheckCircle2 className="w-3 h-3" />
                Configured
              </span>
            </div>

            <p className="text-xs text-stone-600 dark:text-stone-400 leading-relaxed">
              {service.purpose}
            </p>

            <div className="pt-2 border-t border-stone-100 dark:border-stone-800/80 grid grid-cols-2 gap-2 text-xs font-mono">
              <div>
                <span className="text-stone-400 text-[10px] uppercase block font-sans">Image</span>
                <span className="text-stone-700 dark:text-stone-300">{service.image}</span>
              </div>

              <div>
                <span className="text-stone-400 text-[10px] uppercase block font-sans">Mapped Ports</span>
                <span className="text-cyan-700 dark:text-cyan-300 font-semibold">
                  {service.ports.join(', ')}
                </span>
              </div>
            </div>

            {service.volumes && service.volumes.length > 0 && (
              <div className="text-[11px] font-mono text-stone-500 flex items-center gap-1 pt-1">
                <HardDrive className="w-3 h-3 text-stone-400" />
                <span>Volume: {service.volumes.join(', ')}</span>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
