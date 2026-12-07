/*
 * AI Media Verifier — عامل الخدمة (Service Worker)
 * - الملفات الثابتة (CSS/JS/الخطوط/الأيقونات) تُخزَّن محليًا لتفتح الواجهة بسرعة.
 * - صفحات الموقع تُجلب دائمًا من الخادم ولا تُخزَّن أبدًا (قد تحتوي نتائج خاصة بالمستخدم).
 * - عند انقطاع الاتصال تظهر صفحة «لا يوجد اتصال» بدل خطأ المتصفح.
 */
const VERSION = 'aimv-v1';
const STATIC_CACHE = VERSION + '-static';
const OFFLINE_URL = '/offline';
const PRECACHE = [OFFLINE_URL, '/icons/icon-192.png', '/icons/icon-512.png'];
const STATIC_PREFIXES = ['/build/assets/', '/icons/', '/image/'];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(STATIC_CACHE)
            .then((cache) => cache.addAll(PRECACHE))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys()
            .then((keys) => Promise.all(keys.filter((key) => !key.startsWith(VERSION)).map((key) => caches.delete(key))))
            .then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', (event) => {
    const request = event.request;
    if (request.method !== 'GET') return;

    const url = new URL(request.url);
    if (url.origin !== self.location.origin) return;

    if (request.mode === 'navigate') {
        event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
        return;
    }

    if (STATIC_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) {
        event.respondWith(
            caches.match(request).then((cached) => cached || fetch(request).then((response) => {
                if (response.ok) {
                    const copy = response.clone();
                    caches.open(STATIC_CACHE).then((cache) => cache.put(request, copy));
                }
                return response;
            }))
        );
    }
});
