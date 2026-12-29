"""Every voice a film may use, who gets which, and how a line is said.

Gemini     the 30 ready voices and Google's wider voice library (asked for once a week, `refresh`); a line carries its own feeling
           ("whispering, a little scared"). The free key allows only so much a day.
Bilgisayar Supertonic 3: ten voices that speak Turkish on this computer, without a limit and without the internet
           (`install_local`; code MIT, model OpenRAIL-M). It takes over the whole film when Gemini's day is used up, so nobody
           changes their voice in the middle.

FRIDAY herself still speaks with her own voice only (memory/config_manager.py: AVAILABLE_VOICES); this is for films.
Only ready voices are offered: nobody's voice is copied.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

from core.swallowed import note as _swallowed

F, M = "kadın", "erkek"
# name: (whose, how it sounds in Turkish, the same for the script writer)
GEMINI = {
    "Aoede": (F, "ferah (FRIDAY)", "breezy"), "Charon": (M, "bilgili (JARVIS)", "informative"), "Zephyr": (F, "parlak", "bright"), "Puck": (M, "neşeli, enerjik", "upbeat"),
    "Kore": (F, "kararlı", "firm"), "Fenrir": (M, "heyecanlı", "excitable"), "Leda": (F, "genç", "youthful"), "Orus": (M, "kararlı", "firm"), "Callirrhoe": (F, "rahat", "easy-going"),
    "Autonoe": (F, "aydınlık", "bright"), "Enceladus": (M, "nefesli", "breathy"), "Iapetus": (M, "net", "clear"), "Umbriel": (M, "rahat", "easy-going"), "Algieba": (M, "yumuşak", "smooth"),
    "Despina": (F, "akıcı", "smooth"), "Erinome": (F, "net", "clear"), "Algenib": (M, "boğuk, çatallı", "gravelly"), "Rasalgethi": (M, "anlatıcı", "informative"), "Laomedeia": (F, "neşeli", "upbeat"),
    "Achernar": (F, "yumuşacık", "soft"), "Alnilam": (M, "güçlü", "firm"), "Schedar": (M, "dengeli", "even"), "Gacrux": (F, "olgun", "mature"), "Pulcherrima": (F, "atılgan", "forward"),
    "Achird": (M, "arkadaşça", "friendly"), "Zubenelgenubi": (M, "günlük", "casual"), "Sadachbia": (M, "canlı", "lively"), "Sadaltager": (M, "bilge", "knowledgeable"), "Sulafat": (F, "sıcak", "warm"),
    "Vindemiatrix": (F, "nazik", "gentle"),
}
LOCAL = {**{f"yerel-F{i}": (F, f"bilgisayar, {i}. kadın", "") for i in range(1, 6)}, **{f"yerel-M{i}": (M, f"bilgisayar, {i}. erkek", "") for i in range(1, 6)}}
OLD = {"friday": "Aoede", "jarvis": "Charon", "": "Aoede"}
# who a kind of character is when the script names no voice: voices in order of fit, pitch, rings like a robot
KINDS = {
    "fox": (("Puck", "Sadachbia"), 1.08, False), "cat": (("Despina", "Zephyr"), 1.1, False), "dog": (("Achird", "Fenrir"), 1.0, False), "bear": (("Algenib", "Alnilam"), 0.9, False),
    "rabbit": (("Leda", "Laomedeia"), 1.2, False), "owl": (("Gacrux", "Sadaltager"), 1.0, False), "penguin": (("Zubenelgenubi", "Puck"), 1.14, False), "dragon": (("Fenrir", "Orus"), 0.86, False),
    "robot": (("Iapetus", "Schedar"), 1.04, True), "alien": (("Laomedeia", "Autonoe"), 1.3, False), "girl": (("Leda", "Zephyr"), 1.12, False), "boy": (("Sadachbia", "Puck"), 1.26, False),
    "grandpa": (("Sadaltager", "Algenib"), 0.95, False), "person": (("Achird", "Callirrhoe"), 1.0, False),
    "baby": (("Leda", "Zephyr"), 1.34, False), "woman": (("Sulafat", "Callirrhoe"), 1.0, False), "man": (("Achird", "Iapetus"), 1.0, False), "grandma": (("Gacrux", "Vindemiatrix"), 0.97, False),
    "horse": (("Orus", "Schedar"), 0.94, False), "sheep": (("Vindemiatrix", "Achernar"), 1.1, False), "mouse": (("Laomedeia", "Leda"), 1.36, False), "pig": (("Zubenelgenubi", "Umbriel"), 1.06, False),
    "bird": (("Zephyr", "Laomedeia"), 1.3, False), "duck": (("Zubenelgenubi", "Sadachbia"), 1.2, False), "chicken": (("Pulcherrima", "Autonoe"), 1.18, False), "monster": (("Fenrir", "Algenib"), 0.92, False),
    "teapot": (("Despina", "Erinome"), 1.1, False), "mug": (("Puck", "Umbriel"), 1.16, False), "lamp": (("Rasalgethi", "Iapetus"), 1.05, False), "box": (("Umbriel", "Achird"), 0.98, False),
}
TAGS = ("laugh", "sigh", "short pause", "long pause")          # what may stand inside a line, in Gemini's words
PACKAGE = "supertonic==1.3.1"                                  # pins its model's version too
WORKER = Path(__file__).resolve().parent.parent / "video_engine" / "local_voice.py"
_HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}
_mu = threading.Lock()


# ── the catalogue ───────────────────────────────────────────────────────────
def _library_file() -> Path:
    from core.identity import data_home
    return data_home() / "youtube-sesler.json"


def library() -> dict[str, tuple[str, str, str]]:
    """Google's wider library as it was last read: {id: (whose, how, for the writer)}."""
    try:
        got = json.loads(_library_file().read_text("utf-8"))
        return {str(v["id"]): (v["who"], v["how"], v["note"]) for v in got["voices"] if re.fullmatch(r"[\w.\-]{2,90}", str(v["id"]))}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _swallowed(exc)
        return {}


