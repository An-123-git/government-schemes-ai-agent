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

import languages as L
import bhashini

_component = components.declare_component(
    "voice_assistant", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_component"))

# label -> (speech code, gTTS code, language name for the AI, button labels)
LANGUAGES = {
    "English": ("en-IN", "en", "English",
                {"speak": "Tap to speak", "stop": "Listening… tap to stop", "listening": "Listening…",
                 "again": "Listen again"}),
    "हिन्दी (Hindi)": ("hi-IN", "hi", "Hindi",
                       {"speak": "बोलने के लिए दबाएँ", "stop": "सुन रही हूँ… रोकने के लिए दबाएँ",
                        "listening": "सुन रही हूँ…", "again": "फिर से सुनें"}),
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
                           {"speak": "બોલવા માટે દબાવો", "stop": "સાંભળી રહી છું… રોકવા માટે દબાવો",
                            "listening": "સાંભળી રહી છું…", "again": "ફરી સાંભળો"}),
    "ਪੰਜਾਬੀ (Punjabi)": ("pa-IN", "pa", "Punjabi",
                         {"speak": "ਬੋਲਣ ਲਈ ਦਬਾਓ", "stop": "ਸੁਣ ਰਹੀ ਹਾਂ… ਰੋਕਣ ਲਈ ਦਬਾਓ",
                          "listening": "ਸੁਣ ਰਹੀ ਹਾਂ…", "again": "ਦੁਬਾਰਾ ਸੁਣੋ"}),
    "اردو (Urdu)": ("ur-IN", "ur", "Urdu",
                    {"speak": "بولنے کے لیے دبائیں", "stop": "سن رہی ہوں… روکنے کے لیے دبائیں",
                     "listening": "سن رہی ہوں…", "again": "دوبارہ سنیں"}),
}


# Extra button labels: start / end conversation, thinking, speaking
MORE_LABELS = {
    "English": ("Start talking", "End conversation", "Thinking…", "Speaking…"),
    "Hindi": ("बात शुरू करें", "बात खत्म करें", "सोच रही हूँ…", "बोल रही हूँ…"),
    "Telugu": ("మాట్లాడటం మొదలుపెట్టండి", "సంభాషణ ముగించండి", "ఆలోచిస్తున్నాను…", "మాట్లాడుతున్నాను…"),
    "Malayalam": ("സംസാരിച്ചു തുടങ്ങൂ", "സംഭാഷണം അവസാനിപ്പിക്കൂ", "ആലോചിക്കുന്നു…", "സംസാരിക്കുന്നു…"),
    "Tamil": ("பேசத் தொடங்குங்கள்", "உரையாடலை முடிக்கவும்", "யோசிக்கிறேன்…", "பேசுகிறேன்…"),
    "Kannada": ("ಮಾತು ಆರಂಭಿಸಿ", "ಮಾತು ಮುಗಿಸಿ", "ಯೋಚಿಸುತ್ತಿದ್ದೇನೆ…", "ಮಾತನಾಡುತ್ತಿದ್ದೇನೆ…"),
    "Marathi": ("बोलायला सुरुवात करा", "संभाषण संपवा", "विचार करत आहे…", "बोलत आहे…"),
    "Bengali": ("কথা বলা শুরু করুন", "কথা শেষ করুন", "ভাবছি…", "বলছি…"),
    "Gujarati": ("વાત શરૂ કરો", "વાત પૂરી કરો", "વિચારી રહી છું…", "બોલી રહી છું…"),
    "Punjabi": ("ਗੱਲ ਸ਼ੁਰੂ ਕਰੋ", "ਗੱਲ ਖ਼ਤਮ ਕਰੋ", "ਸੋਚ ਰਹੀ ਹਾਂ…", "ਬੋਲ ਰਹੀ ਹਾਂ…"),
    "Urdu": ("بات شروع کریں", "بات ختم کریں", "سوچ رہی ہوں…", "بول رہی ہوں…"),
}

