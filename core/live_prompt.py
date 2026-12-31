"""What FRIDAY is told when a conversation begins, and how the line to Gemini Live is opened.

`written()` puts the instructions together: the hour, who she is and how she speaks to the user, everything remembered, core/prompt.txt, and how to understand spoken
Turkish. What she is told about herself is taken from this computer and from the tools that are really there, so it stays right when one of them changes.
`line()` is the rest of the connection: her voice, when a sentence counts as finished, how large a picture may be.
"""
from __future__ import annotations

import platform
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from core import gemini, live_tools
from core.lazyimport import LazyModule
from memory import config_manager as settings

types = LazyModule("google.genai.types")
PROMPT = Path(__file__).with_name("prompt.txt")

_WITHOUT_A_FILE = "You are FRIDAY, the user's own assistant. Speak shortly and plainly, do what is asked with the tools you are given, and never pretend or guess a result."
_BLENDER = ("A Blender scene or a neighbourhood wanted by voice, with its project or a picture of it, is blender_studio(action=new) with everything the user said, and result=both when they want "
            "both. Opening the program makes no scene. Tell what the tool really did, and research only when asked to.")
_TURKISH = (
    "[TURKISH SPEECH UNDERSTANDING]\n"
    "This is a Turkish-first voice conversation. Recognize everyday Turkish pronunciation and inflected commands, including FRIDAY, as the assistant's name. "
    "Keep Turkish as the response language unless the user clearly and intentionally requests another language or has an unmistakable conversation in that language. A single unclear sound, "
    "accidental foreign-looking transcript or short filler is NOT a language switch. "
    "Do not invent words, commands, meanings, actions, objects or people to fill unclear audio. If a short utterance is uncertain, ask one short natural Turkish confirmation instead of "
    "acting on a guess. When the user says 'yanlış anladın', 'öyle demedim' or corrects a word, prioritize their correction and explicitly restate the correct intent before proceeding. "
    "Distinguish questions ('yaptın mı') from commands ('yap'); preserve negation ('yapma', 'kapatma'). "
    "A pause can split one sentence into two turns: when an utterance stops unfinished ('ışığı…', 'şu dosyayı…') wait for the rest without acting, and read what follows as the end of that "
    "same sentence. Do not repeat an operation because a partial audio transcript or trailing speaker echo repeats. Never claim to have understood a command that was not actually clear.")
_VOICE = ("In voice replies, use natural pacing and an expressive tone suited to the conversation: warm and calm for concerns, brighter for good news, and neutral for routine commands. "
          "Follow explicit voice tone requests.")


def fill(text: str, values: dict) -> str:
    """The {names} in the text, replaced. Only those: people write in that file, and a brace of their own must not keep FRIDAY from starting."""
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


# ── what is remembered ───────────────────────────────────────────────────────
def _facts(_vigil) -> str:
    from memory.memory_manager import format_memory_for_prompt, load_memory
    return format_memory_for_prompt(load_memory())


def _where_we_were(_vigil) -> str:
    from memory.continuity import prompt_context
    return prompt_context()


def _learned(_vigil) -> str:
    from core import tool_lessons
    return tool_lessons.prompt_block()           # what worked after a mistake of her own


def _corrected(_vigil) -> str:
    from core import corrections, project_memory
    return corrections.prompt_block() + project_memory.prompt_block()                   # corrected twice → done right by itself; the project at hand


def _named_routines(_vigil) -> str:
    from core.routines import desktop
    engine = desktop.engine()
    names = [r["name"] for r in (engine.list() if engine else []) if r.get("trigger", {}).get("type") == "command" and r.get("enabled")]
    return ("\n[NAMED ROUTINES — when the user says one of these names, run it with routines(action=run_now, name=…)]: " + ", ".join(names[:30]) + "\n") if names else ""


def _other_devices(_vigil) -> str:
    from core import sync_hub
    return sync_hub.recent_context()             # what was said on the phone, TV …


def _this_moment(vigil) -> str:
    from core import user_now
    return user_now.block(vigil)                 # the hour, hand-ins, what is open


def _manner(_vigil) -> str:
    from core import manner, my_words
    return my_words.prompt_block() + manner.note()                    # the second: habits counted in her own last replies, to change now