def refresh(key: str = "", get=None, force: bool = False) -> int:
    """Read the library for Turkish again when it is older than a week; how many voices there are."""
    f = _library_file()
    if not force and f.is_file() and time.time() - f.stat().st_mtime < 7 * 86400:
        return len(library())
    if not key:
        from core import gemini
        key = gemini.api_key() or ""
    if not key:
        return len(library())
    import httpx
    out, token = [], ""
    for _page in range(4):
        r = (get or httpx.get)("https://generativelanguage.googleapis.com/v1beta/voices", params={"language_code": "tr-TR", "type": "prebuilt", "page_size": 200, **({"page_token": token} if token else {})},
                               headers={"x-goog-api-key": key}, timeout=25)
        if r.status_code != 200:
            raise RuntimeError(f"ses kütüphanesi okunamadı ({r.status_code})")
        data = r.json()
        for v in data.get("voices") or []:
            vid = str(v.get("id") or "")
            if not re.fullmatch(r"[\w.\-]{2,90}", vid) or vid in GEMINI or str(v.get("display_name")) in GEMINI:
                continue
            who = {"female": F, "male": M}.get(str(v.get("gender") or "").lower(), "")
            how = " ".join(str(v.get("description") or v.get("pitch") or "").split())[:70]
            out.append({"id": vid, "who": who, "how": f"{str(v.get('display_name') or vid)[:40]}{': ' + how if how else ''}", "note": how})
        token = str(data.get("next_page_token") or "")
        if not token:
            break
    from core import statefile
    statefile.write(f, {"voices": out[:400]})
    return len(out)


def catalog() -> dict[str, tuple[str, str, str]]:
    return {**GEMINI, **library(), **(LOCAL if local_ready() else {})}


def known(voice: str) -> str:
    """The voice's exact id, "" when there is none such; "friday" and "jarvis" are understood too."""
    v = str(voice or "").strip()
    if v.lower() in OLD and v:
        return OLD[v.lower()]
    low = {k.lower(): k for k in (*GEMINI, *library(), *LOCAL)}
    return low.get(v.lower(), "")


def label(voice: str) -> str:
    who, how, _n = {**GEMINI, **library(), **LOCAL}.get(voice, ("", voice, ""))
    return (f"{voice} — {', '.join(x for x in (who, how) if x)}" if voice in GEMINI else ", ".join(x for x in (how, who if voice not in LOCAL else "") if x)) or voice


def for_the_writer(limit: int = 40) -> str:
    """The voices a script may give its characters, one short line each kind."""
    more = [(k, v) for k, v in library().items() if v[2]][:limit]
    return ("; ".join(f"{k} ({'f' if v[0] == F else 'm'}, {v[2]})" for k, v in GEMINI.items())
            + ("; " + "; ".join(f"{k} ({'f' if v[0] == F else 'm' if v[0] == M else '-'}, {v[2][:40]})" for k, v in more) if more else ""))


# ── who speaks how ──────────────────────────────────────────────────────────
def spec(voice: str, pitch: float = 1.0, robot: bool = False) -> dict:
    return {"voice": voice, "pitch": pitch, "robot": robot}


