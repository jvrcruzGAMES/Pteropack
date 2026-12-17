<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Services;

use RuntimeException;
use ZipArchive;

class PpackArchiveService
{
    private const ALLOWED_LOADERS = ['vanilla', 'forge', 'neoforge', 'fabric', 'quilt'];

    private const ICON_MIME_MAP = [
        'png' => 'image/png',
        'jpg' => 'image/jpeg',
        'jpeg' => 'image/jpeg',
        'webp' => 'image/webp',
        'gif' => 'image/gif',
        'svg' => 'image/svg+xml',
    ];

    private const DISALLOWED_ROOT_EXACT = [
        'run.sh',
        'run.bat',
        'start.sh',
        'start.bat',
        'user_jvm_args.txt',
    ];

    private const DISALLOWED_PREFIXES = [
        'libraries/',
        'versions/',
        'jre/',
        'runtime/',
        'bundler/',
        'cache/',
    ];

    /**
     * Inspect a .ppack archive, validate manifest & ZIP entries, extract icon data URI,
     * and report any stripped server-software entries.
     *
     * @return array{
     *   manifest: array<string, mixed>,
     *   iconDataUri: ?string,
     *   entryCount: int,
     *   totalUncompressedBytes: int,
     *   strippedServerSoftwareEntries: list<string>,
     *   includedTopLevel: list<string>
     * }
     */
    public function inspect(string $archivePath): array
    {
        $zip = $this->openZip($archivePath);

        try {
            $scan = $this->scanAndValidateArchive($zip);
            $iconDataUri = $this->extractIconDataUri($zip, $scan['iconEntry']);

            return [
                'manifest' => $scan['manifest'],
                'iconDataUri' => $iconDataUri,
                'entryCount' => count($scan['safeModpackEntries']),
                'totalUncompressedBytes' => $scan['totalUncompressedBytes'],
                'strippedServerSoftwareEntries' => $scan['strippedEntries'],
                'includedTopLevel' => $scan['includedTopLevel'],
            ];
        } finally {
            $zip->close();
        }
    }

    /**
     * Validate a .ppack archive and repack only safe `modpack/*` entries
     * (with the leading `modpack/` prefix stripped and server software removed)
     * into a staging ZIP suitable for Wings decompression.
     *
     * @return array{
     *   manifest: array<string, mixed>,
     *   iconDataUri: ?string,
     *   copiedFiles: int,
     *   totalBytes: int,
     *   strippedEntries: list<string>,
     *   includedTopLevel: list<string>
     * }
     */
    public function repackForServer(string $archivePath, string $outputZipPath): array
    {
        $sourceZip = $this->openZip($archivePath);

        try {
            $scan = $this->scanAndValidateArchive($sourceZip);
            $iconDataUri = $this->extractIconDataUri($sourceZip, $scan['iconEntry']);

            $stagingZip = new ZipArchive();
            $opened = $stagingZip->open($outputZipPath, ZipArchive::CREATE | ZipArchive::OVERWRITE);
            if ($opened !== true) {
                throw new RuntimeException(sprintf('Unable to create staging ZIP "%s" (error code %d).', $outputZipPath, $opened));
            }

            $copiedFiles = 0;
            $totalBytes = 0;

            try {
                foreach ($scan['safeModpackEntries'] as $entry) {
                    $relativePath = $entry['relativePath'];
                    if ($entry['isDirectory']) {
                        $dirPath = rtrim($relativePath, '/');
                        if ($dirPath !== '') {
                            $stagingZip->addEmptyDir($dirPath);
                        }
                        continue;
                    }

                    $contents = $sourceZip->getFromIndex($entry['index']);
                    if ($contents === false) {
                        throw new RuntimeException(sprintf('Failed to read archive entry "%s".', $entry['rawName']));
                    }

                    if (!$stagingZip->addFromString($relativePath, $contents)) {
                        throw new RuntimeException(sprintf('Failed to write staging entry "%s".', $relativePath));
                    }

                    $copiedFiles++;
                    $totalBytes += strlen($contents);
                }
            } finally {
                $stagingZip->close();
            }

            return [
                'manifest' => $scan['manifest'],
                'iconDataUri' => $iconDataUri,
                'copiedFiles' => $copiedFiles,
                'totalBytes' => $totalBytes,
                'strippedEntries' => $scan['strippedEntries'],
                'includedTopLevel' => $scan['includedTopLevel'],
            ];
        } finally {
            $sourceZip->close();
        }
    }

