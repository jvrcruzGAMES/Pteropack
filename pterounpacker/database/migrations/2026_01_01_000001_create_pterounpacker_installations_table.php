<?php

declare(strict_types=1);

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public function up(): void
    {
        Schema::create('pterounpacker_installations', function (Blueprint $table): void {
            $table->id();
            $table->unsignedInteger('server_id')->index();
            $table->unsignedInteger('user_id')->nullable()->index();
            $table->string('pack_name');
            $table->string('pack_slug')->index();
            $table->string('pack_version');
            $table->string('minecraft_version');
            $table->string('mod_loader_type', 32);
            $table->string('mod_loader_version')->nullable();
            $table->unsignedSmallInteger('java_major_version')->default(21);
            $table->unsignedInteger('egg_id')->nullable();
            $table->boolean('software_installed')->default(false);
            $table->boolean('delete_userdata')->default(false);
            $table->json('deleted_userdata_entries')->nullable();
            $table->json('kept_userdata_entries')->nullable();
            $table->unsignedInteger('file_count')->default(0);
            $table->unsignedBigInteger('total_bytes')->default(0);
            $table->string('status', 32)->default('completed')->index();
            $table->text('error_message')->nullable();
            $table->json('manifest_json')->nullable();
            $table->timestamp('installed_at')->nullable();
            $table->timestamps();

            $table->foreign('server_id')
                ->references('id')
                ->on('servers')
                ->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('pterounpacker_installations');
    }
};
