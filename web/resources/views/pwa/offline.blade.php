{{-- صفحة «لا يوجد اتصال»: مستقلة تمامًا (بلا ملفات خارجية) لأن عامل الخدمة يعرضها من التخزين المحلي --}}
<!DOCTYPE html>
<html lang="{{ app()->getLocale() }}" dir="{{ config('aimv.locales.'.app()->getLocale().'.dir', 'rtl') }}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex">
    <title>{{ __('app.pwa.offline_title') }} | {{ __('app.name') }}</title>
    <style>
        :root { color-scheme: light dark; }
        body {
            margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 1.5rem;
            font-family: 'Cairo', system-ui, -apple-system, 'Segoe UI', Tahoma, sans-serif; line-height: 1.8;
            background: #f6f9fc; color: #1b2a3a;
        }
        main { max-width: 26rem; text-align: center; }
        img { width: 72px; height: 72px; border-radius: 16px; }
        h1 { font-size: 1.35rem; margin: 1rem 0 .5rem; }
        p { margin: 0 0 1.5rem; color: #5d6d80; }
        button {
            font: inherit; font-weight: 700; color: #fff; background: #2f6db0; border: 0; border-radius: 8px;
            padding: .65rem 1.5rem; min-height: 44px; cursor: pointer;
        }
        @media (prefers-color-scheme: dark) {
            body { background: #0c0d10; color: #eceef2; }
            p { color: #9aa2ae; }
        }
    </style>
</head>
<body>
    <main>
        <img src="/icons/icon-192.png" alt="">
        <h1>{{ __('app.pwa.offline_title') }}</h1>
        <p>{{ __('app.pwa.offline_text') }}</p>
        <button type="button" onclick="location.reload()">{{ __('app.pwa.offline_retry') }}</button>
    </main>
</body>
</html>
