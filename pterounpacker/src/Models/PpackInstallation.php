<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Pterodactyl\Models\Egg;
use Pterodactyl\Models\Server;
use Pterodactyl\Models\User;

class PpackInstallation extends Model
{
    protected $table = 'pterounpacker_installations';

    protected $fillable = [
        'server_id',
        'user_id',
        'pack_name',
        'pack_slug',
        'pack_version',
        'minecraft_version',
        'mod_loader_type',
        'mod_loader_version',
        'java_major_version',
        'egg_id',
        'software_installed',
        'delete_userdata',
        'deleted_userdata_entries',
        'kept_userdata_entries',
        'file_count',
        'total_bytes',
        'status',
        'error_message',
        'manifest_json',
        'installed_at',
    ];

    protected $casts = [
        'server_id' => 'integer',
        'user_id' => 'integer',
        'java_major_version' => 'integer',
        'egg_id' => 'integer',
        'software_installed' => 'boolean',
        'delete_userdata' => 'boolean',
        'deleted_userdata_entries' => 'array',
        'kept_userdata_entries' => 'array',
        'file_count' => 'integer',
        'total_bytes' => 'integer',
        'manifest_json' => 'array',
        'installed_at' => 'datetime',
    ];

    public function server(): BelongsTo
    {
        return $this->belongsTo(Server::class);
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(User::class);
    }

    public function egg(): BelongsTo
    {
        return $this->belongsTo(Egg::class);
    }
}
