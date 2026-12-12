"""Government Schemes of India — AI Agent.  Created by Anish CodeLab.

Run locally:   streamlit run app.py
Optional:      set ANTHROPIC_API_KEY (env var or .streamlit/secrets.toml) for natural-language AI chat.
"""
from __future__ import annotations

import html
import os
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

import importlib
import sys

import schemes
import scheme_help
import languages
import bhashini
import memory
import agent
import voice
import languages as L


def _reload_changed_modules():
    """Streamlit re-runs app.py on every update but keeps imported modules in memory. After a new
    version is deployed, reload any helper file that changed on disk, so old and new code never mix."""
    seen = getattr(sys, "_haq_module_mtimes", {})
    for mod in (schemes, scheme_help, languages, bhashini, memory, agent, voice):      # dependencies first
        try:
            mtime = os.path.getmtime(mod.__file__)
        except OSError:
            continue
        if seen.get(mod.__name__) != mtime:
            if mod.__name__ in seen or not getattr(mod, "_haq_fresh", False):
                importlib.reload(mod)
            mod._haq_fresh = True
            seen[mod.__name__] = mtime
    sys._haq_module_mtimes = seen


_reload_changed_modules()
S = schemes

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(APP_DIR, "images", "logo_round.png")
APP_NAME = "Government Schemes AI Agent"
CREDIT = "Created by Anish CodeLab"

st.set_page_config(page_title=APP_NAME, page_icon=LOGO, layout="wide", initial_sidebar_state="collapsed")

