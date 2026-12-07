<?php

namespace App\Services\Media;

use App\Enums\MediaType;
use App\Models\MediaFile;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Storage;

final class ImageWebSearch
{
    public function findExactArchiveMatch(MediaFile $media): array
    {
        if (! $media->existsOnDisk()) {
            return ['state' => 'file_missing'];
        }

        return Cache::remember('image-archive-v1:'.$media->sha256, 600, function () use ($media) {
            $stream = Storage::disk($media->disk)->readStream($media->path);
            if (! is_resource($stream)) {
                return ['state' => 'file_missing'];
            }

            try {
                $hash = hash_init('sha1');
                hash_update_stream($hash, $stream);
                $sha1 = hash_final($hash);
            } finally {
                fclose($stream);
            }

            try {
                $response = Http::connectTimeout(2)->timeout(4)
                    ->withUserAgent('AIMV/1.0 (image source lookup)')
                    ->get('https://commons.wikimedia.org/w/api.php', [
                        'action' => 'query', 'format' => 'json', 'list' => 'allimages',
                        'aisha1' => $sha1, 'ailimit' => 6,
                    ]);
            } catch (ConnectionException) {
                return ['state' => 'unavailable'];
            }

            $images = $response->json('query.allimages');
            if (! $response->successful() || ! is_array($images)) {
                return ['state' => 'unavailable'];
            }

            $pages = collect($images)
                ->filter(fn ($image) => is_string($image['name'] ?? null) && $image['name'] !== '')
                ->map(fn ($image) => [
                    'title' => $image['name'],
                    'url' => 'https://commons.wikimedia.org/wiki/File:'.rawurlencode($image['name']),
                ])->values()->all();

            return ['state' => $pages ? 'exact_found' : 'exact_empty', 'pages' => $pages];
        });
    }

    public function searchArchive(string $query): array
    {
        try {
            $response = Http::timeout(10)
                ->withUserAgent('AIMV/1.0 (image source lookup)')
                ->get('https://commons.wikimedia.org/w/api.php', [
                    'action' => 'query',
                    'list' => 'search',
                    'srsearch' => $query,
                    'srnamespace' => 6,
                    'srlimit' => 6,
                    'srprop' => '',
                    'format' => 'json',
                ]);
        } catch (ConnectionException) {
            return ['state' => 'unavailable'];
        }

        $results = $response->json('query.search');
        if (! $response->successful() || ! is_array($results)) {
            return ['state' => 'unavailable'];
        }

        $pages = collect($results)
            ->filter(fn ($item) => is_int($item['pageid'] ?? null) && is_string($item['title'] ?? null))
            ->map(fn ($item) => [
                'url' => 'https://commons.wikimedia.org/?curid='.$item['pageid'],
                'title' => preg_replace('/^File:/', '', $item['title']),
                'full' => null,
            ])->values()->all();

        return ['state' => $pages ? 'archive_found' : 'archive_empty', 'pages' => $pages, 'query' => $query];
    }

    public function search(MediaFile $media): array
    {
        $key = config('services.image_web_search.key');
        if (! $key) {
            return ['state' => 'unconfigured'];
        }

        // Keep the base64 request within the provider's JSON size limit.
        if ($media->media_type !== MediaType::Image || ! $media->existsOnDisk() || $media->size_bytes > 7_000_000) {
            return ['state' => 'unsupported'];
        }

        $image = Storage::disk($media->disk)->get($media->path);
        if (! is_string($image) || $image === '' || strlen($image) > 7_000_000) {
            return ['state' => 'unsupported'];
        }

        try {
            $response = Http::timeout(15)
                ->withHeader('X-Goog-Api-Key', $key)
                ->post('https://vision.googleapis.com/v1/images:annotate', [
                    'requests' => [[
                        'image' => ['content' => base64_encode($image)],
                        'features' => [['type' => 'WEB_DETECTION', 'maxResults' => 10]],
                    ]],
                ]);
        } catch (ConnectionException) {
            return ['state' => 'unavailable'];
        }

        $annotation = $response->json('responses.0');
        if (! $response->successful() || ! is_array($annotation) || isset($annotation['error'])) {
            return ['state' => 'unavailable'];
        }

        $pages = collect(data_get($annotation, 'webDetection.pagesWithMatchingImages', []))
            ->filter(fn ($page) => is_array($page) && is_string($page['url'] ?? null)
                && filter_var($page['url'], FILTER_VALIDATE_URL) && in_array(parse_url($page['url'], PHP_URL_SCHEME), ['https', 'http'], true))
            ->sortByDesc(fn ($page) => ! empty($page['fullMatchingImages']))
            ->unique('url')->take(6)
            ->map(fn ($page) => [
                'url' => $page['url'],
                'title' => trim(strip_tags((string) ($page['pageTitle'] ?? ''))) ?: parse_url($page['url'], PHP_URL_HOST),
                'full' => ! empty($page['fullMatchingImages']),
            ])->values()->all();

        return ['state' => $pages ? 'found' : 'no_matches', 'pages' => $pages];
    }
}
