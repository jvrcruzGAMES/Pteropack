import React, { useEffect, useState } from 'react';
import { Package, ShieldCheck, Cpu, Layers } from 'lucide-react';
import { useServer } from '@pterodactyl/sdk';
import { fetchPpackStatus, type InstalledMarker } from '../api/ppackApi';

export function InstalledPackBanner(): React.JSX.Element | null {
  const server = useServer();
  const [installed, setInstalled] = useState<InstalledMarker | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!server?.uuid) {
      return undefined;
    }

    fetchPpackStatus(server.uuid)
      .then((res) => {
        if (!cancelled) {
          setInstalled(res.installedPack);
        }
      })
      .catch(() => {
        // Silent fallback on console banner if endpoint unavailable or unauthorized
      });

    return () => {
      cancelled = true;
    };
  }, [server?.uuid]);

  if (!installed) {
    return null;
  }

  const loaderLabel = installed.runtime.modLoader.version
    ? `${installed.runtime.modLoader.type} ${installed.runtime.modLoader.version}`
    : installed.runtime.modLoader.type;

  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-indigo-500/30 bg-slate-900/90 px-4 py-3 text-slate-100 shadow-sm">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-indigo-500/20 text-indigo-300">
          <Package className="h-5 w-5" />
        </div>
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold">
            <span>{installed.pack.name}</span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-xs font-normal text-slate-300">
              v{installed.pack.version}
            </span>
          </div>
          <div className="mt-0.5 flex flex-wrap items-center gap-3 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1">
              <Layers className="h-3.5 w-3.5 text-indigo-400" />
              MC {installed.runtime.minecraftVersion} ({loaderLabel})
            </span>
            <span className="inline-flex items-center gap-1">
              <Cpu className="h-3.5 w-3.5 text-amber-400" />
              Java {installed.runtime.java.recommendedMajorVersion}
            </span>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
        <ShieldCheck className="h-3.5 w-3.5" />
        <span>
          {installed.keptUserdata && installed.keptUserdata.length > 0
            ? `${installed.keptUserdata.length} userdata entries preserved`
            : 'Pteropack managed'}
        </span>
      </div>
    </div>
  );
}
