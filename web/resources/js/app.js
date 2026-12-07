import './bootstrap';
import * as bootstrap from 'bootstrap';
import Alpine from 'alpinejs';
import Chart from 'chart.js/auto';

window.bootstrap = bootstrap;
window.Chart = Chart;
window.Alpine = Alpine;

const humanSize = (bytes) => {
    if (bytes >= 1024 ** 3) return (bytes / 1024 ** 3).toFixed(1) + ' GB';
    if (bytes >= 1024 ** 2) return (bytes / 1024 ** 2).toFixed(1) + ' MB';
    return Math.max(1, Math.round(bytes / 1024)) + ' KB';
};

/**
 * نموذج رفع الملف: يفحص النوع والحجم في المتصفح (للراحة فقط؛ الخادم يعيد الفحص دائمًا)
 * ثم يرسل الملف عبر XHR ليُظهر شريط تقدم الرفع.
 */
Alpine.data('uploader', (cfg) => ({
    type: cfg.initialType,
    file: null,
    dragging: false,
    uploading: false,
    percent: 0,
    error: null,
    // الفحص الجماعي (يُفعَّل بـ cfg.batchMax): قائمة ملفات تُرفع واحدًا تلو الآخر إلى المسار نفسه
    queue: [],
    batchRunning: false,
    batchDone: false,

    get extensions() {
        return cfg.types[this.type] || [];
    },
    get accept() {
        return this.extensions.map((e) => '.' + e).join(',');
    },
    get fileSize() {
        return this.file ? humanSize(this.file.size) : '';
    },

    changeType() {
        this.clearFile();
    },
    clearFile() {
        this.file = null;
        this.error = null;
        this.queue = [];
        this.batchDone = false;
        if (this.$refs.file) this.$refs.file.value = '';
    },
    pick(event) {
        this.take(event.target.files);
    },
    /** ملف واحد يسلك المسار المعتاد؛ عدة ملفات (إن كان الفحص الجماعي مفعّلًا) تدخل القائمة. */
    take(files) {
        if (cfg.batchMax && files.length > 1) {
            this.setQueue(Array.from(files));
            return;
        }
        this.queue = [];
        this.batchDone = false;
        this.setFile(files[0]);
    },
    /** نوع الوسيط الذي ينتمي إليه الامتداد، أو null إن لم يكن مدعومًا. */
    typeOf(file) {
        const ext = file.name.split('.').pop().toLowerCase();
        return Object.keys(cfg.types).find((t) => cfg.types[t].includes(ext)) || null;
    },
    setQueue(files) {
        this.file = null;
        this.batchDone = false;
        this.error = files.length > cfg.batchMax ? cfg.messages.batchTooMany.replace(':max', cfg.batchMax) : null;
        this.queue = files.slice(0, cfg.batchMax).map((file, index) => {
            const type = this.typeOf(file);
            const item = { id: index, file, name: file.name, size: humanSize(file.size), type, state: 'waiting', percent: 0, message: '', url: null };
            if (!type) {
                item.state = 'error';
                item.message = cfg.messages.batchUnsupported;
            } else if (file.size > cfg.maxBytes) {
                item.state = 'error';
                item.message = cfg.messages.tooLarge.replace(':max', cfg.maxLabel);
            }
            return item;
        });
        if (this.$refs.file) this.$refs.file.value = '';
    },
    removeFromQueue(id) {
        this.queue = this.queue.filter((item) => item.id !== id);
    },
    get queueReady() {
        return this.queue.filter((item) => item.state === 'waiting').length;
    },
    /** صورة ملتقطة بالكاميرا: تُنقل إلى حقل الرفع الأصلي (name="file") ليُرسل بالطريقة نفسها. */
    capture(event) {
        const files = event.target.files;
        if (!files.length) return;
        this.$refs.file.files = files;
        this.setFile(files[0]);
    },
    drop(event) {
        this.dragging = false;
        const files = event.dataTransfer.files;
        if (cfg.batchMax && files.length > 1) {
            this.setQueue(Array.from(files));
        } else if (files.length) {
            this.queue = [];
            this.$refs.file.files = files;
            this.setFile(files[0]);
        }
    },
    setFile(file) {
        this.error = null;
        if (!file) {
            this.file = null;
            return;
        }
        const ext = file.name.split('.').pop().toLowerCase();
        // إن كان الامتداد يخص نوعًا آخر مدعومًا، نبدّل النوع تلقائيًا بدل رفض الملف
        const detected = this.typeOf(file);
        if (detected && detected !== this.type) this.type = detected;
        if (!this.extensions.includes(ext)) {
            this.error = cfg.messages.extension.replace(':types', this.extensions.join(', ').toUpperCase());
            this.clearFileKeepError();
            return;
        }
        if (file.size > cfg.maxBytes) {
            this.error = cfg.messages.tooLarge.replace(':max', cfg.maxLabel);
            this.clearFileKeepError();
            return;
        }
        this.file = file;
    },
    clearFileKeepError() {
        this.file = null;
        if (this.$refs.file) this.$refs.file.value = '';
    },

    submit(event) {
        if (!window.XMLHttpRequest || !window.FormData || this.uploading) return;
        if (this.queue.length) {
            event.preventDefault();
            this.submitBatch(event.target);
            return;
        }
        if (!this.file) {
            event.preventDefault();
            this.error = cfg.messages.required;
            return;
        }
        event.preventDefault();

        const form = event.target;
        const xhr = new XMLHttpRequest();
        this.uploading = true;
        this.percent = 0;
        this.error = null;

        xhr.open('POST', form.action);
        xhr.setRequestHeader('Accept', 'application/json');
        xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
        xhr.upload.onprogress = (e) => {
            if (e.lengthComputable) this.percent = Math.round((e.loaded / e.total) * 100);
        };
        xhr.onerror = () => this.fail(cfg.messages.network);
        xhr.onload = () => {
            let body = {};
            try {
                body = JSON.parse(xhr.responseText);
            } catch (e) {}

            if (xhr.status >= 200 && xhr.status < 300 && body.redirect) {
                window.location.href = body.redirect;
            } else if (xhr.status === 422 && body.errors) {
                this.fail(Object.values(body.errors).flat()[0]);
            } else if (xhr.status === 413) {
                this.fail(cfg.messages.tooLarge.replace(':max', cfg.maxLabel));
            } else if (xhr.status === 429) {
                this.fail(cfg.messages.throttle);
            } else {
                this.fail(cfg.messages.generic);
            }
        };
        xhr.send(new FormData(form));
    },
    fail(message) {
        this.uploading = false;
        this.error = message;
    },

    /** يرفع ملفات القائمة واحدًا تلو الآخر؛ كل ملف طلب تحقق مستقل له رابط نتيجته. */
    async submitBatch(form) {
        if (this.batchRunning) return;
        if (!form.querySelector('[name="consent"]')?.checked) {
            this.error = cfg.messages.consent;
            return;
        }
        this.error = null;
        this.batchRunning = true;
        const token = form.querySelector('[name="_token"]').value;
        const reanalyze = form.querySelector('[name="reanalyze"]')?.checked;

        for (const item of this.queue) {
            if (item.state !== 'waiting') continue;
            item.state = 'uploading';
            const data = new FormData();
            data.append('_token', token);
            data.append('media_type', item.type);
            data.append('consent', '1');
            if (reanalyze) data.append('reanalyze', '1');
            data.append('file', item.file);
            try {
                item.url = await this.sendOne(form.action, data, (percent) => (item.percent = percent));
                item.state = 'done';
            } catch (message) {
                item.state = 'error';
                item.message = message;
            }
        }
        this.batchRunning = false;
        this.batchDone = true;
    },
    sendOne(url, data, onProgress) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', url);
            xhr.setRequestHeader('Accept', 'application/json');
            xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            xhr.upload.onprogress = (e) => {
                if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
            };
            xhr.onerror = () => reject(cfg.messages.network);
            xhr.onload = () => {
                let body = {};
                try {
                    body = JSON.parse(xhr.responseText);
                } catch (e) {}
                if (xhr.status >= 200 && xhr.status < 300 && body.redirect) resolve(body.redirect);
                else if (xhr.status === 422 && body.errors) reject(Object.values(body.errors).flat()[0]);
                else if (xhr.status === 413) reject(cfg.messages.tooLarge.replace(':max', cfg.maxLabel));
                else if (xhr.status === 429) reject(cfg.messages.throttle);
                else reject(cfg.messages.generic);
            };
            xhr.send(data);
        });
    },
}));

