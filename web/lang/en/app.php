<?php

return [
    'name' => 'AI Media Verifier',
    'name_ar' => 'AI Media Verifier',
    'tagline' => 'An intelligent platform for verifying digital content authenticity',
    'skip_to_content' => 'Skip to main content',
    'language' => 'Language',
    'short_name' => 'Verifier',

    'theme' => [
        'to_dark' => 'Switch to dark mode',
        'to_light' => 'Switch to light mode',
    ],

    'pwa' => [
        'install' => 'Install app',
        'shortcut_new' => 'New verification',
        'shortcut_history' => 'Verification history',
        'shortcut_compare' => 'Compare two results',
        'offline_title' => 'No connection',
        'offline_text' => 'The platform could not be reached. Analysis runs on the server, so a connection to it is required. Check your network and try again.',
        'offline_retry' => 'Try again',
        'page_title' => 'The AI Media Verifier app',
        'page_text' => 'Install the platform as an app on your phone or computer: an icon on the home screen and its own window without the browser bar, with the same account and history.',
        'status_installed' => 'You are using the installed app now.',
        'status_manual' => 'If the install button does not appear, use the browser menu as in the steps below.',
        'points_title' => 'What the app gives you',
        'points' => [
            'window' => ['title' => 'Its own window', 'text' => 'Opens full screen with its own icon, like any installed app.'],
            'shortcuts' => ['title' => 'Quick shortcuts', 'text' => 'Long-press the icon to open New verification, History or Compare directly.'],
            'devices' => ['title' => 'Phone and computer', 'text' => 'Works on Android, iPhone and Windows from the browser, with no app store.'],
            'theme' => ['title' => 'Light and dark mode', 'text' => 'Switch between white and black with one button; your choice is saved on your device.'],
            'batch' => ['title' => 'Batch checking', 'text' => 'Upload up to 10 files at once; each file gets its own result and report.'],
            'compare' => ['title' => 'Compare two results', 'text' => 'See the results of two files side by side with the differences highlighted.'],
        ],
        'steps_title' => 'How to install',
        'steps_text' => 'Pick your device and follow the steps. No file download is needed.',
        'steps' => [
            'android' => ['title' => 'Android (Chrome)', 'items' => ['Open the platform in Chrome.', 'Tap "Install app", or open the ⋮ menu and choose "Install app".', 'Confirm, and the icon appears on your home screen.']],
            'iphone' => ['title' => 'iPhone (Safari)', 'items' => ['Open the platform in Safari.', 'Tap the Share button.', 'Choose "Add to Home Screen", then "Add".']],
            'desktop' => ['title' => 'Computer (Chrome or Edge)', 'items' => ['Open the platform in the browser.', 'Click the install icon in the address bar, or the "Install app" button.', 'Confirm, and the app opens in its own window.']],
        ],
        'connection_note' => 'The app is a front end to the same platform: analysis runs on the server and needs a connection to it. Installing requires opening the platform over a secure connection (HTTPS) or from the same machine (localhost).',
    ],
    'native' => [
        'title' => 'Android app',
        'text' => 'An app built for the same platform: one account, one history and the same results on the site and in the app, and the analysis always runs on the platform server. To try it on an emulator on this computer, run "تشغيل الكل.bat".',
        'android' => [
            'title' => 'Android (APK file)',
            'download' => 'Download the Android app',
            'items' => [
                'On the computer: run start-aimv-phone.bat so the site listens on the local network, and note the "phone address" it prints.',
                'On the phone (same Wi-Fi network): download the APK and install it, allowing installs from this source if asked.',
                'Open the app, enter the phone address, then tap "Connect".',
            ],
        ],
    ],
];
