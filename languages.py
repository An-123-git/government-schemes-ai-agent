"""The 22 scheduled languages of India (Eighth Schedule) plus English.

- detect_language(text): which language a message is written in, from its script and common words.
- requested_language(text): did the person ask to talk in a language ("talk in Telugu", "తెలుగులో")?

Speech on the device: `stt` is the code the phone or browser listens with, `voice` the code it speaks
with. Languages without their own speech engine use the nearest language that reads the same script
(for example Maithili is read with the Hindi voice); `native_voice` says whether the voice is their own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Lang:
    key: str            # English name, used everywhere in code and for the AI
    native: str         # the language's own name
    stt: str            # speech-recognition locale
    voice: str          # speaking locale
    gtts: str | None    # server voice code (used when the device has no voice)
    native_speech: bool # True if listening and speaking are in this exact language


LANGS = [
    Lang("English", "English", "en-IN", "en-IN", "en", True),
    Lang("Assamese", "অসমীয়া", "as-IN", "as-IN", "bn", True),
    Lang("Bengali", "বাংলা", "bn-IN", "bn-IN", "bn", True),
    Lang("Bodo", "बड़ो", "hi-IN", "hi-IN", "hi", False),
    Lang("Dogri", "डोगरी", "hi-IN", "hi-IN", "hi", False),
    Lang("Gujarati", "ગુજરાતી", "gu-IN", "gu-IN", "gu", True),
    Lang("Hindi", "हिन्दी", "hi-IN", "hi-IN", "hi", True),
    Lang("Kannada", "ಕನ್ನಡ", "kn-IN", "kn-IN", "kn", True),
    Lang("Kashmiri", "کٲشُر", "ur-IN", "ur-IN", "ur", False),
    Lang("Konkani", "कोंकणी", "mr-IN", "mr-IN", "mr", False),
    Lang("Maithili", "मैथिली", "hi-IN", "hi-IN", "hi", False),
    Lang("Malayalam", "മലയാളം", "ml-IN", "ml-IN", "ml", True),
    Lang("Manipuri", "ꯃꯤꯇꯩꯂꯣꯟ", "bn-IN", "bn-IN", "bn", False),
    Lang("Marathi", "मराठी", "mr-IN", "mr-IN", "mr", True),
    Lang("Nepali", "नेपाली", "ne-NP", "ne-NP", "ne", True),
    Lang("Odia", "ଓଡ଼ିଆ", "or-IN", "or-IN", None, True),
    Lang("Punjabi", "ਪੰਜਾਬੀ", "pa-IN", "pa-IN", "pa", True),
    Lang("Sanskrit", "संस्कृतम्", "hi-IN", "hi-IN", "hi", False),
    Lang("Santali", "ᱥᱟᱱᱛᱟᱲᱤ", "hi-IN", "hi-IN", None, False),
    Lang("Sindhi", "سنڌي", "ur-IN", "ur-IN", "ur", False),
    Lang("Tamil", "தமிழ்", "ta-IN", "ta-IN", "ta", True),
    Lang("Telugu", "తెలుగు", "te-IN", "te-IN", "te", True),
    Lang("Urdu", "اردو", "ur-IN", "ur-IN", "ur", True),
]
BY_KEY = {l.key: l for l in LANGS}
SCHEDULED = [l.key for l in LANGS if l.key != "English"]          # the 22


def get(key: str | None) -> Lang:
    return BY_KEY.get(key or "English", BY_KEY["English"])


def label(key: str) -> str:
    l = get(key)
    return l.key if l.key == "English" else f"{l.native} ({l.key})"


# ---------------------------------------------------------------- detection
_RANGES = [  # (start, end, language) for scripts used by only one language here
    (0x0C00, 0x0C7F, "Telugu"), (0x0C80, 0x0CFF, "Kannada"), (0x0D00, 0x0D7F, "Malayalam"),
    (0x0B80, 0x0BFF, "Tamil"), (0x0A80, 0x0AFF, "Gujarati"), (0x0A00, 0x0A7F, "Punjabi"),
    (0x0B00, 0x0B7F, "Odia"), (0xABC0, 0xABFF, "Manipuri"), (0x1C50, 0x1C7F, "Santali"),
]
_BENGALI = (0x0980, 0x09FF)
_DEVANAGARI = (0x0900, 0x097F)
_ARABIC = [(0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)]

_SINDHI_LETTERS = set("ڄٻڀڃڇڍڊڏڙٺٽٿڳڱڪ")
_KASHMIRI_LETTERS = set("ۄٲٳؠۆ")
_DEVANAGARI_WORDS = [   # common words that give the language away, checked in this order
    ("Nepali", r"छु|छौं|छन्|हुनुहुन्छ|मेरो|तपाईं|तपाईको|गर्छु|हुन्छ|छैन"),
    ("Marathi", r"आहे|आहेत|माझे|माझं|माझी|तुम्ही|आणि|नाही|करतो|करते|काय|आमच्या"),
    ("Konkani", r"आसा|आसात|म्हजें|म्हजो|तुमी|कितें|हांव|जाता"),
    ("Maithili", r"अछि|छी|अहाँ|हमर|कहै|छथि|हम्मर"),
    ("Sanskrit", r"अस्ति|अहम्|भवान्|मम|वयम्|किम्|अस्मि|सन्ति"),
    ("Bodo", r"आं|नों|दङ|मोनसे|गोसो|नोंथाङ"),
    ("Dogri", r"ऐं|मिगी|तुसें|कुसै|असें"),
]


def _in(ch, lo, hi):
    return lo <= ord(ch) <= hi


def detect_language(text: str) -> str | None:
    """Best guess of the language a message is written in. Latin text returns None (could be English
    or a language typed in English letters, which the AI works out)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    counts: dict[str, int] = {}
    beng = deva = arab = 0
    for c in letters:
        for lo, hi, name in _RANGES:
            if _in(c, lo, hi):
                counts[name] = counts.get(name, 0) + 1
                break
        else:
            if _in(c, *_BENGALI):
                beng += 1
            elif _in(c, *_DEVANAGARI):
                deva += 1
            elif any(_in(c, lo, hi) for lo, hi in _ARABIC):
                arab += 1
    if beng:
        counts["Assamese" if re.search("[ৰৱ]", text) else "Bengali"] = beng
    if deva:
        name = next((n for n, pat in _DEVANAGARI_WORDS if re.search(pat, text)), "Hindi")
        counts[name] = deva
    if arab:
        chars = set(text)
        name = "Sindhi" if chars & _SINDHI_LETTERS else "Kashmiri" if chars & _KASHMIRI_LETTERS else "Urdu"
        counts[name] = arab
    if not counts:
        return None
    best, n = max(counts.items(), key=lambda kv: kv[1])
    return best if n >= max(2, len(letters) * 0.3) else None


