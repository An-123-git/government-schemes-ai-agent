"""Voice assistant: speak to the agent and hear its replies, in Indian languages.

Speech-to-text and text-to-speech run on the person's own device (the browser's speech engine, or
Android's in the phone app), so there are no extra keys or costs. If the device has no voice for the
chosen language, the server makes the audio instead (Google Translate's text-to-speech, via gTTS)."""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re

import streamlit as st
import streamlit.components.v1 as components

_component = components.declare_component(
    "voice_assistant", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_component"))

# label -> (speech code, gTTS code, language name for the AI, button labels)
LANGUAGES = {
    "English": ("en-IN", "en", "English",
                {"speak": "Tap to speak", "stop": "Listening… tap to stop", "listening": "Listening…",
                 "again": "Listen again"}),
    "हिन्दी (Hindi)": ("hi-IN", "hi", "Hindi",
                       {"speak": "बोलने के लिए दबाएँ", "stop": "सुन रहा हूँ… रोकने के लिए दबाएँ",
                        "listening": "सुन रहा हूँ…", "again": "फिर से सुनें"}),
    "తెలుగు (Telugu)": ("te-IN", "te", "Telugu",
                        {"speak": "మాట్లాడటానికి నొక్కండి", "stop": "వింటున్నాను… ఆపడానికి నొక్కండి",
                         "listening": "వింటున్నాను…", "again": "మళ్ళీ వినండి"}),
    "മലയാളം (Malayalam)": ("ml-IN", "ml", "Malayalam",
                           {"speak": "സംസാരിക്കാൻ അമർത്തുക", "stop": "കേൾക്കുന്നു… നിർത്താൻ അമർത്തുക",
                            "listening": "കേൾക്കുന്നു…", "again": "വീണ്ടും കേൾക്കുക"}),
    "தமிழ் (Tamil)": ("ta-IN", "ta", "Tamil",
                      {"speak": "பேச அழுத்தவும்", "stop": "கேட்கிறேன்… நிறுத்த அழுத்தவும்",
                       "listening": "கேட்கிறேன்…", "again": "மீண்டும் கேளுங்கள்"}),
    "ಕನ್ನಡ (Kannada)": ("kn-IN", "kn", "Kannada",
                        {"speak": "ಮಾತನಾಡಲು ಒತ್ತಿ", "stop": "ಕೇಳುತ್ತಿದ್ದೇನೆ… ನಿಲ್ಲಿಸಲು ಒತ್ತಿ",
                         "listening": "ಕೇಳುತ್ತಿದ್ದೇನೆ…", "again": "ಮತ್ತೆ ಕೇಳಿ"}),
    "मराठी (Marathi)": ("mr-IN", "mr", "Marathi",
                        {"speak": "बोलण्यासाठी दाबा", "stop": "ऐकत आहे… थांबवण्यासाठी दाबा",
                         "listening": "ऐकत आहे…", "again": "पुन्हा ऐका"}),
    "বাংলা (Bengali)": ("bn-IN", "bn", "Bengali",
                        {"speak": "কথা বলতে চাপুন", "stop": "শুনছি… থামাতে চাপুন",
                         "listening": "শুনছি…", "again": "আবার শুনুন"}),
    "ગુજરાતી (Gujarati)": ("gu-IN", "gu", "Gujarati",
                           {"speak": "બોલવા માટે દબાવો", "stop": "સાંભળી રહ્યો છું… રોકવા માટે દબાવો",
                            "listening": "સાંભળી રહ્યો છું…", "again": "ફરી સાંભળો"}),
    "ਪੰਜਾਬੀ (Punjabi)": ("pa-IN", "pa", "Punjabi",
                         {"speak": "ਬੋਲਣ ਲਈ ਦਬਾਓ", "stop": "ਸੁਣ ਰਿਹਾ ਹਾਂ… ਰੋਕਣ ਲਈ ਦਬਾਓ",
                          "listening": "ਸੁਣ ਰਿਹਾ ਹਾਂ…", "again": "ਦੁਬਾਰਾ ਸੁਣੋ"}),
    "اردو (Urdu)": ("ur-IN", "ur", "Urdu",
                    {"speak": "بولنے کے لیے دبائیں", "stop": "سن رہا ہوں… روکنے کے لیے دبائیں",
                     "listening": "سن رہا ہوں…", "again": "دوبارہ سنیں"}),
}


def speakable(markdown: str, limit: int = 1200) -> str:
    """Turns a Markdown reply into plain sentences that sound right when read aloud."""
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", markdown)          # [text](link) -> text
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_`#>|]+", "", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = re.sub(r"\n{2,}", ". ", t).replace("\n", ". ")
    t = re.sub(r"\s*\.\s*\.+", ".", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if len(t) > limit:
        cut = t[:limit]
        t = cut[:max(cut.rfind(". "), cut.rfind("। "), limit // 2) + 1]
    return t


@st.cache_data(show_spinner=False, max_entries=200)
def _server_tts(text: str, lang: str) -> str | None:
    try:
        from gtts import gTTS
        buf = io.BytesIO()
        gTTS(text=text, lang=lang).write_to_fp(buf)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return None


def _device_has_voice(code: str) -> bool:
    caps = st.session_state.get("voice_caps")
    if not caps:
        return True                      # not known yet: try the device first
    base = code.split("-")[0]
    return any(str(v).replace("_", "-").split("-")[0].lower() == base for v in caps.get("voices", []))


def voice_bar(language: str, last_reply: str | None, autospeak: bool, key: str = "voice"):
    """Draws the microphone button. Returns the words the person just said, or None."""
    code, gtts_code, _, labels = LANGUAGES[language]
    say = None
    if last_reply:
        text = speakable(last_reply)
        sid = hashlib.sha1(f"{language}|{text}".encode()).hexdigest()[:16]
        say = {"id": sid, "text": text, "lang": code}
        if not _device_has_voice(code):
            say["audio"] = _server_tts(text, gtts_code)
    val = _component(lang=code, say=say, autospeak=autospeak, labels=labels, key=key, default=None)
    if not isinstance(val, dict) or val.get("id") == st.session_state.get("voice_last_id"):
        return None
    st.session_state.voice_last_id = val.get("id")
    if val.get("kind") == "caps":
        st.session_state.voice_caps = val
        if say and "audio" not in say and not _device_has_voice(code):
            st.session_state.fresh_reply = autospeak
            st.rerun()                   # device has no voice for this language: redraw with server audio
        return None
    if val.get("kind") == "speech":
        return (val.get("text") or "").strip() or None
    return None
