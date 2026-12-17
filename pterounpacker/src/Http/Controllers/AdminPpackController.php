<?php

declare(strict_types=1);

namespace Pteropack\Pterounpacker\Http\Controllers;

use Illuminate\Auth\Access\AuthorizationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Pteropack\Pterounpacker\Services\SoftwareSelectorService;

class AdminPpackController extends Controller
{
    public function __construct(
        private readonly SoftwareSelectorService $softwareSelector,
    ) {
    }

    public function eggs(Request $request): JsonResponse
    {
        $user = $request->user();
        if ($user === null || !$user->root_admin) {
            throw new AuthorizationException('Root administrator privileges are required.');
        }

        return response()->json([
            'data' => $this->softwareSelector->listAnnotatedEggs(),
        ]);
    }
}