/** يستطلع حالة التحليل كل ثانيتين ويحدّث الشريط، ثم ينتقل إلى النتيجة عند الانتهاء. */
Alpine.data('progressTracker', (cfg) => ({
    progress: cfg.progress,
    statusLabel: cfg.statusLabel,
    stageLabel: cfg.stageLabel,
    stage: cfg.stage,
    lostConnection: false,

    init() {
        this.poll();
    },
    get steps() {
        return cfg.steps;
    },
    stepState(key) {
        const order = cfg.steps.map((s) => s.key);
        const current = order.indexOf(this.stage);
        const idx = order.indexOf(key);
        if (current === -1) return 'todo';
        return idx < current ? 'done' : idx === current ? 'active' : 'todo';
    },
    async poll() {
        try {
            const response = await fetch(cfg.url, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
            if (response.ok) {
                const data = await response.json();
                this.lostConnection = false;
                this.progress = data.progress;
                this.statusLabel = data.status_label;
                this.stageLabel = data.stage_label;
                this.stage = data.stage;
                if (data.final) {
                    window.location.href = data.url;
                    return;
                }
            } else if (response.status === 401 || response.status === 419) {
                window.location.reload();
                return;
            }
        } catch (e) {
            this.lostConnection = true;
        }
        setTimeout(() => this.poll(), 2000);
    },
}));

/** نسخ نص إلى الحافظة مع تأكيد مرئي. */
Alpine.data('copyText', (text, doneLabel) => ({
    done: false,
    async copy() {
        try {
            await navigator.clipboard.writeText(text);
        } catch (e) {
            const helper = document.createElement('textarea');
            helper.value = text;
            document.body.appendChild(helper);
            helper.select();
            document.execCommand('copy');
            helper.remove();
        }
        this.done = true;
        setTimeout(() => (this.done = false), 2000);
    },
}));

/** زر إظهار/إخفاء كلمة المرور في حقول x-form.input reveal. */
document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-reveal]');
    if (!button) return;
    const input = document.getElementById(button.dataset.reveal);
    if (!input) return;
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    const label = show ? button.dataset.labelHide : button.dataset.labelShow;
    button.setAttribute('aria-pressed', String(show));
    button.setAttribute('aria-label', label);
    button.title = label;
    button.querySelector('i').className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
});

