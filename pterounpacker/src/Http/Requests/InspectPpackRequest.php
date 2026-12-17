<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;
use Pterodactyl\Models\Server;

class InspectPpackRequest extends FormRequest
{
    public function authorize(): bool
    {
        /** @var ?Server $server */
        $server = $this->route('server');
        $user = $this->user();

        return $server instanceof Server
            && $user !== null
            && $user->can('ext.pterounpacker.view', $server);
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        $maxUploadKb = max(1, (int) ($this->extensionConfig('max_upload_mb', 2048))) * 1024;

        return [
            'archive' => [
                'nullable',
                'file',
                'required_without:server_path',
                'max:' . $maxUploadKb,
            ],
            'server_path' => [
                'nullable',
                'string',
                'required_without:archive',
                'max:512',
            ],
        ];
    }

    public function extensionConfig(?string $key = null, mixed $default = null): mixed
    {
        $config = config('extensions.pterounpacker', []);
        if (!is_array($config)) {
            $config = [];
        }

        if ($key === null) {
            return $config;
        }

        return $config[$key] ?? $default;
    }
}
