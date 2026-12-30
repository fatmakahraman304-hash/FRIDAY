# Rules for coding agents working on FRIDAY

Kod Ajanı (`code_chat/`, asked by voice through `actions/dev_agent.py`), where all of
FRIDAY's coding is done, reads this file before every
change it makes to this project, and so should any other agent or contributor.
Each rule below exists because breaking it produced code that looked right,
passed a syntax check and did nothing when used.

## How the app runs

- One FRIDAY, one mouth, one goodbye. `core/one_friday.py` lets a single process run. Whatever wants to say something calls `plugin_say`
  (or appends to `_say_queue`): what waits is told as one turn, after the answer being given; `tests/test_one_friday.py` fails on a
  new direct `send_client_content`. Anything that makes a sound of its own must be silenced in `FridayLive.leave` or
  `MainWindow._every_sound_off`.
- `main.py` holds the voice session on an asyncio event loop in a background
  thread. The window — the `gui/` package, built by `ui.py` — lives on the
  **Qt main thread**.
- Tools — `actions/*.py` and `plugins/*.py` — run on **worker threads**, never
  on the Qt main thread.
- There is exactly **one** `QApplication`, created by `ui.py`.
- Long work the user asks for in the background — research, drafting — is the
  task engine's job (`core/tasks/`, agents in `agents/*.md`), not a plugin's.

## Threading: the rule that breaks most generated code

Code in `actions/` and `plugins/` must **never create or touch a Qt widget**.
That means no `QApplication`, `QWidget`, `QMainWindow`, `QDialog`, `QThread` or
anything else from `PyQt6.QtWidgets` or `PyQt6.QtGui`. Creating a widget from a
worker thread prints `QObject::setParent: Cannot set parent, new parent is in a
different thread` and nothing appears on screen.

To show something, call the **thread-safe methods on `player`** (the `FridayUI`
object passed to every tool). They hand the work to the Qt thread for you. The
current list, with signatures, is appended below this file by the coding agent
automatically. The ones plugins usually need:

| Need | Call |
|---|---|
| A line in the activity log | `player.write_log("text")` |
| Text in the panel under the head | `player.show_content(title, text)` |
| A quiz the user answers on screen | `player.show_quiz(topic, questions, grade=None)` |
| Play a video in the HUD | `player.show_video(path_or_url, title)` |

`show_quiz` takes `questions` as a list of dicts:
`{"question": str, "options": [str, ...] (empty list for a typed answer),
"answer": str, "note": str (shown after answering, optional)}`.
`grade(question, given) -> True | False | None` is optional; `None` means
"let the assistant judge this answer". The user answers at their own pace and
the result comes back to the conversation by itself — `run()` returns at once.

Do **not** start a separate GUI program (`subprocess` running a PyQt script)
to work around this rule. It hides every error from the user, and the app
already has a screen for it.

## Plugins

A plugin is one file `plugins/<name>.py` (no leading underscore) with:

- `PLUGIN = {"name": ..., "description": ..., "parameters": {"type": "OBJECT", ...}}`
- `def run(parameters: dict, player=None, session_memory=None) -> str`

`run()` must:

- return a **short string** — the assistant turns it into speech;
- **never raise** — catch errors and return a sentence saying what went wrong;
- return **within a few seconds** — put slow work on a `threading.Thread`
  and show its result through `player` when it is done;
- treat `player` as possibly `None` (tests).

Helper modules may live beside it with a leading underscore
(`plugins/_helper.py`); the loader skips those. See `plugins/_template.py`.

A new built-in plugin must also be listed in `plugins/_shipped.txt` (an action in
`actions/_shipped.txt`): FRIDAY runs inside its own process only the files it ships, and
any other `.py` found in those folders is moved to the user plugin store, where it can only
run in the sandbox after the user approves it (`core/shipped_code.py`). Once listed, a
plugin is enabled automatically — nothing else needs to be registered or switched on.
Never edit `config/api_keys.json` to "enable" one; that file holds the user's API keys and
settings.

Tools FRIDAY learns at the user's request (`plugins/learn_new_skill.py`) are NOT built-in
plugins: they are written to the user plugin store and run only in the operating-system
sandbox after the user approves them (`core/sandbox/`, `docs/learned-tools-sandbox.md`).

## Asking a model for something

Always go through `core.gemini` — it has deadlines, a fallback ladder and the
user's chosen provider:

