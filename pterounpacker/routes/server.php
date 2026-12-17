<?php

declare(strict_types=1);

use Illuminate\Support\Facades\Route;
use Pteropack\Pterounpacker\Http\Controllers\ServerPpackController;

Route::get('/status', [ServerPpackController::class, 'status'])
    ->name('status');

Route::post('/inspect', [ServerPpackController::class, 'inspect'])
    ->name('inspect');

Route::post('/install', [ServerPpackController::class, 'install'])
    ->name('install');

Route::get('/history', [ServerPpackController::class, 'history'])
    ->name('history');
