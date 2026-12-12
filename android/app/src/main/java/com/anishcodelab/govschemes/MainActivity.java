/*
 * Government Schemes of India – AI Agent : Android app
 * Created by Anish CodeLab
 *
 * Opens the deployed Streamlit website full screen, with a splash screen,
 * an offline screen with Retry, the phone's Back button, and file downloads.
 */
package com.anishcodelab.govschemes;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {

    private static final int NAVY = Color.parseColor("#12306B");
    private static final int GREY = Color.parseColor("#C9D6F0");
    private static final int BG = Color.parseColor("#0E2552");
    private static final int GREEN = Color.parseColor("#138808");
    private static final int SAFFRON = Color.parseColor("#FFB366");

    private WebView web;
    private View splash;
    private View offline;
    private String homeUrl;
    private String fallbackUrl;
    private VoiceBridge voiceBridge;
    private PermissionRequest pendingMicRequest;
    private static final int PAGE_MIC_REQUEST = 4022;
    private String homeHost;

    private static final String PLACEHOLDER = "your-app.streamlit.app";
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("app", MODE_PRIVATE);
        String saved = isRealUrl(BuildConfig.APP_URL) ? BuildConfig.APP_URL : prefs.getString("url", "");
        if (isRealUrl(saved)) {
            start(saved, savedInstanceState);
        } else {
            setContentView(buildAddressScreen());
        }
    }

    private static boolean isRealUrl(String url) {
        if (url == null) return false;
        url = url.trim();
        Uri u = Uri.parse(url);
        return (url.startsWith("https://") || url.startsWith("http://")) && u.getHost() != null
                && u.getHost().contains(".") && !url.contains(PLACEHOLDER);
    }

    private void start(String url, Bundle savedInstanceState) {
        String base = url.trim().replaceAll("/+$", "");
        // "/~/+/" is the app itself, without Streamlit Cloud's "Built with Streamlit" bar and badges.
        homeUrl = base + "/~/+/";
        fallbackUrl = base + "/";
        homeHost = Uri.parse(base).getHost();

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BG);

        web = new WebView(this);
        setUpWebView();
        voiceBridge = new VoiceBridge(this, web, homeHost);
        web.addJavascriptInterface(voiceBridge, "AndroidVoice");
        root.addView(web, match());

        offline = buildOfflineView();
        offline.setVisibility(View.GONE);
        root.addView(offline, match());

        splash = buildSplash();
        root.addView(splash, match());

        setContentView(root);

        if (savedInstanceState != null) {
            web.restoreState(savedInstanceState);
            splash.setVisibility(View.GONE);
        } else {
            loadHome();
        }
    }

    /** First launch (or "Change address"): asks for the Streamlit website address and remembers it. */
    private View buildAddressScreen() {
        LinearLayout box = column();
        box.setBackgroundColor(Color.WHITE);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.splash_logo);
        box.addView(logo, new LinearLayout.LayoutParams(dp(120), dp(120)));
        box.addView(text("Welcome!", 22, NAVY, true), wrap(dp(18)));
        box.addView(text("Enter the website address of your Government Schemes AI Agent", 15, GREY, false), wrap(dp(8)));
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("https://" + PLACEHOLDER);
        String saved = prefs.getString("url", "");
        input.setText(isRealUrl(saved) ? saved : "https://");
        input.setSelection(input.getText().length());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(18);
        box.addView(input, lp);
        Button save = new Button(this);
        save.setText("Open app");
        save.setTextColor(Color.WHITE);
        save.setBackgroundColor(NAVY);
        save.setOnClickListener(v -> {
            String url = input.getText().toString().trim();
            if (!url.startsWith("http")) url = "https://" + url;
            if (!isRealUrl(url)) {
                input.setError("Enter a full address, e.g. https://my-app.streamlit.app");
                return;
            }
            prefs.edit().putString("url", url).apply();
            start(url, null);
        });
        box.addView(save, wrap(dp(18)));
        box.addView(text("Created by Anish CodeLab", 13, NAVY, true), wrap(dp(36)));
        return box;
    }

    private void setUpWebView() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // Our own website may record the voice (for Bhashini speech recognition); nothing else may.
                runOnUiThread(() -> {
                    Uri origin = request.getOrigin();
                    boolean ours = origin != null && homeHost != null && homeHost.equals(origin.getHost());
                    boolean wantsMic = false;
                    for (String r : request.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) wantsMic = true;
                    }
                    if (!ours || !wantsMic) {
                        request.deny();
                        return;
                    }
                    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                        request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                    } else {
                        pendingMicRequest = request;
                        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, PAGE_MIC_REQUEST);
                    }
                });
            }

            @Override
            public void onProgressChanged(WebView view, int progress) {
                if (progress >= 90 && splash.getVisibility() == View.VISIBLE) {
                    splash.animate().alpha(0f).setDuration(350)
                            .withEndAction(() -> splash.setVisibility(View.GONE)).start();
                }
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String host = uri.getHost() == null ? "" : uri.getHost();
                boolean inApp = host.equals(homeHost) || host.endsWith("streamlit.app")
                        || host.endsWith("streamlit.io");
                if (inApp) return false;
                // Official scheme portals and other links open in the phone's browser.
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) showOffline();
            }

            @Override
            public void onReceivedHttpError(WebView view, WebResourceRequest request,
                                            WebResourceResponse response) {
                // If the app is asleep the inner page can fail: open the normal page, which has the wake-up button.
                if (request.isForMainFrame() && response.getStatusCode() >= 400
                        && request.getUrl().toString().contains("/~/+/")) {
                    view.loadUrl(fallbackUrl);
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                // Hide Streamlit Cloud's badges if the normal page had to be used.
                view.evaluateJavascript("(function(){var s=document.createElement('style');"
                        + "s.textContent='[class*=viewerBadge],[class*=profileContainer],"
                        + "[data-testid=appCreatorAvatar],a[href*=\\'streamlit.io/cloud\\']{display:none!important}';"
                        + "document.head&&document.head.appendChild(s);})()", null);
            }
        });

        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, length) -> {
            try {
                String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                req.setMimeType(mimeType);
                req.addRequestHeader("Cookie", CookieManager.getInstance().getCookie(url));
                req.addRequestHeader("User-Agent", userAgent);
                req.setTitle(name);
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(req);
                Toast.makeText(this, "Saving " + name + " to Downloads", Toast.LENGTH_SHORT).show();
            } catch (Exception e) {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            }
        });
    }

    private void loadHome() {
        if (!isOnline()) {
            showOffline();
            return;
        }
        offline.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        web.loadUrl(homeUrl);
    }

    private void showOffline() {
        splash.setVisibility(View.GONE);
        web.setVisibility(View.INVISIBLE);
        offline.setVisibility(View.VISIBLE);
    }

    @SuppressWarnings("deprecation")
    private boolean isOnline() {
        ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
        NetworkInfo info = cm == null ? null : cm.getActiveNetworkInfo();
        return info != null && info.isConnected();
    }

    // ---------- screens built in code (no layout files needed)

    private View buildSplash() {
        LinearLayout box = column();
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.splash_logo);
        box.addView(logo, new LinearLayout.LayoutParams(dp(150), dp(150)));
        box.addView(text("Government Schemes", 22, Color.WHITE, true), wrap(dp(22)));
        box.addView(text("of India – AI Agent", 18, Color.WHITE, true), wrap(dp(2)));
        ProgressBar bar = new ProgressBar(this);
        box.addView(bar, wrap(dp(26)));
        box.addView(text("Starting… the first open can take up to a minute", 13, GREY, false), wrap(dp(10)));

        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(BG);
        frame.setClickable(true);
        frame.addView(box, match());
        TextView credit = text("Created by Anish CodeLab", 13, SAFFRON, true);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        lp.bottomMargin = dp(28);
        frame.addView(credit, lp);
        return frame;
    }

    private View buildOfflineView() {
        LinearLayout box = column();
        box.setBackgroundColor(BG);
        box.setClickable(true);
        box.addView(text("No internet connection", 20, Color.WHITE, true), wrap(0));
        box.addView(text("Connect to mobile data or Wi-Fi, then tap Retry.", 14, GREY, false), wrap(dp(10)));
        Button retry = new Button(this);
        retry.setText("Retry");
        retry.setTextColor(Color.WHITE);
        retry.setBackgroundColor(GREEN);
        retry.setOnClickListener(v -> loadHome());
        box.addView(retry, wrap(dp(22)));
        if (isRealUrl(BuildConfig.APP_URL)) return box;
        Button change = new Button(this);
        change.setText("Change website address");
        change.setTextColor(SAFFRON);
        change.setBackgroundColor(Color.TRANSPARENT);
        change.setOnClickListener(v -> setContentView(buildAddressScreen()));
        box.addView(change, wrap(dp(8)));
        return box;
    }

    private LinearLayout column() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(24), dp(24), dp(24), dp(24));
        return box;
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private LinearLayout.LayoutParams wrap(int top) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = top;
        return p;
    }

    private static FrameLayout.LayoutParams match() {
        return new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    // ---------- lifecycle

    @Override
    public void onBackPressed() {
        if (web != null && offline.getVisibility() != View.VISIBLE && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) web.saveState(outState);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) web.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        boolean granted = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == VoiceBridge.MIC_REQUEST && voiceBridge != null) {
            voiceBridge.onPermissionResult(granted);
        }
        if (requestCode == PAGE_MIC_REQUEST && pendingMicRequest != null) {
            if (granted) pendingMicRequest.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            else pendingMicRequest.deny();
            pendingMicRequest = null;
        }
    }

    @Override
    protected void onDestroy() {
        if (voiceBridge != null) voiceBridge.destroy();
        super.onDestroy();
    }
}
