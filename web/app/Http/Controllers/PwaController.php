<?php

namespace App\Http\Controllers;

use Illuminate\Http\JsonResponse;
use Illuminate\View\View;

/**
 * التطبيق القابل للتثبيت (PWA): ملف التعريف بلغة الواجهة، صفحة «لا يوجد اتصال»، وصفحة التعريف بالتطبيق.
 * التطبيق هو الموقع نفسه بنافذة مستقلة؛ التحليل يبقى على الخادم ولا تُخزَّن أي صفحة خاصة في الجهاز.
 */
class PwaController extends Controller
{
    public function manifest(): JsonResponse
    {
        $locale = app()->getLocale();
        $icon = fn (string $file, string $size, string $purpose = 'any') => [
            'src' => asset('icons/'.$file), 'sizes' => $size, 'type' => 'image/png', 'purpose' => $purpose,
        ];
        $shortcutIcons = [$icon('icon-192.png', '192x192')];

        return response()->json([
            'id' => '/',
            'name' => __('app.name'),
            'short_name' => __('app.short_name'),
            'description' => __('app.tagline'),
            'lang' => $locale,
            'dir' => config('aimv.locales.'.$locale.'.dir', 'rtl'),
            'start_url' => '/?source=pwa',
            'scope' => '/',
            'display' => 'standalone',
            'orientation' => 'any',
            'background_color' => '#f6f9fc',
            'theme_color' => '#f6f9fc',
            'categories' => ['utilities', 'security', 'productivity'],
            'icons' => [
                $icon('icon-192.png', '192x192'),
                $icon('icon-512.png', '512x512'),
                $icon('maskable-512.png', '512x512', 'maskable'),
            ],
            'shortcuts' => [
                ['name' => __('app.pwa.shortcut_new'), 'url' => '/verifications/new', 'icons' => $shortcutIcons],
                ['name' => __('app.pwa.shortcut_history'), 'url' => '/verifications', 'icons' => $shortcutIcons],
                ['name' => __('app.pwa.shortcut_compare'), 'url' => '/verifications/compare', 'icons' => $shortcutIcons],
            ],
        ], 200, ['Content-Type' => 'application/manifest+json'], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    }

    public function offline(): View
    {
        return view('pwa.offline');
    }

    public function app(): View
    {
        return view('pages.app');
    }
}