def remembered(vigil=None, say: Callable[[str], None] = print) -> str:
    """All of it, one part after the other. A part that cannot be read is said and left out: she starts without it."""
    out = ""
    for part in (_facts, _where_we_were, _learned, _corrected, _named_routines, _other_devices, _this_moment, _manner):
        try:
            out += part(vigil) or ""
        except Exception as exc:                 # noqa: BLE001
            (say if part in (_facts, _where_we_were) else print)(f"SYS: Hafızanın bir bölümü okunamadı ({part.__name__.strip('_')}): {exc}")
    return out


# ── the instructions ─────────────────────────────────────────────────────────
def written(name: str, user: str, tools: list, vigil=None, say: Callable[[str], None] = print) -> str:
    there = {live_tools.name_of(tool) for tool in tools}
    address = f"ADDRESS: Always call the user '{user}'." if user else (
        'ADDRESS: Call the user "patron" in Turkish ("boss" in English, the same friendly word for a boss in any other language) and use "sen". Never "efendim", "beyefendi", "sir" or any '
        "archaic or servile form.")
    try:
        prompt = PROMPT.read_text(encoding="utf-8")
    except OSError:
        prompt = _WITHOUT_A_FILE
    prompt = fill(prompt, {"assistant_name": name, "platform": f"{platform.system()} {platform.release()}".strip(), "capabilities": live_tools.abilities(tools),
                           "limits": live_tools.limits(sees="screen_process" in there)})
    return "\n".join(filter(None, (
        f"[NOW]\nIt is {datetime.now():%A, %d %B %Y, %H:%M}. Reckon every time the user speaks of from here.\n",
        f"[IDENTITY]\nYou are {name}, and that is what you call yourself.\n{address}\n",
        _BLENDER if "blender_studio" in there else "", remembered(vigil, say), prompt, _TURKISH, _VOICE)))


# ── the line ─────────────────────────────────────────────────────────────────
def _when_a_sentence_ends() -> dict:
    """Most of the wait for an answer is the server making sure that the user has finished; left alone it is careful enough for everybody."""
    chosen = settings.get_turn_tuning()
    if not chosen.get("enabled", True):
        return {}
    hears = {"silence_duration_ms": chosen["silence_ms"], "prefix_padding_ms": chosen["prefix_ms"]}
    for which, kinds in (("start", types.StartSensitivity), ("end", types.EndSensitivity)):
        how = str(chosen[f"{which}_sensitivity"]).upper()
        if how in ("HIGH", "LOW"):
            hears[f"{which}_of_speech_sensitivity"] = kinds[f"{which}_SENSITIVITY_{how}".upper()]
    return {"realtime_input_config": types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(**hears))}


def _fine_points(model: str) -> dict:
    """What the server may do without. These belong to a part of Gemini that still changes: when it refuses them, main.py connects again and leaves them out."""
    out = {**_when_a_sentence_ends(), "input_audio_transcription": gemini.ears(model)}          # Turkish first: short sentences were written down in Spanish or English
    size = settings.get_media_resolution()
    if size != "default":                        # a picture stays in the conversation, so it is paid for in every answer after it
        out["media_resolution"] = types.MediaResolution[f"MEDIA_RESOLUTION_{size.upper()}"]
    if settings.get_thinking_enabled() and not gemini.new_ears(model):          # not said otherwise: it made the first word come no sooner
        out["thinking_config"] = types.ThinkingConfig(thinking_budget=-1)
    return out


def line(model: str, told: str, tools: list, resume: str | None, by_herself: bool, fine: bool) -> types.LiveConnectConfig:
    """`resume` takes up the conversation that broke off. by_herself: she keeps silent when what is said is not meant for her."""
    voice = types.PrebuiltVoiceConfig(voice_name=settings.get_voice())
    out = dict(
        response_modalities=["AUDIO"], input_audio_transcription={}, output_audio_transcription={},
        system_instruction=told, tools=[{"function_declarations": gemini.live_tools(model, tools)}],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=voice)),
        session_resumption=types.SessionResumptionConfig(handle=resume),
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()))       # a long talk drops its oldest words and goes on
    if by_herself and settings.get_proactive_audio_enabled() and not gemini.new_ears(model):          # the new ones do it by themselves
        out["proactivity"] = types.ProactivityConfig(proactive_audio=True)
    return types.LiveConnectConfig(**out | (_fine_points(model) if fine else {}))
