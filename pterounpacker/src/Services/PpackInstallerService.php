<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Services;

use Illuminate\Auth\Access\AuthorizationException;
use Illuminate\Support\Carbon;
use Illuminate\Support\Str;
use Pterodactyl\Models\Server;
use Pterodactyl\Models\User;
use Pterodactyl\Repositories\Wings\DaemonFileRepository;
use Pterodactyl\Repositories\Wings\DaemonPowerRepository;
use Pterodactyl\Repositories\Wings\DaemonServerRepository;
use Pteropack\Pterounpacker\Models\PpackInstallation;
use RuntimeException;
use Throwable;

class PpackInstallerService
{
    public const INSTALLED_MARKER_FILE = '.pteropack-installed.json';

    public function __construct(
        private readonly PpackArchiveService $archiveService,
        private readonly SoftwareSelectorService $softwareSelector,
        private readonly UserdataProtectionService $userdataProtection,
        private readonly DaemonFileRepository $fileRepository,
        private readonly DaemonPowerRepository $powerRepository,
        private readonly DaemonServerRepository $serverRepository,
    ) {
    }

    /**
     * Install a .ppack archive onto the target server:
     * 1. Inspect archive & validate manifest/paths.
     * 2. Enforce userdata deletion permission if deleteUserdata === true.
     * 3. Stop server if running.
     * 4. Install/reinstall server software BEFORE copying modpack files.
     * 5. Clean modpack-managed directories (and explicitly approved userdata only).
     * 6. Repack safe modpack/* (prefix stripped, no server software), upload & decompress on Wings.
     * 7. Write .pteropack-installed.json and record installation history row.
     *
     * @param array<string, mixed> $config
     * @param list<string> $userdataToDelete
     * @return array{
     *   installation: PpackInstallation,
     *   softwarePlan: ?array<string, mixed>,
     *   userdataPlan: array<string, mixed>,
     *   strippedEntries: list<string>
     * }
     */
    public function install(
        Server $server,
        User $user,
        string $archivePath,
        array $config,
        bool $installSoftware = true,
        ?int $overrideEggId = null,
        bool $deleteUserdata = false,
        array $userdataToDelete = [],
    ): array {
        if ($deleteUserdata && !$user->can('ext.pterounpacker.delete_userdata', $server)) {
            throw new AuthorizationException('You do not have permission to delete userdata during installation.');
        }

        $inspection = $this->archiveService->inspect($archivePath);
        $manifest = $inspection['manifest'];

        $installation = PpackInstallation::query()->create([
            'server_id' => $server->id,
            'user_id' => $user->id,
            'pack_name' => (string) $manifest['pack']['name'],
            'pack_slug' => (string) $manifest['pack']['slug'],
            'pack_version' => (string) $manifest['pack']['version'],
            'minecraft_version' => (string) $manifest['runtime']['minecraftVersion'],
            'mod_loader_type' => (string) $manifest['runtime']['modLoader']['type'],
            'mod_loader_version' => $manifest['runtime']['modLoader']['version'] ?? null,
            'java_major_version' => (int) $manifest['runtime']['java']['recommendedMajorVersion'],
            'egg_id' => $server->egg_id,
            'software_installed' => false,
            'delete_userdata' => $deleteUserdata,
            'deleted_userdata_entries' => [],
            'kept_userdata_entries' => [],
            'file_count' => $inspection['entryCount'],
            'total_bytes' => $inspection['totalUncompressedBytes'],
            'status' => 'installing',
            'manifest_json' => $manifest,
        ]);

        $stagingZipPath = sys_get_temp_dir() . DIRECTORY_SEPARATOR . 'ppack-stage-' . Str::uuid()->toString() . '.zip';
        $remoteStagingName = '.pteropack-staging-' . Str::random(12) . '.zip';

        try {
            // Step 1: Ensure server is stopped before modifying software or files
            $this->stopServerIfRunning($server);

            // Step 2: Apply server software (Egg + Java Docker image + env vars + Reinstall) BEFORE modpack files
            $softwarePlan = null;
            if ($installSoftware) {
                $softwarePlan = $this->softwareSelector->applySoftware($server, $manifest, $config, $overrideEggId);
                $installation->egg_id = $softwarePlan['egg']['id'] ?? $server->egg_id;
                $installation->software_installed = true;
            }

            // Step 3: Build & apply userdata protection plan (never deletes userdata unless explicitly opted-in)
            $userdataPlan = $this->userdataProtection->inspectAndBuildPlan(
                $server,
                $manifest,
                $config,
                $deleteUserdata,
                $userdataToDelete,
            );
            $this->userdataProtection->applyDeletionPlan($server, $userdataPlan);

            // Step 4: Repack safe modpack/* (stripped prefix, no server software) into staging ZIP
            $repack = $this->archiveService->repackForServer($archivePath, $stagingZipPath);

            // Step 5: Upload staging ZIP to Wings and decompress at server root
            $this->uploadAndDecompress($server, $stagingZipPath, $remoteStagingName);

            // Step 6: Write .pteropack-installed.json marker at server root
            $markerPayload = [
                'formatVersion' => 1,
                'pack' => $manifest['pack'],
                'runtime' => $manifest['runtime'],
                'installedAt' => Carbon::now()->toIso8601String(),
                'installedByUserId' => $user->id,
                'eggId' => $installation->egg_id,
                'softwareInstalled' => $installation->software_installed,
                'keptUserdata' => $userdataPlan['keptUserdata'],
                'deletedUserdata' => $userdataPlan['toDeleteUserdata'],
                'strippedServerSoftwareEntries' => $repack['strippedEntries'],
            ];

            $this->fileRepository->setServer($server)->putContent(
                self::INSTALLED_MARKER_FILE,
                json_encode($markerPayload, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR)
            );

            $installation->forceFill([
                'status' => 'completed',
                'deleted_userdata_entries' => $userdataPlan['toDeleteUserdata'],
                'kept_userdata_entries' => $userdataPlan['keptUserdata'],
                'file_count' => $repack['copiedFiles'],
                'total_bytes' => $repack['totalBytes'],
                'installed_at' => Carbon::now(),
            ])->save();

            return [
                'installation' => $installation->fresh() ?? $installation,
                'softwarePlan' => $softwarePlan,
                'userdataPlan' => $userdataPlan,
                'strippedEntries' => $repack['strippedEntries'],
            ];
        } catch (Throwable $exception) {
            $installation->forceFill([
                'status' => 'failed',
                'error_message' => $exception->getMessage(),
            ])->save();

            throw $exception;
        } finally {
            if (is_file($stagingZipPath)) {
                @unlink($stagingZipPath);
            }
        }
    }