# ---------------------------------------------------------------- "talk to me in X"
_ALIASES = {
    "English": ["english", "angrezi", "अंग्रेज़ी", "अंग्रेजी", "ఇంగ్లీష్", "ఆంగ్లం", "ഇംഗ്ലീഷ്", "ஆங்கிலம்", "ಇಂಗ್ಲಿಷ್",
                "इंग्रजी", "ইংরেজি", "અંગ્રેજી", "ਅੰਗਰੇਜ਼ੀ", "انگریزی"],
    "Assamese": ["assamese", "asamiya", "অসমীয়া", "অসমীয়াত"],
    "Bengali": ["bengali", "bangla", "বাংলা", "বাংলায়"],
    "Bodo": ["bodo", "boro", "बड़ो", "बोडो"],
    "Dogri": ["dogri", "डोगरी"],
    "Gujarati": ["gujarati", "gujrati", "ગુજરાતી", "ગુજરાતીમાં"],
    "Hindi": ["hindi", "हिंदी", "हिन्दी"],
    "Kannada": ["kannada", "ಕನ್ನಡ", "ಕನ್ನಡದಲ್ಲಿ"],
    "Kashmiri": ["kashmiri", "koshur", "کٲشُر", "कश्मीरी"],
    "Konkani": ["konkani", "कोंकणी"],
    "Maithili": ["maithili", "मैथिली"],
    "Malayalam": ["malayalam", "മലയാളം", "മലയാളത്തിൽ"],
    "Manipuri": ["manipuri", "meitei", "meiteilon", "মণিপুরী", "ꯃꯤꯇꯩꯂꯣꯟ"],
    "Marathi": ["marathi", "मराठी", "मराठीत"],
    "Nepali": ["nepali", "नेपाली"],
    "Odia": ["odia", "oriya", "ଓଡ଼ିଆ", "ଓଡ଼ିଆରେ"],
    "Punjabi": ["punjabi", "panjabi", "ਪੰਜਾਬੀ"],
    "Sanskrit": ["sanskrit", "संस्कृत", "संस्कृतम्"],
    "Santali": ["santali", "santhali", "ᱥᱟᱱᱛᱟᱲᱤ"],
    "Sindhi": ["sindhi", "سنڌي", "सिंधी"],
    "Tamil": ["tamil", "தமிழ்", "தமிழில்"],
    "Telugu": ["telugu", "తెలుగు", "తెలుగులో"],
    "Urdu": ["urdu", "اردو"],
}
_REQUEST_WORDS = re.compile(
    r"\b(talk|speak|reply|chat|answer|respond|write|tell|explain|use|switch|change|continue)\b|"
    r"\b(lo|mein|me|mai|la|il|ill|alli|ma|vich|madhe|te)\b|"
    r"మాట్లాడ|చెప్ప|बात|बोल|बोलो|बताओ|में|मध्ये|त बोला|பேசு|சொல்|സംസാരി|പറയ|ಮಾತನಾಡ|ಹೇಳಿ|বলুন|কথা|વાત|બોલો|"
    r"ਗੱਲ|ਬੋਲੋ|بات|بولو|میں", re.I)


def requested_language(text: str) -> str | None:
    """Returns a language the person asked to talk in, or None. A bare language name ("Telugu")
    also counts, so a person can just say the language they want."""
    t = text.strip().lower()
    t = re.sub(r"tamil\s*nadu|தமிழ்நாடு|punjab(?!i)", " ", t)          # places, not languages
    if not t.strip():
        return None
    found, name_hit = None, ""
    for key, names in _ALIASES.items():
        for n in names:
            if re.search(r"(?<![\w])" + re.escape(n.lower()), t):
                found, name_hit = key, n.lower()
                break
        if found:
            break
    if not found:
        return None
    short = len(t.split()) <= 3
    in_lang = re.search(r"\bin\s+" + re.escape(name_hit), t)
    return found if (short or in_lang or _REQUEST_WORDS.search(t)) else None
