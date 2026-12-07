@extends('layouts.site')

@section('title', __('app.pwa.page_title'))

@section('content')
    <section class="hero">
        <div class="container">
            <div class="site-section-head mb-0">
                <h1 class="hero-title">{{ __('app.pwa.page_title') }}</h1>
                <p class="hero-text">{{ __('app.pwa.page_text') }}</p>

                <div class="hero-actions align-items-center">
                    <button type="button" class="btn btn-site btn-lg" data-pwa-install hidden>
                        <i class="bi bi-download me-2" aria-hidden="true"></i>{{ __('app.pwa.install') }}
                    </button>
                    <span class="app-status" data-pwa-status
                          data-text-installed="{{ __('app.pwa.status_installed') }}"
                          data-text-manual="{{ __('app.pwa.status_manual') }}">
                        <i class="bi bi-info-circle" aria-hidden="true"></i>
                        <span data-pwa-status-text>{{ __('app.pwa.status_manual') }}</span>
                    </span>
                </div>
            </div>
        </div>
    </section>

    <section class="site-section site-section-alt">
        <div class="container">
            <div class="site-section-head">
                <h2 class="site-h2">{{ __('app.pwa.points_title') }}</h2>
            </div>
            <ul class="app-points">
                @foreach (['window' => 'bi-window', 'shortcuts' => 'bi-lightning-charge', 'devices' => 'bi-phone', 'theme' => 'bi-moon-stars', 'batch' => 'bi-collection', 'compare' => 'bi-layout-split'] as $key => $icon)
                    <li class="app-point">
                        <i class="bi {{ $icon }}" aria-hidden="true"></i>
                        <h3>{{ __('app.pwa.points.'.$key.'.title') }}</h3>
                        <p>{{ __('app.pwa.points.'.$key.'.text') }}</p>
                    </li>
                @endforeach
            </ul>
        </div>
    </section>

    {{-- تطبيق أندرويد المبني (APK). رابط التنزيل يظهر فقط إن كان الملف مبنيًّا فعلًا --}}
    <section class="site-section">
        <div class="container">
            <div class="site-section-head">
                <h2 class="site-h2">{{ __('app.native.title') }}</h2>
                <p class="site-lead mb-0">{{ __('app.native.text') }}</p>
            </div>
            <div class="app-steps" style="grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr));">
                <div class="app-step">
                    <h3><i class="bi bi-android2" aria-hidden="true"></i>{{ __('app.native.android.title') }}</h3>
                    <ol>
                        @foreach (__('app.native.android.items') as $item)
                            <li>{{ $item }}</li>
                        @endforeach
                    </ol>
                    @if (is_file(public_path('downloads/AIMediaVerifier.apk')))
                        <a href="{{ asset('downloads/AIMediaVerifier.apk') }}" class="btn btn-site btn-sm mt-3" download>
                            <i class="bi bi-download me-2" aria-hidden="true"></i>{{ __('app.native.android.download') }}
                        </a>
                    @endif
                </div>
            </div>
        </div>
    </section>

    <section class="site-section site-section-alt">
        <div class="container">
            <div class="site-section-head">
                <h2 class="site-h2">{{ __('app.pwa.steps_title') }}</h2>
                <p class="site-lead mb-0">{{ __('app.pwa.steps_text') }}</p>
            </div>
            <div class="app-steps">
                @foreach (['android' => 'bi-android2', 'iphone' => 'bi-apple', 'desktop' => 'bi-laptop'] as $key => $icon)
                    <div class="app-step">
                        <h3><i class="bi {{ $icon }}" aria-hidden="true"></i>{{ __('app.pwa.steps.'.$key.'.title') }}</h3>
                        <ol>
                            @foreach (__('app.pwa.steps.'.$key.'.items') as $item)
                                <li>{{ $item }}</li>
                            @endforeach
                        </ol>
                    </div>
                @endforeach
            </div>
            <p class="site-note mt-4 mb-0">
                <i class="bi bi-wifi" aria-hidden="true"></i>
                <span>{{ __('app.pwa.connection_note') }}</span>
            </p>
        </div>
    </section>
@endsection
