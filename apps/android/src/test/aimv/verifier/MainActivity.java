package test.aimv.verifier;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ImageView;
import android.widget.PopupMenu;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Locale;

/**
 * الشاشة الرئيسية: تعرض منصة AI Media Verifier نفسها داخل التطبيق (الحساب والسجل والنتائج كما في الموقع).
 * التحليل يجري على الخادم؛ التطبيق يضيف شاشة بدء، شريط تنقل سفليًا، رفع الملفات من الهاتف،
 * تنزيل تقارير PDF، زر الرجوع، ومطابقة ألوان النظام للوضع الفاتح/الداكن المختار في المنصة.
 */
public class MainActivity extends Activity {
    private static final int REQUEST_FILE = 41;

    private static final int LIGHT_BACKGROUND = 0xFFF6F9FC, LIGHT_SURFACE = 0xFFFFFFFF, LIGHT_LINE = 0xFFD9E3EE, LIGHT_MUTED = 0xFF5D6D80, LIGHT_ACCENT = 0xFF2F6DB0;
    private static final int DARK_BACKGROUND = 0xFF0C0D10, DARK_SURFACE = 0xFF16181D, DARK_LINE = 0xFF2B2F38, DARK_MUTED = 0xFF9AA2AE, DARK_ACCENT = 0xFF7FB2EA;

    private WebView web;
    private ProgressBar progress;
    private View error;
    private View splash;
    private ViewGroup[] tabs;
    private String server;
    private boolean dark;
    private Resources strings;
    private int activeTab = 0;
    private ValueCallback<Uri[]> fileCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // على المحاكي فقط: سكربت التشغيل يمرّر عنوان الخادم مع أمر الفتح فيتصل التطبيق مباشرة بلا شاشة الإعداد
        String passed = SetupActivity.normalize(getIntent().getStringExtra("server"));
        if (passed != null && SetupActivity.isEmulator()) {
            getSharedPreferences(SetupActivity.PREFS, MODE_PRIVATE).edit().putString(SetupActivity.KEY_SERVER, passed).apply();
        }

        server = getSharedPreferences(SetupActivity.PREFS, MODE_PRIVATE).getString(SetupActivity.KEY_SERVER, null);
        if (server == null) {
            openSetup();
            return;
        }

        setContentView(R.layout.activity_main);
        web = (WebView) findViewById(R.id.web);
        progress = (ProgressBar) findViewById(R.id.progress);
        error = findViewById(R.id.error);
        splash = findViewById(R.id.splash);
        ((TextView) findViewById(R.id.error_address)).setText(server);

