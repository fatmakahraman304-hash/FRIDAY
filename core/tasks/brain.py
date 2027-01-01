"""One turn of a model that can call tools: what does it say or ask for next?

The models are asked in the order of core/gemini.py, then the connected services, and the first that answers counts. The talk is kept in a form of its
own, so a task may begin with one model and go on with another, also after a restart:

    {"role": "user", "text"}    {"role": "model", "text", "calls": [{id, name, args, sig}]}    {"role": "tool", "results": [{id, name, result}]}

Gemini signs its calls (`sig`) and wants to see its signature again; another model's it refuses, and is then asked without.
"""
from __future__ import annotations

import base64
import hashlib
import json
import threading
import time


class NoModel(RuntimeError):
    """None answered. `transient`: later one may (used up, overloaded, no connection), unlike with no key at all."""

    def __init__(self, message: str, transient: bool):
        super().__init__(message)
        self.transient = bool(transient)


def _is_network(message: str) -> bool:
    return any(sign in message.lower() for sign in ("connect", "timed out", "timeout", "getaddrinfo", "temporarily", "network", "unreachable", "reset by peer"))


# ── which models this key may use ────────────────────────────────────────────
_catalog = {"key": "", "at": 0.0, "models": None}              # of the last key asked for, under its hash; None: it could not be read
_catalog_lock = threading.Lock()
_CATALOG_CAP = 2_000_000


def _fetch_catalog(key, params, timeout):
    """One page of Google's list. A redirect is not followed: the key would go along to wherever it leads."""
    from urllib.parse import urlencode
    from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

    from core import tls

    class Stay(HTTPRedirectHandler):
        def redirect_request(self, *_a, **_k):
            return None
    ask = Request(f"https://generativelanguage.googleapis.com/v1beta/models?{urlencode(params)}", headers={"x-goog-api-key": key, "Accept": "application/json"})
    with build_opener(Stay(), HTTPSHandler(context=tls.context())).open(ask, timeout=timeout) as answer:
        said = answer.read(_CATALOG_CAP + 1)
    page = json.loads(said) if len(said) <= _CATALOG_CAP else None
    if not isinstance(page, dict):
        raise ValueError("invalid model catalog")
    return page


def _read_catalog(key: str) -> set[str]:
    names, token, until = set(), "", time.monotonic() + 12
    for _ in range(5):
        left = until - time.monotonic()
        if left <= 0:
            raise TimeoutError("model discovery deadline")
        page = _fetch_catalog(key, {"pageSize": 200, **({"pageToken": token} if token else {})}, timeout=min(left, 10))
        if not isinstance(page.get("models"), list):
            raise ValueError("invalid model catalog")
        names |= {str(model.get("name") or "").removeprefix("models/") for model in page["models"]
                  if isinstance(model, dict) and "generateContent" in (model.get("supportedGenerationMethods") or ())}
        token = page.get("nextPageToken") or ""
        if not isinstance(token, str) or len(token) > 1024:
            raise ValueError("invalid model page token")
        if not token:
            break
    return names - {""}


def _accessible_gemini(key: str):
    """The text models this key may use, or None when that cannot be found out now. Kept for ten minutes, a failure for half of one."""
    known_as = hashlib.sha256(key.encode("utf-8")).hexdigest()
    with _catalog_lock:
        old = time.monotonic() - _catalog["at"]
        if _catalog["key"] != known_as or old >= (30 if _catalog["models"] is None else 600):
            try:
                models = _read_catalog(key)
            except Exception:                                  # noqa: BLE001 - said to the caller as None
                models = None
            _catalog.update(key=known_as, at=time.monotonic(), models=models)
        return None if _catalog["models"] is None else set(_catalog["models"])


# ── the talk in each model's own form ────────────────────────────────────────
def to_gemini(turns: list, signatures: bool = True) -> list:
    from google.genai import types

    def called(call: dict):
        sig = {"thought_signature": base64.b64decode(call["sig"])} if signatures and call.get("sig") else {}
        return types.Part(function_call=types.FunctionCall(name=call["name"], args=call.get("args") or {}), **sig)
    out = []
    for turn in turns:
        if turn["role"] == "tool":
            parts = [types.Part.from_function_response(name=r["name"], response={"result": r["result"]}) for r in turn["results"]]
        elif turn["role"] == "model":
            parts = [types.Part(text=turn["text"])] if turn.get("text") else []
            parts += map(called, turn.get("calls") or ())
        else:
            parts = [types.Part(text=turn.get("text") or "")]
        if parts:
            out.append(types.Content(role="model" if turn["role"] == "model" else "user", parts=parts))
    return out


def to_openai(turns: list, system: str) -> list:
    out = [{"role": "system", "content": system}]
    for turn in turns:
        if turn["role"] == "tool":
            out += ({"role": "tool", "tool_call_id": r["id"], "name": r["name"], "content": str(r["result"])} for r in turn["results"])
        elif turn["role"] == "model":
            calls = [{"id": call["id"], "type": "function", "function": {"name": call["name"], "arguments": json.dumps(call.get("args") or {})}} for call in turn.get("calls") or ()]
            out.append({"role": "assistant", "content": turn.get("text") or None, **({"tool_calls": calls} if calls else {})})
        else:
            out.append({"role": "user", "content": turn.get("text") or ""})
    return out


