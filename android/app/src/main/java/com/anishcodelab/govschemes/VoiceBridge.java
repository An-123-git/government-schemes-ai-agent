package com.anishcodelab.govschemes;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Locale;
import java.util.Set;

/**
 * Lets the website talk and listen inside the app. Android's WebView has no Web Speech API, so the
 * page calls window.AndroidVoice and this class uses the phone's own speech recognition and voices.
 */
public class VoiceBridge {
    static final int MIC_REQUEST = 4021;

    private final Activity act;
    private final WebView web;
    private final String allowedHost;
    private SpeechRecognizer recognizer;
    private TextToSpeech tts;
    private volatile boolean ttsReady = false;

    private volatile String state = "idle", text = "", partial = "", message = "";
    private String pendingLang = null;

    VoiceBridge(Activity act, WebView web, String allowedHost) {
        this.act = act;
        this.web = web;
        this.allowedHost = allowedHost;
        tts = new TextToSpeech(act, status -> ttsReady = (status == TextToSpeech.SUCCESS));
    }

    /** Only our own website may use the microphone. */
    private boolean pageAllowed() {
        final String[] host = {null};
        final Object lock = new Object();
        act.runOnUiThread(() -> {
            synchronized (lock) {
                String u = web.getUrl();
                host[0] = u == null ? "" : Uri.parse(u).getHost();
                lock.notifyAll();
            }
        });
        synchronized (lock) {
            try {
                if (host[0] == null) lock.wait(1500);
            } catch (InterruptedException ignored) {
            }
        }
        return allowedHost != null && allowedHost.equals(host[0]);
    }

    @JavascriptInterface
    public void listen(String lang) {
        if (!pageAllowed()) return;
        state = "listening";
        text = "";
        partial = "";
        message = "";
        if (act.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            pendingLang = lang;
            act.runOnUiThread(() -> act.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC_REQUEST));
            return;
        }
        act.runOnUiThread(() -> startRecognizer(lang));
    }

    void onPermissionResult(boolean granted) {
        if (granted && pendingLang != null) {
            startRecognizer(pendingLang);
        } else {
            fail("Please allow the microphone so you can talk to the assistant.");
        }
        pendingLang = null;
    }

    private void fail(String why) {
        message = why;
        state = "error";
    }

    private void startRecognizer(String lang) {
        if (!SpeechRecognizer.isRecognitionAvailable(act)) {
            fail("Voice typing is not available on this phone. Please install or update the Google app.");
            return;
        }
        if (recognizer != null) recognizer.destroy();
        recognizer = SpeechRecognizer.createSpeechRecognizer(act);
        recognizer.setRecognitionListener(new RecognitionListener() {
            @Override public void onReadyForSpeech(Bundle b) { }
            @Override public void onBeginningOfSpeech() { }
            @Override public void onRmsChanged(float v) { }
            @Override public void onBufferReceived(byte[] b) { }
            @Override public void onEndOfSpeech() { }
            @Override public void onEvent(int t, Bundle b) { }

            @Override
            public void onPartialResults(Bundle b) {
                ArrayList<String> r = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                if (r != null && !r.isEmpty()) partial = r.get(0);
            }

            @Override
            public void onResults(Bundle b) {
                ArrayList<String> r = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                text = (r != null && !r.isEmpty()) ? r.get(0) : partial;
                state = "done";
            }

            @Override
            public void onError(int error) {
                if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
                    text = partial;
                    state = "done";
                } else if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                    fail("Please allow the microphone so you can talk to the assistant.");
                } else if (error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT) {
                    fail("Voice needs an internet connection. Please check your data or Wi-Fi.");
                } else if (error == 12 || error == 13) {   // language not supported / not downloaded
                    fail("This language is not available for voice typing on this phone yet.");
                } else {
                    fail("I couldn't hear that. Please tap the microphone and try again.");
                }
            }
        });
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang);
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        recognizer.startListening(i);
    }

    @JavascriptInterface
    public void stopListening() {
        act.runOnUiThread(() -> {
            if (recognizer != null) recognizer.stopListening();
        });
    }

    /** Called by the page every 300 ms while listening. */
    @JavascriptInterface
    public String poll() {
        try {
            JSONObject o = new JSONObject();
            o.put("state", state);
            o.put("text", text);
            o.put("partial", partial);
            o.put("message", message);
            if (state.equals("done") || state.equals("error")) state = "idle";
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    @JavascriptInterface
    public void speak(String words, String lang) {
        if (!ttsReady || words == null) return;
        tts.setLanguage(Locale.forLanguageTag(lang));
        tts.setSpeechRate(0.95f);
        tts.speak(words, TextToSpeech.QUEUE_FLUSH, null, "reply");
    }

    /** Lets the page know when the reply has been spoken, so it can listen again. */
    @JavascriptInterface
    public boolean isSpeaking() {
        return tts != null && tts.isSpeaking();
    }

    @JavascriptInterface
    public void stopSpeaking() {
        if (tts != null) tts.stop();
    }

    /** Languages the phone can speak, e.g. ["en-IN","hi-IN"]. */
    @JavascriptInterface
    public String voices() {
        JSONArray a = new JSONArray();
        try {
            if (ttsReady) {
                Set<Locale> langs = tts.getAvailableLanguages();
                if (langs != null) {
                    for (Locale l : langs) {
                        int ok = tts.isLanguageAvailable(l);
                        if (ok >= TextToSpeech.LANG_AVAILABLE) a.put(l.toLanguageTag());
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return a.toString();
    }

    void destroy() {
        if (recognizer != null) recognizer.destroy();
        if (tts != null) tts.shutdown();
    }
}