    /**
     * Validate decoded manifest.json payload against the .ppack specification.
     *
     * @param mixed $data
     * @return array<string, mixed>
     */
    public function validateManifest(mixed $data): array
    {
        if (!is_array($data)) {
            throw new RuntimeException('Invalid .ppack manifest: manifest.json must be a JSON object.');
        }

        $errors = [];

        if (($data['formatVersion'] ?? null) !== 1) {
            $errors[] = 'formatVersion must equal 1';
        }

        $pack = $data['pack'] ?? null;
        if (!is_array($pack)) {
            $errors[] = 'pack must be an object';
        } else {
            if (!is_string($pack['name'] ?? null) || trim($pack['name']) === '') {
                $errors[] = 'pack.name must be a non-empty string';
            }
            if (!is_string($pack['slug'] ?? null) || preg_match('/^[a-z0-9]+(?:-[a-z0-9]+)*$/', $pack['slug']) !== 1) {
                $errors[] = 'pack.slug must be a lowercase kebab-case string';
            }
            if (!is_string($pack['version'] ?? null) || trim($pack['version']) === '') {
                $errors[] = 'pack.version must be a non-empty string';
            }
        }

        $runtime = $data['runtime'] ?? null;
        if (!is_array($runtime)) {
            $errors[] = 'runtime must be an object';
        } else {
            if (!is_string($runtime['minecraftVersion'] ?? null) || trim($runtime['minecraftVersion']) === '') {
                $errors[] = 'runtime.minecraftVersion must be a non-empty string';
            }

            $modLoader = $runtime['modLoader'] ?? null;
            if (!is_array($modLoader)) {
                $errors[] = 'runtime.modLoader must be an object';
            } else {
                $loaderType = $modLoader['type'] ?? null;
                if (!is_string($loaderType) || !in_array($loaderType, self::ALLOWED_LOADERS, true)) {
                    $errors[] = 'runtime.modLoader.type must be one of: ' . implode(', ', self::ALLOWED_LOADERS);
                }
                if (array_key_exists('version', $modLoader) && $modLoader['version'] !== null && !is_string($modLoader['version'])) {
                    $errors[] = 'runtime.modLoader.version must be a string or null';
                }
            }

            $java = $runtime['java'] ?? null;
            if (!is_array($java) || !is_int($java['recommendedMajorVersion'] ?? null) || $java['recommendedMajorVersion'] < 8) {
                $errors[] = 'runtime.java.recommendedMajorVersion must be an integer >= 8';
            }
        }

        $contents = $data['contents'] ?? null;
        if (!is_array($contents)) {
            $errors[] = 'contents must be an object';
        } else {
            if (($contents['rootPrefix'] ?? null) !== 'modpack/') {
                $errors[] = 'contents.rootPrefix must equal "modpack/"';
            }
            foreach (['fileCount', 'totalBytes', 'modCount'] as $numField) {
                if (!is_int($contents[$numField] ?? null) || $contents[$numField] < 0) {
                    $errors[] = "contents.{$numField} must be a non-negative integer";
                }
            }
            if (!is_array($contents['includedTopLevel'] ?? null)) {
                $errors[] = 'contents.includedTopLevel must be an array';
            }
            if (!is_array($contents['excludedPatterns'] ?? null)) {
                $errors[] = 'contents.excludedPatterns must be an array';
            }
        }

        $userdata = $data['userdata'] ?? null;
        if (!is_array($userdata) || !is_array($userdata['protectedDefaults'] ?? null)) {
            $errors[] = 'userdata.protectedDefaults must be an array';
        }

        if (!is_string($data['createdAt'] ?? null) || strtotime($data['createdAt']) === false) {
            $errors[] = 'createdAt must be a valid ISO-8601 date-time string';
        }

        $createdBy = $data['createdBy'] ?? null;
        if (!is_array($createdBy) || !is_string($createdBy['tool'] ?? null) || $createdBy['tool'] === '' || !is_string($createdBy['version'] ?? null) || $createdBy['version'] === '') {
            $errors[] = 'createdBy.tool and createdBy.version must be non-empty strings';
        }

        if ($errors !== []) {
            throw new RuntimeException('Invalid .ppack manifest: ' . implode('; ', $errors));
        }

        return $data;
    }

