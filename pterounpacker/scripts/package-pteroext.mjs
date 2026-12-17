import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import archiver from 'archiver';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = path.resolve(__dirname, '..');

/**
 * Validate required Pterodactyl 2.0 extension.json fields.
 */
export function validateExtensionManifest(manifest) {
  const errors = [];
  if (!manifest || typeof manifest !== 'object') {
    return { valid: false, errors: ['extension.json must be a JSON object'] };
  }

  for (const field of ['id', 'name', 'version', 'provider']) {
    if (typeof manifest[field] !== 'string' || manifest[field].trim() === '') {
      errors.push(`"${field}" must be a non-empty string`);
    }
  }

  if (!manifest.autoload || typeof manifest.autoload !== 'object') {
    errors.push('"autoload" must be an object');
  }

  if (!manifest.requires || typeof manifest.requires !== 'object') {
    errors.push('"requires" must be an object');
  } else {
    for (const reqField of ['panel', 'sdk', 'php']) {
      if (typeof manifest.requires[reqField] !== 'string' || manifest.requires[reqField].trim() === '') {
        errors.push(`"requires.${reqField}" must be a non-empty string`);
      }
    }
  }

  if (!manifest.ui || typeof manifest.ui !== 'object') {
    errors.push('"ui" must be an object');
  } else {
    if (typeof manifest.ui.entry !== 'string' || manifest.ui.entry.trim() === '') {
      errors.push('"ui.entry" must be a non-empty string');
    }
    if (!Array.isArray(manifest.ui.screens) || manifest.ui.screens.length === 0) {
      errors.push('"ui.screens" must be a non-empty array');
    }
  }

  if (!manifest.config || typeof manifest.config !== 'object') {
    errors.push('"config" must be an object');
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}

/**
 * Recursively collect files in a directory, skipping excluded top-level subdirectories.
 */
function collectFiles(baseDir, currentDir = baseDir, skipTopDirs = new Set()) {
  if (!fs.existsSync(currentDir)) {
    return [];
  }

  const results = [];
  const entries = fs.readdirSync(currentDir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(currentDir, entry.name);
    const relFromBase = path.relative(baseDir, fullPath).replace(/\\/g, '/');
    const topDir = relFromBase.split('/')[0];

    if (skipTopDirs.has(topDir)) {
      continue;
    }

    if (entry.isDirectory()) {
      results.push(...collectFiles(baseDir, fullPath, skipTopDirs));
    } else if (entry.isFile()) {
      results.push({ fullPath, relPath: relFromBase });
    }
  }
  return results;
}

/**
 * Build the .pteroext ZIP archive containing the PHP backend, manifest, and built UI bundle.
 */
export async function packagePteroext(options = {}) {
  const rootDir = options.rootDir ?? DEFAULT_ROOT;
  const outputPath =
    options.outputPath ?? path.join(rootDir, 'dist', 'pterounpacker.pteroext');

  const extensionJsonPath = path.join(rootDir, 'extension.json');
  const composerJsonPath = path.join(rootDir, 'composer.json');
  const distDir = path.join(rootDir, 'dist');
  const clientEntryPath = path.join(distDir, 'client.js');

  if (!fs.existsSync(extensionJsonPath)) {
    throw new Error(`Missing extension.json at ${extensionJsonPath}`);
  }
  if (!fs.existsSync(composerJsonPath)) {
    throw new Error(`Missing composer.json at ${composerJsonPath}`);
  }

  const manifest = JSON.parse(fs.readFileSync(extensionJsonPath, 'utf8'));
  const validation = validateExtensionManifest(manifest);
  if (!validation.valid) {
    throw new Error(`Invalid extension.json: ${validation.errors.join('; ')}`);
  }

  if (!fs.existsSync(clientEntryPath)) {
    throw new Error(
      `Built UI bundle missing at ${clientEntryPath}. Run "npm run build" before packaging.`
    );
  }

  fs.mkdirSync(path.dirname(outputPath), { recursive: true });

  const archive = archiver('zip', { zlib: { level: 9 } });
  const output = fs.createWriteStream(outputPath);

  const entries = [];

  await new Promise((resolve, reject) => {
    output.on('close', resolve);
    output.on('error', reject);
    archive.on('error', reject);

    archive.pipe(output);

    archive.file(extensionJsonPath, { name: 'extension.json' });
    entries.push('extension.json');

    archive.file(composerJsonPath, { name: 'composer.json' });
    entries.push('composer.json');

    // Include PHP backend under src/, excluding frontend src/client and src/sdk-shim
    const phpFiles = collectFiles(
      path.join(rootDir, 'src'),
      path.join(rootDir, 'src'),
      new Set(['client', 'sdk-shim'])
    );
    for (const file of phpFiles) {
      const archiveName = `src/${file.relPath}`;
      archive.file(file.fullPath, { name: archiveName });
      entries.push(archiveName);
    }

    for (const dirName of ['routes', 'database']) {
      const dirFiles = collectFiles(path.join(rootDir, dirName));
      for (const file of dirFiles) {
        const archiveName = `${dirName}/${file.relPath}`;
        archive.file(file.fullPath, { name: archiveName });
        entries.push(archiveName);
      }
    }

    // Include built client.js and any CSS files in dist/
    archive.file(clientEntryPath, { name: 'dist/client.js' });
    entries.push('dist/client.js');

    for (const distEntry of fs.readdirSync(distDir, { withFileTypes: true })) {
      if (distEntry.isFile() && distEntry.name.endsWith('.css')) {
        const archiveName = `dist/${distEntry.name}`;
        archive.file(path.join(distDir, distEntry.name), { name: archiveName });
        entries.push(archiveName);
      }
    }

    archive.finalize();
  });

  return {
    outputPath,
    bytes: fs.statSync(outputPath).size,
    entries,
  };
}

const isMain =
  process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isMain) {
  packagePteroext()
    .then((result) => {
      console.log(
        `Packaged ${result.outputPath} (${result.entries.length} entries, ${result.bytes} bytes)`
      );
    })
    .catch((err) => {
      console.error(err instanceof Error ? err.message : String(err));
      process.exitCode = 1;
    });
}
