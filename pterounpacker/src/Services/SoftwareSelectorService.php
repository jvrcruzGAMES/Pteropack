<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Services;

use Illuminate\Support\Collection;
use Pterodactyl\Models\Egg;
use Pterodactyl\Models\EggVariable;
use Pterodactyl\Models\Server;
use Pterodactyl\Models\ServerVariable;
use Pterodactyl\Services\Servers\ReinstallServerService;
use RuntimeException;

class SoftwareSelectorService
{
    public function __construct(
        private readonly ReinstallServerService $reinstallService,
    ) {
    }

    /**
     * Build a software selection plan (Egg, Docker image, startup environment variables)
     * for the given .ppack manifest and extension config.
     *
     * @param array<string, mixed> $manifest
     * @param array<string, mixed> $config
     * @return array{
     *   egg: ?array{id: int, nestId: int, name: string, startup: string},
     *   dockerImage: string,
     *   javaMajorVersion: int,
     *   modLoader: array{type: string, version: ?string},
     *   minecraftVersion: string,
     *   desiredEnvironment: array<string, string>,
     *   appliedEnvironment: array<string, string>,
     *   matchMethod: string,
     *   warnings: list<string>
     * }
     */
    public function buildPlan(array $manifest, array $config, ?int $overrideEggId = null): array
    {
        $runtime = $manifest['runtime'] ?? [];
        $mcVersion = (string) ($runtime['minecraftVersion'] ?? '');
        $modLoader = $runtime['modLoader'] ?? [];
        $loaderType = strtolower((string) ($modLoader['type'] ?? 'vanilla'));
        $loaderVersion = isset($modLoader['version']) && $modLoader['version'] !== null
            ? (string) $modLoader['version']
            : null;
        $javaMajor = $this->normalizeJavaMajorVersion(
            (int) ($runtime['java']['recommendedMajorVersion'] ?? 0),
            $mcVersion
        );

        $eggs = Egg::with(['variables', 'nest'])->get();
        $resolved = $this->resolveEgg($eggs, $loaderType, $config, $overrideEggId);

        /** @var ?Egg $egg */
        $egg = $resolved['egg'];
        $warnings = $resolved['warnings'];

        $dockerImage = $this->selectDockerImage($javaMajor, $egg);
        $desiredEnv = $this->buildDesiredEnvironment($mcVersion, $loaderType, $loaderVersion);
        $appliedEnv = $egg !== null ? $this->mapEnvironmentToEggVariables($egg, $desiredEnv) : [];

        if ($egg === null) {
            $warnings[] = sprintf('No matching Pterodactyl Egg found for loader "%s".', $loaderType);
        }

        return [
            'egg' => $egg !== null ? [
                'id' => (int) $egg->id,
                'nestId' => (int) $egg->nest_id,
                'name' => (string) $egg->name,
                'startup' => (string) $egg->startup,
            ] : null,
            'dockerImage' => $dockerImage,
            'javaMajorVersion' => $javaMajor,
            'modLoader' => [
                'type' => $loaderType,
                'version' => $loaderVersion,
            ],
            'minecraftVersion' => $mcVersion,
            'desiredEnvironment' => $desiredEnv,
            'appliedEnvironment' => $appliedEnv,
            'matchMethod' => $resolved['matchMethod'],
            'warnings' => $warnings,
        ];
    }

    /**
     * Update the server's Egg, Docker image, startup command, and ServerVariable values,
     * then run ReinstallServerService BEFORE modpack files are copied.
     *
     * @param array<string, mixed> $manifest
     * @param array<string, mixed> $config
     * @return array<string, mixed>
     */
    public function applySoftware(Server $server, array $manifest, array $config, ?int $overrideEggId = null): array
    {
        $plan = $this->buildPlan($manifest, $config, $overrideEggId);

        if ($plan['egg'] === null) {
            throw new RuntimeException(
                sprintf('Unable to select a target Egg for %s (%s). Configure an Egg ID in Pterounpacker settings or pick one manually.', $plan['modLoader']['type'], $plan['minecraftVersion'])
            );
        }

        /** @var Egg $egg */
        $egg = Egg::with('variables')->findOrFail($plan['egg']['id']);

        $server->egg_id = $egg->id;
        $server->nest_id = $egg->nest_id;
        $server->startup = $egg->startup;
        $server->image = $plan['dockerImage'];
        $server->save();

        $this->syncServerVariables($server, $egg, $plan['desiredEnvironment']);

        $server->refresh();
        $this->reinstallService->handle($server);

        return $plan;
    }

