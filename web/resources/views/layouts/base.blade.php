<!DOCTYPE html>
<html lang="{{ app()->getLocale() }}" dir="{{ config('aimv.locales.'.app()->getLocale().'.dir', 'rtl') }}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="csrf-token" content="{{ csrf_token() }}">
    <title>@yield('title', __('app.name')) | {{ __('app.name') }}</title>
    <meta name="description" content="@yield('description', __('app.tagline'))">

    {{-- التطبيق القابل للتثبيت (PWA) --}}
    <link rel="manifest" href="{{ route('pwa.manifest') }}">
    <meta name="theme-color" content="#f6f9fc">
    <meta name="mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-title" content="{{ __('app.short_name') }}">
    <link rel="icon" type="image/png" sizes="192x192" href="{{ asset('icons/icon-192.png') }}">
    <link rel="apple-touch-icon" href="{{ asset('icons/apple-touch-icon.png') }}">

    {{-- الوضع الداكن: يُطبَّق قبل رسم الصفحة لتفادي وميض الأبيض. صفحات الطباعة تبقى فاتحة دائمًا --}}
    @unless (trim($__env->yieldContent('light-only')))
        <script>
            (function () {
                try {
                    if (localStorage.getItem('aimv-theme') === 'dark') {
                        var root = document.documentElement;
                        root.setAttribute('data-theme', 'dark');
                        root.setAttribute('data-bs-theme', 'dark');
                        document.querySelector('meta[name="theme-color"]').setAttribute('content', '#0c0d10');
                    }
                } catch (e) {}
            })();
        </script>
    @endunless

    @vite([app()->getLocale() === 'ar' ? 'resources/css/app-rtl.css' : 'resources/css/app-ltr.css', 'resources/js/app.js'])
    @stack('head')
</head>
<body>
    <a class="skip-link" href="#main">{{ __('app.skip_to_content') }}</a>
    @yield('body')
    @stack('scripts')
</body>
</html>