    /**
     * Determine whether a modpack-relative path is a disallowed server software or runtime entry.
     */
    public function isDisallowedServerSoftwareEntry(string $relativePath): bool
    {
        $normalized = ltrim(strtolower($relativePath), '/');
        if ($normalized === '') {
            return false;
        }

        foreach (self::DISALLOWED_PREFIXES as $prefix) {
            $dirName = rtrim($prefix, '/');
            if ($normalized === $dirName || str_starts_with($normalized, $prefix)) {
                return true;
            }
        }

        if (in_array($normalized, self::DISALLOWED_ROOT_EXACT, true)) {
            return true;
        }

        // Reject root-level *.jar files directly inside modpack/ (server jars belong to Pterodactyl Eggs)
        if (!str_contains($normalized, '/') && str_ends_with($normalized, '.jar')) {
            return true;
        }

        return false;
    }

    private function openZip(string $archivePath): ZipArchive
    {
        if (!is_file($archivePath)) {
            throw new RuntimeException(sprintf('Archive file not found at "%s".', $archivePath));
        }

        $zip = new ZipArchive();
        $result = $zip->open($archivePath);
        if ($result !== true) {
            throw new RuntimeException(sprintf('Failed to open .ppack archive "%s" (ZipArchive code %d).', $archivePath, $result));
        }

        return $zip;
    }

    /**
     * @return array{
     *   manifest: array<string, mixed>,
     *   iconEntry: ?string,
     *   safeModpackEntries: list<array{index: int, rawName: string, relativePath: string, isDirectory: bool, size: int}>,
     *   strippedEntries: list<string>,
     *   includedTopLevel: list<string>,
     *   totalUncompressedBytes: int
     * }
     */
    private function scanAndValidateArchive(ZipArchive $zip): array
    {
        $manifestIndex = null;
        $iconEntry = null;
        $safeModpackEntries = [];
        $strippedEntries = [];
        $topLevelSet = [];
        $totalUncompressedBytes = 0;

        for ($i = 0; $i < $zip->numFiles; $i++) {
            $stat = $zip->statIndex($i);
            if ($stat === false) {
                throw new RuntimeException(sprintf('Unable to inspect ZIP entry at index %d.', $i));
            }

            $rawName = (string) ($stat['name'] ?? '');
            $this->assertSafeZipEntry($rawName, $stat);

            if ($rawName === 'manifest.json') {
                $manifestIndex = $i;
                continue;
            }

            if ($this->isRootIconEntry($rawName)) {
                if ($iconEntry === null) {
                    $iconEntry = $rawName;
                }
                continue;
            }

            if ($rawName === 'modpack/') {
                continue;
            }

            if (!str_starts_with($rawName, 'modpack/')) {
                throw new RuntimeException(sprintf('Disallowed entry outside modpack/ prefix: "%s".', $rawName));
            }

            $relativePath = substr($rawName, strlen('modpack/'));
            $isDirectory = str_ends_with($rawName, '/');
            $trimmedRelative = rtrim($relativePath, '/');

            if ($trimmedRelative === '') {
                continue;
            }

            if ($this->isDisallowedServerSoftwareEntry($trimmedRelative)) {
                $strippedEntries[] = $trimmedRelative;
                continue;
            }

            $size = (int) ($stat['size'] ?? 0);
            if (!$isDirectory) {
                $totalUncompressedBytes += max(0, $size);
            }

            $topSegment = explode('/', $trimmedRelative, 2)[0];
            if ($topSegment !== '') {
                $topLevelSet[$topSegment] = true;
            }

            $safeModpackEntries[] = [
                'index' => $i,
                'rawName' => $rawName,
                'relativePath' => $isDirectory ? $trimmedRelative . '/' : $trimmedRelative,
                'isDirectory' => $isDirectory,
                'size' => $size,
            ];
        }

        if ($manifestIndex === null) {
            throw new RuntimeException('Archive is missing required root manifest.json.');
        }

        $manifestRaw = $zip->getFromIndex($manifestIndex);
        if ($manifestRaw === false) {
            throw new RuntimeException('Unable to read manifest.json from .ppack archive.');
        }

        $decoded = json_decode($manifestRaw, true);
        if (json_last_error() !== JSON_ERROR_NONE) {
            throw new RuntimeException('manifest.json contains invalid JSON: ' . json_last_error_msg());
        }

        $manifest = $this->validateManifest($decoded);
        $includedTopLevel = array_keys($topLevelSet);
        sort($includedTopLevel);

        return [
            'manifest' => $manifest,
            'iconEntry' => $iconEntry,
            'safeModpackEntries' => $safeModpackEntries,
            'strippedEntries' => $strippedEntries,
            'includedTopLevel' => $includedTopLevel,
            'totalUncompressedBytes' => $totalUncompressedBytes,
        ];
    }

