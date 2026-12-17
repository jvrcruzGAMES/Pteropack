export interface ExtensionManifestValidation {
  valid: boolean;
  errors: string[];
}

export interface PackagePteroextOptions {
  rootDir?: string;
  outputPath?: string;
}

export interface PackagePteroextResult {
  outputPath: string;
  bytes: number;
  entries: string[];
}

export function validateExtensionManifest(manifest: unknown): ExtensionManifestValidation;
export function packagePteroext(options?: PackagePteroextOptions): Promise<PackagePteroextResult>;
