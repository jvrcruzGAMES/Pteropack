<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Services;

use Pterodactyl\Models\Server;
use Pterodactyl\Repositories\Wings\DaemonFileRepository;
use Throwable;

class UserdataProtectionService
{
    public const USERDATA_PROTECTED_DEFAULTS = [
        'world',
        'world_nether',
        'world_the_end',
        'saves',
        'backups',
        'server.properties',
        'ops.json',
        'whitelist.json',
        'banned-players.json',
        'banned-ips.json',
        'usercache.json',
        'eula.txt',
    ];

    private const SERVER_RUNTIME_EXACT = [
        'libraries',
        'versions',
        'jre',
        'runtime',
        'bundler',
        'cache',
        'run.sh',
        'run.bat',
        'start.sh',
        'start.bat',
        'user_jvm_args.txt',
        '.pteropack-installed.json',
    ];

    private const MODPACK_MANAGED_DIRS = [
        'mods',
        'config',
        'kubejs',
        'scripts',
        'defaultconfigs',
        'datapacks',
        'packmenu',
        'fancymenu_data',
        'global_packs',
        'patchouli_books',
        'structures',
    ];

    public function __construct(
        private readonly DaemonFileRepository $fileRepository,
    ) {
    }

    /**
     * Inspect server root directory and build a userdata protection plan.
     *
     * @param array<string, mixed> $manifest
     * @param array<string, mixed> $config
     * @param list<string> $userdataToDelete
     * @return array<string, mixed>
     */
    public function inspectAndBuildPlan(
        Server $server,
        array $manifest,
        array $config,
        bool $deleteUserdata = false,
        array $userdataToDelete = [],
    ): array {
        $repo = $this->fileRepository->setServer($server);

        $rootEntries = [];
        try {
            $raw = $repo->getDirectory('/');
            if (is_array($raw)) {
                $rootEntries = $raw;
            }
        } catch (Throwable) {
            $rootEntries = [];
        }

        $serverPropertiesContent = null;
        $hasServerProperties = false;
        foreach ($rootEntries as $entry) {
            if (strtolower((string) ($entry['name'] ?? '')) === 'server.properties') {
                $hasServerProperties = true;
                break;
            }
        }

        if ($hasServerProperties) {
            try {
                $serverPropertiesContent = $repo->getContent('server.properties');
            } catch (Throwable) {
                $serverPropertiesContent = null;
            }
        }

        return $this->buildPlan(
            $rootEntries,
            $serverPropertiesContent,
            $manifest,
            $config,
            $deleteUserdata,
            $userdataToDelete,
        );
    }