# ── asking one ───────────────────────────────────────────────────────────────
def _ask_gemini(model: str, system: str, turns: list, decls) -> dict:
    from google.genai import types

    from core import gemini
    how = types.GenerateContentConfig(system_instruction=system, automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                                      tools=[{"function_declarations": decls}] if decls else None)
    ask = gemini.client(timeout_ms=120_000).models.generate_content
    try:
        answer = ask(model=model, contents=to_gemini(turns), config=how)
    except Exception as exc:                                   # noqa: BLE001
        if "signature" not in str(exc).lower():
            raise
        answer = ask(model=model, contents=to_gemini(turns, signatures=False), config=how)
    first = (answer.candidates or [None])[0]
    text, calls = "", []
    for part in getattr(getattr(first, "content", None), "parts", None) or ():
        wanted, sig = getattr(part, "function_call", None), getattr(part, "thought_signature", None)
        if getattr(part, "thought", False):
            continue
        if wanted is not None and wanted.name:
            calls.append({"id": wanted.id or f"call_{len(calls)}_{time.time_ns() // 1_000_000}", "name": wanted.name, "args": dict(wanted.args or {}),
                          "sig": base64.b64encode(sig).decode("ascii") if sig else ""})
        else:
            text += getattr(part, "text", None) or ""
    if not text and not calls:
        raise RuntimeError(f"empty answer ({getattr(first, 'finish_reason', 'no candidate')})")

    def said(owner: str, key: str, kind: type):
        value = getattr(getattr(answer, owner, None) if owner else answer, key, None)
        return value if type(value) is kind and (kind is str or value >= 0) else None
    return {"text": text.strip(), "calls": calls, "reported_model": said("", "model_version", str),
            "input_tokens": said("usage_metadata", "prompt_token_count", int), "output_tokens": said("usage_metadata", "candidates_token_count", int)}


def _ask_service(model: str, system: str, turns: list, decls) -> dict:
    from core import brains
    service = brains.spec_of(model)
    if service is None:
        raise RuntimeError("404 service not connected")
    text, calls = brains.complete(service, to_openai(turns, system), tools=brains.to_tools(decls) if decls else None, timeout=120)
    text = str(text or "").strip()
    if not text and not calls:
        raise RuntimeError("the service returned an empty response")
    return {"text": text, "calls": [{"id": call.id, "name": call.name, "args": dict(call.args), "sig": ""} for call in calls]}


# ── asking until one answers ─────────────────────────────────────────────────
def _what_happened(model: str, said: str) -> tuple[str, bool]:
    """(the kind of failure, can waiting help). Only the kind goes on: a service's own words may hold the key or the task."""
    from core import gemini, model_watch
    if gemini.is_key_error(said):
        return "credential rejected", False
    for is_it, name, rest, later in (
            (gemini.is_quota_error, "quota exhausted", lambda: model_watch.quota_rest(said, gemini._COOLDOWN_SECONDS), True),
            (gemini.is_gone_error, "model unavailable", lambda: gemini._GONE_SECONDS, False),
            (gemini.is_unavailable_error, "temporarily unavailable", lambda: gemini._UNAVAILABLE_SECONDS, True)):
        if is_it(said):
            gemini._cool(model, rest())
            return name, later
    return ("network failure", True) if _is_network(said) else ("model request failed", False)


def ask(system: str, turns: list, decls: list | None, *, tier: str = "smart", verified_models: bool = False) -> dict:
    """{"text", "calls", …} of the first model that answers, else NoModel. `verified_models`: of Gemini only those the key is known to have."""
    from core import brains, gemini, model_watch
    if tier not in (gemini.FAST, gemini.SMART):
        raise ValueError("unsupported background model tier")
    decls, key, failures, later = list(decls or ()) or None, gemini.api_key(), [], False
    own: list[str] = []
    if key:                                                    # the live voice model has no such turns
        own = [m for m in model_watch.ladder(tier, tuple(gemini._LADDERS[tier])) if m != gemini.LIVE and not m.startswith(gemini.PROVIDER_PREFIX)]
        if verified_models:
            there = _accessible_gemini(key)
            own = [m for m in own if m in (there or ())]
            if not own:
                failures.append("Gemini model availability could not be checked" if there is None else "no configured Gemini model was listed as available")
                later = True
    services = [brains.rung(service) for service in brains.specs("smart" if tier == gemini.SMART else "fast")]
    key_refused = False
    for models, how in ((own, _ask_gemini), (services, _ask_service)):
        for model in gemini.usable_rungs(models) if models else ():
            if key_refused and how is _ask_gemini:
                break
            began = time.monotonic()
            try:
                answer = how(model, system, turns, decls)
                return {**answer, "route": model, "elapsed_ms": round(1000 * (time.monotonic() - began)), "failed_routes": len(failures)}
            except Exception as exc:                           # noqa: BLE001 - the next one is asked
                kind, can_wait = _what_happened(model, str(exc))
                print(f"[Tasks] model route failed: {kind}")
                failures.append(kind)
                later, key_refused = later or can_wait, key_refused or kind == "credential rejected" and how is _ask_gemini
    raise NoModel("no model answered — " + "; ".join(failures[-3:]) if failures else "no Gemini key and no service connected", transient=later)
