<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Http\Controllers;

use Illuminate\Auth\Access\AuthorizationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Pterodactyl\Models\Server;
use Pterodactyl\Repositories\Wings\DaemonFileRepository;
use Pteropack\Pterounpacker\Http\Requests\InspectPpackRequest;
use Pteropack\Pterounpacker\Http\Requests\InstallPpackRequest;
use Pteropack\Pterounpacker\Models\PpackInstallation;
use Pteropack\Pterounpacker\Services\PpackArchiveService;
use Pteropack\Pterounpacker\Services\PpackInstallerService;
use Pteropack\Pterounpacker\Services\SoftwareSelectorService;
use Pteropack\Pterounpacker\Services\UserdataProtectionService;
use RuntimeException;
use Throwable;

class ServerPpackController extends Controller
{
    public function __construct(
        private readonly PpackArchiveService $archiveService,
        private readonly SoftwareSelectorService $softwareSelector,
        private readonly UserdataProtectionService $userdataProtection,
        private readonly PpackInstallerService $installerService,
        private readonly DaemonFileRepository $fileRepository,
    ) {
    }

    public function status(Request $request, Server $server): JsonResponse
    {
        $user = $request->user();
        if ($user === null || !$user->can('ext.pterounpacker.view', $server)) {
            throw new AuthorizationException('You do not have permission to view Pteropack status.');
        }

        $config = $this->getExtensionConfig();
        $installedMarker = null;

        try {
            $rawMarker = $this->fileRepository->setServer($server)->getContent(PpackInstallerService::INSTALLED_MARKER_FILE);
            $decoded = json_decode($rawMarker, true);
            if (is_array($decoded)) {
                $installedMarker = $decoded;
            }
        } catch (Throwable) {
            $installedMarker = null;
        }

        $userdataPlan = $this->userdataProtection->inspectAndBuildPlan($server, [], $config, false, []);
        $latestInstallation = PpackInstallation::query()
            ->where('server_id', $server->id)
            ->orderByDesc('id')
            ->first();

        return response()->json([
            'installedPack' => $installedMarker,
            'latestInstallation' => $latestInstallation,
            'userdataPreview' => $userdataPlan,
            'permissions' => [
                'canView' => true,
                'canInstall' => $user->can('ext.pterounpacker.install', $server),
                'canDeleteUserdata' => $user->can('ext.pterounpacker.delete_userdata', $server),
            ],
            'config' => [
                'maxUploadMb' => (int) ($config['max_upload_mb'] ?? 2048),
            ],
        ]);
    }

    public function inspect(InspectPpackRequest $request, Server $server): JsonResponse
    {
        $config = $this->getExtensionConfig();
        [$archivePath, $shouldUnlink] = $this->resolveArchiveSource($request, $server);

        try {
            $inspection = $this->archiveService->inspect($archivePath);
            $manifest = $inspection['manifest'];

            $softwarePlan = $this->softwareSelector->buildPlan($manifest, $config);
            $availableEggs = $this->softwareSelector->listAnnotatedEggs();
            $userdataPlan = $this->userdataProtection->inspectAndBuildPlan(
                $server,
                $manifest,
                $config,
                false,
                [],
            );

            return response()->json([
                'manifest' => $manifest,
                'iconDataUri' => $inspection['iconDataUri'],
                'archiveStats' => [
                    'entryCount' => $inspection['entryCount'],
                    'totalUncompressedBytes' => $inspection['totalUncompressedBytes'],
                    'includedTopLevel' => $inspection['includedTopLevel'],
                    'strippedServerSoftwareEntries' => $inspection['strippedServerSoftwareEntries'],
                ],
                'softwarePlan' => $softwarePlan,
                'availableEggs' => $availableEggs,
                'userdataPlan' => $userdataPlan,
            ]);
        } finally {
            if ($shouldUnlink && is_file($archivePath)) {
                @unlink($archivePath);
            }
        }
    }

    public function install(InstallPpackRequest $request, Server $server): JsonResponse
    {
        $user = $request->user();
        if ($user === null) {
            throw new AuthorizationException('Authentication required.');
        }

        $config = $this->getExtensionConfig();
        [$archivePath, $shouldUnlink] = $this->resolveArchiveSource($request, $server);

        $installSoftware = $request->boolean('install_software', true);
        $overrideEggId = $request->filled('egg_id') ? (int) $request->input('egg_id') : null;
        $deleteUserdata = $request->boolean('delete_userdata', false);
        $userdataToDelete = $deleteUserdata
            ? array_values(array_filter((array) $request->input('userdata_to_delete', []), 'is_string'))
            : [];

        try {
            $result = $this->installerService->install(
                server: $server,
                user: $user,
                archivePath: $archivePath,
                config: $config,
                installSoftware: $installSoftware,
                overrideEggId: $overrideEggId,
                deleteUserdata: $deleteUserdata,
                userdataToDelete: $userdataToDelete,
            );

            return response()->json([
                'installation' => $result['installation'],
                'softwarePlan' => $result['softwarePlan'],
                'userdataPlan' => $result['userdataPlan'],
                'strippedServerSoftwareEntries' => $result['strippedEntries'],
            ]);
        } finally {
            if ($shouldUnlink && is_file($archivePath)) {
                @unlink($archivePath);
            }
        }
    }

    public function history(Request $request, Server $server): JsonResponse
    {
        $user = $request->user();
        if ($user === null || !$user->can('ext.pterounpacker.view', $server)) {
            throw new AuthorizationException('You do not have permission to view installation history.');
        }

        $installations = PpackInstallation::query()
            ->where('server_id', $server->id)
            ->orderByDesc('id')
            ->limit(25)
            ->get();

        return response()->json([
            'data' => $installations,
        ]);
    }

    /**
     * @return array{0: string, 1: bool} [localArchivePath, shouldUnlinkAfter]
     */
    private function resolveArchiveSource(Request $request, Server $server): array
    {
        $uploaded = $request->file('archive');
        if ($uploaded !== null) {
            $realPath = $uploaded->getRealPath();
            if ($realPath === false || !is_file($realPath)) {
                throw new RuntimeException('Uploaded .ppack archive could not be read.');
            }

            return [$realPath, false];
        }

        $serverPath = trim((string) $request->input('server_path', ''));
        if ($serverPath === '') {
            throw new RuntimeException('Either an uploaded .ppack file or server_path must be provided.');
        }

        $tempPath = $this->installerService->downloadServerArchiveToTemp($server, $serverPath);

        return [$tempPath, true];
    }

    /**
     * @return array<string, mixed>
     */
    private function getExtensionConfig(): array
    {
        $config = config('extensions.pterounpacker', []);

        return is_array($config) ? $config : [];
    }
}
