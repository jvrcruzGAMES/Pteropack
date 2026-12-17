<?php

declare(strict_types=1);

use Illuminate\Support\Facades\Route;
use Pteropack\Pterounpacker\Http\Controllers\AdminPpackController;

Route::get('/eggs', [AdminPpackController::class, 'eggs'])
    ->name('eggs');