    /**
     * List all Eggs annotated with auto-detected Minecraft loader affinity for admin/client selectors.
     *
     * @return list<array<string, mixed>>
     */
    public function listAnnotatedEggs(): array
    {
        return Egg::with(['variables', 'nest'])
            ->orderBy('nest_id')
            ->orderBy('name')
            ->get()
            ->map(function (Egg $egg): array {
                $detectedLoaders = [];
                foreach (['vanilla', 'forge', 'neoforge', 'fabric', 'quilt'] as $loader) {
                    if ($this->scoreEggForLoader($egg, $loader) > 0) {
                        $detectedLoaders[] = $loader;
                    }
                }

                return [
                    'id' => (int) $egg->id,
                    'nestId' => (int) $egg->nest_id,
                    'nestName' => (string) ($egg->nest?->name ?? ''),
                    'name' => (string) $egg->name,
                    'description' => (string) ($egg->description ?? ''),
                    'dockerImages' => is_array($egg->docker_images) ? $egg->docker_images : [],
                    'variables' => $egg->variables->map(fn (EggVariable $v): string => (string) $v->env_variable)->values()->all(),
                    'detectedLoaders' => $detectedLoaders,
                ];
            })
            ->values()
            ->all();
    }

    public function selectDockerImage(int $javaMajorVersion, ?Egg $egg = null): string
    {
        $bucket = $javaMajorVersion <= 8 ? 8 : ($javaMajorVersion <= 17 ? 17 : 21);
        $defaultImage = sprintf('ghcr.io/pterodactyl/yolks:java_%d', $bucket);

        if ($egg !== null && is_array($egg->docker_images)) {
            $suffix = sprintf('java_%d', $bucket);
            foreach ($egg->docker_images as $image) {
                if (is_string($image) && str_contains(strtolower($image), $suffix)) {
                    return $image;
                }
            }
        }

        return $defaultImage;
    }

    /**
     * @return array<string, string>
     */
    public function buildDesiredEnvironment(string $mcVersion, string $loaderType, ?string $loaderVersion): array
    {
        $env = [
            'MINECRAFT_VERSION' => $mcVersion,
            'MC_VERSION' => $mcVersion,
        ];

        switch ($loaderType) {
            case 'forge':
                if ($loaderVersion !== null && $loaderVersion !== '') {
                    $env['FORGE_VERSION'] = $loaderVersion;
                }
                break;

            case 'neoforge':
                if ($loaderVersion !== null && $loaderVersion !== '') {
                    $env['NEOFORGE_VERSION'] = $loaderVersion;
                }
                break;

            case 'fabric':
                if ($loaderVersion !== null && $loaderVersion !== '') {
                    $env['FABRIC_VERSION'] = $loaderVersion;
                    $env['LOADER_VERSION'] = $loaderVersion;
                }
                break;

            case 'quilt':
                if ($loaderVersion !== null && $loaderVersion !== '') {
                    $env['QUILT_VERSION'] = $loaderVersion;
                    $env['LOADER_VERSION'] = $loaderVersion;
                }
                break;

            case 'vanilla':
            default:
                $env['VANILLA_VERSION'] = $mcVersion;
                break;
        }

        return $env;
    }

    private function normalizeJavaMajorVersion(int $recommendedMajor, string $mcVersion): int
    {
        if ($recommendedMajor >= 8) {
            return $recommendedMajor;
        }

        if (preg_match('/^(\d+)\.(\d+)(?:\.(\d+))?/', ltrim($mcVersion, 'vV'), $m) === 1) {
            $major = (int) $m[1];
            $minor = (int) $m[2];
            $patch = isset($m[3]) ? (int) $m[3] : 0;

            if ($major > 1 || $minor > 20 || ($minor === 20 && $patch >= 5)) {
                return 21;
            }

            if ($minor >= 17) {
                return 17;
            }

            return 8;
        }

        return 21;
    }

    /**
     * @param Collection<int, Egg> $eggs
     * @param array<string, mixed> $config
     * @return array{egg: ?Egg, matchMethod: string, warnings: list<string>}
     */
    private function resolveEgg(Collection $eggs, string $loaderType, array $config, ?int $overrideEggId): array
    {
        $warnings = [];

        if ($overrideEggId !== null && $overrideEggId > 0) {
            $override = $eggs->firstWhere('id', $overrideEggId);
            if ($override instanceof Egg) {
                return ['egg' => $override, 'matchMethod' => 'override', 'warnings' => $warnings];
            }
            $warnings[] = sprintf('Requested Egg override ID %d was not found; falling back to config/auto-detect.', $overrideEggId);
        }

        $configKey = sprintf('egg_id_%s', $loaderType);
        $configuredId = (int) ($config[$configKey] ?? 0);
        if ($configuredId > 0) {
            $configured = $eggs->firstWhere('id', $configuredId);
            if ($configured instanceof Egg) {
                return ['egg' => $configured, 'matchMethod' => 'config', 'warnings' => $warnings];
            }
            $warnings[] = sprintf('Configured %s=%d was not found; falling back to auto-detect.', $configKey, $configuredId);
        }

        $bestEgg = null;
        $bestScore = 0;

        foreach ($eggs as $egg) {
            $score = $this->scoreEggForLoader($egg, $loaderType);
            if ($score > $bestScore) {
                $bestScore = $score;
                $bestEgg = $egg;
            }
        }

        return [
            'egg' => $bestEgg,
            'matchMethod' => 'auto',
            'warnings' => $warnings,
        ];
    }