def assign(film: dict, narrator: str = "Aoede", local: bool = False) -> tuple[dict, dict[str, dict]]:
    """The narrator's voice and one for every character: the script's choice first, no two the same while there are others."""
    told = known(narrator) or "Aoede"
    if local and told not in LOCAL:
        told = "yerel-F1" if (GEMINI.get(told) or library().get(told) or (F,))[0] != M else "yerel-M1"
    taken, out = {told}, {}
    for c in film["cast"]:
        first, pitch, robot = KINDS.get(c["kind"], KINDS["person"])
        wish = known(c.get("voice", ""))
        if wish:                                                       # a voice chosen for the character is not bent as far
            pitch = 1 + (pitch - 1) * 0.5
        if local:
            who = (GEMINI.get(wish or first[0]) or library().get(wish) or LOCAL.get(wish) or (F,))[0]
            row = [k for k, v in LOCAL.items() if v[0] == (who or F)] + [k for k, v in LOCAL.items() if v[0] != (who or F)]
            options = ([wish] if wish in LOCAL else []) + row
        else:
            options = ([wish] if wish and (wish not in LOCAL or local_ready()) else []) + list(first) + [k for k, v in GEMINI.items() if v[0] == GEMINI[first[0]][0]]
        voice = next((v for v in options if v not in taken), options[0])
        taken.add(voice)
        out[c["id"]] = spec(voice, round(pitch, 3), robot)
    return spec(told), out


def split_tags(text: str) -> tuple[str, str]:
    """(what is read on the screen, what is said): only the vocal tags on the list stay, and only in what is said."""
    raw = str(text or "")
    said = re.sub(r"<\s*([a-z ]{2,20})\s*>", lambda m: f"⟦{m.group(1).strip()}⟧" if m.group(1).strip() in TAGS else " ", raw)
    shown = re.sub(r"⟦[^⟧]*⟧", " ", said)
    said = re.sub(r"⟦([^⟧]*)⟧", r" <\1> ", re.sub(r"[<>*_`#\[\]{}]", " ", said))
    return shown, " ".join(said.split())


def plain_how(how: str) -> str:
    return " ".join(re.sub(r"[^\w ,'-]", " ", str(how or "")).split())[:90]


# ── Gemini ──────────────────────────────────────────────────────────────────
def payload(model: str, text: str, voice: str, how: str) -> dict:
    part = {"type": "text", "text": text}
    if how:
        part["annotations"] = [{"type": "speech_metadata", "style": how}]
    return {"model": model, "input": [{"type": "user_input", "content": [part]}], "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": voice}]}}


def gemini_line(key: str, model: str, text: str, voice: str, how: str = "", post=None) -> np.ndarray:
    """One line, 24 kHz float. RuntimeError with the HTTP number in it; Google's answer is never repeated."""
    from core import tts_gemini as tg
    if not text or len(text) > tg.MAX_TEXT or not re.fullmatch(r"[\w.\-]{2,90}", voice):
        raise ValueError("Ses ya da metin uygun değil")
    import httpx
    try:
        r = (post or httpx.post)(tg.URL, json=payload(model, text, voice, how), headers={"x-goog-api-key": key}, timeout=90)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Gemini'ye ulaşılamadı ({type(exc).__name__})") from None
    if r.status_code != 200:
        raise RuntimeError(f"Gemini TTS HTTP {r.status_code}")
    return np.frombuffer(tg.GeminiTTS._parse(r.content), dtype=np.int16).astype(np.float32) / 32768


# ── the voices on this computer ─────────────────────────────────────────────
def local_dir() -> Path:
    from core import video_studio as vs
    return vs.engine_dir() / "yerel-ses"


def _python(folder: Path) -> Path:
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def local_ready() -> bool:
    try:
        return (local_dir() / ".hazir").read_text("utf-8").strip() == PACKAGE and _python(local_dir()).is_file()
    except OSError:
        return False


