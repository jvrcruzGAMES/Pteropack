export type ModLoaderType = 'vanilla' | 'forge' | 'neoforge' | 'fabric' | 'quilt';

export interface PpackSourceMetadata {
  launcher: 'curseforge' | 'custom';
  instanceGuid?: string;
  projectId?: number;
  fileId?: number;
}

export interface PpackPackMetadata {
  name: string;
  slug: string;
  version: string;
  author?: string;
  description?: string;
  websiteUrl?: string;
  icon?: string;
  iconUrl?: string;
  source?: PpackSourceMetadata;
}

export interface PpackRuntimeMetadata {
  minecraftVersion: string;
  modLoader: {
    type: ModLoaderType;
    version: string | null;
    rawId?: string | null;
  };
  java: {
    recommendedMajorVersion: number;
  };
  memory?: {
    recommendedMb?: number;
  };
}

export interface PpackContentsMetadata {
  rootPrefix: 'modpack/';
  fileCount: number;
  totalBytes: number;
  modCount: number;
  includedTopLevel: string[];
  excludedPatterns: string[];
  contentSha256?: string;
}

export interface PpackManifest {
  formatVersion: 1;
  pack: PpackPackMetadata;
  runtime: PpackRuntimeMetadata;
  contents: PpackContentsMetadata;
  userdata: {
    protectedDefaults: string[];
  };
  createdAt: string;
  createdBy: {
    tool: string;
    version: string;
  };
}

export interface ProfileIconInfo {
  source: 'local-profile-image' | 'local-file' | 'remote-thumbnail' | 'none';
  localPath?: string;
  remoteUrl?: string;
}

export interface CurseForgeProfileSummary {
  id: string;
  name: string;
  slug: string;
  instancePath: string;
  gameRootPath: string;
  version: string;
  author?: string;
  websiteUrl?: string;
  minecraftVersion: string;
  modLoader: {
    type: ModLoaderType;
    version: string | null;
    rawId?: string | null;
  };
  recommendedJavaMajorVersion: number;
  recommendedMb?: number;
  modCount: number;
  estimatedPackBytes: number;
  topLevelEntries: string[];
  icon: ProfileIconInfo;
  source: PpackSourceMetadata;
}

export type ExclusionCategory = 'server-software' | 'launcher-client' | 'userdata' | 'custom';

export interface ExclusionRule {
  pattern: string;
  category: ExclusionCategory;
  reason: string;
  locked: boolean;
}

export interface ExclusionDecision {
  excluded: boolean;
  reason?: string;
  category?: ExclusionCategory;
  locked?: boolean;
}

export interface PackOptions {
  profileId: string;
  outputPath?: string;
  packName?: string;
  packVersion?: string;
  author?: string;
  description?: string;
  recommendedMb?: number;
  extraExcludes?: string[];
  forceInclude?: string[];
  embedIcon?: boolean;
}

export interface PackProgressEvent {
  jobId: string;
  phase: 'scanning' | 'packing' | 'finalizing' | 'complete' | 'error';
  processedFiles: number;
  totalFiles: number;
  processedBytes: number;
  totalBytes: number;
  currentFile?: string;
  outputPath?: string;
  manifest?: PpackManifest;
  error?: string;
}

export interface UserdataEntry {
  name: string;
  isDirectory: boolean;
  size: number;
  protected: boolean;
  selectedForDeletion: boolean;
  reason: string;
}

export interface UserdataProtectionPlan {
  deleteUserdata: boolean;
  keptUserdata: string[];
  toDeleteUserdata: string[];
  toDeleteModpackManaged: string[];
  preservedServerRuntime: string[];
}