        findViewById(R.id.retry).setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                error.setVisibility(View.GONE);
                web.reload();
            }
        });
        findViewById(R.id.change).setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                openSetup();
            }
        });

        strings = getResources();
        setUpNavigation();

        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setSupportMultipleWindows(false);
        settings.setTextZoom(100);
        settings.setUserAgentString(settings.getUserAgentString() + " AIMVApp/1.1");
        CookieManager.getInstance().setAcceptCookie(true);

        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setBackgroundColor(LIGHT_BACKGROUND);
        web.addJavascriptInterface(new Bridge(), "AimvApp");
        web.setWebViewClient(new PlatformClient());
        web.setWebChromeClient(new PlatformChrome());
        web.setDownloadListener(new ReportDownloader());

        applyTheme(false);
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) {
            web.loadUrl(server + "/?source=android");
        }
    }

    private void openSetup() {
        startActivity(new Intent(this, SetupActivity.class));
        finish();
    }

    private boolean isPlatformUrl(Uri uri) {
        Uri base = Uri.parse(server);
        return base.getHost() != null && base.getHost().equals(uri.getHost()) && base.getPort() == uri.getPort();
    }

    // ---------------------------------------------------------------- التنقل السفلي

    private void setUpNavigation() {
        tabs = new ViewGroup[] {
            (ViewGroup) findViewById(R.id.nav_home),
            (ViewGroup) findViewById(R.id.nav_check),
            (ViewGroup) findViewById(R.id.nav_history),
            (ViewGroup) findViewById(R.id.nav_more),
        };
        final String[] paths = {"/", "/verifications/new", "/verifications"};

        for (int i = 0; i < paths.length; i++) {
            final String path = paths[i];
            tabs[i].setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View view) {
                    open(path);
                }
            });
        }
        tabs[3].setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                showMore(view);
            }
        });
    }

    private void open(String path) {
        error.setVisibility(View.GONE);
        web.loadUrl(server + path);
    }

    private void showMore(View anchor) {
        PopupMenu menu = new PopupMenu(this, anchor);
        menu.inflate(R.menu.more);
        // عناوين القائمة بلغة المنصة الحالية لا بلغة الهاتف
        int[][] titles = {{R.id.menu_compare, R.string.menu_compare}, {R.id.menu_account, R.string.menu_account}, {R.id.menu_theme, R.string.menu_theme},
            {R.id.menu_language, R.string.menu_language}, {R.id.menu_reload, R.string.menu_reload}, {R.id.menu_server, R.string.error_change}};
        for (int[] title : titles) {
            menu.getMenu().findItem(title[0]).setTitle(strings.getString(title[1]));
        }
        menu.setOnMenuItemClickListener(new PopupMenu.OnMenuItemClickListener() {
            @Override
            public boolean onMenuItemClick(MenuItem item) {
                int id = item.getItemId();
                if (id == R.id.menu_compare) {
                    open("/verifications/compare");
                } else if (id == R.id.menu_account) {
                    open("/profile");
                } else if (id == R.id.menu_theme) {
                    web.evaluateJavascript("var b = document.querySelector('[data-theme-toggle]'); if (b) b.click();", null);
                } else if (id == R.id.menu_language) {
                    web.evaluateJavascript("location.href = '/lang/' + (document.documentElement.lang === 'ar' ? 'en' : 'ar')", null);
                } else if (id == R.id.menu_reload) {
                    error.setVisibility(View.GONE);
                    web.reload();
                } else if (id == R.id.menu_server) {
                    openSetup();
                }
                return true;
            }
        });
        menu.show();
    }

    /** يميّز الوجهة الحالية في الشريط السفلي بحسب مسار الصفحة المعروضة. */
    private void highlight(String url) {
        String path = url == null ? "/" : Uri.parse(url).getPath();
        if (path == null) {
            path = "/";
        }
        if (path.startsWith("/verifications/new")) {
            activeTab = 1;
        } else if (path.startsWith("/verifications") || path.startsWith("/reports")) {
            activeTab = 2;
        } else if (path.equals("/") || path.startsWith("/dashboard")) {
            activeTab = 0;
        } else {
            activeTab = -1;
        }
        paintTabs();
    }

    private void paintTabs() {
        int accent = dark ? DARK_ACCENT : LIGHT_ACCENT;
        int muted = dark ? DARK_MUTED : LIGHT_MUTED;
        for (int i = 0; i < tabs.length; i++) {
            int color = i == activeTab ? accent : muted;
            ((ImageView) tabs[i].getChildAt(0)).setImageTintList(ColorStateList.valueOf(color));
            ((TextView) tabs[i].getChildAt(1)).setTextColor(color);
        }
    }

    /** ألوان النظام (شريط الحالة، شريط التنقل، الخلفية) تتبع الوضع المختار في المنصة. */
    private void applyTheme(boolean useDark) {
        dark = useDark;
        int background = dark ? DARK_BACKGROUND : LIGHT_BACKGROUND;
        int surface = dark ? DARK_SURFACE : LIGHT_SURFACE;

        getWindow().setStatusBarColor(background);
        getWindow().setNavigationBarColor(surface);
        int flags = getWindow().getDecorView().getSystemUiVisibility();
        flags = dark ? flags & ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR : flags | View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            flags = dark ? flags & ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : flags | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        }
        getWindow().getDecorView().setSystemUiVisibility(flags);

        findViewById(R.id.root).setBackgroundColor(background);
        findViewById(R.id.nav).setBackgroundColor(surface);
        findViewById(R.id.nav_line).setBackgroundColor(dark ? DARK_LINE : LIGHT_LINE);
        web.setBackgroundColor(background);
        paintTabs();
    }

    /** شريط التنقل يتبع لغة المنصة (عربي/إنجليزي) واتجاهها، لا لغة الهاتف. */
    private void applyLanguage(String language) {
        Locale locale = new Locale("ar".equals(language) ? "ar" : "en");
        Configuration configuration = new Configuration(getResources().getConfiguration());
        configuration.setLocale(locale);
        strings = createConfigurationContext(configuration).getResources();

        int[] labels = {R.string.nav_home, R.string.nav_check, R.string.nav_history, R.string.nav_more};
        for (int i = 0; i < tabs.length; i++) {
            ((TextView) tabs[i].getChildAt(1)).setText(strings.getString(labels[i]));
        }
        findViewById(R.id.nav).setLayoutDirection("ar".equals(language) ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
    }

    /** جسر صغير تستدعيه المنصة لإبلاغ التطبيق بالوضع (فاتح/داكن) واللغة؛ لا يكشف أي بيانات أو وظائف أخرى. */
    private class Bridge {
        @JavascriptInterface
        public void setLanguage(final String language) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    applyLanguage(language);
                }
            });
        }

        @JavascriptInterface
        public void setTheme(final boolean useDark) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    applyTheme(useDark);
                }
            });
        }
    }

    // ---------------------------------------------------------------- عرض المنصة

    /** روابط المنصة تبقى داخل التطبيق؛ أي رابط خارجي يُفتح في متصفح الهاتف. */
    private class PlatformClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (isPlatformUrl(uri)) {
                return false;
            }
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
            } catch (ActivityNotFoundException ignored) {
            }
            return true;
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap favicon) {
            highlight(url);
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            highlight(url);
            reveal();
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError failure) {
            if (request.isForMainFrame()) {
                error.setVisibility(View.VISIBLE);
                reveal();
            }
        }
    }

    /** يخفي شاشة البدء بتلاشٍ قصير بعد أن تُرسم أول صفحة. */
    private void reveal() {
        if (splash.getVisibility() != View.VISIBLE) {
            return;
        }
        web.setVisibility(View.VISIBLE);
        splash.animate().alpha(0f).setDuration(220).withEndAction(new Runnable() {
            @Override
            public void run() {
                splash.setVisibility(View.GONE);
            }
        });
    }

    private class PlatformChrome extends WebChromeClient {
        @Override
        public void onProgressChanged(WebView view, int value) {
            progress.setProgress(value);
            progress.setVisibility(value < 100 && splash.getVisibility() != View.VISIBLE ? View.VISIBLE : View.GONE);
        }

        /** نموذج الرفع في المنصة: يفتح منتقي ملفات الهاتف، ويدعم اختيار عدة ملفات للفحص الجماعي. */
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (fileCallback != null) {
                fileCallback.onReceiveValue(null);
            }
            fileCallback = callback;

            Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("*/*");
            intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"image/*", "video/*", "audio/*"});
            intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            try {
                startActivityForResult(Intent.createChooser(intent, getString(R.string.choose_file)), REQUEST_FILE);
            } catch (ActivityNotFoundException e) {
                fileCallback = null;
                return false;
            }
            return true;
        }
    }

    /** تنزيل تقارير PDF: يُمرَّر ملف تعريف الجلسة لأن التقرير محمي بتسجيل الدخول. */
    private class ReportDownloader implements DownloadListener {
        @Override
        public void onDownloadStart(String url, String userAgent, String disposition, String mime, long length) {
            DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
            String cookies = CookieManager.getInstance().getCookie(url);
            if (cookies != null) {
                request.addRequestHeader("Cookie", cookies);
            }
            request.addRequestHeader("User-Agent", userAgent);
            request.setMimeType(mime);
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            String name = URLUtil.guessFileName(url, disposition, mime);
            // مجلد «التنزيلات» العام لا يحتاج إذنًا من أندرويد 10؛ قبله يُحفظ الملف في مجلد التطبيق
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            } else {
                request.setDestinationInExternalFilesDir(MainActivity.this, Environment.DIRECTORY_DOWNLOADS, name);
            }
            ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(request);
            Toast.makeText(MainActivity.this, R.string.download_started, Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode != REQUEST_FILE || fileCallback == null) {
            return;
        }

        Uri[] result = null;
        if (resultCode == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                result = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < result.length; i++) {
                    result[i] = data.getClipData().getItemAt(i).getUri();
                }
            } else if (data.getData() != null) {
                result = new Uri[] {data.getData()};
            }
        }
        fileCallback.onReceiveValue(result);
        fileCallback = null;
    }

    @Override
    public void onBackPressed() {
        if (web != null && error.getVisibility() != View.VISIBLE && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) {
            web.saveState(outState);
        }
    }
}