# Spoken greeting when a conversation starts ({name} = first name)
GREETINGS = {
    "English": "Namaste {name} ji! I'm your government schemes helper. Just talk to me the way you'd talk to a friend. Tell me about yourself and your family, and I'll tell you which schemes can help you today, and which ones will secure your future. So tell me, how old are you, and what work do you do?",
    "Hindi": "नमस्ते {name} जी! मैं आपकी सरकारी योजनाओं की सहायक हूँ। मुझसे वैसे ही बात कीजिए जैसे किसी अपने से करते हैं। अपने और अपने परिवार के बारे में बताइए, मैं बताऊँगी कि कौन सी योजनाएँ आज आपकी मदद कर सकती हैं, और कौन सी आपका भविष्य सुरक्षित करेंगी। तो बताइए, आपकी उम्र क्या है और आप क्या काम करते हैं?",
    "Telugu": "నమస్తే {name} గారు! నేను మీ ప్రభుత్వ పథకాల సహాయకురాలిని. ఒక స్నేహితురాలితో మాట్లాడినట్టే నాతో మాట్లాడండి. మీ గురించి, మీ కుటుంబం గురించి చెప్పండి. ఈ రోజు మీకు ఏ పథకాలు సహాయపడతాయో, మీ భవిష్యత్తును ఏవి భద్రంగా ఉంచుతాయో నేను చెబుతాను. చెప్పండి, మీ వయస్సు ఎంత, మీరు ఏ పని చేస్తారు?",
    "Malayalam": "നമസ്കാരം {name}! ഞാൻ നിങ്ങളുടെ സർക്കാർ പദ്ധതി സഹായിയാണ്. ഒരു സുഹൃത്തിനോട് സംസാരിക്കുന്നതുപോലെ എന്നോട് സംസാരിക്കൂ. നിങ്ങളെക്കുറിച്ചും കുടുംബത്തെക്കുറിച്ചും പറയൂ. ഇന്ന് നിങ്ങളെ സഹായിക്കുന്ന പദ്ധതികളും, നിങ്ങളുടെ ഭാവി സുരക്ഷിതമാക്കുന്ന പദ്ധതികളും ഞാൻ പറഞ്ഞുതരാം. പറയൂ, നിങ്ങൾക്ക് എത്ര വയസ്സായി, എന്ത് ജോലിയാണ് ചെയ്യുന്നത്?",
    "Tamil": "வணக்கம் {name}! நான் உங்கள் அரசுத் திட்ட உதவியாளர். ஒரு நண்பரிடம் பேசுவது போல என்னிடம் பேசுங்கள். உங்களைப் பற்றியும் உங்கள் குடும்பத்தைப் பற்றியும் சொல்லுங்கள். இன்று உங்களுக்கு உதவும் திட்டங்களையும், உங்கள் எதிர்காலத்தைப் பாதுகாக்கும் திட்டங்களையும் நான் சொல்கிறேன். சொல்லுங்கள், உங்கள் வயது என்ன, நீங்கள் என்ன வேலை செய்கிறீர்கள்?",
    "Kannada": "ನಮಸ್ಕಾರ {name} ಅವರೇ! ನಾನು ನಿಮ್ಮ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಸಹಾಯಕಿ. ಸ್ನೇಹಿತರ ಜೊತೆ ಮಾತಾಡುವ ಹಾಗೆ ನನ್ನ ಜೊತೆ ಮಾತಾಡಿ. ನಿಮ್ಮ ಬಗ್ಗೆ, ನಿಮ್ಮ ಕುಟುಂಬದ ಬಗ್ಗೆ ಹೇಳಿ. ಇಂದು ನಿಮಗೆ ಸಹಾಯ ಮಾಡುವ, ಮತ್ತು ನಿಮ್ಮ ಭವಿಷ್ಯವನ್ನು ಸುರಕ್ಷಿತಗೊಳಿಸುವ ಯೋಜನೆಗಳನ್ನು ನಾನು ಹೇಳುತ್ತೇನೆ. ಹೇಳಿ, ನಿಮ್ಮ ವಯಸ್ಸು ಎಷ್ಟು, ನೀವು ಏನು ಕೆಲಸ ಮಾಡುತ್ತೀರಿ?",
    "Marathi": "नमस्कार {name} जी! मी तुमची सरकारी योजनांची मदतनीस आहे. एखाद्या मैत्रिणीशी बोलता तसं माझ्याशी बोला. तुमच्याबद्दल आणि तुमच्या कुटुंबाबद्दल सांगा. आज तुम्हाला कोणत्या योजना मदत करतील, आणि कोणत्या तुमचं भविष्य सुरक्षित करतील, ते मी सांगेन. सांगा, तुमचं वय किती आहे आणि तुम्ही काय काम करता?",
    "Bengali": "নমস্কার {name}! আমি আপনার সরকারি প্রকল্পের সহায়ক। বন্ধুর সঙ্গে যেমন কথা বলেন, আমার সঙ্গেও তেমনি কথা বলুন। আপনার আর আপনার পরিবারের কথা বলুন। কোন প্রকল্প আজ আপনাকে সাহায্য করবে, আর কোনটা আপনার ভবিষ্যৎ সুরক্ষিত করবে, আমি বলে দেব। বলুন, আপনার বয়স কত, আর আপনি কী কাজ করেন?",
    "Gujarati": "નમસ્તે {name} જી! હું તમારી સરકારી યોજનાઓની સહાયક છું. કોઈ મિત્ર સાથે વાત કરો એ રીતે મારી સાથે વાત કરો. તમારા અને તમારા પરિવાર વિશે કહો. આજે કઈ યોજનાઓ તમને મદદ કરશે, અને કઈ તમારું ભવિષ્ય સુરક્ષિત કરશે, તે હું કહીશ. કહો, તમારી ઉંમર કેટલી છે અને તમે શું કામ કરો છો?",
    "Punjabi": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ {name} ਜੀ! ਮੈਂ ਤੁਹਾਡੀ ਸਰਕਾਰੀ ਸਕੀਮਾਂ ਦੀ ਸਹਾਇਕ ਹਾਂ। ਜਿਵੇਂ ਕਿਸੇ ਦੋਸਤ ਨਾਲ ਗੱਲ ਕਰਦੇ ਹੋ, ਉਵੇਂ ਮੇਰੇ ਨਾਲ ਗੱਲ ਕਰੋ। ਆਪਣੇ ਅਤੇ ਆਪਣੇ ਪਰਿਵਾਰ ਬਾਰੇ ਦੱਸੋ। ਅੱਜ ਕਿਹੜੀਆਂ ਸਕੀਮਾਂ ਤੁਹਾਡੀ ਮਦਦ ਕਰਨਗੀਆਂ, ਅਤੇ ਕਿਹੜੀਆਂ ਤੁਹਾਡਾ ਭਵਿੱਖ ਸੁਰੱਖਿਅਤ ਕਰਨਗੀਆਂ, ਮੈਂ ਦੱਸਾਂਗੀ। ਦੱਸੋ, ਤੁਹਾਡੀ ਉਮਰ ਕਿੰਨੀ ਹੈ ਅਤੇ ਤੁਸੀਂ ਕੀ ਕੰਮ ਕਰਦੇ ਹੋ?",
    "Urdu": "آداب {name} جی! میں آپ کی سرکاری اسکیموں کی مددگار ہوں۔ مجھ سے ویسے ہی بات کیجیے جیسے کسی دوست سے کرتے ہیں۔ اپنے اور اپنے گھر والوں کے بارے میں بتائیے۔ کون سی اسکیمیں آج آپ کی مدد کر سکتی ہیں، اور کون سی آپ کا مستقبل محفوظ کریں گی، میں بتاؤں گی۔ بتائیے، آپ کی عمر کیا ہے اور آپ کیا کام کرتے ہیں؟",
}


