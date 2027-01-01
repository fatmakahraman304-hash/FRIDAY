"""The few tools that belong to the conversation itself: they need its microphone, its camera or its memory, so main.py carries them out. Every other tool stands in a
file of its own under actions/ or plugins/ and is found there. Here is also what the model is told of what it can and cannot do, taken from what is really there.
"""
from __future__ import annotations


def _tool(name: str, about: str, needs: str = "", /, **fields) -> dict:
    """One tool the way Gemini wants it. A field is its description (a text), or (its type, its description); `needs` names the ones that must be given."""
    given = {field: {"type": kind, "description": text} for field, (kind, text) in ((f, v if isinstance(v, tuple) else ("STRING", v)) for f, v in fields.items())}
    return {"name": name, "description": about, "parameters": {"type": "OBJECT", "properties": given, "required": needs.split()}}


TOOLS = [
    _tool("system_status",
          "Puts this computer's figures (processor, memory, temperature …) on the panel. You are given the processor's and the memory's percentage only if the user has switched hardware "
          "sharing on in the settings. A figure that did not come back is never to be made up."),
    _tool("screen_process",
          "Your eyes: takes one picture of the screen or of the camera and gives it to you. Call it whenever the user asks what is on the screen, what you see, or wants something looked at; "
          "without it you see nothing at all. The picture comes with the answer: say what is in it and answer the question. 'verileri aktar ve yansıt' and scanning something with the camera "
          "is camera_scan, not this. The camera's picture stays open until the user wants it closed.",
          "text", angle="'screen' (default) or 'camera'", text="What the user wants to know about the picture"),
    _tool("close_camera", "Closes the camera picture on the screen. Call it when the user, in whatever language, wants the camera shut or feels watched by it."),
    _tool("manage_monitor",
          "The subjects FRIDAY follows for the user: she looks once a day and tells when there is something new. add: 'X'i takip et', 'follow X'. remove: 'X'i bırak', 'stop following X'. "
          "list: what is being followed. Never add shares, crypto or anything to trade with.",
          "action", action="add | remove | list", topic="The subject, for example 'space exploration'"),
    _tool("save_memory",
          "Write something into long-term memory — ONLY when the user asks for it in so many words: 'bunu hatırla', 'kaydet', 'unutma', 'not al', 'aklında tut', 'bundan sonra …', "
          "'remember that …'. What the user merely tells you about themselves, their day, people or projects is conversation: use it now, never save it, and do not offer to save it. "
          "Afterwards say in a few words that you will remember it. The value is written in English, whatever language is spoken.",
          "category key value",
          category="instructions — HOW THE USER WANTS YOU TO BEHAVE, said as a correction or a rule ('don't call me sir', 'answer shorter', 'do not ask before X', 'never read the news in the "
                   "morning'): value = the rule in English, followed every time from then on | identity — who they are: name, age, birthday, city, work, language | preferences — what they like: "
                   "food, colours, music, films, games, sports | relationships — family, friends, colleagues | projects — what they are working on or towards | wishes — what they want to buy, "
                   "do or see one day | notes — everything else worth keeping, habits and fixed times included",
          key="A short name in snake_case: name, favorite_food, sister_name", value="The fact itself, short, in English",
          remove=("BOOLEAN", "true = forget this key (e.g. the user takes back an instruction: 'you can call me sir again')")),
    _tool("recall_memory",
          "Looks up what you were told to remember. Your instructions hold only part of it; [ALSO REMEMBERED] there names the rest. Call this first when the user asks about something named "
          "there, before you say you do not know something about them, and when they ask what you remember (no query then). It reads a file on this computer: at once and free.",
          query="A word to look for: a name, a subject or a category. Empty for everything."),
    _tool("undo",
          "Takes back the last thing YOU changed on this computer: a file moved, renamed, made or written, a setting (sound, brightness, dark mode, WiFi), a step in an architecture or Blender "
          "project; also after a restart. Call it whenever the user wants something taken back or says you did the wrong thing, in any language. 'list' when they ask what can be taken back. The "
          "Ctrl+Z of the program they are working in is not this: that is computer_settings with 'undo'.",
          action="undo (default) | list", count=("INTEGER", "How many of the last changes ('son üç işi geri al' → 3); 1 if not said")),
]


def name_of(tool) -> str:
    return (tool.get("name") if isinstance(tool, dict) else getattr(tool, "name", "")) or ""


def abilities(tools) -> str:
    """The names of all tools there are, the user's own included, so that she never claims one that was taken away. Names only: the
    declarations go to the model beside this text, and the beginning of each description stood here a second time."""
    names = [name_of(tool) for tool in tools or () if name_of(tool)]
    return f"{', '.join(names)}.\nWhat each of them does stands in its own declaration; go by that." if names else ""


def limits(sees: bool = True) -> str:
    """What is out of her reach and why, as this computer and this program really are. Who knows that does not make something up instead."""
    told = ["What is not in the list above you cannot do. Say so in a few words and offer the nearest thing you can; never act as if you had done it, and never tell a result you were not given.",
            "You work on this computer. The user's other devices, accounts and machines you reach only through the tools above.",
            "You know what stands under memory and what was said in this conversation. Anything else you were once told is gone unless it was saved."]
    try:
        from core import platform_support        # a system that lets no program click or see says "done" all the same
        told += [line.removeprefix("- ") for line in platform_support.describe_for_model(platform_support.detect())]
    except Exception as exc:                     # noqa: BLE001
        print(f"[Sınırlar] bu bilgisayarın neye izin verdiği okunamadı: {exc}")
    told += ["You do not see all the time: only the one picture a tool brings you, as it was at that moment. You cannot watch the screen or notice that something on it changes."
             if sees else "You cannot see anything on this computer.",
             "While the microphone is off you hear nothing, and you cannot switch it on yourself."]
    return "\n".join(f"- {line}" for line in told)