```python
from core import gemini
text = gemini.text(prompt, tier=gemini.FAST)       # short answers
data = gemini.as_json(prompt, tier=gemini.SMART)    # structured, may return None
```

Every call can fail or return `None`. Code must handle that — for example with
a small built-in fallback — instead of crashing.

## Changing the window (`gui/`)

- The window is the `gui/` package: `window.py` (MainWindow — columns, drawers,
  content panel), `widgets.py`, `overlays.py`, `brains_view.py`, `hud.py`.
  `ui.py` keeps only `FridayUI` and re-exports every older name.
- Widgets are created and changed only on the Qt thread.
- To let other threads trigger a change: add a `pyqtSignal` to `MainWindow` in
  `gui/window.py`, connect it to a slot in its `__init__`, and add a thin public
  method on `FridayUI` in `ui.py` that only emits the signal. `show_content` /
  `_content_sig` / `_show_content` is the pattern to copy.
- Kod Ajanı (`code_chat/`) has its own calm look, `code_chat/look.py`; the rest of the window follows the next line.
- Colours come from the `C` palette in `gui/theme.py`; stylesheets use only its
  hex values, so the live re-theme can repaint them. Fonts come from
  `gui/style.py` — `hud_font(size)`, `mono_font(size)`, `px_font(px)` — never a
  hard-coded family.

## Two things that ended FRIDAY without a word (27.12.2026)

- Python's collector runs only on the window's thread (`gui/collector.py`); never `gc.enable()` or `gc.collect()` elsewhere.
- No lambda or partial on `destroyed`: use `weakref.finalize`.
- What draws with the graphics card for long (the globe, the Holo Masa) runs in a process of its own (`gui/globe_page.py`, `gui/globe_view.py`; `gui/holo_page.py`, `gui/holo_stage.py`), and has ways without the card (`WAYS`), the last without a window of its own.

## What made FRIDAY stutter (28.12.2026)

- What moves all the time (the core, the face) is drawn in `gui/draw_page.py`, a process of its own;
  its widget orders pictures through a `Sheet` (`gui/drawn_apart.py`) and only lays them down. No numpy in a `paintEvent` or in a
  timer of the window: every such call lets go of the interpreter and waits for the busy threads to get it back.
- `update(rect)` with what moved, not `update()`, at more than a few pictures a second.
- `gui/pulse.py` writes down what held the window up; the audit shows it.
- `tools/measure_smoothness.py` opens every screen and says how long the window waits and what it costs while nobody touches it. A new
  screen should need less than a fifth of the window's thread at rest. The debate room has nothing that moves by itself: keep it so.

## One way for each thing

The same thing is done by one piece of code, whoever asks (a sentence, the phone, a button); `tests/test_one_way.py` holds some of it.

- This computer (windows, programs, clipboard, Wi-Fi, power, lock, a picture of the screen): `core/this_pc.py`. Typing, keys and clicks: `actions/computer_control.py`, with its approval.
- Opening a page, a folder or a file for the owner: `core/open_page.py` (their Chrome, never Edge first).
- Anything done inside a web page: the owner's own Chrome through the FRIDAY Köprüsü extension (`core/chrome_bridge.py`; a window out of sight: `core/bg_chrome.py`). FRIDAY has no Chrome or profile of
  her own; when the extension is not there, say `chrome_bridge.ready()`'s sentence. A new step is a named operation in `browser_bridge/background.js` (raise its version and `NEEDED`), never code sent to it.
- Sending to another device: the `send_to_device` tool and `sync_hub.send_to_device`. A file by its name: `core/my_files.py`. A YouTube video by its name: `core/youtube_find.py`.
- Where a file of FRIDAY's own goes: `core/identity.py` (`works_home`, `pictures_home`, `projects_home`, `data_home` …), all of it in `~/FRIDAY`; what she needs herself in `~/FRIDAY/.sistem`. Older places are moved there by `core/one_home.py`.
- Several steps in the background: `core/tasks/cognitive.py`. The program folder: `memory.config_manager.BASE_DIR`; the operating system: `config.get_os`; Turkish-aware comparing: `core.turkish.fold`.

## General

- Never send a child process's output to `DEVNULL` without logging it, and
  never report success without checking that the thing actually happened.
- Settings and keys live in `config/api_keys.json` through
  `memory/config_manager.py`; never write that file directly.
- Keep to the libraries already in `requirements.txt`.