    private function scoreEggForLoader(Egg $egg, string $loaderType): int
    {
        $name = strtolower((string) $egg->name);
        $description = strtolower((string) ($egg->description ?? ''));
        $startup = strtolower((string) $egg->startup);
        $nestName = strtolower((string) ($egg->nest?->name ?? ''));
        $envVars = $egg->variables
            ->map(fn (EggVariable $v): string => strtoupper((string) $v->env_variable))
            ->all();

        $score = 0;

        if (str_contains($nestName, 'minecraft')) {
            $score += 10;
        }

        switch ($loaderType) {
            case 'neoforge':
                if (str_contains($name, 'neoforge')) {
                    $score += 100;
                }
                if (in_array('NEOFORGE_VERSION', $envVars, true)) {
                    $score += 60;
                }
                if (str_contains($description, 'neoforge') || str_contains($startup, 'neoforge')) {
                    $score += 30;
                }
                if ($score <= 10) {
                    return 0;
                }
                break;

            case 'forge':
                // Prevent Forge from matching NeoForge unless explicitly desired
                if (str_contains($name, 'neoforge') || in_array('NEOFORGE_VERSION', $envVars, true)) {
                    return 0;
                }
                if (str_contains($name, 'forge')) {
                    $score += 100;
                }
                if (in_array('FORGE_VERSION', $envVars, true)) {
                    $score += 60;
                }
                if (str_contains($description, 'forge') || str_contains($startup, 'forge')) {
                    $score += 30;
                }
                if ($score <= 10) {
                    return 0;
                }
                break;

            case 'fabric':
                if (str_contains($name, 'fabric')) {
                    $score += 100;
                }
                if (in_array('FABRIC_VERSION', $envVars, true)) {
                    $score += 60;
                }
                if (in_array('LOADER_VERSION', $envVars, true) && str_contains($name, 'fabric')) {
                    $score += 20;
                }
                if (str_contains($description, 'fabric')) {
                    $score += 25;
                }
                if ($score <= 10) {
                    return 0;
                }
                break;

            case 'quilt':
                if (str_contains($name, 'quilt')) {
                    $score += 100;
                }
                if (in_array('QUILT_VERSION', $envVars, true)) {
                    $score += 60;
                }
                if (str_contains($description, 'quilt')) {
                    $score += 25;
                }
                if ($score <= 10) {
                    return 0;
                }
                break;

            case 'vanilla':
            default:
                if (str_contains($name, 'vanilla')) {
                    $score += 100;
                } elseif (str_contains($name, 'paper') || str_contains($name, 'purpur')) {
                    $score += 40;
                }
                if (in_array('VANILLA_VERSION', $envVars, true)) {
                    $score += 40;
                }
                if (
                    str_contains($name, 'forge') ||
                    str_contains($name, 'fabric') ||
                    str_contains($name, 'quilt') ||
                    str_contains($name, 'bedrock')
                ) {
                    return 0;
                }
                if ($score <= 10) {
                    return 0;
                }
                break;
        }

        return $score;
    }

    /**
     * @param array<string, string> $desiredEnv
     * @return array<string, string>
     */
    private function mapEnvironmentToEggVariables(Egg $egg, array $desiredEnv): array
    {
        $applied = [];
        foreach ($egg->variables as $variable) {
            $envName = strtoupper((string) $variable->env_variable);
            if (array_key_exists($envName, $desiredEnv)) {
                $applied[$envName] = $desiredEnv[$envName];
            }
        }

        return $applied;
    }

    /**
     * @param array<string, string> $desiredEnv
     */
    private function syncServerVariables(Server $server, Egg $egg, array $desiredEnv): void
    {
        foreach ($egg->variables as $eggVariable) {
            $envName = strtoupper((string) $eggVariable->env_variable);
            $value = $desiredEnv[$envName] ?? null;

            $existing = ServerVariable::query()
                ->where('server_id', $server->id)
                ->where('variable_id', $eggVariable->id)
                ->first();

            if ($existing !== null) {
                if ($value !== null) {
                    $existing->variable_value = $value;
                    $existing->save();
                }
                continue;
            }

            ServerVariable::query()->create([
                'server_id' => $server->id,
                'variable_id' => $eggVariable->id,
                'variable_value' => $value ?? (string) $eggVariable->default_value,
            ]);
        }
    }
}
