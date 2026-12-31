# Rules for whoever changes FRIDAY's code

Kod Ajanı (`code_chat/`, asked by voice through `actions/dev_agent.py`) does all of FRIDAY's coding and
reads this file before every change to this project; so should every other agent and person. Nothing here
is a matter of taste: each rule was broken once, and the code looked right, passed its checks and did nothing.

## How the app runs

- One FRIDAY, one mouth, one goodbye. `core/one_friday.py` lets a single process run. Whatever wants to say something calls `plugin_say`
  (or appends to `_say_queue`): what waits is told as one turn, after the answer being given; `tests/test_one_friday.py` fails on a
  new direct `send_client_content`. Anything that makes a sound of its own must be silenced in `FridayLive.leave` or
  `MainWindow._every_sound_off`.
- `main.py` holds the conversation (`FridayLive`): an asyncio loop on a thread of its own. What she is told is in `core/live_prompt.py`,
  her own few tools in `core/live_tools.py`. The window is the `gui/` package, made by `ui.py`, on the **main thread**.
- Every tool (`actions/*.py`, `plugins/*.py`) runs on a **worker thread**, never on the main one.
- There is **one** `QApplication`; `ui.py` makes it.
- What the user wants done in the background and what takes long (research, drafting) belongs to the task
  engine (`core/tasks/`, its agents in `agents/*.md`) and not to a plugin.

## Threads: what generated code gets wrong most often

Nothing in `actions/` or `plugins/` may **make or touch a part of the window**: no `QApplication`, `QWidget`,
`QMainWindow`, `QDialog`, `QThread`, nothing from `PyQt6.QtWidgets` or `PyQt6.QtGui`. From a worker thread Qt only
writes `QObject::setParent: Cannot set parent, new parent is in a different thread` to the console, and the user sees nothing.

What is to be seen goes through `player`, the `FridayUI` every tool is given: its methods marked "Thread-safe"
hand the work to the main thread. Kod Ajanı adds the whole list, with what each takes, below this file by itself. The usual ones:

| To show | Call |
|---|---|
| a line in the conversation | `player.write_log("text")` |
| a text on the plate under the core | `player.show_content(title, text)` |
| questions to be answered on the screen | `player.show_quiz(topic, questions, grade=None)` |
| a film in the middle of the window | `player.show_video(path_or_url, title)` |

A question for `show_quiz` is `{"question": str, "options": [str, ...], "answer": str, "note": str}`: no options
means that the answer is written, and the note is shown after it. `grade(question, given)` may say `True` or `False`, or `None`
to leave it to FRIDAY. `run()` returns at once; the answers come to the conversation by themselves when the user is done.

Starting a second program with a window of its own is **no** way around this: the user sees none of its errors, and there is a
window already.

## Plugins

One file, `plugins/<name>.py`, whose name does not begin with an underscore, with

- `PLUGIN = {"name": ..., "description": ..., "parameters": {"type": "OBJECT", ...}}`
- `def run(parameters: dict, player=None) -> str`

`plugins/_template.py` is one to copy; a file that begins with an underscore (`plugins/_helper.py`) is not loaded as a tool
and may hold what several share. `run()`

- answers with a **short text**, which FRIDAY says in her own words;
- **never raises**: what went wrong is its answer;
- is done **in a few seconds**: anything longer goes to a `threading.Thread` and is shown through `player` when it is there;
- works without a `player` too (`None` in the tests).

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

Only through `core.gemini`. It knows how long to wait, which model comes next when one has no quota left, and whom the
user wants to think:

```python
from core import gemini
text = gemini.text(prompt, tier=gemini.FAST)        # a short answer
data = gemini.as_json(prompt, tier=gemini.SMART)    # data, or None
```

Any of these may fail or give `None`. Have something of your own ready for that, however small; do not fall over.

## Changing the window (`gui/`)

- `gui/window.py` is the window itself (`MainWindow`); what stands in it is beside it: `hud.py` (the core), `film_view.py` (camera, film,
  picture), `system_card.py`, `quiz_panel.py`, `widgets.py`, `overlays.py`, a file for every page. `ui.py` is what the rest of FRIDAY sees of it.
- Its parts are made and changed on the main thread and nowhere else.
- For something another thread may ask for: a `pyqtSignal` in `MainWindow`, its line in `_listen_to_signals`, and a method of
  `FridayUI` that does nothing but send it. `show_content`, `_content_sig` and `_show_content` show how.
- Kod Ajanı (`code_chat/`) has its own calm look, `code_chat/look.py`; the rest of the window follows the next line.
- Colours are those of `C` in `gui/theme.py`, in stylesheets as the hex values it holds: that is how a change of colours finds them. A font
  comes from `gui/style.py` (`px_font(px)`, `hud_font(size)`, `mono_font(size)`) and is never named in place.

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

- What a program you start says is kept or logged, never thrown away (`DEVNULL`), and "done" is said only after looking whether it is.
- Settings and keys are saved through `memory/config_manager.py`; nobody else writes `config/api_keys.json`.
- Use the packages that stand in `requirements.txt` already.
