@if ($media->media_type === \App\Enums\MediaType::Image)
    @php
        $lookup = session('image_web_search');
        $webResult = ($lookup['id'] ?? null) === $verification->id ? $lookup['result'] : null;
        $automaticResult = app(\App\Services\Media\ImageWebSearch::class)->findExactArchiveMatch($media);
    @endphp
    <section class="aimv-card case-block p-4 mb-4" aria-labelledby="image-web-search-title">
        <h2 id="image-web-search-title" class="h5">{{ __('image_web_search.title') }}</h2>
        <p role="status">{{ __('image_web_search.'.$automaticResult['state']) }}</p>
        @foreach ($automaticResult['pages'] ?? [] as $page)
            <p><a href="{{ $page['url'] }}" target="_blank" rel="noopener noreferrer">{{ $page['title'] }}</a></p>
        @endforeach
        <p>{{ __('image_web_search.help') }}</p>
        @if (config('services.image_web_search.key'))
            <form action="{{ $webSearchUrl }}" method="POST" class="mb-3">
                @csrf
                <button type="submit" class="btn btn-outline-primary">{{ __('image_web_search.submit') }}</button>
                <div class="form-text">{{ __('image_web_search.consent') }}</div>
            </form>
        @endif
        <form action="{{ $webSearchUrl }}" method="POST" class="mb-3">
            @csrf
            <label for="archive-query" class="form-label">{{ __('image_web_search.archive_label') }}</label>
            <div class="input-group">
                <input id="archive-query" name="archive_query" type="search" class="form-control" minlength="2" maxlength="160"
                       value="{{ old('archive_query', $webResult['query'] ?? '') }}" required>
                <button type="submit" class="btn btn-outline-primary">{{ __('image_web_search.archive_submit') }}</button>
            </div>
            <div class="form-text">{{ __('image_web_search.archive_help') }}</div>
            @error('archive_query')
                <div class="text-danger">{{ $message }}</div>
            @enderror
        </form>
        <p><a href="https://tineye.com/" target="_blank" rel="noopener noreferrer">{{ __('image_web_search.tineye') }}</a></p>
        @if ($webResult)
            <p role="status">{{ __('image_web_search.'.$webResult['state']) }}</p>
            @if (! empty($webResult['pages']))
                <ul class="mb-0">
                    @foreach ($webResult['pages'] as $page)
                        <li>
                            <a href="{{ $page['url'] }}" target="_blank" rel="noopener noreferrer">{{ $page['title'] }}</a>
                            @if ($page['full'] !== null)
                                <small class="text-muted">{{ __('image_web_search.'.($page['full'] ? 'full' : 'related')) }}</small>
                            @endif
                        </li>
                    @endforeach
                </ul>
            @endif
        @endif
    </section>
@endif