BUTTONS = {v[2]: v[3] for v in LANGUAGES.values()}          # button labels by language name

ASK_LANGUAGE = ("Namaste {name} ji! I'm your government schemes helper. Which language would you like to talk "
                "in? Please talk to me in English, Telugu, Malayalam or Tamil. Just say its name.")
# Said when the person has been quiet for a minute in a voice conversation
ASK_AFTER_QUIET = ("{name} ji, are you still there? Please talk to me in English, Telugu, Malayalam or Tamil. "
                   "Just say the language name, and we'll carry on.")


def greeting(lang_key: str, full_name: str, translate=None) -> str:
    """Spoken greeting in the person's language. `translate(text, language)` (the AI) fills in languages
    that have no ready-made greeting."""
    first = (full_name or "").split()[0] if full_name else ""
    if lang_key in GREETINGS:
        return GREETINGS[lang_key].format(name=first).replace("  ", " ")
    english = GREETINGS["English"].format(name=first)
    if translate:
        try:
            return translate(english, lang_key)
        except Exception:
            pass
    return english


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


@st.cache_data(show_spinner=False, max_entries=200)
def _bhashini_tts(text: str, lang_key: str) -> str | None:
    try:
        return bhashini.tts(text, lang_key)
    except Exception:
        return None


def _device_can_listen(code: str) -> bool:
    """Whether this device's own speech recognition knows the language (the iPhone app lists its languages)."""
    caps = st.session_state.get("voice_caps") or {}
    langs = caps.get("sttLangs")
    if langs is None:
        return bool(caps.get("stt", True))
    return code.lower() in {str(x).replace("_", "-").lower() for x in langs}


