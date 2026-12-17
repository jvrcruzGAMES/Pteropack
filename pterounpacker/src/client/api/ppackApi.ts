import type { PpackManifest } from '@pteropack/shared';
import type { PterodactylEggSummary, SoftwareMatchPlan } from '../logic/softwareMatcher';
import type { DetailedUserdataPlan } from '../logic/userdataPlanner';

export interface InstalledMarker {
  formatVersion: number;
  pack: PpackManifest['pack'];
  runtime: PpackManifest['runtime'];
  installedAt: string;
  eggId?: number | null;
  softwareInstalled?: boolean;
  keptUserdata?: string[];
  deletedUserdata?: string[];
  strippedServerSoftwareEntries?: string[];
}

export interface InstallationRecord {
  id: number;
  server_id: number;
  pack_name: string;
  pack_slug: string;
  pack_version: string;
  minecraft_version: string;
  mod_loader_type: string;
  mod_loader_version: string | null;
  java_major_version: number;
  egg_id: number | null;
  software_installed: boolean;
  delete_userdata: boolean;
  deleted_userdata_entries: string[] | null;
  kept_userdata_entries: string[] | null;
  file_count: number;
  total_bytes: number;
  status: 'installing' | 'completed' | 'failed';
  error_message: string | null;
  installed_at: string | null;
  created_at: string;
}

export interface ServerStatusResponse {
  installedPack: InstalledMarker | null;
  latestInstallation: InstallationRecord | null;
  userdataPreview: DetailedUserdataPlan;
  permissions: {
    canView: boolean;
    canInstall: boolean;
    canDeleteUserdata: boolean;
  };
  config: {
    maxUploadMb: number;
  };
}

export interface InspectResponse {
  manifest: PpackManifest;
  iconDataUri: string | null;
  archiveStats: {
    entryCount: number;
    totalUncompressedBytes: number;
    includedTopLevel: string[];
    strippedServerSoftwareEntries: string[];
  };
  softwarePlan: SoftwareMatchPlan;
  availableEggs: PterodactylEggSummary[];
  userdataPlan: DetailedUserdataPlan;
}

export interface InstallResponse {
  installation: InstallationRecord;
  softwarePlan: SoftwareMatchPlan | null;
  userdataPlan: DetailedUserdataPlan;
  strippedServerSoftwareEntries: string[];
}

function getXsrfToken(): string | null {
  if (typeof document === 'undefined') {
    return null;
  }
  const match = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const xsrf = getXsrfToken();
  const headers = new Headers(init?.headers ?? {});
  headers.set('Accept', 'application/json');
  if (xsrf) {
    headers.set('X-XSRF-TOKEN', xsrf);
  }

  const response = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      (payload && typeof payload.message === 'string' && payload.message) ||
      (payload?.errors &&
        Object.values(payload.errors as Record<string, string[]>)
          .flat()
          .join('; ')) ||
      `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return payload as T;
}

function baseUrl(serverUuid: string): string {
  return `/api/client/servers/${encodeURIComponent(serverUuid)}/extensions/pterounpacker`;
}

export function fetchPpackStatus(serverUuid: string): Promise<ServerStatusResponse> {
  return requestJson<ServerStatusResponse>(`${baseUrl(serverUuid)}/status`);
}

export function fetchPpackHistory(serverUuid: string): Promise<{ data: InstallationRecord[] }> {
  return requestJson<{ data: InstallationRecord[] }>(`${baseUrl(serverUuid)}/history`);
}

export function inspectPpackArchive(
  serverUuid: string,
  source: { file?: File | null; serverPath?: string }
): Promise<InspectResponse> {
  const form = new FormData();
  if (source.file) {
    form.append('archive', source.file);
  } else if (source.serverPath) {
    form.append('server_path', source.serverPath);
  }

  return requestJson<InspectResponse>(`${baseUrl(serverUuid)}/inspect`, {
    method: 'POST',
    body: form,
  });
}

export function installPpackArchive(
  serverUuid: string,
  params: {
    file?: File | null;
    serverPath?: string;
    installSoftware: boolean;
    eggId?: number | null;
    deleteUserdata: boolean;
    userdataToDelete: string[];
  }
): Promise<InstallResponse> {
  const form = new FormData();
  if (params.file) {
    form.append('archive', params.file);
  } else if (params.serverPath) {
    form.append('server_path', params.serverPath);
  }

  form.append('install_software', params.installSoftware ? '1' : '0');
  if (params.eggId && params.eggId > 0) {
    form.append('egg_id', String(params.eggId));
  }
  form.append('delete_userdata', params.deleteUserdata ? '1' : '0');

  if (params.deleteUserdata) {
    for (const entry of params.userdataToDelete) {
      form.append('userdata_to_delete[]', entry);
    }
  }

  return requestJson<InstallResponse>(`${baseUrl(serverUuid)}/install`, {
    method: 'POST',
    body: form,
  });
}