# --------------------------------------------------------------------------
# Styling
# --------------------------------------------------------------------------
st.markdown("""
<style>
  #MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stSidebarCollapsedControl"] {display:none !important;}
  header[data-testid="stHeader"] {background: transparent; height: 0;}
  [data-testid="stElementToolbar"], [data-testid="StyledFullScreenButton"] {display: none !important;}
  [data-testid="stImage"] img {border-radius: 50%; box-shadow: 0 4px 16px rgba(0,0,0,.35);}
  [data-testid="stChatMessageAvatarCustom"] img, [data-testid="stChatMessage"] img {border-radius: 50%;}
  .block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1280px;}
  .brand-title {font-size: 26px; font-weight: 800; color: #FFFFFF; line-height: 1.15; margin: 0;}
  .brand-sub {font-size: 15px; color: #C9D6F0; margin-top: 4px;}
  .tricolor {height: 4px; border-radius: 4px; margin: 10px 0 18px;
             background: linear-gradient(90deg, #FF9933 0 33%, #ffffff 33% 66%, #138808 66% 100%);}
  .kpi {background:#163572; border:1px solid #2B4F92; border-radius:14px; padding:16px 18px; height:100%;}
  .kpi .label {font-size:14px; color:#C9D6F0; font-weight:600;}
  .kpi .value {font-size:34px; font-weight:800; color:#FFB366; line-height:1.2; margin-top:4px;}
  .kpi .note {font-size:14px; color:#C9D6F0;}
  .card {background:#163572; border:1px solid #2B4F92; border-radius:14px; padding:16px 18px; margin-bottom:12px;}
  .card h4 {margin:0 0 6px; font-size:17px; color:#FFFFFF;}
  .card p {margin:4px 0; font-size:15px; color:#E6ECF8;}
  .badge {display:inline-block; padding:2px 10px; border-radius:999px; font-size:13px; font-weight:700; margin-left:6px; vertical-align:middle;}
  .b-eligible {background:#E3F4E6; color:#0B6B2B;}
  .b-likely {background:#FFF1DB; color:#8A4B00;}
  .b-cat {background:#DCE5F7; color:#12306B;}
  .section-title {font-size:20px; font-weight:800; color:#FFFFFF; margin:8px 0 10px;}
  .credit {text-align:center; color:#FFB366; font-weight:700; font-size:15px; padding:18px 0 6px;
           border-top:1px solid #2B4F92; margin-top:28px;}
  .credit span {color:#C9D6F0; font-weight:500;}
  .login-card {background:#163572; border:1px solid #2B4F92; border-radius:18px; padding:26px 28px;}
  div[data-testid="stChatMessage"] {background:#163572; border:1px solid #2B4F92; border-radius:14px;}
  button[role="radio"][aria-checked="true"] {background:#138808 !important; border-color:#138808 !important;}
  button[role="radio"][aria-checked="true"] * {color:#FFFFFF !important;}
  [role="tab"] p {font-size:16px; font-weight:700;}
  [role="tab"][aria-selected="true"], [role="tab"][aria-selected="true"] * {color:#FFB366 !important;}
  div[data-baseweb="tab-highlight"] {background-color:#FFB366 !important;}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def secret(key: str):
    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key)


@st.cache_resource
def claude_client():
    key = secret("ANTHROPIC_API_KEY")
    if not key:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=key)


def esc(s) -> str:
    return html.escape(str(s))


def header(user=None):
    c1, c2, c3 = st.columns([1.1, 6, 2.4], vertical_alignment="center")
    with c1:
        st.image(LOGO, width=96)
    with c2:
        st.markdown(f'<div class="brand-title">{APP_NAME}</div>'
                    '<div class="brand-sub">Find every central government scheme you are entitled to, '
                    'with the documents and steps to apply.</div>', unsafe_allow_html=True)
    if user:
        with c3:
            st.markdown(f"**{esc(user['name'])}**")
            if st.button("Log out", use_container_width=True):
                for k in ("user_key", "welcomed", "nav"):
                    st.session_state.pop(k, None)
                st.rerun()
    st.markdown('<div class="tricolor"></div>', unsafe_allow_html=True)


def credit():
    st.markdown(f'<div class="credit">{CREDIT}<br><span>Independent project · not an official Government of '
                f'India website · always confirm at the official portal</span></div>', unsafe_allow_html=True)


def kpi(col, label, value, note=""):
    col.markdown(f'<div class="kpi"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>'
                 f'<div class="note">{esc(note)}</div></div>', unsafe_allow_html=True)


def scheme_card(m: dict, show_status=True):
    status = ""
    if show_status and m.get("status"):
        status = ('<span class="badge b-eligible">Eligible</span>' if m["status"] == "eligible"
                  else '<span class="badge b-likely">Likely, confirm</span>')
    why = ""
    if m.get("why"):
        why = "<p><b>Why:</b> " + esc("; ".join(m["why"])) + "</p>"
    st.markdown(f'<div class="card"><h4>{esc(m["name"])}{status}<span class="badge b-cat">{esc(m["category"])}'
                f'</span></h4><p><b>Benefit:</b> {esc(m["benefit"])}</p>{why}</div>', unsafe_allow_html=True)


def checklist_text(user, res) -> str:
    lines = [APP_NAME.upper(), f"Prepared for: {user['name']}", f"Date: {datetime.now():%d %b %Y}", ""]
    docs = []
    for m in res["schemes"]:
        lines += [f"{m['name']} ({'Eligible' if m['status'] == 'eligible' else 'Likely - confirm'})",
                  f"  Benefit: {m['benefit']}", f"  Apply: {m['apply']}", f"  Website: {m['source']}",
                  f"  Documents: {', '.join(m['documents'])}", ""]
        docs += [d for d in m["documents"] if d not in docs]
    lines += ["ALL DOCUMENTS TO COLLECT:"] + [f"  [ ] {d}" for d in docs]
    lines += ["", "Applying for government schemes is free. Never pay a middleman.", CREDIT]
    return "\n".join(lines)


def welcome_text(user, res) -> str:
    n_el, n_li = len(res["eligible"]), len(res["likely"])
    if user.get("previous_visit"):
        msg = f"Welcome back, **{user['name']}**! Your last visit was on {user['previous_visit']}."
        if res["schemes"]:
            msg += f" From what you told me before, you qualify for **{n_el}** scheme(s) and may qualify for **{n_li}** more."
    else:
        msg = (f"Namaste **{user['name']}**! I am your Government Schemes assistant. Tell me about yourself in "
               "your own words, for example: *I am 45, a widow from a village in Bihar, I do daily-wage work "
               "and earn ₹8,000 a month.*")
    if res["ask_next"]:
        msg += f"\n\n{res['ask_next'][0]['question']}"
    return msg


# --------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------
def _try_login(name: str, pin: str, mode: str):
    if len(name.strip()) < 2:
        st.error("Please enter your name.")
    elif not (pin.isdigit() and len(pin) == 4):
        st.error("The PIN must be exactly 4 digits.")
    else:
        user, info = memory.login(name, pin, mode)
        if user is None:
            st.error(info)
        else:
            st.session_state.user_key = user["key"]
            st.session_state.previous_visit = user.get("previous_visit")
            st.session_state.goto = "Chat Assistant" if info else "Dashboard"
            st.rerun()


def login_page():
    header()
    left, mid, right = st.columns([1, 1.4, 1])
    with mid:
        st.markdown('<div class="section-title">Welcome</div>', unsafe_allow_html=True)
        st.write("Sign in with your name and 4-digit PIN, or create a free account. "
                 "The app remembers your profile and every conversation, even after you close it.")
        tab_in, tab_new = st.tabs(["Sign in", "Create account"])
        with tab_in:
            with st.form("signin"):
                name = st.text_input("Your name", placeholder="e.g. Sita Devi", key="in_name")
                pin = st.text_input("4-digit PIN", type="password", max_chars=4, placeholder="••••", key="in_pin")
                go_in = st.form_submit_button("Sign in", type="primary", use_container_width=True)
            if go_in:
                _try_login(name, pin, "signin")
        with tab_new:
            with st.form("create"):
                new_name = st.text_input("Your full name", placeholder="e.g. Sita Devi", key="new_name")
                new_pin = st.text_input("Choose a 4-digit PIN", type="password", max_chars=4, placeholder="••••",
                                        key="new_pin")
                new_pin2 = st.text_input("Type the PIN again", type="password", max_chars=4, placeholder="••••",
                                         key="new_pin2")
                go_new = st.form_submit_button("Create account", type="primary", use_container_width=True)
            if go_new:
                if new_pin != new_pin2:
                    st.error("The two PINs do not match.")
                else:
                    _try_login(new_name, new_pin, "create")
        st.markdown(f"**{len(S.SCHEMES)} central government schemes** across "
                    f"{len(S.CATEGORIES)} categories: {', '.join(S.CATEGORIES)}.")
    credit()


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_dashboard(user, res):
    prev = st.session_state.get("previous_visit")
    st.markdown(f'<div class="section-title">Hello, {esc(user["name"])}</div>', unsafe_allow_html=True)
    if prev:
        st.write(f"Welcome back. Your last visit was on {prev}.")

    k1, k2, k3, k4 = st.columns(4)
    kpi(k1, "Eligible schemes", len(res["eligible"]), "You meet the main conditions")
    kpi(k2, "Likely eligible", len(res["likely"]), "Confirm at the office")
    kpi(k3, "Profile complete", f"{res['completeness']}%", f"{res['undecided']} checks need more answers")
    kpi(k4, "Schemes in database", len(S.SCHEMES), f"{len(S.CATEGORIES)} categories")
    st.write("")

    if not res["schemes"]:
        st.info("No schemes matched yet. Tell the Chat Assistant about yourself or fill in My Profile.")
        if st.button("Start chatting", type="primary"):
            st.session_state.goto = "Chat Assistant"
            st.rerun()
        return

    left, right = st.columns([1.5, 1], gap="large")
    with left:
        st.markdown('<div class="section-title">Your top recommendations</div>', unsafe_allow_html=True)
        for m in res["schemes"][:6]:
            scheme_card(m)
    with right:
        st.markdown('<div class="section-title">Schemes found by category</div>', unsafe_allow_html=True)
        df = (pd.DataFrame(res["schemes"]).groupby("category").size().reset_index(name="Schemes")
              .sort_values("Schemes", ascending=False))
        base = alt.Chart(df).encode(
            y=alt.Y("category:N", sort="-x", title=None, axis=alt.Axis(labelFontSize=13, labelLimit=200)),
            x=alt.X("Schemes:Q", title=None, axis=alt.Axis(tickMinStep=1, grid=True, gridColor="#2B4F92",
                                                            labelFontSize=12)),
            tooltip=[alt.Tooltip("category:N", title="Category"), alt.Tooltip("Schemes:Q", title="Schemes")],
        )
        bars = base.mark_bar(color="#FF9933", cornerRadiusEnd=4, size=18)
        labels = base.mark_text(align="left", dx=6, fontSize=13, fontWeight="bold", color="#FFFFFF").encode(
            text="Schemes:Q")
        st.altair_chart((bars + labels).properties(height=max(160, 34 * len(df))).configure_view(strokeWidth=0),
                        use_container_width=True)

        st.markdown('<div class="section-title">Answer these to unlock more</div>', unsafe_allow_html=True)
        if res["ask_next"]:
            for q in res["ask_next"][:4]:
                why = ", ".join(q.get("for_schemes", [])[:3])
                st.markdown(f"- {q['question']}" + (f"  \n  Decides: {why}" if why else ""))
            if st.button("Answer in chat", type="primary", use_container_width=True):
                st.session_state.goto = "Chat Assistant"
                st.rerun()
        else:
            st.success("Your profile is complete for every scheme we check.")

    st.markdown('<div class="section-title">All your matched schemes</div>', unsafe_allow_html=True)
    table = pd.DataFrame([{"Scheme": m["name"], "Category": m["category"],
                           "Status": "Eligible" if m["status"] == "eligible" else "Likely",
                           "Benefit": m["benefit"], "Official website": m["source"]} for m in res["schemes"]])
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Official website": st.column_config.LinkColumn(display_text="Open")})
    st.download_button("Download my scheme checklist", checklist_text(user, res),
                       file_name="my_scheme_checklist.txt", use_container_width=False)


def page_chat(user, res):
    client = claude_client()
    history = memory.get_messages(user["key"])
    if not st.session_state.get("welcomed"):
        memory.add_message(user["key"], "assistant", welcome_text({**user, "previous_visit":
                                                                    st.session_state.get("previous_visit")}, res))
        if res["ask_next"]:
            memory.save_profile(user["key"], user["profile"], res["ask_next"][0]["field"])
        st.session_state.welcomed = True
        user = memory.get_user(user["key"])
        history = memory.get_messages(user["key"])

    st.markdown('<div class="section-title">Chat Assistant</div>', unsafe_allow_html=True)
    st.write("Talk to me in your own language, any of India's 22 languages, and I'll talk back in it. "
             "Typed chat is in English; ask me any time to chat in your language.")
    prof = dict(user["profile"])
    lc, sc = st.columns([2, 1], vertical_alignment="bottom")
    AUTO = "Auto-detect (recommended)"
    options = [AUTO] + [l.key for l in L.LANGS]
    picked = lc.selectbox("Voice language", options, key="voice_pick",
                          format_func=lambda k: k if k == AUTO else L.label(k))
    autospeak = sc.toggle("Speak replies aloud", value=True, key="autospeak")

    # The person's own language: picked > detected/remembered > phone's language > English
    if picked != AUTO:
        voice_lang = picked
    else:
        voice_lang = prof.get("_voice_language") or voice.device_language() or "English"
    chat_lang = prof.get("_chat_language") or "English"
    reply_lang = st.session_state.get("last_reply_lang", chat_lang)

    note = st.empty()        # fixed slots keep the microphone in the same place, so it is not rebuilt
    vl = L.get(voice_lang)
    bits = [f"Talking in **{L.label(voice_lang)}**" + (" (detected)" if picked == AUTO and prof.get("_voice_language") else ""),
            f"chat replies in **{chat_lang}**"]
    if not vl.native_speech:
        if voice.bhashini.code_for(vl.key, "asr") or voice.bhashini.code_for(vl.key, "tts"):
            bits.append(f"native {vl.key} speech by Bhashini")
        else:
            bits.append(f"voice uses the nearest available speech engine for {vl.key}")
    caption = " · ".join(bits) + "."
    if client is None and not bhashini.configured() and (voice_lang != "English" or chat_lang != "English"):
        caption += (" To understand and reply in Indian languages, add the free Bhashini keys "
                    "(BHASHINI_USER_ID and BHASHINI_API_KEY); until then replies are in English.")
    note.caption(caption)

    chat = st.container()
    with chat:
        for m in history[-60:]:
            with st.chat_message(m["role"], avatar=LOGO if m["role"] == "assistant" else None):
                st.markdown(m["content"])

    last_reply = next((m["content"] for m in reversed(history) if m["role"] == "assistant"), None)
    event, spoken = voice.voice_bar(voice_lang, reply_lang, last_reply,
                                    autospeak and st.session_state.pop("fresh_reply", False))
    if client is not None:
        translate = lambda t, lang: agent.translate(client, t, lang)
    elif bhashini.configured():      # free: Bhashini translation
        translate = lambda t, lang: bhashini.translate(t, "English", lang)
    else:
        translate = None
    if event == "start":         # "Start talking": greet the person aloud
        known = picked != AUTO or prof.get("_voice_language") or voice.device_language()
        if known:
            msg = voice.greeting(voice_lang, user["name"], translate)
            ready = voice_lang in voice.GREETINGS or translate is not None
            st.session_state.last_reply_lang = voice_lang if ready else "English"
        else:                    # language not known yet: ask which one (they can just say "Telugu")
            msg, st.session_state.last_reply_lang = voice.ASK_LANGUAGE.format(name=user["name"].split()[0]), "English"
        memory.add_message(user["key"], "assistant", msg)
        st.session_state.fresh_reply = True
        st.rerun()

    if event == "silence":       # quiet for a minute: ask them to talk in English, Telugu, Malayalam or Tamil
        if picked == AUTO:       # listen in English so the language name is understood
            prof["_voice_language"] = "English"
            memory.save_profile(user["key"], prof, user["pending_field"])
        msg = voice.ASK_AFTER_QUIET.format(name=user["name"].split()[0])
        st.session_state.last_reply_lang = "English"
        memory.add_message(user["key"], "assistant", msg)
        st.session_state.fresh_reply = True
        st.rerun()

    typed = st.chat_input("Type your message, e.g. 'I am a farmer with 3 acres'")
    text = typed or spoken
    if text:
        memory.add_message(user["key"], "user", text)
        # Work out languages from what they said
        asked = L.requested_language(text)
        seen = L.detect_language(text)
        if asked and spoken:       # said by voice: change the voice language
            if picked == AUTO:
                prof["_voice_language"] = voice_lang = asked
        elif asked:                # typed: change the chat language (and their own language, if not English)
            prof["_chat_language"] = chat_lang = asked
            if picked == AUTO and asked != "English":
                prof["_voice_language"] = voice_lang = asked
        elif seen and picked == AUTO:
            prof["_voice_language"] = voice_lang = seen
        reply_lang = voice_lang if spoken else chat_lang

        with chat, st.chat_message("user"):
            st.markdown(text)
        with chat, st.chat_message("assistant", avatar=LOGO):
            with st.spinner("Checking schemes..."):
                reply, profile, pending = None, prof, user["pending_field"]
                only_asked = asked and len(text.split()) <= 3
                if only_asked:   # they just named a language: greet them in it
                    reply = voice.greeting(reply_lang, user["name"], translate)
                    if reply_lang not in voice.GREETINGS and translate is None:
                        reply_lang = "English"
                elif client is not None:
                    try:
                        u = {**user, "profile": prof, "previous_visit": st.session_state.get("previous_visit")}
                        reply, profile, pending = agent.claude_reply(client, u, history, text, language=reply_lang,
                                                                     voice=bool(spoken), user_language=voice_lang)
                        reply, tagged = agent.split_lang_tag(reply)
                        if tagged in L.BY_KEY and tagged != "English" and picked == AUTO and not asked:
                            profile["_voice_language"] = tagged   # e.g. Telugu typed in English letters
                    except Exception as e:  # network / key / rate-limit problems: fall back to guided mode
                        st.toast(f"AI service unavailable, using guided mode ({type(e).__name__}).")
                        reply = None
                if reply is None:
                    # Built-in scheme engine (English). With Bhashini (free) the person's words are translated
                    # to English for it, and its answer is translated back into their language.
                    use_bh = bhashini.configured()
                    msg_lang = voice_lang if spoken else seen
                    english = text
                    if use_bh and msg_lang and msg_lang != "English":
                        try:
                            english = bhashini.translate(text, msg_lang, "English")
                        except Exception as e:
                            st.toast(f"Translation unavailable ({type(e).__name__}); replying in English.")
                    guided = agent.guided_spoken if spoken else agent.guided_reply
                    reply, profile, pending = guided(user["name"], prof, user["pending_field"], english)
                    if use_bh and reply_lang != "English":
                        try:
                            reply = (bhashini.translate(reply, "English", reply_lang) if spoken
                                     else bhashini.translate_markdown(reply, "English", reply_lang))
                        except Exception as e:
                            st.toast(f"Translation unavailable ({type(e).__name__}); replying in English.")
                            reply_lang = "English"
                    else:
                        reply_lang = "English"
                for k in ("_voice_language", "_chat_language"):
                    if k in prof and k not in profile:
                        profile[k] = prof[k]
            st.markdown(reply)
        memory.save_profile(user["key"], profile, pending)
        memory.add_message(user["key"], "assistant", reply)
        st.session_state.last_reply_lang = reply_lang
        st.session_state.fresh_reply = True
        st.rerun()


def page_profile(user):
    p = S.normalise(user["profile"])
    st.markdown('<div class="section-title">My Profile</div>', unsafe_allow_html=True)
    st.write("Every answer is optional. Leave anything as \"Not sure\" and the app will tell you which "
             "answers unlock more schemes.")
    NS = "Not sure"

    def enum_box(col, f):
        opts = [NS] + S.FIELDS[f]["options"]
        cur = p.get(f, NS)
        return col.selectbox(S.FIELDS[f]["label"], opts, index=opts.index(cur) if cur in opts else 0,
                             format_func=lambda o: S.OPTION_LABELS.get(o, o) if o != NS else NS, key=f"pf_{f}")

    def bool_box(col, f):
        opts = [NS, "Yes", "No"]
        cur = {True: "Yes", False: "No"}.get(p.get(f), NS)
        return col.radio(S.FIELDS[f]["label"], opts, index=opts.index(cur), horizontal=True, key=f"pf_{f}")

    with st.form("profile_form"):
        st.markdown("**Personal details**")
        c1, c2, c3 = st.columns(3)
        age = c1.number_input("Age", 0, 110, value=int(p["age"]) if "age" in p else None, key="pf_age")
        vals = {"age": age, "gender": enum_box(c2, "gender"), "marital_status": enum_box(c3, "marital_status")}
        c1, c2, c3 = st.columns(3)
        states = [NS] + sorted(s.title() for s in agent.STATES)
        cur_state = p.get("state", NS)
        vals["state"] = c1.selectbox("State", states, index=states.index(cur_state) if cur_state in states else 0)
        vals["area"] = enum_box(c2, "area")
        vals["category"] = enum_box(c3, "category")

        st.markdown("**Work and income**")
        c1, c2, c3 = st.columns(3)
        vals["occupation"] = enum_box(c1, "occupation")
        monthly = c2.number_input("Household income per month (₹)", 0, 10_000_000, step=1000,
                                  value=int(p["annual_income"] / 12) if "annual_income" in p else None)
        vals["annual_income"] = monthly * 12 if monthly is not None else None
        vals["studying_level"] = enum_box(c3, "studying_level")
        c1, c2, c3 = st.columns(3)
        for col, f in zip((c1, c2, c3), ("is_bpl", "pays_income_tax", "in_epfo_esic")):
            vals[f] = bool_box(col, f)
        c1, c2, c3 = st.columns(3)
        vals["is_govt_employee"] = bool_box(c1, "is_govt_employee")
        vals["has_bank_account"] = bool_box(c2, "has_bank_account")
        vals["owns_farmland"] = bool_box(c3, "owns_farmland")
        vals["land_acres"] = st.number_input("Farmland owned (acres)", 0.0, 10000.0, step=0.5,
                                             value=float(p["land_acres"]) if "land_acres" in p else None)

        st.markdown("**Home and family**")
        c1, c2, c3 = st.columns(3)
        for col, f in zip((c1, c2, c3), ("owns_pucca_house", "has_lpg_connection", "has_daughter_under_10")):
            vals[f] = bool_box(col, f)
        c1, c2, c3 = st.columns(3)
        for col, f in zip((c1, c2, c3), ("has_child_under_6", "is_pregnant", "has_disability")):
            vals[f] = bool_box(col, f)
        vals["disability_percent"] = st.number_input("Disability % (from certificate)", 0, 100,
                                                     value=int(p["disability_percent"]) if "disability_percent" in p else None)
        saved = st.form_submit_button("Save profile", type="primary", use_container_width=True)

    if saved:
        new = {}
        for f, v in vals.items():
            if v is None or v == NS:
                continue
            new[f] = {"Yes": True, "No": False}.get(v, v) if isinstance(v, str) else v
        res = S.check(new)
        new = {**{k: v for k, v in user["profile"].items() if k.startswith("_")}, **new}   # keep language settings
        memory.save_profile(user["key"], new, res["ask_next"][0]["field"] if res["ask_next"] else None)
        st.success(f"Saved. You now qualify for {len(res['eligible'])} scheme(s) and may qualify for "
                   f"{len(res['likely'])} more. See the Dashboard.")


def page_explorer(res):
    st.markdown('<div class="section-title">Scheme Explorer</div>', unsafe_allow_html=True)
    mine = {m["id"]: m for m in res["schemes"]}
    c1, c2, c3 = st.columns([2, 2, 1.2], vertical_alignment="bottom")
    q = c1.text_input("Search schemes", placeholder="e.g. pension, loan, scholarship, farmer")
    cats = c2.multiselect("Category", S.CATEGORIES)
    only_mine = c3.toggle("Only schemes for me")
    items = []
    for s in S.SCHEMES:
        text = f"{s.name} {s.benefit} {s.category} {s.ministry}".lower()
        if q and not all(w in text for w in q.lower().split()):
            continue
        if cats and s.category not in cats:
            continue
        if only_mine and s.id not in mine:
            continue
        items.append(s)
    st.write(f"Showing **{len(items)}** of {len(S.SCHEMES)} schemes.")
    for s in sorted(items, key=lambda s: (s.id not in mine, s.category, s.name)):
        m = mine.get(s.id)
        label = s.name + ("  ·  Eligible" if m and m["status"] == "eligible" else "  ·  Likely" if m else "")
        with st.expander(label):
            st.markdown(f"**Category:** {s.category}  \n**Ministry:** {s.ministry or '-'}")
            st.markdown(f"**Benefit:** {s.benefit}")
            if m:
                st.markdown("**Why it fits you:** " + "; ".join(m["why"]))
            st.markdown("**Documents:**\n" + "\n".join(f"- {d}" for d in s.documents))
            st.markdown(f"**How to apply:** {s.apply}")
            st.link_button("Open official website", s.source)


def page_history(user):
    st.markdown('<div class="section-title">Conversation History</div>', unsafe_allow_html=True)
    stx = memory.stats(user["key"])
    k1, k2, k3, k4 = st.columns(4)
    kpi(k1, "Messages saved", stx["messages"])
    kpi(k2, "Days active", stx["days"])
    kpi(k3, "Member since", user["created_at"][:10])
    kpi(k4, "Last message", (stx["last"] or "-")[:16])
    st.write("")
    msgs = memory.get_messages(user["key"])
    if not msgs:
        st.info("No conversations yet. Start one in the Chat Assistant.")
    else:
        transcript = "\n\n".join(f"[{m['created_at']}] {'You' if m['role'] == 'user' else 'Assistant'}: "
                                 f"{m['content']}" for m in msgs)
        st.download_button("Download full transcript", transcript, file_name="my_conversations.txt")
        by_day = {}
        for m in msgs:
            by_day.setdefault(m["created_at"][:10], []).append(m)
        for day in sorted(by_day, reverse=True):
            with st.expander(f"{datetime.strptime(day, '%Y-%m-%d'):%d %B %Y}  ·  {len(by_day[day])} messages"):
                for m in by_day[day]:
                    who = "You" if m["role"] == "user" else "Assistant"
                    st.markdown(f"**{who}** · {m['created_at'][11:]}")
                    st.markdown(m["content"])
                    st.divider()

    st.markdown('<div class="section-title">Your data</div>', unsafe_allow_html=True)
    st.caption("Saved securely in the online database, so it is kept even when the server restarts."
               if memory.USING_POSTGRES else "Saved on this device.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Clear chat history (keep profile)", use_container_width=True):
            memory.clear_chat(user["key"])
            st.session_state.welcomed = False
            st.rerun()
    with c2:
        confirm = st.checkbox("I understand this permanently deletes my profile and all conversations")
        if st.button("Delete my account", disabled=not confirm, use_container_width=True):
            memory.delete_user(user["key"])
            st.session_state.clear()
            st.rerun()


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    key = st.session_state.get("user_key")
    if not key:
        login_page()
        return
    try:
        user = memory.get_user(key)
    except TypeError:  # account was deleted
        st.session_state.clear()
        st.rerun()
    res = S.check(user["profile"])
    header(user)

    pages = ["Dashboard", "Chat Assistant", "My Profile", "Scheme Explorer", "History"]
    if "goto" in st.session_state:
        st.session_state.nav = st.session_state.pop("goto")
    st.session_state.setdefault("nav", "Dashboard")
    nav = st.segmented_control("Navigation", pages, key="nav", label_visibility="collapsed")
    nav = nav or "Dashboard"
    st.write("")

    if nav == "Dashboard":
        page_dashboard(user, res)
    elif nav == "Chat Assistant":
        page_chat(user, res)
    elif nav == "My Profile":
        page_profile(user)
    elif nav == "Scheme Explorer":
        page_explorer(res)
    else:
        page_history(user)
    credit()


main()