def install_local(log=lambda t: None, run=subprocess.run) -> tuple[bool, str]:
    """An own Python room for the engine, so that FRIDAY's packages stay as they are; ready only after it really spoke."""
    d = local_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / ".hazir").unlink(missing_ok=True)
    exe = Path(sys.executable)
    exe = exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file() else exe
    for what, cmd, wait in (("Ses motorunun yeri hazırlanıyor", [str(exe), "-m", "venv", str(d)], 300),
                            ("Ses motoru indiriliyor", [str(_python(d)), "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "--only-binary=:all:", PACKAGE], 1200)):
        log(what)
        try:
            r = run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait, **_HIDE)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"Yerel sesler kurulamadı ({type(exc).__name__})"
        if r.returncode:
            tail = (r.stderr or r.stdout or "").strip()
            print("[Yerel ses] kurulum:\n" + tail[-800:])
            return False, "Yerel sesler kurulamadı: " + (tail.splitlines()[-1][:160] if tail else "bilinmeyen hata")
    log("Türkçe ses modeli indiriliyor (yaklaşık 400 MB, bir kez)")
    try:
        with Local(first_wait=2400) as speaker:
            x, _rate = speaker.say("Merhaba, artık bilgisayarından konuşabiliyorum.", "yerel-F1", "tr")
            if len(x) < 8000 or float(np.max(np.abs(x))) < 0.02:
                return False, "Yerel ses kuruldu ama sessiz kaldı"
    except RuntimeError as exc:
        return False, f"Yerel ses konuşamadı: {exc}"
    (d / ".hazir").write_text(PACKAGE, "utf-8")
    return True, "Bilgisayarındaki sesler hazır: 10 ses, sınırsız ve internetsiz"


class Local:
    """The engine in its own process: one line in, one WAV out, for as long as a film needs it."""

    def __init__(self, first_wait: float = 240):
        self._first, self._p, self._n, self._reader = first_wait, None, 0, None
        self._lines: list[str] = []
        self._new = threading.Condition()

    def __enter__(self):
        d = local_dir()
        env = {**os.environ, "SUPERTONIC_CACHE_DIR": str(d / "model"), "HF_HUB_DISABLE_TELEMETRY": "1"}
        try:
            self._p = subprocess.Popen([str(_python(d)), "-I", "-X", "utf8", str(WORKER), str(d / "model"), str(d / "cikti")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env, **_HIDE)
        except OSError as exc:
            raise RuntimeError(f"ses motoru başlamadı ({type(exc).__name__})") from None
        self._reader = threading.Thread(target=self._read, args=(self._p.stdout,), daemon=True, name="yerel-ses")
        self._reader.start()
        try:
            self._wait("hazir", self._first)
        except RuntimeError:
            self.__exit__()
            raise
        return self

    def _read(self, out):
        for row in out:
            with self._new:
                self._lines.append(row.rstrip("\n"))
                self._new.notify_all()
        with self._new:
            self._lines.append('{"son": true}')
            self._new.notify_all()

    def _wait(self, want, seconds: float) -> dict:
        end = time.monotonic() + seconds
        with self._new:
            while True:
                while self._lines:
                    row = self._lines.pop(0)
                    try:
                        got = json.loads(row)
                    except ValueError:
                        if row.strip():
                            print("[Yerel ses] " + row[:200])
                        continue
                    if not isinstance(got, dict):
                        continue
                    if got.get("son"):
                        raise RuntimeError("ses motoru kapandı")
                    if got.get("hata") and got.get("n") in (None, want):
                        raise RuntimeError(str(got["hata"])[:160])
                    if got.get("n") == want or got.get(str(want)):
                        return got
                left = end - time.monotonic()
                if left <= 0 or not self._new.wait(left):
                    raise RuntimeError("ses motoru zamanında cevap vermedi")

    def say(self, text: str, voice: str, lang: str = "tr") -> tuple[np.ndarray, int]:
        self._n += 1
        try:
            self._p.stdin.write(json.dumps({"n": self._n, "text": text, "voice": voice.removeprefix("yerel-"), "lang": lang}, ensure_ascii=False) + "\n")
            self._p.stdin.flush()
        except (OSError, ValueError):
            raise RuntimeError("ses motoru kapandı") from None
        file = Path(self._wait(self._n, 180)["file"])
        with wave.open(str(file), "rb") as w:
            rate = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
        file.unlink(missing_ok=True)
        return x, rate

    def __exit__(self, *_a):
        p, self._p = self._p, None
        if p is None:
            return
        try:
            p.stdin.close()
            p.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait(10)
        if self._reader:
            self._reader.join(5)
        p.stdout.close()


def lang_code(language: str) -> str:
    low = str(language or "").lower()
    for word, code in (("tür", "tr"), ("tur", "tr"), ("ing", "en"), ("eng", "en"), ("alm", "de"), ("ger", "de"), ("fran", "fr"), ("fre", "fr"), ("isp", "es"), ("spa", "es"), ("ital", "it"), ("rus", "ru"), ("arap", "ar"), ("arab", "ar"), ("rom", "ro")):
        if low.startswith(word):
            return code
    return "na"