/**
 * حالات الحقول في نماذج الدخول والتسجيل: عند تعديل حقل عليه خطأ من الخادم يزول تمييز الخطأ،
 * وعند مغادرة حقل صالح يظهر تمييز النجاح. رسائل الخطأ نفسها تبقى من الخادم (مترجمة).
 */
document.querySelectorAll('form[data-field-states]').forEach((form) => {
    form.addEventListener('input', (event) => {
        const field = event.target;
        if (!field.classList?.contains('form-control')) return;
        if (field.classList.contains('is-invalid')) {
            field.classList.remove('is-invalid');
            field.removeAttribute('aria-invalid');
            document.getElementById(field.id + '-error')?.remove();
        }
        field.classList.remove('is-valid');
    });
    form.addEventListener('focusout', (event) => {
        const field = event.target;
        if (!field.classList?.contains('form-control') || field.type === 'password') return;
        field.classList.toggle('is-valid', field.value.trim() !== '' && field.checkValidity() && !field.classList.contains('is-invalid'));
    });
});

/** الوضع الفاتح/الداكن: الاختيار يُحفظ في المتصفح ويُطبَّق قبل رسم الصفحة (layouts/base). */
const themeRoot = document.documentElement;
const syncThemeButtons = () => {
    const dark = themeRoot.getAttribute('data-theme') === 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
        const label = dark ? button.dataset.labelLight : button.dataset.labelDark;
        button.setAttribute('aria-label', label);
        button.setAttribute('aria-pressed', String(dark));
        button.title = label;
    });
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0c0d10' : '#f6f9fc');
    // داخل تطبيق أندرويد: نُبلغ التطبيق ليطابق ألوان شريط الحالة وشريط التنقل
    if (window.AimvApp) {
        window.AimvApp.setTheme(dark);
        window.AimvApp.setLanguage(document.documentElement.lang);
    }
    Chart.defaults.color = dark ? '#c9ced6' : '#666';
    Chart.defaults.borderColor = dark ? 'rgba(255, 255, 255, .1)' : 'rgba(0, 0, 0, .1)';
};
document.addEventListener('click', (event) => {
    if (!event.target.closest('[data-theme-toggle]')) return;
    const dark = themeRoot.getAttribute('data-theme') !== 'dark';
    if (dark) {
        themeRoot.setAttribute('data-theme', 'dark');
        themeRoot.setAttribute('data-bs-theme', 'dark');
    } else {
        themeRoot.removeAttribute('data-theme');
        themeRoot.removeAttribute('data-bs-theme');
    }
    try {
        localStorage.setItem('aimv-theme', dark ? 'dark' : 'light');
    } catch (e) {}
    syncThemeButtons();
    // الرسوم البيانية المرسومة مسبقًا تأخذ ألوان الوضع الجديد
    Object.values(Chart.instances).forEach((chart) => {
        Object.values(chart.options.scales || {}).forEach((scale) => {
            scale.ticks.color = Chart.defaults.color;
            scale.grid.color = Chart.defaults.borderColor;
        });
        if (chart.options.plugins?.legend?.labels) chart.options.plugins.legend.labels.color = Chart.defaults.color;
        chart.update('none');
    });
});
syncThemeButtons();

