import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import AdmZip from 'adm-zip';
import { describe, expect, it } from 'vitest';
import { USERDATA_PROTECTED_DEFAULTS } from '@pteropack/shared';
import {
  packagePteroext,
  validateExtensionManifest,
} from '../scripts/package-pteroext.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXTENSION_ROOT = path.resolve(__dirname, '..');

describe('extension.json & .pteroext packaging', () => {
  it('validates extension.json metadata, PSR-4 autoload, and config defaults', () => {
    const extensionJson = JSON.parse(
      fs.readFileSync(path.join(EXTENSION_ROOT, 'extension.json'), 'utf8')
    );
    const composerJson = JSON.parse(
      fs.readFileSync(path.join(EXTENSION_ROOT, 'composer.json'), 'utf8')
    );

    const validation = validateExtensionManifest(extensionJson);
    expect(validation.valid).toBe(true);
    expect(extensionJson.id).toBe('pterounpacker');
    expect(extensionJson.provider).toBe(
      'Pteropack\\Pterounpacker\\PterounpackerServiceProvider'
    );
    expect(extensionJson.autoload['Pteropack\\Pterounpacker\\']).toBe('src');
    expect(composerJson.autoload['psr-4']['Pteropack\\Pterounpacker\\']).toBe('src/');

    expect(extensionJson.ui).toMatchObject({
      entry: 'dist/client.js',
      mode: 'native',
      prefix: 'punpack',
    });
    expect(extensionJson.ui.screens[0]).toMatchObject({
      id: 'pterounpacker',
      area: 'server',
      path: 'pteropack',
      permission: 'ext.pterounpacker.view',
    });

    expect(extensionJson.config.max_upload_mb.default).toBe(2048);
    expect(extensionJson.config.egg_id_vanilla.default).toBe(0);
    expect(extensionJson.config.egg_id_forge.default).toBe(0);
    expect(extensionJson.config.egg_id_neoforge.default).toBe(0);
    expect(extensionJson.config.egg_id_fabric.default).toBe(0);
    expect(extensionJson.config.egg_id_quilt.default).toBe(0);
    expect(extensionJson.config.protected_userdata.default).toBe(
      USERDATA_PROTECTED_DEFAULTS.join(',')
    );
  });

  it('packages PHP backend, routes, migrations, and built UI into .pteroext without frontend sources', async () => {
    const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'pteroext-test-'));

    try {
      // Copy extension structure into tempRoot with a synthetic dist/client.js
      for (const file of ['extension.json', 'composer.json']) {
        fs.copyFileSync(path.join(EXTENSION_ROOT, file), path.join(tempRoot, file));
      }
      for (const dir of ['src', 'routes', 'database']) {
        fs.cpSync(path.join(EXTENSION_ROOT, dir), path.join(tempRoot, dir), {
          recursive: true,
        });
      }
      fs.mkdirSync(path.join(tempRoot, 'dist'), { recursive: true });
      fs.writeFileSync(path.join(tempRoot, 'dist', 'client.js'), 'export default {};');
      fs.writeFileSync(path.join(tempRoot, 'dist', 'style.css'), 'body{}');

      const outPath = path.join(tempRoot, 'dist', 'pterounpacker.pteroext');
      const result = await packagePteroext({ rootDir: tempRoot, outputPath: outPath });

      expect(fs.existsSync(result.outputPath)).toBe(true);

      const zip = new AdmZip(result.outputPath);
      const entryNames = zip.getEntries().map((e) => e.entryName);

      expect(entryNames).toContain('extension.json');
      expect(entryNames).toContain('composer.json');
      expect(entryNames).toContain('src/PterounpackerServiceProvider.php');
      expect(entryNames).toContain('src/Services/PpackArchiveService.php');
      expect(entryNames).toContain('src/Services/SoftwareSelectorService.php');
      expect(entryNames).toContain('src/Services/UserdataProtectionService.php');
      expect(entryNames).toContain('src/Services/PpackInstallerService.php');
      expect(entryNames).toContain('routes/server.php');
      expect(entryNames).toContain('routes/admin.php');
      expect(entryNames).toContain(
        'database/migrations/2026_01_01_000001_create_pterounpacker_installations_table.php'
      );
      expect(entryNames).toContain('dist/client.js');
      expect(entryNames).toContain('dist/style.css');

      // Must NOT include frontend TypeScript sources or sdk-shim
      expect(entryNames.some((name) => name.startsWith('src/client/'))).toBe(false);
      expect(entryNames.some((name) => name.startsWith('src/sdk-shim/'))).toBe(false);
    } finally {
      fs.rmSync(tempRoot, { recursive: true, force: true });
    }
  });
});