    /**
     * Download an existing .ppack file from the server via Wings into a local temporary file.
     */
    public function downloadServerArchiveToTemp(Server $server, string $serverPath): string
    {
        $cleanPath = ltrim(str_replace('\\', '/', $serverPath), '/');
        if ($cleanPath === '' || str_contains($cleanPath, '..')) {
            throw new RuntimeException('Invalid server archive path.');
        }

        $tempPath = sys_get_temp_dir() . DIRECTORY_SEPARATOR . 'ppack-dl-' . Str::uuid()->toString() . '.ppack';
        $repo = $this->fileRepository->setServer($server);

        if (method_exists($repo, 'getHttpClient')) {
            $response = $repo->getHttpClient()->get(
                sprintf('/api/servers/%s/files/contents', $server->uuid),
                [
                    'query' => ['file' => '/' . $cleanPath],
                    'sink' => $tempPath,
                ]
            );
            if ($response->getStatusCode() >= 400) {
                throw new RuntimeException(sprintf('Failed to download "%s" from server.', $cleanPath));
            }

            return $tempPath;
        }

        $contents = $repo->getContent($cleanPath);
        file_put_contents($tempPath, $contents);

        return $tempPath;
    }

    private function stopServerIfRunning(Server $server): void
    {
        $state = null;
        try {
            $details = $this->serverRepository->setServer($server)->getDetails();
            $state = strtolower((string) ($details['state'] ?? ''));
        } catch (Throwable) {
            $state = null;
        }

        if ($state === 'offline') {
            return;
        }

        try {
            $this->powerRepository->setServer($server)->send('stop');
        } catch (Throwable) {
            return;
        }

        // Wait briefly for server to stop gracefully before proceeding
        for ($attempt = 0; $attempt < 15; $attempt++) {
            usleep(500_000);
            try {
                $details = $this->serverRepository->setServer($server)->getDetails();
                if (strtolower((string) ($details['state'] ?? '')) === 'offline') {
                    return;
                }
            } catch (Throwable) {
                return;
            }
        }
    }

    private function uploadAndDecompress(Server $server, string $localZipPath, string $remoteZipName): void
    {
        $repo = $this->fileRepository->setServer($server);
        $uploaded = false;

        try {
            if (method_exists($repo, 'getHttpClient')) {
                $stream = fopen($localZipPath, 'rb');
                if ($stream === false) {
                    throw new RuntimeException('Failed to open local staging ZIP for upload.');
                }

                try {
                    $repo->getHttpClient()->post(
                        sprintf('/api/servers/%s/files/upload', $server->uuid),
                        [
                            'query' => ['directory' => '/'],
                            'multipart' => [
                                [
                                    'name' => 'files',
                                    'contents' => $stream,
                                    'filename' => $remoteZipName,
                                ],
                            ],
                        ]
                    );
                    $uploaded = true;
                } finally {
                    if (is_resource($stream)) {
                        fclose($stream);
                    }
                }
            } else {
                $contents = file_get_contents($localZipPath);
                if ($contents === false) {
                    throw new RuntimeException('Failed to read local staging ZIP.');
                }
                $repo->putContent($remoteZipName, $contents);
                $uploaded = true;
            }

            $repo->decompressFile('/', $remoteZipName);
        } finally {
            if ($uploaded) {
                try {
                    $repo->deleteFiles('/', [$remoteZipName]);
                } catch (Throwable) {
                    // Best-effort cleanup of remote staging archive
                }
            }
        }
    }
}