def _device_has_voice(code: str) -> bool:
    caps = st.session_state.get("voice_caps")
    if not caps:
        return True                      # not known yet: try the device first
    base = code.split("-")[0]
    return any(str(v).replace("_", "-").split("-")[0].lower() == base for v in caps.get("voices", []))


def device_language() -> str | None:
    """The phone's or browser's own language, if it is one of ours (from navigator.languages)."""
    caps = st.session_state.get("voice_caps") or {}
    for tag in caps.get("nav", []) or []:
        base = str(tag).split("-")[0].lower()
        for lang in L.LANGS:
            if lang.native_speech and lang.stt.split("-")[0] == base and lang.key != "English":
                return lang.key
    return None


def voice_bar(listen_key: str, reply_key: str, last_reply: str | None, autospeak: bool, key: str = "voice"):
    """Draws the voice controls. Listens in `listen_key`; speaks the last reply in `reply_key`.
    Returns ("speech", words), ("start", None) or (None, None)."""
    listen, speak_lang = L.get(listen_key), L.get(reply_key)
    labels = dict(BUTTONS.get(listen.key, BUTTONS["English"]))
    start, end, thinking, speaking = MORE_LABELS.get(listen.key, MORE_LABELS["English"])
    labels.update({"start": start, "end": end, "thinking": thinking, "speakingNow": speaking})
    caps = st.session_state.get("voice_caps") or {}
    # Listening: the device's own engine for languages it knows; Bhashini records and transcribes the rest
    record = (not listen.native_speech or not _device_can_listen(listen.stt)) \
        and bhashini.code_for(listen.key, "asr") is not None
    say = None
    if last_reply:
        text = speakable(last_reply)
        sid = hashlib.sha1(f"{speak_lang.key}|{text}".encode()).hexdigest()[:16]
        say = {"id": sid, "text": text, "lang": speak_lang.voice}
        own_voice = speak_lang.native_speech and _device_has_voice(speak_lang.voice)
        if not own_voice and bhashini.code_for(speak_lang.key, "tts"):
            audio = _bhashini_tts(text, speak_lang.key)                  # native Bhashini voice
            if audio:
                say.update(audio=audio, mime="audio/wav")
        if "audio" not in say and not _device_has_voice(speak_lang.voice) and speak_lang.gtts:
            say.update(audio=_server_tts(text, speak_lang.gtts), mime="audio/mpeg")
    val = _component(lang=listen.stt, listen_mode="record" if record else "device", say=say,
                     autospeak=autospeak, labels=labels, key=key, default=None)
    if not isinstance(val, dict) or val.get("id") == st.session_state.get("voice_last_id"):
        return None, None
    st.session_state.voice_last_id = val.get("id")
    if val.get("kind") == "caps":
        st.session_state.voice_caps = val
        if say and "audio" not in say and speak_lang.gtts and not _device_has_voice(speak_lang.voice):
            st.session_state.fresh_reply = autospeak
        st.rerun()                       # redraw with what this device can do (voices, its language)
    if val.get("kind") in ("start", "silence"):
        return val["kind"], None
    if val.get("kind") == "speech":
        words = (val.get("text") or "").strip()
        return ("speech", words) if words else (None, None)
    if val.get("kind") == "audio":       # recorded speech: Bhashini turns it into text
        try:
            words = bhashini.asr(val.get("wav", ""), listen.key, int(val.get("rate") or 16000))
        except Exception as e:
            st.toast(f"Couldn't understand the recording ({type(e).__name__}). Please try again.")
            return None, None
        return ("speech", words) if words else (None, None)
    return None, None
