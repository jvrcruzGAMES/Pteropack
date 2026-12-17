<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;
use Pterodactyl\Models\Server;

class InstallPpackRequest extends FormRequest
{
    public function authorize(): bool
    {
        /** @var ?Server $server */
        $server = $this->route('server');
        $user = $this->user();

        if (!$server instanceof Server || $user === null) {
            return false;
        }

        if (!$user->can('ext.pterounpacker.install', $server)) {
            return false;
        }

        if ($this->boolean('delete_userdata', false) && !$user->can('ext.pterounpacker.delete_userdata', $server)) {
            return false;
        }

        return true;
    }

    protected function prepareForValidation(): void
    {
        if (!$this->has('delete_userdata')) {
            $this->merge(['delete_userdata' => false]);
        }
        if (!$this->has('install_software')) {
            $this->merge(['install_software' => true]);
        }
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
            'install_software' => ['sometimes', 'boolean'],
            'egg_id' => ['nullable', 'integer', 'min:1'],
            'delete_userdata' => ['sometimes', 'boolean'],
            'userdata_to_delete' => ['nullable', 'array'],
            'userdata_to_delete.*' => ['string', 'max:255'],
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
