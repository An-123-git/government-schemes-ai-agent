"""Bhashini (Government of India, Digital India Bhashini Division) speech services.

Gives native speech recognition (ASR) and native voices (TTS) for India's scheduled languages, including
the ones phones have no speech engine for (Bodo, Dogri, Kashmiri, Konkani, Maithili, Manipuri, Sanskrit,
Santali, Sindhi).

Set two secrets (Streamlit Secrets or environment variables) from https://bhashini.gov.in/ulca/profile:
    BHASHINI_USER_ID = "..."
    BHASHINI_API_KEY = "..."      # the ulcaApiKey

API (https://bhashini.gitbook.io/bhashini-apis): a "config" call returns, for a task and language, the
serviceId and the compute endpoint with its key; the "compute" call then does the work.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import threading
import time
import urllib.request
import wave

CONFIG_URL = os.environ.get("BHASHINI_CONFIG_URL",
                            "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline")
PIPELINE_ID = os.environ.get("BHASHINI_PIPELINE_ID", "64392f96daac500b55c543cd")   # MeitY pipeline

# Our language name -> Bhashini language codes to try (first one the service supports wins)
CODES = {
    "English": ["en"], "Assamese": ["as"], "Bengali": ["bn"], "Bodo": ["brx"], "Dogri": ["doi"],
    "Gujarati": ["gu"], "Hindi": ["hi"], "Kannada": ["kn"], "Kashmiri": ["ks"], "Konkani": ["gom", "kok"],
    "Maithili": ["mai"], "Malayalam": ["ml"], "Manipuri": ["mni"], "Marathi": ["mr"], "Nepali": ["ne"],
    "Odia": ["or"], "Punjabi": ["pa"], "Sanskrit": ["sa"], "Santali": ["sat"], "Sindhi": ["sd"],
    "Tamil": ["ta"], "Telugu": ["te"], "Urdu": ["ur"],
}


def _secret(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        try:
            import streamlit as st
            v = str(st.secrets.get(name, "")).strip()
        except Exception:
            v = ""
    return v


def configured() -> bool:
    return bool(_secret("BHASHINI_USER_ID") and _secret("BHASHINI_API_KEY"))


def _post(url: str, body: dict, headers: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


_cache: dict = {}
_lock = threading.Lock()
_TTL = 6 * 3600


def _cached(key, fn):
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < _TTL:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (time.time(), val)
    return val


def _auth():
    return {"userID": _secret("BHASHINI_USER_ID"), "ulcaApiKey": _secret("BHASHINI_API_KEY")}


def supported(task: str) -> set[str]:
    """Bhashini language codes available for "asr" or "tts" (asked from the service, cached)."""
    def fetch():
        r = _post(CONFIG_URL, {"pipelineTasks": [{"taskType": task}],
                               "pipelineRequestConfig": {"pipelineId": PIPELINE_ID}}, _auth())
        codes = set()
        for block in r.get("pipelineResponseConfig", []):
            if block.get("taskType") == task:
                for c in block.get("config", []):
                    lang = (c.get("language") or {}).get("sourceLanguage")
                    if lang:
                        codes.add(lang)
        for pair in r.get("languages", []):          # older response shape
            if pair.get("sourceLanguage"):
                codes.add(pair["sourceLanguage"])
        return codes
    try:
        return _cached(("supported", task), fetch)
    except Exception:
        with _lock:                       # remember the failure for 5 minutes, so pages stay fast
            _cache[("supported", task)] = (time.time() - _TTL + 300, set())
        return set()


def code_for(lang_key: str, task: str) -> str | None:
    """The Bhashini code for one of our languages, if Bhashini supports it for this task."""
    if not configured():
        return None
    have = supported(task)
    return next((c for c in CODES.get(lang_key, []) if c in have), None)


def _service(task: str, code: str, target: str | None = None) -> dict:
    """serviceId + compute endpoint + key for a task/language (cached)."""
    def fetch():
        lang = {"sourceLanguage": code, **({"targetLanguage": target} if target else {})}
        r = _post(CONFIG_URL, {"pipelineTasks": [{"taskType": task, "config": {"language": lang}}],
                               "pipelineRequestConfig": {"pipelineId": PIPELINE_ID}}, _auth())
        sid = None
        for block in r.get("pipelineResponseConfig", []):
            if block.get("taskType") == task:
                for c in block.get("config", []):
                    got = c.get("language") or {}
                    if got.get("sourceLanguage") == code and (not target or got.get("targetLanguage") in (target, None)):
                        sid = c.get("serviceId")
                        break
        ep = r.get("pipelineInferenceAPIEndPoint") or {}
        key = ep.get("inferenceApiKey") or {}
        if not (sid and ep.get("callbackUrl") and key.get("value")):
            raise RuntimeError(f"Bhashini has no {task} service for '{code}'")
        return {"serviceId": sid, "url": ep["callbackUrl"], "header": {key.get("name") or "Authorization": key["value"]}}
    return _cached(("service", task, code, target), fetch)


def _task_output(resp: dict, task: str) -> dict:
    """Handles both response shapes in the docs (with and without the pipelineResponse wrapper)."""
    for item in resp.get("pipelineResponse") or []:
        if item.get("taskType") == task:
            return item
    return resp


def asr(wav_b64: str, lang_key: str, sampling_rate: int = 16000) -> str:
    """Speech (base64 WAV, mono 16-bit) -> text in that language."""
    code = code_for(lang_key, "asr")
    if not code:
        raise RuntimeError(f"Bhashini speech recognition is not available for {lang_key}")
    s = _service("asr", code)
    body = {"pipelineTasks": [{"taskType": "asr", "config": {"language": {"sourceLanguage": code},
                                                             "serviceId": s["serviceId"], "audioFormat": "wav",
                                                             "samplingRate": sampling_rate}}],
            "inputData": {"audio": [{"audioContent": wav_b64}]}}
    out = _task_output(_post(s["url"], body, s["header"], timeout=60), "asr")
    parts = [o.get("source", "") for o in out.get("output") or []]
    return " ".join(p for p in parts if p).strip()


def _chunks(text: str, size: int = 300) -> list[str]:
    parts = re.findall(r"[^.!?।॥\n]+[.!?।॥]?", text) or [text]
    out, cur = [], ""
    for p in parts:
        if len(cur) + len(p) > size and cur:
            out.append(cur.strip())
            cur = p
        else:
            cur += p
    if cur.strip():
        out.append(cur.strip())
    return out


def _join_wavs(blobs: list[bytes]) -> bytes:
    frames, params = [], None
    for b in blobs:
        with wave.open(io.BytesIO(b)) as w:
            if params is None:
                params = w.getparams()
            frames.append(w.readframes(w.getnframes()))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams(params)
        for f in frames:
            w.writeframes(f)
    return buf.getvalue()


def tts(text: str, lang_key: str, gender: str = "female") -> str:
    """Text -> base64 WAV spoken in that language with a native voice."""
    code = code_for(lang_key, "tts")
    if not code:
        raise RuntimeError(f"Bhashini voice is not available for {lang_key}")
    s = _service("tts", code)
    blobs = []
    for piece in _chunks(text):
        body = {"pipelineTasks": [{"taskType": "tts", "config": {"language": {"sourceLanguage": code},
                                                                 "serviceId": s["serviceId"], "gender": gender}}],
                "inputData": {"input": [{"source": piece}]}}
        out = _task_output(_post(s["url"], body, s["header"], timeout=60), "tts")
        audio = (out.get("audio") or [{}])[0].get("audioContent")
        if audio:
            blobs.append(base64.b64decode(audio))
    if not blobs:
        raise RuntimeError("Bhashini returned no audio")
    return base64.b64encode(blobs[0] if len(blobs) == 1 else _join_wavs(blobs)).decode()


def translate_many(lines: list[str], src_key: str, tgt_key: str) -> list[str]:
    """Translates several pieces of text in one call (Bhashini NMT). Keeps the order."""
    if src_key == tgt_key or not lines:
        return list(lines)
    if not configured():
        raise RuntimeError("Bhashini is not set up")
    src = next(iter(CODES.get(src_key, [])), None)
    tgt = next(iter(CODES.get(tgt_key, [])), None)
    if src_key == "Konkani" or tgt_key == "Konkani":          # pick the code Bhashini actually uses
        src = code_for(src_key, "translation") or src if src_key == "Konkani" else src
        tgt = code_for(tgt_key, "translation") or tgt if tgt_key == "Konkani" else tgt
    if not (src and tgt):
        raise RuntimeError(f"No language code for {src_key} or {tgt_key}")
    s = _service("translation", src, tgt)
    body = {"pipelineTasks": [{"taskType": "translation",
                               "config": {"language": {"sourceLanguage": src, "targetLanguage": tgt},
                                          "serviceId": s["serviceId"]}}],
            "inputData": {"input": [{"source": l} for l in lines]}}
    out = _task_output(_post(s["url"], body, s["header"], timeout=60), "translation")
    got = [o.get("target", "") for o in out.get("output") or []]
    if len(got) != len(lines):
        raise RuntimeError("Bhashini returned a different number of translations")
    return got


def translate(text: str, src_key: str, tgt_key: str) -> str:
    return translate_many([text], src_key, tgt_key)[0]


_MD_LINE = re.compile(r"^(\s*(?:[-*•]|\d+\.)\s+)?(.*)$")


def translate_markdown(md: str, src_key: str, tgt_key: str) -> str:
    """Translates a Markdown reply line by line, keeping bullets and paragraphs (bold/italics dropped)."""
    if src_key == tgt_key:
        return md
    lines = md.split("\n")
    plan, texts = [], []
    for line in lines:
        m = _MD_LINE.match(line)
        prefix, body = m.group(1) or "", re.sub(r"[*_`#>]+", "", m.group(2)).strip()
        if body:
            plan.append((prefix, len(texts)))
            texts.append(body)
        else:
            plan.append((prefix, None))
    done = translate_many(texts, src_key, tgt_key) if texts else []
    return "\n".join(prefix + (done[i] if i is not None else "") for prefix, i in plan)