    /**
     * Pure planner operating on Wings directory listings and optional server.properties content.
     *
     * Guarantees `toDeleteUserdata` is ALWAYS empty unless `$deleteUserdata === true` AND
     * explicit `$userdataToDelete` entries are provided.
     *
     * @param array<int, array<string, mixed>> $rootEntries
     * @param array<string, mixed> $manifest
     * @param array<string, mixed> $config
     * @param list<string> $userdataToDelete
     * @return array{
     *   deleteUserdata: bool,
     *   customLevelName: ?string,
     *   protectedNames: list<string>,
     *   keptUserdata: list<string>,
     *   toDeleteUserdata: list<string>,
     *   toDeleteModpackManaged: list<string>,
     *   preservedServerRuntime: list<string>,
     *   entries: list<array{
     *     name: string,
     *     isDirectory: bool,
     *     size: int,
     *     category: string,
     *     protected: bool,
     *     selectedForDeletion: bool,
     *     reason: string
     *   }>
     * }
     */
    public function buildPlan(
        array $rootEntries,
        ?string $serverPropertiesContent,
        array $manifest,
        array $config,
        bool $deleteUserdata = false,
        array $userdataToDelete = [],
    ): array {
        $baseProtected = $this->parseProtectedConfig($config['protected_userdata'] ?? null);
        $customLevelName = $this->extractLevelNameFromServerProperties($serverPropertiesContent);
        $protectedNames = $this->mergeProtectedNames($baseProtected, $customLevelName);

        $protectedLookup = [];
        foreach ($protectedNames as $name) {
            $protectedLookup[strtolower($name)] = true;
        }

        $manifestTopLevel = [];
        foreach ((array) ($manifest['contents']['includedTopLevel'] ?? []) as $top) {
            if (is_string($top) && $top !== '') {
                $manifestTopLevel[strtolower($top)] = true;
            }
        }

        $requestedDeleteLookup = [];
        if ($deleteUserdata === true) {
            foreach ($userdataToDelete as $item) {
                if (is_string($item) && trim($item) !== '') {
                    $requestedDeleteLookup[strtolower(trim($item))] = true;
                }
            }
        }

        $keptUserdata = [];
        $toDeleteUserdata = [];
        $toDeleteModpackManaged = [];
        $preservedServerRuntime = [];
        $entries = [];

        foreach ($rootEntries as $rawEntry) {
            $name = (string) ($rawEntry['name'] ?? '');
            if ($name === '' || $name === '.' || $name === '..') {
                continue;
            }

            $isDirectory = $this->isDirectoryEntry($rawEntry);
            $size = (int) ($rawEntry['size'] ?? 0);
            $lower = strtolower($name);

            if (isset($protectedLookup[$lower])) {
                $selected = $deleteUserdata === true && isset($requestedDeleteLookup[$lower]);
                if ($selected) {
                    $toDeleteUserdata[] = $name;
                } else {
                    $keptUserdata[] = $name;
                }

                $entries[] = [
                    'name' => $name,
                    'isDirectory' => $isDirectory,
                    'size' => $size,
                    'category' => 'userdata',
                    'protected' => true,
                    'selectedForDeletion' => $selected,
                    'reason' => $customLevelName !== null && str_starts_with($lower, strtolower($customLevelName))
                        ? sprintf('Protected custom world/userdata from server.properties level-name=%s', $customLevelName)
                        : 'Protected world/userdata entry preserved by default',
                ];
                continue;
            }

            if ($this->isServerRuntimeEntry($lower)) {
                $preservedServerRuntime[] = $name;
                $entries[] = [
                    'name' => $name,
                    'isDirectory' => $isDirectory,
                    'size' => $size,
                    'category' => 'server_runtime',
                    'protected' => true,
                    'selectedForDeletion' => false,
                    'reason' => 'Server software/runtime file managed by Pterodactyl',
                ];
                continue;
            }

            $isModpackManaged = isset($manifestTopLevel[$lower])
                || in_array($lower, self::MODPACK_MANAGED_DIRS, true);

            if ($isModpackManaged) {
                $toDeleteModpackManaged[] = $name;
                $entries[] = [
                    'name' => $name,
                    'isDirectory' => $isDirectory,
                    'size' => $size,
                    'category' => 'modpack_managed',
                    'protected' => false,
                    'selectedForDeletion' => true,
                    'reason' => 'Modpack-managed directory/file replaced during installation',
                ];
                continue;
            }

            // Unknown/custom root entries default to preserved unless explicitly part of modpack
            $preservedServerRuntime[] = $name;
            $entries[] = [
                'name' => $name,
                'isDirectory' => $isDirectory,
                'size' => $size,
                'category' => 'server_runtime',
                'protected' => true,
                'selectedForDeletion' => false,
                'reason' => 'Unrecognized server root entry preserved by default',
            ];
        }

        // Strict safety invariant: toDeleteUserdata is NEVER populated unless deleteUserdata === true
        if ($deleteUserdata !== true) {
            $toDeleteUserdata = [];
        }

        return [
            'deleteUserdata' => $deleteUserdata,
            'customLevelName' => $customLevelName,
            'protectedNames' => $protectedNames,
            'keptUserdata' => $keptUserdata,
            'toDeleteUserdata' => $toDeleteUserdata,
            'toDeleteModpackManaged' => $toDeleteModpackManaged,
            'preservedServerRuntime' => $preservedServerRuntime,
            'entries' => $entries,
        ];
    }

