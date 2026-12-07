{{-- زر التبديل بين الوضع الفاتح والداكن (المنطق في app.js، والاختيار يُحفظ في المتصفح)، وزر تثبيت التطبيق يظهر فقط حين يتيح المتصفح التثبيت --}}
<button type="button" class="icon-btn" data-pwa-install hidden
        aria-label="{{ __('app.pwa.install') }}" title="{{ __('app.pwa.install') }}">
    <i class="bi bi-download" aria-hidden="true"></i>
</button>
<button type="button" class="icon-btn theme-toggle" data-theme-toggle
        data-label-dark="{{ __('app.theme.to_dark') }}" data-label-light="{{ __('app.theme.to_light') }}"
        aria-label="{{ __('app.theme.to_dark') }}" title="{{ __('app.theme.to_dark') }}">
    <i class="bi bi-moon-stars" aria-hidden="true"></i>
    <i class="bi bi-sun" aria-hidden="true"></i>
</button>
