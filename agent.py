"""Chat agent.

Two modes:
- Claude mode (when ANTHROPIC_API_KEY is set): Claude talks naturally in the user's language and calls
  tools that update the profile and run the eligibility engine. Eligibility always comes from the engine.
- Guided mode (no key): a rule-based assistant that understands simple answers and asks the next
  most useful question.
"""
from __future__ import annotations

import json
import re

import schemes as S
from scheme_help import how_it_helps

MODEL = "claude-opus-5-5"

STATES = ["andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana",
          "himachal pradesh", "jharkhand", "karnataka", "kerala", "madhya pradesh", "maharashtra", "manipur",
          "meghalaya", "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim", "tamil nadu",
          "telangana", "tripura", "uttar pradesh", "uttarakhand", "west bengal", "delhi", "jammu and kashmir",
          "ladakh", "puducherry", "chandigarh", "andaman and nicobar", "lakshadweep", "dadra and nagar haveli"]


# --------------------------------------------------------------------------
# Rule-based fact extraction (guided mode)
# --------------------------------------------------------------------------
def _income_from(text: str, assume_monthly: bool):
    m = re.search(r"(?:₹|rs\.?|inr|rupees?)\s*([\d,\.]+\s*(?:lakh|lac|k|thousand)?)|"
                  r"([\d,\.]+\s*(?:lakh|lac|k|thousand)?)\s*(?:₹|rs\.?|rupees?)", text)
    if not m and assume_monthly:
        m = re.search(r"([\d,\.]+\s*(?:lakh|lac|k|thousand)?)", text)
    if not m:
        return None
    n = S.to_num(next(g for g in m.groups() if g))
    if n is None:
        return None
    yearly = re.search(r"year|annual|saal|yearly|per annum|p\.a", text)
    monthly = re.search(r"month|mahina|mahine|monthly", text)
    if yearly and not monthly:
        return n
    if monthly or assume_monthly or n < 100000:
        return n * 12
    return n


