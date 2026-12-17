# Pteropack

Pteropack is a two-part toolkit for turning local CurseForge Minecraft modpack instances into portable `.ppack` archives and installing them cleanly onto **Pterodactyl 2.0** servers with automatic server software provisioning and userdata preservation.

## Architecture

```mermaid
flowchart LR
    CF["CurseForge Instances<br/>(minecraftinstance.json, mods/, config/, kubejs/)"]
    Packer["Pteropacker (.exe)<br/>(Python + PyQt6-Fluent-Widgets + PyInstaller)"]
    Archive[".ppack Archive<br/>(manifest.json, icon.*, modpack/*)"]
    Unpacker["Pterounpacker (.pteroext)<br/>(Laravel/PHP Backend + Pterodactyl 2.0 Native UI)"]
    Wings["Pterodactyl Wings Server<br/>(Egg software + modpack/* + preserved userdata)"]

    CF -->|"Read-only scan & filter"| Packer
    Packer -->|"Build ZIP"| Archive
    Archive -->|"Upload or server path"| Unpacker
    Unpacker -->|"1. Match Egg & reinstall software<br/>2. Preserve userdata by default<br/>3. Extract modpack/*"| Wings
```

### Repository Components

| Path | Component | Purpose |
| --- | --- | --- |
| `spec/` | `.ppack` JSON Schema | Canonical manifest specification ([`spec/ppack-manifest.schema.json`](spec/ppack-manifest.schema.json)) |
| `packages/shared` | `@pteropack/shared` | Shared `.ppack` TypeScript types, manifest validator, exclusion rules, Java recommendations, slug helpers |
| `pteropacker` | `Pteropacker` (Python + PyQt6) | Self-contained Windows desktop app (`Pteropacker.exe`) and CLI using PyQt6, `PyQt6-Fluent-Widgets`, and PyInstaller |
| `pterounpacker` | `@pteropack/pterounpacker` | Native Pterodactyl 2.0 extension (`pterounpacker.pteroext`) with Laravel/PHP backend and React extension UI |

---

## `.ppack` Archive Format

A `.ppack` file is a standard ZIP archive validated against [`spec/ppack-manifest.schema.json`](spec/ppack-manifest.schema.json):

```text
my-modpack-1.0.0.ppack
├── manifest.json          # Required pack, runtime, contents, and userdata metadata (formatVersion: 1)
├── icon.<ext>             # Optional embedded pack icon (png, jpg, jpeg, webp)
└── modpack/               # Required root prefix containing only modpack-owned files
    ├── mods/
    ├── config/
    ├── defaultconfigs/
    └── kubejs/
```

### Default Exclusion & Protection Rules

- **Server software & runtime (always locked/excluded, never packed):**
  `libraries/**`, `versions/**`, `jre/**`, `runtime/**`, `bundler/**`, `cache/**`, root `*.jar`, `run.sh`, `run.bat`, `start.sh`, `start.bat`, `user_jvm_args.txt`.
- **Userdata & world saves (excluded from `.ppack`, preserved by default on target server):**
  `world`, `world_nether`, `world_the_end`, `saves`, `backups`, `server.properties`, `ops.json`, `whitelist.json`, `banned-players.json`, `banned-ips.json`, `usercache.json`, `eula.txt`.
- **Launcher metadata & client-only directories:**
  `minecraftinstance.json`, `manifest.json`, `modlist.html`, `launcher_profiles.json`, `icon.*`, `options*.txt`, `servers.dat*`, `command_history.txt`, `.mixin.out/**`, `logs/**`, `crash-reports/**`, `downloads/**`, `resourcepacks/**`, `shaderpacks/**`, `screenshots/**`, `dynamic-resource-pack-cache/**`, `journeymap/**`, `local/**`, `patchouli_data.json`, `ponders_watched*.json`, `observable_announce`.

---

## Pteropacker (Self-Contained Desktop App)

Pteropacker is distributed as a single self-contained Windows executable (`pteropacker/dist/Pteropacker.exe`) built with PyInstaller and PyQt6-Fluent-Widgets — **no external Python or Node.js runtime is required** to run it. It operates strictly **read-only** against your CurseForge directory and never modifies original instances.

### Features

- **Customizable CurseForge Directory:** Automatically defaults to `~/curseforge/minecraft/Instances` (or `~/Documents/curseforge/minecraft/Instances` on macOS if present) and resolves CurseForge root, `minecraft`, or `Instances` paths. Change or reset the directory directly from the Profiles bar or Settings.
- **Profile Grid with Icons & Loader Badges:** Displays discovered modpack instances with local or cached CurseForge artwork, mod loader badges (`NeoForge`, `Forge`, `Fabric`, `Quilt`, `Vanilla`), Minecraft version, mod count, and search/loader filtering.
- **Pack Builder with Interactive Exclusion Preview:** Edit pack metadata (`name`, `version`, `author`, `description`, recommended RAM, and icon embedding), inspect top-level directories/files in an interactive table, toggle non-locked entries on/off, add custom exclude/force-include glob patterns, and track archive creation progress with cancellation support. Locked server-software entries remain excluded even if force-included.
- **`.ppack` Inspector:** Drag-and-drop or browse any `.ppack` archive to validate `manifest.json` against the `.ppack` specification, preview the embedded icon, check runtime/Java recommendations, and inspect included `modpack/*` entries.
- **Settings:** Configure default CurseForge and export directories (exports default to `~/.pteropack/exports`), switch between **Dark**, **Light**, and **System** Fluent themes, and set default icon embedding. Preferences are persisted to `~/.pteropack/config.json` (or `PTEROPACK_CONFIG_PATH`).

