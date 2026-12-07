package test.aimv.verifier;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;

import java.net.HttpURLConnection;
import java.net.URL;

/**
 * شاشة إدخال عنوان الخادم. المنصة تعمل على حاسوب المستخدم، فالتطبيق يحتاج عنوانه على الشبكة المحلية.
 * قبل الحفظ يُفحص العنوان فعليًا بطلب ملف تعريف التطبيق (/manifest.webmanifest) للتأكد أنه منصة AI Media Verifier.
 */
public class SetupActivity extends Activity {
    static final String PREFS = "aimv";
    static final String KEY_SERVER = "server";

    private EditText address;
    private TextView message;
    private Button connect;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_setup);

        address = (EditText) findViewById(R.id.address);
        message = (TextView) findViewById(R.id.message);
        connect = (Button) findViewById(R.id.connect);

        String saved = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_SERVER, null);
        address.setText(saved != null ? saved : (isEmulator() ? EMULATOR_HOST : BuildDefaults.SERVER));
        address.setSelection(address.getText().length());

        connect.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                submit();
            }
        });
        address.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView view, int actionId, KeyEvent event) {
                if (actionId == EditorInfo.IME_ACTION_GO) {
                    submit();
                    return true;
                }
                return false;
            }
        });
    }

    /** داخل محاكي أندرويد، العنوان 10.0.2.2 يشير إلى الحاسوب المستضيف نفسه. */
    static final String EMULATOR_HOST = "http://10.0.2.2:8010";

    static boolean isEmulator() {
        return Build.HARDWARE.contains("ranchu") || Build.HARDWARE.contains("goldfish")
            || Build.FINGERPRINT.startsWith("generic") || Build.PRODUCT.startsWith("sdk");
    }

    /** يوحّد العنوان: بلا مسافات ولا شرطة مائلة في آخره؛ يعيد null إن لم يكن عنوان http/https صالحًا. */
    static String normalize(String input) {
        String value = input == null ? "" : input.trim();
        while (value.endsWith("/")) {
            value = value.substring(0, value.length() - 1);
        }
        if (!(value.startsWith("http://") || value.startsWith("https://"))) {
            return null;
        }
        try {
            URL url = new URL(value);
            return url.getHost().isEmpty() ? null : value;
        } catch (Exception e) {
            return null;
        }
    }

    private void submit() {
        final String server = normalize(address.getText().toString());
        if (server == null) {
            show(getString(R.string.setup_invalid));
            return;
        }

        connect.setEnabled(false);
        connect.setText(R.string.setup_checking);
        message.setVisibility(View.GONE);

        new Thread(new Runnable() {
            @Override
            public void run() {
                final boolean reachable = isPlatform(server);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        connect.setEnabled(true);
                        connect.setText(R.string.setup_connect);
                        if (reachable) {
                            save(server);
                        } else {
                            show(getString(R.string.setup_unreachable));
                        }
                    }
                });
            }
        }).start();
    }

    private static boolean isPlatform(String server) {
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(server + "/manifest.webmanifest").openConnection();
            connection.setConnectTimeout(6000);
            connection.setReadTimeout(6000);
            String type = connection.getContentType();
            return connection.getResponseCode() == 200 && type != null && type.contains("manifest");
        } catch (Exception e) {
            return false;
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
    }

    private void save(String server) {
        SharedPreferences.Editor editor = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
        editor.putString(KEY_SERVER, server);
        editor.apply();

        startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_NEW_TASK));
        finish();
    }

    private void show(String text) {
        message.setText(text);
        message.setVisibility(View.VISIBLE);
    }
}
