<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker;

use Pterodactyl\Extensions\ExtensionProvider;
use Pteropack\Pterounpacker\Services\PpackArchiveService;
use Pteropack\Pterounpacker\Services\PpackInstallerService;
use Pteropack\Pterounpacker\Services\SoftwareSelectorService;
use Pteropack\Pterounpacker\Services\UserdataProtectionService;

class PterounpackerServiceProvider extends ExtensionProvider
{
    public function register(): void
    {
        $this->app->singleton(PpackArchiveService::class);
        $this->app->singleton(SoftwareSelectorService::class);
        $this->app->singleton(UserdataProtectionService::class);
        $this->app->singleton(PpackInstallerService::class);
    }

    public function boot(): void
    {
        $this->registerApiRoutes();
        $this->loadExtensionMigrations();
        $this->registerPermissions('Manage Pteropack (.ppack) modpack installations.', [
            'view' => 'View installed modpack status, inspect .ppack archives, and read installation history.',
            'install' => 'Upload and install .ppack modpack archives onto the server.',
            'delete_userdata' => 'Allow opt-in deletion of protected world and userdata files during modpack installation.',
        ]);
    }
}