/**
 * التطبيق القابل للتثبيت (PWA): تسجيل عامل الخدمة، وإظهار زر «تثبيت التطبيق» فقط حين يتيح المتصفح التثبيت.
 */
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}
let installPrompt = null;
const setInstallButtons = (visible) => document.querySelectorAll('[data-pwa-install]').forEach((button) => (button.hidden = !visible));
const setInstallStatus = (key) => {
    const status = document.querySelector('[data-pwa-status]');
    if (!status) return;
    const text = key ? status.dataset[key] : '';
    status.hidden = !text;
    status.querySelector('[data-pwa-status-text]').textContent = text || '';
};
if (window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true) {
    setInstallStatus('textInstalled');
}
window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    installPrompt = event;
    setInstallButtons(true);
    setInstallStatus(null);
});
window.addEventListener('appinstalled', () => {
    installPrompt = null;
    setInstallButtons(false);
    setInstallStatus('textInstalled');
});
document.addEventListener('click', async (event) => {
    if (!event.target.closest('[data-pwa-install]') || !installPrompt) return;
    installPrompt.prompt();
    await installPrompt.userChoice;
    installPrompt = null;
    setInstallButtons(false);
});

// Refresh the report when the slow local edit map finishes after the quick result.
document.querySelectorAll('[data-image-audit-pending="true"][data-status-url]').forEach((panel) => {
    const pollLocalization = async () => {
        try {
            const response = await fetch(panel.dataset.statusUrl, {
                headers: { Accept: 'application/json' },
                credentials: 'same-origin',
                cache: 'no-store',
            });
            if (response.status === 401 || response.status === 419 || response.status === 404) return;
            if (response.ok) {
                const state = await response.json();
                if (state.audit_pending === false) {
                    window.location.reload();
                    return;
                }
            }
        } catch (e) {
            // Keep the quick result visible if the status endpoint is briefly unavailable.
        }
        window.setTimeout(pollLocalization, 5000);
    };
    window.setTimeout(pollLocalization, 5000);
});

Alpine.start();