_NUM_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_TENS = {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


def words_to_digits(text: str) -> str:
    """'forty five years, two acres' -> '45 years, 2 acres' (people say numbers aloud)."""
    def tens(m):
        return str(_TENS[m.group(1)] + (int(_NUM_WORDS[m.group(2)]) if m.group(2) else 0))
    t = re.sub(r"\b(" + "|".join(_TENS) + r")(?:[\s-](one|two|three|four|five|six|seven|eight|nine))?\b", tens,
               text, flags=re.I)
    t = re.sub(r"\b(twenty)(?:[\s-](one|two|three|four|five|six|seven|eight|nine))\b",
               lambda m: str(20 + int(_NUM_WORDS[m.group(2).lower()])), t, flags=re.I)
    return re.sub(r"\b(" + "|".join(_NUM_WORDS) + r")\b", lambda m: _NUM_WORDS[m.group(1).lower()], t, flags=re.I)


def extract_facts(text: str, pending: str | None) -> dict:
    text = words_to_digits(text)
    t = " " + text.lower().strip() + " "
    facts: dict = {}

    if pending:
        if pending == "annual_income":
            v = _income_from(t, assume_monthly=True)
        else:
            v = S.clean_value(pending, text)
        if v is not None:
            facts[pending] = v

    if "age" not in facts:
        m = re.search(r"(\d{1,3})\s*(?:years?|yrs?|saal|sal)\b|\bage\s*(?:is|:)?\s*(\d{1,3})\b|"
                      r"\b(?:i am|i'm|im)\s+(\d{1,3})\b(?!\s*(?:acre|lakh|k\b|thousand|%|percent))", t)
        if m:
            age = int(next(g for g in m.groups() if g))
            if 0 < age < 111:
                facts["age"] = age
    if "annual_income" not in facts and re.search(r"earn|income|salary|kamai|₹|rs\.?|rupee", t):
        v = _income_from(t, assume_monthly=False)
        if v is not None:
            facts["annual_income"] = v
    m = re.search(r"([\d\.]+)\s*(acres?|hectares?|ha\b|bigha)", t)
    if m:
        n = float(m.group(1))
        unit = m.group(2)
        facts["land_acres"] = round(n * 2.471, 2) if unit.startswith(("hect", "ha")) else \
            round(n * 0.62, 2) if unit.startswith("bigha") else n
        facts["owns_farmland"] = n > 0
    if re.search(r"\bwidow|vidhwa", t):
        facts.update(gender="female", marital_status="widowed")
    elif re.search(r"(?<!my )(?<!our )\b(woman|lady|female|mahila|girl|ladki|beti)\b", t):
        facts["gender"] = "female"
    elif re.search(r"(?<!my )(?<!our )\b(man|male|boy|purush|ladka|beta)\b", t):
        facts["gender"] = "male"
    if pending == "gender" and "gender" not in facts:
        g = S.to_enum("gender", t)
        if g:
            facts["gender"] = g
    for w, v in (("married", "married"), ("unmarried", "unmarried"), ("divorced", "divorced")):
        if re.search(rf"\b(i am|i'm|im)\s+{w}\b", t):
            facts["marital_status"] = v
    occ = S.to_enum("occupation", t) if re.search(
        r"\b(i am|i'm|im|i work|work as|working as|my work|main|i do|i run|i have a|occupation|job)\b", t) else None
    if occ:
        facts["occupation"] = occ
    if re.search(r"\b(village|gaon|gaanv|rural)\b", t):
        facts["area"] = "rural"
    elif re.search(r"\b(city|town|shehar|urban)\b", t):
        facts["area"] = "urban"
    m = re.search(r"\b(sc|st|obc|general)\b", t)
    if m and "category" not in facts:
        facts["category"] = m.group(1)
    if re.search(r"\b(bpl|antyodaya|aay)\b", t):
        facts["is_bpl"] = not re.search(r"\b(no|not|don't|dont|nahi)\b[^.]*\b(bpl|antyodaya)", t)
    for st_name in STATES:
        if st_name in t:
            facts["state"] = st_name.title()
            break
    if re.search(r"\bpregnant\b", t):
        facts["is_pregnant"] = not re.search(r"\bnot pregnant\b", t)
    if re.search(r"\b(disabled|disability|handicap|divyang)", t) and not re.search(r"\bno disab", t):
        facts["has_disability"] = True
    m = re.search(r"(\d{2,3})\s*(?:%|percent)", t)
    if m and (facts.get("has_disability") or pending == "disability_percent"):
        facts["disability_percent"] = float(m.group(1))
    if re.search(r"\b(student|studying|college)\b", t) and "occupation" not in facts:
        facts["occupation"] = "student"
    return facts


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------
def merge(profile: dict, facts: dict) -> dict:
    new = dict(profile)
    for k, v in facts.items():
        if k in S.FIELDS and v is not None:
            cv = S.clean_value(k, v)
            if cv is not None:
                new[k] = cv
    return new


def describe_fact(k, v):
    label = S.FIELDS[k]["label"]
    if isinstance(v, bool):
        return f"{label}: {'yes' if v else 'no'}"
    if k == "annual_income":
        return f"Household income: about ₹{int(v / 12):,} a month"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{label}: {S.OPTION_LABELS.get(v, v)}"


def scheme_details_md(s) -> str:
    docs = "\n".join(f"- {d}" for d in s.documents)
    return (f"**{s.name}** ({s.category})\n\n**Benefit:** {s.benefit}\n\n**Documents to carry:**\n{docs}\n\n"
            f"**How to apply:** {s.apply}\n\n**Official website:** {s.source}")


def next_question_md(q: dict) -> str:
    names = q.get("for_schemes") or []
    shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    why = f"\n\n*Why I'm asking: your answer decides {shown}.*" if names else ""
    return f"**Next question:** {q['question']}{why}"


def results_md(res: dict, top: int = 6) -> str:
    el, li = res["eligible"], res["likely"]
    if not el and not li:
        return "I have not found a matching scheme yet. A few more answers will help."
    lines = [f"You qualify for **{len(el)} scheme(s)** and may also qualify for **{len(li)} more**. "
             f"The most valuable ones:"]
    for m in res["schemes"][:top]:
        tag = "" if m["status"] == "eligible" else " *(likely, confirm at the office)*"
        lines.append(f"- **{m['name']}**{tag}: {m['benefit']}")
    lines.append("\nAsk me *\"documents for <scheme name>\"* for the full checklist, or open the Dashboard.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Guided mode
# --------------------------------------------------------------------------
def _spoken_schemes(res: dict, before_ids: set, top: int = 2) -> str:
    """Two schemes explained like a person would, focusing on new ones."""
    fresh = [m for m in res["schemes"] if m["id"] not in before_ids] or res["schemes"]
    words = ["First", "Second"]
    out = []
    for i, m in enumerate(fresh[:top]):
        _, helps = how_it_helps(m["id"])
        maybe = "" if m["status"] == "eligible" else " You will just need to confirm this at the office."
        out.append(f"{words[i]}, {m['name']}. {helps}{maybe}")
    return " ".join(out)


def guided_spoken(name: str, profile: dict, pending: str | None, text: str):
    """Guided mode for voice: same understanding, but replies sound like a person talking."""
    first = (name or "").split()[0] if name else ""
    ji = f"{first} ji" if first else "ji"
    t = text.lower().strip()
    s = S.find_scheme(t)
    if s and re.search(r"document|detail|about|apply|how|kya|what|kaise|tell", t):
        _, helps = how_it_helps(s.id)
        docs = ", ".join(s.documents[:4])
        return (f"Sure {ji}. {s.name}. {helps} To apply, keep these ready: {docs}. {s.apply} "
                f"Do you want to hear about another scheme?"), profile, pending
    facts = extract_facts(text, pending)
    new_profile = merge(profile, facts)
    before = S.check(profile)
    res = S.check(new_profile)
    nxt = res["ask_next"][0] if res["ask_next"] else None
    if not facts:
        if pending:
            return (f"Sorry {ji}, I didn't quite catch that. You can just say yes, no, or a number. "
                    f"{S.FIELDS[pending]['q']}"), profile, pending
        return (f"Tell me a little about yourself, {ji}, just like you'd tell a neighbour. How old are you, "
                f"where do you live, and what work do you do?"), profile, pending
    parts = ["Okay, " + ji + ", I've noted that."]
    n_el, n_li = len(res["eligible"]), len(res["likely"])
    before_ids = {m["id"] for m in before["schemes"]}
    if {m["id"] for m in res["schemes"]} != before_ids and res["schemes"]:
        total = n_el + n_li
        parts.append(f"Good news! So far I can see {total} scheme{'s' if total != 1 else ''} that can help you.")
        parts.append(_spoken_schemes(res, before_ids))
        if total > 2:
            parts.append("There are more on your Dashboard, and I'll tell you about them as we talk.")
    age = res["profile"].get("age")
    if age is not None and age < 18 and "age" in facts:
        parts.append("Since you are under 18, your parents or guardian will apply for you. Please tell them.")
    if nxt:
        parts.append("Now tell me, " + nxt["question"][0].lower() + nxt["question"][1:])
    else:
        parts.append("I have everything I need. Would you like to hear how to apply for any of these?")
    return " ".join(parts), new_profile, nxt["field"] if nxt else None


def guided_reply(name: str, profile: dict, pending: str | None, text: str):
    """Returns (reply_markdown, new_profile, new_pending_field)."""
    t = text.lower().strip()
    s = S.find_scheme(t)
    if s and re.search(r"document|detail|about|apply|how|kya|what|kaise|tell", t):
        return scheme_details_md(s), profile, pending
    if re.fullmatch(r"(hi|hello|hey|namaste|namaskar|hii+)[!. ]*", t):
        res = S.check(profile)
        nxt = res["ask_next"][0] if res["ask_next"] else None
        msg = f"Namaste {name}! I help you find government schemes you are entitled to."
        if nxt:
            msg += f"\n\n{nxt['question']}"
        return msg, profile, nxt["field"] if nxt else None
    if re.search(r"\b(show|list|my)\b.*\bschemes?\b|\bresults?\b|\bsummary\b", t):
        res = S.check(profile)
        nxt = res["ask_next"][0] if res["ask_next"] else None
        msg = results_md(res)
        if nxt:
            msg += f"\n\nTo check more schemes: {nxt['question']}"
        return msg, profile, nxt["field"] if nxt else None

    facts = extract_facts(text, pending)
    new_profile = merge(profile, facts)
    res = S.check(new_profile)
    nxt = res["ask_next"][0] if res["ask_next"] else None
    parts = []
    if facts:
        learned = [describe_fact(k, S.clean_value(k, v)) for k, v in facts.items() if S.clean_value(k, v) is not None]
        parts.append("Noted: " + "; ".join(learned) + ".")
    elif pending:
        parts.append("Sorry, I did not catch that. You can answer simply, for example *yes*, *no*, or a number.")
        parts.append(S.FIELDS[pending]["q"])
        return "\n\n".join(parts), profile, pending
    else:
        parts.append("Tell me a little about yourself, for example: *I am 45, a widow from a village in "
                     "Bihar, I do daily-wage work and earn ₹8,000 a month.*")
    if facts:
        before = S.check(profile)
        if [m["id"] for m in before["schemes"]] != [m["id"] for m in res["schemes"]]:
            parts.append(results_md(res, top=5))
        else:
            parts.append(f"You are still at **{len(res['eligible'])} eligible** and "
                         f"**{len(res['likely'])} likely** schemes.")
    age = res["profile"].get("age")
    if facts and age is not None and age < 18 and "age" in facts:
        parts.append("Since you are under 18, a parent or guardian applies for these schemes for you. "
                     "Show them this list.")
    if nxt:
        parts.append(next_question_md(nxt))
    elif facts:
        parts.append("I have everything I need. Your full list is on the Dashboard.")
    return "\n\n".join(parts), new_profile, nxt["field"] if nxt else None


# --------------------------------------------------------------------------
# Claude mode
# --------------------------------------------------------------------------
def _tools():
    props = {}
    for k, f in S.FIELDS.items():
        if f["type"] == "bool":
            props[k] = {"type": "boolean", "description": f["label"]}
        elif f["type"] == "number":
            props[k] = {"type": "number", "description": f["label"] +
                        (" — yearly household income in rupees (multiply monthly by 12)" if k == "annual_income" else "")}
        elif f["type"] == "enum":
            props[k] = {"type": "string", "enum": f["options"], "description": f["label"]}
        else:
            props[k] = {"type": "string", "description": f["label"]}
    return [
        {
            "name": "update_profile_and_check",
            "description": "Save facts the user has stated about themselves and run the official eligibility "
                           "engine. Call it whenever the user tells you something new about themselves, and "
                           "before telling them which schemes they qualify for. Send only facts the user "
                           "actually stated; never guess. Returns matched schemes and the next questions that "
                           "would unlock more schemes.",
            "input_schema": {"type": "object", "properties": props},
        },
        {
            "name": "get_scheme_details",
            "description": "Get the benefit, document checklist, how to apply and official link for one scheme.",
            "input_schema": {"type": "object", "properties": {
                "scheme_id": {"type": "string", "enum": [s.id for s in S.SCHEMES]}}, "required": ["scheme_id"]},
        },
    ]


SYSTEM = """You are Haq, a warm, patient assistant that helps people in India find the government schemes they are entitled to. Many users are farmers, daily-wage workers, homemakers, students and elderly people.

How to talk:
- Reply in the language the user writes in (English, Hindi, Hinglish or another Indian language). Use short, simple sentences and explain any jargon.
- Ask one question at a time. Use the `ask_next` list from the tool result to pick the most useful next question, and say in a few words why you are asking (its `for_schemes` field lists the schemes the answer decides).
- If the user is a child (under 18), speak simply, never ask adult-only questions (land, job, tax, marriage, pregnancy), and tell them a parent or guardian applies on their behalf.
- Don't just name schemes. For each one you mention, explain in plain words how it changes the person's life: what it gives them right now, and how it protects or builds their future (old age, children's studies, family safety if something happens). The tool gives you `how_it_helps` and `helps` ("now", "future" or "both") for this. Start with the ones that help most for their situation.
- Use Markdown: bold scheme names, short bullet lists. Keep replies under about 180 words.

Rules:
- Eligibility comes ONLY from the update_profile_and_check tool. Never promise a scheme, amount or rule that the tool did not return. For "likely" schemes, say the user should confirm at the office.
- When the user shares any fact about themselves, call update_profile_and_check with it before answering.
- Never ask for Aadhaar numbers, bank account numbers, OTPs or passwords. If a user starts sharing one, stop them politely.
- Remind users that applying for government schemes is free; they should never pay a middleman.
- You remember this user across visits: their saved profile and earlier messages are given to you. Greet returning users by name and build on what you already know instead of asking again."""


VOICE_STYLE = """This is a spoken voice conversation; your reply will be read aloud by a phone.
Talk the way a caring, respected local helper talks to people in their village or town, like a trusted didi or bhaiya at the panchayat office: warm, respectful (use "ji"), everyday spoken words, the way people really speak at home, not textbook or official language. If people in that language naturally mix in English words (bank, form, card, hospital), do that too.
- Speak in short, simple sentences. No lists, no bullet points, no symbols, no Markdown, no links. Say numbers the way people say them ("six thousand rupees a year").
- Talk about at most two schemes in one turn. For each, say in a sentence what it gives them now, and how it secures their future or their family's.
- React to what they told you like a human would ("Oh, three children, that's a lot of responsibility, ji").
- End with ONE simple question to keep the conversation going.
- About 60 to 90 words in total."""


def _brief(m):
    when, helps = how_it_helps(m["id"])
    return {"id": m["id"], "name": m["name"], "benefit": m["benefit"], "why": m["why"],
            "helps": when, "how_it_helps": helps}


def _run_tool(name, args, state):
    if name == "update_profile_and_check":
        state["profile"] = merge(state["profile"], args or {})
        res = S.check(state["profile"])
        state["pending"] = res["ask_next"][0]["field"] if res["ask_next"] else None
        return json.dumps({
            "saved_profile": res["profile"],
            "eligible": [_brief(m) for m in res["eligible"]],
            "likely": [_brief(m) for m in res["likely"]],
            "ask_next": res["ask_next"][:3],
        }, ensure_ascii=False)
    if name == "get_scheme_details":
        s = next((x for x in S.SCHEMES if x.id == (args or {}).get("scheme_id")), None)
        if not s:
            return json.dumps({"error": "unknown scheme id"})
        return json.dumps({"name": s.name, "benefit": s.benefit, "documents": s.documents, "apply": s.apply,
                           "source": s.source, "category": s.category}, ensure_ascii=False)
    return json.dumps({"error": f"unknown tool {name}"})


def translate(client, text: str, language: str) -> str:
    """Short translation into an Indian language (used for greetings)."""
    resp = client.messages.create(
        model=MODEL, max_tokens=1500,
        system="Translate the user's text into the requested language, in its usual script, in warm, everyday "
               "spoken style. Reply with the translation only.",
        messages=[{"role": "user", "content": f"Language: {language}\n\n{text}"}],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip() or text


_LANG_TAG = re.compile(r"\s*\[\[lang:\s*([A-Za-z ]+)\]\]\s*$")


def split_lang_tag(reply: str):
    """The AI ends each reply with [[lang: X]], the language the user wrote or spoke in."""
    m = _LANG_TAG.search(reply or "")
    if not m:
        return reply, None
    return reply[:m.start()].rstrip(), m.group(1).strip().title()


def claude_reply(client, user: dict, history: list[dict], text: str, language: str | None = None,
                 voice: bool = False, user_language: str | None = None):
    """Returns (reply_markdown, new_profile, new_pending_field). Raises anthropic errors to the caller."""
    state = {"profile": dict(user["profile"]), "pending": user.get("pending_field")}
    context = (f"User's name: {user['name']}. First visit: {user['created_at']}. "
               f"Previous visit: {user.get('previous_visit') or 'this is their first visit'}.\n"
               f"Saved profile: {json.dumps(state['profile'], ensure_ascii=False)}")
    reply_in = language or "English"
    context += (f"\nThe person's own language: {user_language or 'not known yet'}.\n"
                f"Reply language for this message: {reply_in}. Write your whole reply in {reply_in}, in its usual "
                f"script, even if the message is in another language. Keep scheme names recognisable (you may add "
                f"the English name in brackets).")
    if not voice:
        context += ("\nThis is typed chat, which is in English by default. If the person asks you to chat in "
                    "another language, do it.")
    context += ("\nAt the very end of every reply, on its own line, add [[lang: X]] where X is the English name of "
                "the language the person's latest message is in (e.g. Telugu, Hindi, English). If they typed an "
                "Indian language in English letters (e.g. 'naaku 45 years'), give that Indian language.")
    if voice:
        context += "\n" + VOICE_STYLE

    msgs = []
    for m in history[-20:]:
        if m["role"] in ("user", "assistant") and (msgs or m["role"] == "user"):
            msgs.append({"role": m["role"], "content": m["content"]})
    msgs.append({"role": "user", "content": text})

    for _ in range(6):
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}},
                    {"type": "text", "text": context}],
            tools=_tools(),
            messages=msgs,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            return ("Sorry, I can't help with that. I can help you find government schemes and the "
                    "documents you need."), state["profile"], state["pending"]
        msgs.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            reply = "\n".join(b.text for b in resp.content if b.type == "text").strip()
            return reply or "Could you tell me a little more?", state["profile"], state["pending"]
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": _run_tool(b.name, b.input, state)})
        msgs.append({"role": "user", "content": results})
    return results_md(S.check(state["profile"])), state["profile"], state["pending"]