    /**
     * Reject path traversal, absolute paths, Windows drive letters, null bytes, and ZIP symlinks.
     *
     * @param array<string, mixed> $stat
     */
    private function assertSafeZipEntry(string $name, array $stat): void
    {
        if ($name === '' || str_contains($name, "\0")) {
            throw new RuntimeException('Archive contains an empty or null-byte entry path.');
        }

        if (str_contains($name, '\\')) {
            throw new RuntimeException(sprintf('Archive entry "%s" contains disallowed backslashes.', $name));
        }

        if (str_starts_with($name, '/') || preg_match('/^[A-Za-z]:/', $name) === 1) {
            throw new RuntimeException(sprintf('Archive entry "%s" uses an absolute path.', $name));
        }

        $segments = explode('/', rtrim($name, '/'));
        foreach ($segments as $segment) {
            if ($segment === '..' || $segment === '.') {
                throw new RuntimeException(sprintf('Archive entry "%s" contains unsafe path traversal segment.', $name));
            }
        }

        // Check POSIX file mode stored in upper 16 bits of external_attributes for symlinks (0120000)
        $externalAttr = (int) ($stat['external_attributes'] ?? 0);
        $posixMode = ($externalAttr >> 16) & 0170000;
        if ($posixMode === 0120000) {
            throw new RuntimeException(sprintf('Archive entry "%s" is a symlink, which is not permitted.', $name));
        }
    }

    private function isRootIconEntry(string $rawName): bool
    {
        if (str_contains($rawName, '/')) {
            return false;
        }

        $lower = strtolower($rawName);
        if (!str_starts_with($lower, 'icon.')) {
            return false;
        }

        $ext = pathinfo($lower, PATHINFO_EXTENSION);

        return array_key_exists($ext, self::ICON_MIME_MAP);
    }

    private function extractIconDataUri(ZipArchive $zip, ?string $iconEntry): ?string
    {
        if ($iconEntry === null) {
            return null;
        }

        $binary = $zip->getFromName($iconEntry);
        if ($binary === false || $binary === '') {
            return null;
        }

        // Cap embedded preview icons at 2 MB to keep inspect responses fast
        if (strlen($binary) > 2 * 1024 * 1024) {
            return null;
        }

        $ext = strtolower(pathinfo($iconEntry, PATHINFO_EXTENSION));
        $mime = self::ICON_MIME_MAP[$ext] ?? 'image/png';

        return sprintf('data:%s;base64,%s', $mime, base64_encode($binary));
    }
}
