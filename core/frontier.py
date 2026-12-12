"""FRIDAY's frontier brains for thinking, outside the coding agent.

When the user has given an OpenAI or Anthropic key (Ayarlar → Zekâ ve hafıza →
Üst düzey zekâ), the hard questions — the SMART tier of core/gemini.py:
research, planning, long reasoning, writing — go to GPT-6 Astra or Claude Opus
first, and fall back to the Gemini ladder when they cannot answer. Quick
one-line decisions (FAST) and anything carrying images or audio stay on
Gemini: cheaper, faster, and those models do not need the help.

Text only, no tools: the coding agent (core/aether_agent.py) is where these
models act; here they only think and answer.
"""
from __future__ import annotations

from core import aether_agent as _agent

ANSWER_SYSTEM = (
    "You are FRIDAY's reasoning engine, answering for a voice assistant. Think the problem "
    "through broadly before answering: what is really being asked, what the person will need "
    "next, the strongest approaches and their trade-offs, edge cases and risks. Be accurate; "
    "say plainly when something is uncertain instead of guessing. Answer in the language of "
    "the request (usually Turkish), clearly and without filler."
)


def enabled(cfg: dict | None = None) -> bool:
    cfg = _agent._settings() if cfg is None else cfg
    if cfg.get("use_frontier", True) is False or cfg.get("frontier_for_thinking", True) is False:
        return False
    keys = _agent.frontier_keys(cfg)
    return bool(keys["openai"] or keys["anthropic"])


def rungs(cfg: dict | None = None) -> tuple[str, ...]:
    """Ladder names for core/gemini.py, in the user's order; () when not set up."""
    if not enabled(cfg):
        return ()
    return tuple("frontier:" + ("openai" if isinstance(b, _agent.AstraBrain) else "anthropic")
                 for b in _agent.frontier_brains(cfg))


def _text(contents) -> str:
    if isinstance(contents, str):
        return contents
    return "\n\n".join(str(x) for x in contents)


def complete(rung: str, contents, system: str = "", timeout_s: float = 180.0,
             cfg: dict | None = None) -> str:
    """One answer from one frontier model. Raises on any failure, like every
    other rung of the ladder, so the caller's error handling applies."""
    cfg = _agent._settings() if cfg is None else cfg
    effort = cfg.get("thinking_effort") or "medium"
    brains = {("openai" if isinstance(b, _agent.AstraBrain) else "anthropic"): b
              for b in _agent.frontier_brains(cfg)}
    brain = brains.get(rung.partition(":")[2])
    if brain is None:
        raise RuntimeError("404 frontier model not configured")
    prompt = _text(contents)
    instructions = ANSWER_SYSTEM + ("\n\n" + system if system else "")
    timeout = max(20, int(timeout_s))
    if isinstance(brain, _agent.AstraBrain):
        body = {"model": brain.model, "instructions": instructions, "input": prompt,
                "reasoning": {"effort": _agent._effort(effort)},
                "max_output_tokens": 32000}
        js = _agent._http_json(f"{brain.base}/responses", body,
                               {"Authorization": f"Bearer {brain.key}"}, timeout=timeout)
        if js.get("status") == "incomplete":
            raise RuntimeError("frontier answer incomplete")
        out = "".join(str(p.get("text") or "")
                      for item in js.get("output") or () if isinstance(item, dict) and item.get("type") == "message"
                      for p in item.get("content") or () if isinstance(p, dict))
    else:
        body = {"model": brain.model, "max_tokens": 32000, "system": instructions,
                "messages": [{"role": "user", "content": prompt}],
                "thinking": {"type": "adaptive"},
                "output_config": {"effort": _agent._effort(effort, ("low", "medium", "high", "max"))}}
        js = _agent._http_json(f"{brain.base}/messages", body,
                               {"x-api-key": brain.key, "anthropic-version": "2023-06-01"}, timeout=timeout)
        if js.get("stop_reason") in ("max_tokens", "refusal"):
            raise RuntimeError(f"frontier answer stopped: {js.get('stop_reason')}")
        out = "".join(str(b.get("text") or "") for b in js.get("content") or ()
                      if isinstance(b, dict) and b.get("type") == "text")
    out = out.strip()
    if not out:
        raise RuntimeError("the frontier model returned an empty answer")
    return out


def save_keys(openai_key: str | None = None, anthropic_key: str | None = None) -> None:
    """Store keys through config_manager (encrypted at rest by secret_storage).
    None leaves a key as it is; "" removes it."""
    from memory.config_manager import save_plugin_config
    values = {}
    if openai_key is not None:
        values["openai_api_key"] = str(openai_key).strip()
    if anthropic_key is not None:
        values["anthropic_api_key"] = str(anthropic_key).strip()
    if values:
        save_plugin_config("coding", values)


def check() -> tuple[bool, str]:
    """Ask every configured frontier model for one word. -> (all ok, summary)."""
    cfg = dict(_agent._settings(), thinking_effort="low")
    brains = _agent.frontier_brains(dict(cfg, use_frontier=True))
    if not brains:
        return False, "Anahtar girilmedi"
    results, ok_all = [], True
    for b in brains:
        rung = "frontier:" + ("openai" if isinstance(b, _agent.AstraBrain) else "anthropic")
        try:
            complete(rung, "Yalnızca 'Hazır' yaz.", timeout_s=60, cfg=dict(cfg, use_frontier=True))
            results.append(f"{b.model} ✓")
        except Exception as exc:
            ok_all = False
            results.append(f"{b.model} ✕ {_reason(exc)}")
    return ok_all, " · ".join(results)


def _reason(exc: Exception) -> str:
    text = str(exc)
    low = text.lower()
    if text.startswith(("401", "403")) or ("invalid" in low and "key" in low):
        return "anahtar geçersiz"
    if text.startswith(("402", "429")) or "quota" in low or "credit" in low:
        return "kota/bakiye yok"
    if text.startswith("404"):
        return "model bu hesapta yok"
    return text[:80] or type(exc).__name__