    /**
     * Execute the approved deletions on the Wings node.
     *
     * @param array<string, mixed> $plan
     * @return list<string>
     */
    public function applyDeletionPlan(Server $server, array $plan): array
    {
        $toDelete = [];

        foreach ((array) ($plan['toDeleteModpackManaged'] ?? []) as $entry) {
            if (is_string($entry) && $entry !== '') {
                $toDelete[] = $entry;
            }
        }

        if (($plan['deleteUserdata'] ?? false) === true) {
            foreach ((array) ($plan['toDeleteUserdata'] ?? []) as $entry) {
                if (is_string($entry) && $entry !== '') {
                    $toDelete[] = $entry;
                }
            }
        }

        $toDelete = array_values(array_unique($toDelete));
        if ($toDelete !== []) {
            $this->fileRepository->setServer($server)->deleteFiles('/', $toDelete);
        }

        return $toDelete;
    }

    /**
     * Extract `level-name=...` from server.properties safely.
     */
    public function extractLevelNameFromServerProperties(?string $content): ?string
    {
        if ($content === null || trim($content) === '') {
            return null;
        }

        $lines = preg_split('/\r\n|\r|\n/', $content) ?: [];
        foreach ($lines as $line) {
            $trimmed = trim($line);
            if ($trimmed === '' || str_starts_with($trimmed, '#') || str_starts_with($trimmed, '!')) {
                continue;
            }

            if (preg_match('/^level-name\s*=\s*(.+)$/i', $trimmed, $matches) === 1) {
                $value = trim($matches[1]);
                if (
                    $value === '' ||
                    $value === '.' ||
                    $value === '..' ||
                    str_contains($value, '/') ||
                    str_contains($value, '\\') ||
                    str_contains($value, '..')
                ) {
                    return null;
                }

                return $value;
            }
        }

        return null;
    }

    /**
     * @return list<string>
     */
    private function parseProtectedConfig(mixed $configValue): array
    {
        if (!is_string($configValue) || trim($configValue) === '') {
            return self::USERDATA_PROTECTED_DEFAULTS;
        }

        $parts = array_values(array_filter(array_map(
            static fn (string $v): string => trim($v),
            explode(',', $configValue)
        ), static fn (string $v): bool => $v !== ''));

        return $parts !== [] ? $parts : self::USERDATA_PROTECTED_DEFAULTS;
    }

    /**
     * @param list<string> $baseProtected
     * @return list<string>
     */
    private function mergeProtectedNames(array $baseProtected, ?string $customLevelName): array
    {
        $seen = [];
        $result = [];

        $candidates = $baseProtected;
        if ($customLevelName !== null) {
            $candidates[] = $customLevelName;
            $candidates[] = $customLevelName . '_nether';
            $candidates[] = $customLevelName . '_the_end';
        }

        foreach ($candidates as $item) {
            $lower = strtolower($item);
            if (!isset($seen[$lower])) {
                $seen[$lower] = true;
                $result[] = $item;
            }
        }

        return $result;
    }

    /**
     * @param array<string, mixed> $entry
     */
    private function isDirectoryEntry(array $entry): bool
    {
        if (array_key_exists('file', $entry)) {
            return !$entry['file'];
        }
        if (array_key_exists('is_file', $entry)) {
            return !$entry['is_file'];
        }
        if (array_key_exists('directory', $entry)) {
            return (bool) $entry['directory'];
        }

        return (bool) ($entry['is_directory'] ?? false);
    }

    private function isServerRuntimeEntry(string $lowerName): bool
    {
        if (in_array($lowerName, self::SERVER_RUNTIME_EXACT, true)) {
            return true;
        }

        return str_ends_with($lowerName, '.jar');
    }
}