### CLI Flags

`Pteropacker.exe` (or `python -m pteropacker.main`) also supports headless CLI automation:

```powershell
# Scan default CurseForge Instances directory and write JSON output
.\pteropacker\dist\Pteropacker.exe --scan --output-json scan.json

# Scan a custom CurseForge / Instances directory
.\pteropacker\dist\Pteropacker.exe --scan --dir "C:\path\to\CurseForge\Instances" --output-json scan.json

# Pack a profile by name, slug, or ID into a .ppack archive
.\pteropacker\dist\Pteropacker.exe --pack "All The Mods 10" --dir "C:\path\to\Instances" -o .\exports\atm10.ppack --output-json pack.json

# Pack without embedding the pack icon
.\pteropacker\dist\Pteropacker.exe --pack my-pack --no-icon -o .\exports\my-pack.ppack

# Validate and inspect an existing .ppack archive
.\pteropacker\dist\Pteropacker.exe --inspect .\exports\atm10.ppack --output-json inspect.json

# Construct MainWindow offscreen, verify interfaces/icons, and emit a JSON smoke-test report
$env:QT_QPA_PLATFORM = "offscreen"
.\pteropacker\dist\Pteropacker.exe --smoke-test smoke.json
```

### Building `Pteropacker.exe` from Source

Requires Python `>= 3.12` with `pteropacker` dependencies (`PyQt6`, `PyQt6-Fluent-Widgets`) and dev tools (`pytest`, `jsonschema`, `pyinstaller`) installed in `pteropacker/.venv`:

```powershell
# Build single-file pteropacker/dist/Pteropacker.exe via PyInstaller
pteropacker\.venv\Scripts\python.exe pteropacker\scripts\build_exe.py
```

Or via the root npm script:

```powershell
npm run build:packer
```

---

## Pterounpacker (Pterodactyl 2.0 Extension)

Pterounpacker is a native Pterodactyl 2.0 extension (`id: pterounpacker`) that lets authorized server users inspect and install `.ppack` archives from the **Pteropack** server tab (`/server/:id/pteropack`), while displaying an installed-pack summary banner on the server console.

### Build `.pteroext` Package

```bash
npm run build
npm run package:unpacker
```

This produces `pterounpacker/dist/pterounpacker.pteroext`, containing `extension.json`, `composer.json`, the PHP service provider/controllers/services/routes/migrations, and the compiled `dist/client.js` + `dist/pterounpacker.css` (excluding frontend TypeScript source and SDK shim files).

### Install onto Pterodactyl 2.0

1. Upload `pterounpacker/dist/pterounpacker.pteroext` in **Admin → Extensions**, or install via Artisan on the panel host:

   ```bash
   php artisan p:extension:install /path/to/pterounpacker.pteroext --enable
   ```

2. Run migrations if not executed automatically by the panel installer (creates `pterounpacker_installations`).
3. Configure extension settings in **Admin → Extensions → Pterounpacker**:
   - `max_upload_mb` (default: `2048`)
   - `egg_id_vanilla`, `egg_id_forge`, `egg_id_neoforge`, `egg_id_fabric`, `egg_id_quilt` (`0` for automatic egg matching by name/tag)
   - `protected_userdata` (comma-separated defaults preserved during installation)

### Installation Workflow on a Server

1. **Inspect:** Upload a `.ppack` file or specify an archive already on the server. `PpackArchiveService` validates `manifest.json`, rejects path traversal, and rejects archives containing prohibited server software.
2. **Server Software Selection (before unpacking):** `SoftwareSelectorService` matches the `.ppack` loader (`vanilla`, `forge`, `neoforge`, `fabric`, `quilt`) to a Pterodactyl Egg (using configured Egg ID overrides or auto-detection), computes the appropriate startup/egg variables (`MINECRAFT_VERSION`, `FORGE_VERSION`/`NEOFORGE_VERSION`, `FABRIC_VERSION`, `QUILT_VERSION`), stops the server if running, updates the server Egg/variables, and runs server software installation/reinstall **before** extracting modpack files.
3. **Userdata Preservation & Opt-In Deletion:** By default (`deleteUserdata: false`), `UserdataProtectionService` preserves all `protected_userdata` paths (`world`, `world_nether`, `world_the_end`, `saves`, `backups`, `server.properties`, `ops.json`, `whitelist.json`, `banned-players.json`, `banned-ips.json`, `usercache.json`, `eula.txt`). Deleting specific userdata entries requires both explicit user opt-in and the `ext.pterounpacker.delete_userdata` permission.
4. **Extract & Record:** Modpack-owned directories (`mods`, `config`, `defaultconfigs`, `kubejs`, etc.) are extracted cleanly with `modpack/` stripped, `.pteropack-installed.json` is written to the server root, and an audit row is recorded in `pterounpacker_installations`.

---

## Development & Verification Commands

```bash
# Build @pteropack/shared and @pteropack/pterounpacker
npm run build

# Run shared + pterounpacker Vitest test suites
npm test

# Package pterounpacker/dist/pterounpacker.pteroext
npm run package:unpacker

# Run Pteropacker Python pytest suite
npm run test:packer

# Build standalone pteropacker/dist/Pteropacker.exe
npm run build:packer
```
