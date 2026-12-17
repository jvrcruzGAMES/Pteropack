import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileArchive,
  FolderLock,
  History,
  Layers,
  Package,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react';
import { Button, toast, usePermission, useServer } from '@pterodactyl/sdk';
import {
  fetchPpackHistory,
  fetchPpackStatus,
  inspectPpackArchive,
  installPpackArchive,
  type InspectResponse,
  type InstallationRecord,
  type ServerStatusResponse,
} from '../api/ppackApi';
import { matchEggForManifest } from '../logic/softwareMatcher';

type SourceMode = 'upload' | 'server_path';
type InstallPhase = 'idle' | 'inspecting' | 'installing' | 'complete' | 'error';

function formatBytes(bytes: number): string {
  if (bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const exp = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exp;
  return `${value.toFixed(exp === 0 ? 0 : 1)} ${units[exp]}`;
}

export function PterounpackerScreen(): React.JSX.Element {
  const server = useServer();
  const canInstallPerm = usePermission('ext.pterounpacker.install');
  const canDeleteUserdataPerm = usePermission('ext.pterounpacker.delete_userdata');

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [status, setStatus] = useState<ServerStatusResponse | null>(null);
  const [history, setHistory] = useState<InstallationRecord[]>([]);
  const [loadingStatus, setLoadingStatus] = useState(true);

  const [sourceMode, setSourceMode] = useState<SourceMode>('upload');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [serverPath, setServerPath] = useState('');
  const [dragActive, setDragActive] = useState(false);

  const [phase, setPhase] = useState<InstallPhase>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [inspection, setInspection] = useState<InspectResponse | null>(null);

  // Software selector options
  const [installSoftware, setInstallSoftware] = useState(true);
  const [selectedEggId, setSelectedEggId] = useState<number | null>(null);

  // Userdata preservation panel (STRICTLY protected by default)
  const [deleteUserdata, setDeleteUserdata] = useState(false);
  const [selectedUserdataToDelete, setSelectedUserdataToDelete] = useState<string[]>([]);
  const [confirmUserdataDeletion, setConfirmUserdataDeletion] = useState(false);

  const refreshServerData = useCallback(async () => {
    if (!server?.uuid) return;
    setLoadingStatus(true);
    try {
      const [statusRes, historyRes] = await Promise.all([
        fetchPpackStatus(server.uuid),
        fetchPpackHistory(server.uuid),
      ]);
      setStatus(statusRes);
      setHistory(historyRes.data);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to load Pteropack server status.';
      toast.error(msg);
    } finally {
      setLoadingStatus(false);
    }
  }, [server?.uuid]);

  useEffect(() => {
    void refreshServerData();
  }, [refreshServerData]);

  const effectiveCanInstall = status ? status.permissions.canInstall : canInstallPerm;
  const effectiveCanDeleteUserdata = status
    ? status.permissions.canDeleteUserdata
    : canDeleteUserdataPerm;
  const maxUploadMb = status?.config.maxUploadMb ?? 2048;

  const activeSoftwarePlan = useMemo(() => {
    if (!inspection) return null;
    if (selectedEggId && selectedEggId !== inspection.softwarePlan.egg?.id) {
      return matchEggForManifest(
        inspection.manifest,
        inspection.availableEggs,
        {},
        selectedEggId
      );
    }
    return inspection.softwarePlan;
  }, [inspection, selectedEggId]);

  const userdataEntries = useMemo(() => {
    const entries = inspection?.userdataPlan.entries ?? status?.userdataPreview.entries ?? [];
    return entries.filter((entry) => entry.protected && entry.reason.toLowerCase().includes('userdata'));
  }, [inspection, status]);

  const customLevelName =
    inspection?.userdataPlan.customLevelName ?? status?.userdataPreview.customLevelName ?? null;

  const handleFilePick = (file: File | null) => {
    if (!file) return;
    const maxBytes = maxUploadMb * 1024 * 1024;
    if (file.size > maxBytes) {
      const msg = `Archive exceeds maximum upload limit of ${maxUploadMb} MB.`;
      setErrorMessage(msg);
      toast.error(msg);
      return;
    }
    setSelectedFile(file);
    setErrorMessage(null);
    setInspection(null);
    setPhase('idle');
  };

  const handleInspect = async () => {
    if (!server?.uuid) return;
    if (sourceMode === 'upload' && !selectedFile) {
      setErrorMessage('Please select or drop a .ppack file first.');
      return;
    }
    if (sourceMode === 'server_path' && serverPath.trim().length === 0) {
      setErrorMessage('Please enter the path to a .ppack file on the server.');
      return;
    }

    setPhase('inspecting');
    setErrorMessage(null);
    setDeleteUserdata(false);
    setSelectedUserdataToDelete([]);
    setConfirmUserdataDeletion(false);

    try {
      const res = await inspectPpackArchive(server.uuid, {
        file: sourceMode === 'upload' ? selectedFile : null,
        serverPath: sourceMode === 'server_path' ? serverPath.trim() : undefined,
      });
      setInspection(res);
      setSelectedEggId(res.softwarePlan.egg?.id ?? null);
      setPhase('idle');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to inspect .ppack archive.';
      setErrorMessage(msg);
      setPhase('error');
      toast.error(msg);
    }
  };

  const toggleUserdataEntry = (name: string) => {
    setSelectedUserdataToDelete((prev) =>
      prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
    );
  };

  const handleDeleteUserdataToggle = (checked: boolean) => {
    setDeleteUserdata(checked);
    if (!checked) {
      setSelectedUserdataToDelete([]);
      setConfirmUserdataDeletion(false);
    }
  };

  const canSubmitInstall =
    Boolean(inspection) &&
    effectiveCanInstall &&
    phase !== 'installing' &&
    phase !== 'inspecting' &&
    (!deleteUserdata ||
      (effectiveCanDeleteUserdata &&
        selectedUserdataToDelete.length > 0 &&
        confirmUserdataDeletion));

  const handleInstall = async () => {
    if (!server?.uuid || !inspection || !canSubmitInstall) return;

    setPhase('installing');
    setErrorMessage(null);

    try {
      const result = await installPpackArchive(server.uuid, {
        file: sourceMode === 'upload' ? selectedFile : null,
        serverPath: sourceMode === 'server_path' ? serverPath.trim() : undefined,
        installSoftware,
        eggId: installSoftware ? selectedEggId : null,
        deleteUserdata,
        userdataToDelete: deleteUserdata ? selectedUserdataToDelete : [],
      });

      setPhase('complete');
      toast.success(
        `Installed ${result.installation.pack_name} v${result.installation.pack_version} successfully.`
      );
      setDeleteUserdata(false);
      setSelectedUserdataToDelete([]);
      setConfirmUserdataDeletion(false);
      await refreshServerData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Modpack installation failed.';
      setErrorMessage(msg);
      setPhase('error');
      toast.error(msg);
      await refreshServerData();
    }
  };

  return (
    <div className="space-y-6 text-slate-100">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/90 p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-indigo-500/20 text-indigo-300">
            <Package className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Pteropack Modpack Installer</h1>
            <p className="text-sm text-slate-400">
              Install <code className="text-indigo-300">.ppack</code> archives with automatic
              Minecraft software matching and default userdata protection.
            </p>
          </div>
        </div>

        <Button
          variant="ghost"
          size="sm"
          onClick={() => void refreshServerData()}
          disabled={loadingStatus}
        >
          <RefreshCw className={`h-4 w-4 ${loadingStatus ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </div>

      {/* Currently Installed Pack */}
      {status?.installedPack && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="h-5 w-5 text-indigo-400" />
            <div>
              <div className="text-sm font-medium">
                Active Modpack: <span className="font-semibold">{status.installedPack.pack.name}</span>{' '}
                <span className="text-slate-400">v{status.installedPack.pack.version}</span>
              </div>
              <div className="text-xs text-slate-400">
                Minecraft {status.installedPack.runtime.minecraftVersion} •{' '}
                {status.installedPack.runtime.modLoader.type}
                {status.installedPack.runtime.modLoader.version
                  ? ` ${status.installedPack.runtime.modLoader.version}`
                  : ''}{' '}
                • Java {status.installedPack.runtime.java.recommendedMajorVersion}
              </div>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            Userdata Protected
          </span>
        </div>
      )}

      {/* Step 1: Select or Upload .ppack */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold">1. Select .ppack Archive</h2>
          <div className="inline-flex rounded-lg border border-slate-700 bg-slate-950 p-1 text-xs">
            <button
              type="button"
              onClick={() => {
                setSourceMode('upload');
                setErrorMessage(null);
              }}
              className={`rounded-md px-3 py-1.5 font-medium transition-colors cursor-pointer ${
                sourceMode === 'upload'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Upload .ppack
            </button>
            <button
              type="button"
              onClick={() => {
                setSourceMode('server_path');
                setErrorMessage(null);
              }}
              className={`rounded-md px-3 py-1.5 font-medium transition-colors cursor-pointer ${
                sourceMode === 'server_path'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Path on Server
            </button>
          </div>
        </div>

        {sourceMode === 'upload' ? (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const file = e.dataTransfer.files?.[0] ?? null;
              handleFilePick(file);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
              dragActive
                ? 'border-indigo-400 bg-indigo-500/10'
                : 'border-slate-700 bg-slate-950/60 hover:border-slate-500'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".ppack,.zip"
              className="hidden"
              onChange={(e) => handleFilePick(e.target.files?.[0] ?? null)}
            />
            <Upload className="mb-3 h-8 w-8 text-indigo-400" />
            {selectedFile ? (
              <div className="space-y-1">
                <p className="text-sm font-medium text-slate-100">{selectedFile.name}</p>
                <p className="text-xs text-slate-400">{formatBytes(selectedFile.size)} • Ready to inspect</p>
              </div>
            ) : (
              <div className="space-y-1">
                <p className="text-sm font-medium text-slate-200">
                  Drag &amp; drop your <span className="text-indigo-300">.ppack</span> file here, or
                  click to browse
                </p>
                <p className="text-xs text-slate-500">Maximum upload size: {maxUploadMb} MB</p>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            <label className="block text-xs font-medium text-slate-300">
              Archive Path Relative to Server Root
            </label>
            <input
              type="text"
              value={serverPath}
              onChange={(e) => {
                setServerPath(e.target.value);
                setInspection(null);
              }}
              placeholder="e.g. uploads/my-modpack-1.0.0.ppack"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        )}

        <div className="flex items-center justify-end gap-3">
          <Button
            variant="secondary"
            onClick={() => void handleInspect()}
            loading={phase === 'inspecting'}
            disabled={
              phase === 'installing' ||
              (sourceMode === 'upload' ? !selectedFile : serverPath.trim().length === 0)
            }
          >
            <FileArchive className="h-4 w-4" />
            Inspect Archive
          </Button>
        </div>

        {errorMessage && (
          <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
        )}
      </section>

      {/* Step 2: Manifest & Software Selector Review */}
      {inspection && activeSoftwarePlan && (
        <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 space-y-5">
          <h2 className="text-base font-semibold">2. Manifest &amp; Server Software Review</h2>

          <div className="flex flex-wrap items-start gap-4 rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            {inspection.iconDataUri ? (
              <img
                src={inspection.iconDataUri}
                alt={inspection.manifest.pack.name}
                className="h-16 w-16 rounded-lg border border-slate-700 object-cover"
              />
            ) : (
              <div className="flex h-16 w-16 items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-indigo-300">
                <Package className="h-8 w-8" />
              </div>
            )}

            <div className="flex-1 min-w-[220px] space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold">{inspection.manifest.pack.name}</h3>
                <span className="rounded bg-indigo-500/20 px-2 py-0.5 text-xs font-medium text-indigo-300">
                  v{inspection.manifest.pack.version}
                </span>
                {inspection.manifest.pack.author && (
                  <span className="text-xs text-slate-400">
                    by {inspection.manifest.pack.author}
                  </span>
                )}
              </div>
              {inspection.manifest.pack.description && (
                <p className="text-xs text-slate-400">{inspection.manifest.pack.description}</p>
              )}

              <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-300">
                <span className="inline-flex items-center gap-1 rounded bg-slate-900 px-2 py-1">
                  <Layers className="h-3.5 w-3.5 text-indigo-400" />
                  MC {inspection.manifest.runtime.minecraftVersion} •{' '}
                  {inspection.manifest.runtime.modLoader.type}
                  {inspection.manifest.runtime.modLoader.version
                    ? ` ${inspection.manifest.runtime.modLoader.version}`
                    : ''}
                </span>
                <span className="inline-flex items-center gap-1 rounded bg-slate-900 px-2 py-1">
                  <Cpu className="h-3.5 w-3.5 text-amber-400" />
                  Java {activeSoftwarePlan.javaMajorVersion}
                  {inspection.manifest.runtime.memory?.recommendedMb
                    ? ` • ${inspection.manifest.runtime.memory.recommendedMb} MB RAM`
                    : ''}
                </span>
                <span className="rounded bg-slate-900 px-2 py-1">
                  {inspection.manifest.contents.modCount} mods •{' '}
                  {inspection.archiveStats.entryCount} entries (
                  {formatBytes(inspection.archiveStats.totalUncompressedBytes)})
                </span>
              </div>
            </div>
          </div>

          {inspection.archiveStats.strippedServerSoftwareEntries.length > 0 && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              Stripped {inspection.archiveStats.strippedServerSoftwareEntries.length} bundled server
              software entries from the modpack payload (handled by Pterodactyl Egg instead):{' '}
              <span className="font-mono">
                {inspection.archiveStats.strippedServerSoftwareEntries.slice(0, 6).join(', ')}
                {inspection.archiveStats.strippedServerSoftwareEntries.length > 6 ? '…' : ''}
              </span>
            </div>
          )}

          {/* Software Selector Controls */}
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-3">
            <label className="flex items-center gap-2.5 text-sm font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={installSoftware}
                onChange={(e) => setInstallSoftware(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-500"
              />
              <span>
                Install &amp; configure Pterodactyl server software before copying modpack files
              </span>
            </label>

            {installSoftware && (
              <div className="grid gap-4 md:grid-cols-2 pt-2">
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-slate-400">
                    Target Pterodactyl Egg ({activeSoftwarePlan.matchMethod})
                  </label>
                  <select
                    value={selectedEggId ?? ''}
                    onChange={(e) =>
                      setSelectedEggId(e.target.value ? Number(e.target.value) : null)
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="">-- Select an Egg --</option>
                    {inspection.availableEggs.map((egg) => (
                      <option key={egg.id} value={egg.id}>
                        {egg.nestName ? `${egg.nestName} / ` : ''}
                        {egg.name} (#{egg.id})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-slate-400">
                    Docker Image &amp; Startup Variables
                  </label>
                  <div className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-mono text-slate-300 space-y-1">
                    <div>image: {activeSoftwarePlan.dockerImage}</div>
                    <div className="text-slate-400">
                      {Object.entries(activeSoftwarePlan.desiredEnvironment)
                        .map(([k, v]) => `${k}=${v}`)
                        .join(' • ')}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {activeSoftwarePlan.warnings.length > 0 && (
              <div className="text-xs text-amber-300">
                {activeSoftwarePlan.warnings.join(' ')}
              </div>
            )}
          </div>
        </section>
      )}

      {/* Step 3: Userdata Preservation Panel */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <FolderLock className="h-5 w-5 text-emerald-400" />
            <h2 className="text-base font-semibold">3. Userdata Preservation</h2>
          </div>

          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-semibold text-emerald-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            Protected by default
          </span>
        </div>

        <p className="text-xs text-slate-400">
          World saves, player lists, bans, and <code className="text-slate-200">server.properties</code>{' '}
          are always preserved during installation unless you explicitly opt in below.
          {customLevelName && (
            <span className="ml-1 text-emerald-300">
              Detected custom <code className="font-mono">level-name={customLevelName}</code> —
              protected automatically.
            </span>
          )}
        </p>

        {/* List of kept userdata entries */}
        <div className="flex flex-wrap gap-2">
          {(userdataEntries.length > 0
            ? userdataEntries.map((e) => e.name)
            : status?.userdataPreview.protectedNames ?? []
          ).map((name) => {
            const markedForDeletion = deleteUserdata && selectedUserdataToDelete.includes(name);
            return (
              <span
                key={name}
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-mono ${
                  markedForDeletion
                    ? 'border-rose-500/50 bg-rose-500/15 text-rose-200 line-through'
                    : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
                }`}
              >
                {markedForDeletion ? (
                  <Trash2 className="h-3 w-3 text-rose-400" />
                ) : (
                  <ShieldCheck className="h-3 w-3 text-emerald-400" />
                )}
                {name}
              </span>
            );
          })}
        </div>

        {/* Opt-in deletion toggle (ALWAYS unchecked by default) */}
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-3">
          <label
            className={`flex items-center gap-2.5 text-sm font-medium ${
              effectiveCanDeleteUserdata ? 'cursor-pointer text-slate-200' : 'cursor-not-allowed text-slate-500'
            }`}
          >
            <input
              type="checkbox"
              checked={deleteUserdata}
              disabled={!effectiveCanDeleteUserdata}
              onChange={(e) => handleDeleteUserdataToggle(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-rose-500"
            />
            <span>Delete userdata folders during installation</span>
            {!effectiveCanDeleteUserdata && (
              <span className="text-xs font-normal text-slate-500">
                (Requires <code className="font-mono">ext.pterounpacker.delete_userdata</code>)
              </span>
            )}
          </label>

          {deleteUserdata && effectiveCanDeleteUserdata && (
            <div className="space-y-3 border-t border-rose-500/30 pt-3">
              <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <div>
                  <strong>Warning:</strong> Selected world/userdata files will be permanently deleted
                  before the new modpack is extracted. Unselected entries remain preserved.
                </div>
              </div>

              {userdataEntries.length > 0 ? (
                <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-3">
                  {userdataEntries.map((entry) => (
                    <label
                      key={entry.name}
                      className="flex items-center gap-2 rounded border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-mono cursor-pointer hover:border-rose-500/40"
                    >
                      <input
                        type="checkbox"
                        checked={selectedUserdataToDelete.includes(entry.name)}
                        onChange={() => toggleUserdataEntry(entry.name)}
                        className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-950 text-rose-500"
                      />
                      <span>{entry.name}</span>
                    </label>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-400">
                  No existing userdata entries were found on the server root.
                </p>
              )}

              <label className="flex items-center gap-2 text-xs font-medium text-rose-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmUserdataDeletion}
                  onChange={(e) => setConfirmUserdataDeletion(e.target.checked)}
                  className="h-4 w-4 rounded border-rose-500/50 bg-slate-950 text-rose-500"
                />
                <span>
                  I understand that the selected userdata entries will be permanently deleted.
                </span>
              </label>
            </div>
          )}
        </div>

        {/* Install Action & Progress */}
        {inspection && (
          <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
            <div className="text-xs text-slate-400">
              {phase === 'installing' && 'Stopping server, configuring software, and unpacking modpack…'}
              {phase === 'complete' && 'Installation finished cleanly.'}
              {phase === 'idle' &&
                (deleteUserdata
                  ? `Ready to install (${selectedUserdataToDelete.length} userdata entries marked for deletion).`
                  : 'Ready to install with all userdata preserved.')}
            </div>

            <Button
              variant={deleteUserdata ? 'danger' : 'primary'}
              onClick={() => void handleInstall()}
              loading={phase === 'installing'}
              disabled={!canSubmitInstall}
            >
              {deleteUserdata ? 'Install Modpack & Delete Selected Userdata' : 'Install Modpack'}
            </Button>
          </div>
        )}
      </section>

      {/* Step 4: Installation History Table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <History className="h-5 w-5 text-indigo-400" />
          <h2 className="text-base font-semibold">Installation History</h2>
        </div>

        {history.length === 0 ? (
          <p className="text-sm text-slate-400">No .ppack installations recorded for this server yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4 font-medium">Modpack</th>
                  <th className="py-2 pr-4 font-medium">Runtime</th>
                  <th className="py-2 pr-4 font-medium">Files</th>
                  <th className="py-2 pr-4 font-medium">Userdata</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 font-medium">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {history.map((row) => (
                  <tr key={row.id} className="text-slate-200">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium">{row.pack_name}</div>
                      <div className="text-slate-400">v{row.pack_version}</div>
                    </td>
                    <td className="py-2.5 pr-4">
                      MC {row.minecraft_version} • {row.mod_loader_type}
                      {row.mod_loader_version ? ` ${row.mod_loader_version}` : ''} (Java{' '}
                      {row.java_major_version})
                    </td>
                    <td className="py-2.5 pr-4">
                      {row.file_count} ({formatBytes(row.total_bytes)})
                    </td>
                    <td className="py-2.5 pr-4">
                      {row.delete_userdata && (row.deleted_userdata_entries?.length ?? 0) > 0 ? (
                        <span className="text-rose-300">
                          Deleted {row.deleted_userdata_entries?.length}
                        </span>
                      ) : (
                        <span className="text-emerald-300">Preserved</span>
                      )}
                    </td>
                    <td className="py-2.5 pr-4">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          row.status === 'completed'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : row.status === 'failed'
                              ? 'bg-rose-500/15 text-rose-300'
                              : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {row.status}
                      </span>
                    </td>
                    <td className="py-2.5 text-slate-400">
                      {new Date(row.installed_at ?? row.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
