from core.swallowed import note as _swallowed
import os
import subprocess
import sys
import json
import re
import time
from pathlib import Path


from core import places


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR           = get_base_dir()
API_CONFIG_PATH    = BASE_DIR / "config" / "api_keys.json"
DESKTOP            = places.known("desktop")
MAX_BUILD_ATTEMPTS = 3
MAX_CODE           = 60000        # characters that go to the model and come back whole
TOO_LONG           = "Bu dosya {} karakter; {} karakterden uzununu tek seferde güvenle değiştiremem, dosyaya dokunmadım. Değişecek bölümü söyle ya da dosyayı böl."
# Model choice lives in core/gemini.py, and so does the timeout and the
# fallback ladder. Writing a model name here is what left this file hanging
# forever whenever that one alias was unwell.
from core import gemini


def _get_api_key() -> str:
    from memory.config_manager import read_config
    return read_config(API_CONFIG_PATH)["gemini_api_key"]


def _get_gemini(tier: str = gemini.SMART):
    """Writing and fixing code is the reasoning tier; a 60s deadline because a
    whole file can come back."""
    class _W:
        def generate_content(self, contents):
            resp = gemini.call(contents, tier=tier, timeout_ms=60000)
            if resp is None:
                raise RuntimeError("every Gemini model on the ladder failed")
            return resp

    return _W()


def _clean_code(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
    text = re.sub(r"\n?```$", "", text)
    return text.strip()


def _resolve_save_path(output_path: str, language: str, description: str = "") -> Path:
    ext_map = {
        "python": ".py", "py": ".py",
        "javascript": ".js", "js": ".js",
        "typescript": ".ts", "ts": ".ts",
        "html": ".html", "css": ".css",
        "java": ".java", "cpp": ".cpp", "c": ".c",
        "bash": ".sh", "shell": ".sh", "powershell": ".ps1",
        "sql": ".sql", "json": ".json", "rust": ".rs", "go": ".go",
    }
    ext = ext_map.get((language or "python").lower(), ".py")
    if output_path:
        p = Path(output_path)
        p = p if p.is_absolute() else DESKTOP / p
        return p if p.suffix else p.with_name(p.name + ext)
    return DESKTOP / f"{_name_for(description)}{ext}"


_NO_NAME = {"bir", "bana", "icin", "ile", "ve", "yaz", "yap", "yazan", "yapan", "olan", "kod", "kodu", "program", "programi", "python", "script", "a", "an", "the", "that", "which", "to", "for",
            "of", "and", "with", "code", "write", "create", "make"}


def _name_for(description: str) -> str:
    """A file name that says what it is ("hesap_makinesi"), so the second one written is not called the same as the first."""
    from core.turkish import fold
    words = [w for w in re.findall(r"[a-z0-9]+", fold(description)) if w not in _NO_NAME and len(w) > 1]
    return "_".join(words[:4])[:48] or "friday_kod"


def _free(path: Path) -> Path:
    """The path itself, or name_2, name_3 when a file is already there: new code never replaces an older file."""
    n, out = 2, path
    while out.exists():
        out, n = path.with_name(f"{path.stem}_{n}{path.suffix}"), n + 1
    return out


def _find(file_path: str) -> tuple[Path | None, str]:
    """The code file meant: its path, or its name wherever it stands on the desktop and in the user's folders."""
    if not file_path:
        return None, "No file path provided."
    hit, more = places.file(file_path)
    if hit:
        return hit, ""
    if more:
        return None, "Hangisi? " + " · ".join(str(q) for q in more)
    return None, f"File not found: {file_path}"


def _read_file(file_path: str) -> tuple[str, str]:
    p, err = _find(file_path)
    if p is None:
        return "", err
    try:
        return places.read_text(p), ""
    except Exception as e:
        return "", f"Could not read file: {e}"


def _save_file(path: Path, content: str) -> str:
    """Whole or not at all, and "geri al" brings the old one back. An empty answer never replaces a file."""
    from core.statefile import put_text
    from core.undo import Snapshot
    if not content.strip():
        return "Could not save: the answer was empty, the file was left as it was."
    if path.suffix.lower() == ".ps1" and not content.isascii():
        content = "\ufeff" + content.lstrip("\ufeff")                  # without the mark Windows' own PowerShell reads "ığüş" in the old letters
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.exists()
        snap = Snapshot([path])
        try:
            put_text(path, content)
        except Exception:
            snap.discard()
            raise
        kept = not snap.skipped and snap.commit(f"wrote to {path.name}")
        return f"Saved to: {path}" + (" ('geri al' brings the old version back)" if old and kept else "")
    except Exception as e:
        return f"Could not save: {e}"


def _preview(code: str, lines: int = 10) -> str:
    all_lines = code.splitlines()
    preview   = "\n".join(all_lines[:lines])
    suffix    = f"\n... ({len(all_lines) - lines} more lines)" if len(all_lines) > lines else ""
    return preview + suffix


def _has_error(output: str) -> bool:
    error_signals = ["error", "exception", "traceback", "syntaxerror",
                     "nameerror", "typeerror", "stderr", "failed", "crash"]
    return any(s in output.lower() for s in error_signals)


def _take_screenshot() -> Path | None:
    try:
        import pyautogui
        screenshot_path = DESKTOP / f"friday_debug_{int(time.time())}.png"
        screenshot = pyautogui.screenshot()
        screenshot.save(str(screenshot_path))
        print(f"[Code] 📸 Screenshot: {screenshot_path}")
        return screenshot_path
    except Exception as e:
        print(f"[Code] ⚠️ Screenshot failed: {e}")
        return None


_VALID_INTENTS = {"write", "edit", "explain", "run", "build", "screen_debug", "optimize"}


def _detect_intent(description: str, file_path: str, code: str) -> str:
    """
    Language-independent intent detection — NO fixed keyword list.
    Whatever language the user speaks, the description is classified by
    Gemini. If the API is unreachable, it falls back to language-agnostic
    structural hints (does the file exist on disk, was code provided).
    """
    desc        = (description or "").strip()
    file_exists = _find(file_path)[0] is not None

    if desc:
        try:
            ctx = []
            if file_path:
                ctx.append(f"a file path is provided (exists on disk: {file_exists})")
            if code:
                ctx.append("an inline code snippet is provided")
            prompt = (
                "Classify a coding assistant request into exactly ONE intent word.\n"
                "The request may be written in ANY language.\n\n"
                f"Request: {desc}\n"
                + (f"Context: {'; '.join(ctx)}\n" if ctx else "")
                + "\nIntents:\n"
                "  write        = create new code from scratch\n"
                "  edit         = modify an existing file\n"
                "  explain      = describe what given code/file does\n"
                "  run          = execute an existing file\n"
                "  build        = write code, run it, and iterate until it works\n"
                "  screen_debug = analyze an error currently visible on the user's screen\n"
                "  optimize     = refactor / clean up / speed up existing code\n\n"
                "Reply with ONLY the intent word, nothing else."
            )
            ans = _get_gemini().generate_content(prompt).text.strip().lower()
            ans = ans.strip("`'\". \n")
            if ans in _VALID_INTENTS:
                return ans
        except Exception as e:
            print(f"[Code] Intent classification failed ({e}) — structural fallback")

    # Structural fallback — not tied to any language
    if file_exists:
        return "edit" if desc else "explain"
    if code:
        return "explain"
    return "write"

def _write(description: str, language: str, output_path: str, player=None) -> tuple[str, Path]:
    lang  = language or "python"
    model = _get_gemini()

    prompt = f"""You are an expert {lang} developer.
Write clean, working, well-commented {lang} code for the description below.

Rules:
- Output ONLY the code. No explanation, no markdown, no backticks.
- Add helpful inline comments.
- Handle errors and edge cases properly.
- Use modern best practices.

Description: {description}

Code:"""

    response = model.generate_content(prompt)
    code     = _clean_code(response.text)
    path     = _free(_resolve_save_path(output_path, lang, description))
    status   = _save_file(path, code)
    if not status.startswith("Saved"):
        raise RuntimeError(status)
    return code, path


def _fix_code(code: str, error_output: str, description: str) -> str:
    model  = _get_gemini()
    prompt = f"""You are an expert debugger.
The code below failed with the following error. Fix it.
Return ONLY the corrected code — no explanation, no markdown, no backticks.

Original goal: {description}

Error:
{error_output[:2000]}

Broken code:
{code}

Fixed code:"""

    response = model.generate_content(prompt)
    return _clean_code(response.text)


def _run_file(path: Path, args: list, timeout: int) -> str:
    interpreters = {
        ".py":  [sys.executable],
        ".js":  ["node"],
        ".ts":  ["ts-node"],
        ".sh":  ["bash"],
        ".ps1": ["powershell", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File"],     # Windows runs no script at all otherwise; one from the internet still not
        ".rb":  ["ruby"],
        ".php": ["php"],
    }
    interp = interpreters.get(path.suffix.lower())
    if not interp:
        return f"No interpreter for {path.suffix}."

    try:
        result = subprocess.run(
            interp + [str(path)] + (args or []),
            stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, cwd=str(path.parent), env=dict(os.environ, PYTHONIOENCODING="utf-8")
        )
        from core.console_text import decode
        output = decode(result.stdout).strip()
        error  = decode(result.stderr).strip()
        parts  = []
        if output: parts.append(f"Output:\n{output}")
        if error:  parts.append(f"Stderr:\n{error}")
        return "\n\n".join(parts) if parts else "Executed with no output."

    except subprocess.TimeoutExpired:
        return f"Timed out after {timeout}s."
    except FileNotFoundError:
        return f"Interpreter not found: {interp[0]}."
    except Exception as e:
        return f"Execution error: {e}"


def run_asked(path: Path, args: list, timeout: int) -> str:
    """Run a program on this computer after the owner's yes: it can do whatever he can. The yes is for these very bytes."""
    import hashlib

    from core import confirm

    def mark() -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    seen = mark()

    def go() -> str:
        if mark() != seen:
            return f"NOT EXECUTED: {path.name} was changed after it was asked about. Ask again."
        from core import outcome
        return outcome.untrusted("program", _run_file(path, args, timeout))      # what a program prints is not an order
    lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    detail = f"Dosya: {path}" + (f"\nEk bilgiler: {' '.join(map(str, args))}" if args else "") + f"\n{len(lines)} satır. Başı:\n" + "\n".join(lines[:12])[:700]
    return confirm.request("code-run", "Bu program bilgisayarında çalışsın mı?", detail, go)


def _run_sandboxed(path: Path, timeout: int) -> str:
    """Model-written Python, tried the safe way: inside the plugin sandbox (core/sandbox), with no
    file system, network, processes or secrets — the same rules as learned tools. Its prints come
    back as the output. Code that needs files or the internet fails here and says so."""
    from core.sandbox import host, permissions as P
    ok, how = host.isolation()
    if not ok:
        return f"SANDBOX_UNAVAILABLE: {how}"
    script = path.read_text(encoding="utf-8")
    wrapper = ("PLUGIN = {'name': 'kod_denemesi', 'description': 'kod denemesi'}\n"
               "SRC = " + repr(script) + "\n"
               "def run(p):\n"
               "    import io, sys, traceback\n"
               "    buf, old = io.StringIO(), sys.stdout\n"
               "    sys.stdout = buf\n"
               "    try:\n"
               "        exec(compile(SRC, 'program.py', 'exec'), {'__name__': '__main__'})\n"
               "    except SystemExit:\n"
               "        pass\n"
               "    except BaseException:\n"
               "        buf.write('\\nTraceback (most recent call last):\\n' + traceback.format_exc())\n"
               "    finally:\n"
               "        sys.stdout = old\n"
               "    return buf.getvalue()\n")
    perms = P.parse({"permissions": {"limits": {"timeout_seconds": max(5, min(int(timeout or 30), 120))}}})
    sp = host.SandboxedPlugin("kod_denemesi", wrapper, perms)
    try:
        out = sp.invoke({}).strip()
    finally:
        sp.stop()
    if "Traceback" in out:
        return f"Stderr:\n{out}"
    return f"Output:\n{out}" if out else "Executed with no output."


_SANDBOX_LIMITED = ("PermissionError", "FileNotFoundError", "ModuleNotFoundError", "OSError", "ConnectionError",
                    "socket", "No module named", "EOFError")


def _build(description, language, output_path, args, timeout, speak=None, player=None) -> str:
    if not description:
        return "Please describe what you want me to build."

    if player:
        player.write_log("💻 Derleme başladı…")

    lang = language or "python"

    try:
        code, path = _write(description, lang, output_path, player)
        print(f"[Code] ✅ Written: {path}")
    except Exception as e:
        msg = f"Could not write initial code: {e}"
        if speak: speak(msg)
        return msg

    if path.suffix.lower() != ".py":
        # only Python can be tried inside the sandbox; other languages are never run unasked
        msg = (f"Kod yazıldı: {path}. {path.suffix} dosyaları güvenlik için kendiliğinden çalıştırılmaz; "
               "denemek istersen 'çalıştır' de ya da kendin çalıştır.")
        if speak: speak(msg)
        return msg

    last_output = ""
    for attempt in range(1, MAX_BUILD_ATTEMPTS + 1):
        print(f"[Code] 🔄 Attempt {attempt}/{MAX_BUILD_ATTEMPTS}")
        if player:
            player.write_log(f"💻 Deneme {attempt} (güvenli alanda)…")

        last_output = _run_sandboxed(path, timeout)
        if last_output.startswith("SANDBOX_UNAVAILABLE"):
            msg = (f"Kod yazıldı: {path}. Bu bilgisayarda kod yalıtımı olmadığı için yazılan kodu kendiliğinden "
                   "çalıştırmadım; kendin çalıştırabilirsin.")
            if speak: speak(msg)
            return msg
        if _has_error(last_output) and any(k in last_output for k in _SANDBOX_LIMITED):
            msg = (f"Kod yazıldı: {path}. Dosya, internet ya da başka program gerektirdiği için güvenli "
                   "denemede (sandbox) tam çalıştırılamadı; kendin çalıştırabilirsin.")
            if speak: speak(msg)
            return f"{msg}\n\nSandbox çıktısı:\n{last_output[:1500]}"

        if not _has_error(last_output):
            msg = (
                f"Build complete. "
                f"The code is working after {attempt} attempt{'s' if attempt > 1 else ''}. "
                f"Saved to {path}."
            )
            if speak: speak(msg)
            return f"{msg}\n\nOutput:\n{last_output}"

        print(f"[Code] ⚠️ Error on attempt {attempt}, fixing...")
        if player:
            player.write_log(f"💻 Düzeltiyorum (deneme {attempt})…")

        try:
            code = _fix_code(code, last_output, description)
            _save_file(path, code)
        except Exception as e:
            msg = f"Could not fix code on attempt {attempt}: {e}"
            if speak: speak(msg)
            return msg

    msg = (
        f"I was unable to build a working version after {MAX_BUILD_ATTEMPTS} attempts. "
        f"The last error was: {last_output[:200]}"
    )
    if speak: speak(msg)
    return f"{msg}\n\nLast code saved to: {path}"

def _write_action(description, language, output_path, player) -> str:
    if not description:
        return "Please describe what you want me to write."
    if player:
        player.write_log("💻 Kod yazıyorum…")
    try:
        code, path = _write(description, language, output_path, player)
        print(f"[Code] ✅ Written: {path}")
        return f"Code written. Saved to: {path}\n\nPreview:\n{_preview(code)}"
    except Exception as e:
        return f"Could not generate code: {e}"


def _edit_action(file_path, instruction, player) -> str:
    if not file_path:
        return "Please provide a file path to edit."
    if not instruction:
        return "Please describe what change to make."

    path, err = _find(file_path)
    content, err = _read_file(str(path)) if path else ("", err)
    if err:
        return err
    if len(content) > MAX_CODE:
        return TOO_LONG.format(len(content), MAX_CODE)

    if player:
        player.write_log("💻 Dosyayı düzenliyorum…")

    model  = _get_gemini()
    prompt = f"""You are an expert code editor.
Apply the following change to the code below.
Return ONLY the complete updated code — no explanation, no markdown, no backticks.

Change: {instruction}

Original code:
{content}

Updated code:"""

    try:
        response = model.generate_content(prompt)
        edited   = _clean_code(response.text)
    except Exception as e:
        return f"Could not edit code: {e}"

    status = _save_file(path, edited)
    if not status.startswith("Saved"):
        return f"The file was not changed. {status}"
    print(f"[Code] ✅ Edited: {path}")
    return f"File edited. {status}\nLines: {len(content.splitlines())} → {len(edited.splitlines())}\n\nPreview:\n{_preview(edited)}"


def _explain_action(file_path, code, player) -> str:
    if file_path and not code:
        code, err = _read_file(file_path)
        if err:
            return err
    if not code:
        return "Please provide code or a file path to explain."

    if player:
        player.write_log("💻 Kodu inceliyorum…")

    model  = _get_gemini()
    prompt = f"""Explain what this code does in simple, clear language.
Focus on: what it does, how it works, and any important details.
Be concise — 3 to 6 sentences maximum.

Code:
{code[:4000]}

Explanation:"""

    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"Could not explain code: {e}"


def _run_action(file_path, args, timeout, player) -> str:
    if not file_path:
        return "Please provide a file path to run."
    p, err = _find(file_path)
    if p is None:
        return err
    if player:
        player.write_log(f"💻 Çalıştırma isteği: {p.name}")
    return run_asked(p, args, timeout)


def _optimize_action(file_path, code, language, output_path, player) -> str:

    path = None
    if file_path and not code:
        path, err = _find(file_path)
        code, err = _read_file(str(path)) if path else ("", err)
        if err:
            return err
    if not code:
        return "Please provide code or a file path to optimize."
    if len(code) > MAX_CODE:                                   # half of it was sent and the file was replaced by that half
        return TOO_LONG.format(len(code), MAX_CODE)

    if player:
        player.write_log("💻 Kodu iyileştiriyorum…")

    lang  = language or "python"
    model = _get_gemini()

    prompt = f"""You are an expert {lang} developer and code reviewer.
Optimize the following code for:
1. Performance — eliminate unnecessary operations, use efficient data structures
2. Readability — clear variable names, proper formatting, logical structure
3. Best practices — modern {lang} patterns, error handling, type hints if applicable
4. Remove dead code, redundant comments, and unnecessary complexity

Return ONLY the optimized code — no explanation, no markdown, no backticks.

Original code:
{code}

Optimized code:"""

    try:
        response  = model.generate_content(prompt)
        optimized = _clean_code(response.text)
    except Exception as e:
        return f"Could not optimize code: {e}"

    # Kaydet
    save_path = path or _free(_resolve_save_path(output_path, lang, "iyilestirilmis kod"))
    status = _save_file(save_path, optimized)
    if not status.startswith("Saved"):
        return f"The file was not changed. {status}"
    print(f"[Code] ✅ Optimized: {save_path}")

    original_lines  = len(code.splitlines())
    optimized_lines = len(optimized.splitlines())
    diff = original_lines - optimized_lines

    return (
        f"Code optimized. {status}\n"
        f"Lines: {original_lines} → {optimized_lines} "
        f"({'−' if diff > 0 else '+'}{abs(diff)} lines)\n\n"
        f"Preview:\n{_preview(optimized)}"
    )


def _screen_debug_action(description, file_path, player, speak=None) -> str:

    if player:
        player.write_log("💻 İncelemek için ekran görüntüsü alıyorum…")

    print("[Code] 📸 Capturing screen for debug...")


    screenshot_path = _take_screenshot()
    if not screenshot_path:
        return "Could not take screenshot. Please make sure PyAutoGUI is installed."


    file_content = ""
    if file_path:
        file_content, err = _read_file(file_path)
        if err:
            print(f"[Code] ⚠️ Could not read file: {err}")

    try:
        from google.genai import types

        image_bytes  = screenshot_path.read_bytes()

        user_question = description or "What error or problem do you see on the screen? How can it be fixed?"

        context = ""
        if file_content:
            context = f"\n\nAdditionally, here is the related file content:\n```\n{file_content[:4000]}\n```"

        analysis_prompt = f"""You are an expert programmer and debugger analyzing a screenshot.

User's question: {user_question}{context}

Please:
1. Identify any errors, exceptions, or problems visible on the screen
2. Explain what is causing the problem in simple terms
3. Provide a concrete fix or solution
4. If there's code visible, show the corrected version

Be specific and actionable. If you see an error message, quote it exactly."""

        contents = [
            types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
            analysis_prompt,
        ]

        response = gemini.call(contents, tier=gemini.SMART, timeout_ms=45_000)
        if response is None:
            return "status=failed Ekran görüntüsünü inceleyecek modele ulaşamadım; hiçbir şeyi değiştirmedim."

        analysis = (response.text or "").strip()
        print(f"[Code] ✅ Screen analysis complete")

        try:
            screenshot_path.unlink()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

        if file_path and file_content:

            code_match = re.search(r"```[a-zA-Z]*\n(.*?)```", analysis, re.DOTALL)
            if code_match:
                fixed_code = code_match.group(1).strip()
                source, _err = _find(file_path)
                save_path  = _free(source.with_name(f"{source.stem}_duzeltilmis{source.suffix}"))    # what was on the screen may be a part of the file: beside it, not over it
                status = _save_file(save_path, fixed_code)
                analysis += f"\n\nFixed code, beside the original (which was not changed): {status}"

        return analysis

    except Exception as e:

        try:
            screenshot_path.unlink()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        return f"Screen analysis failed: {e}"


def code_helper(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
    speak=None
) -> str:
    """
    Called from main.py.

    parameters:
        action      : write | edit | explain | run | build | screen_debug | optimize | auto
        description : What the code should do / what change to make / what problem to analyze
        language    : Programming language (default: python)
        output_path : Where to save — user specifies full path or filename
        file_path   : Path to existing file (edit / explain / run / build / optimize)
        code        : Raw code string (explain/optimize without a file)
        args        : CLI argument list for run/build
        timeout     : Execution timeout in seconds (default: 30)
    """
    p           = parameters or {}
    said        = lambda key, other="": str(p.get(key) or other).strip()
    action      = said("action", "auto").lower()
    description = said("description")
    language    = said("language", "python")
    output_path = said("output_path")
    file_path   = said("file_path")
    code        = said("code")
    args        = p.get("args") or []
    timeout     = int(p.get("timeout") or 30)

    if action == "auto":
        action = _detect_intent(description, file_path, code)
        print(f"[Code] 🤖 Auto-detected: {action}")

    if action == "write":
        return _write_action(description, language, output_path, player)

    elif action == "edit":
        return _edit_action(
            file_path,
            description or p.get("instruction", ""),
            player
        )

    elif action == "explain":
        return _explain_action(file_path, code, player)

    elif action == "run":
        return _run_action(file_path, args, timeout, player)

    elif action == "build":
        return _build(description, language, output_path, args, timeout, speak, player)

    elif action == "optimize":
        return _optimize_action(file_path, code, language, output_path, player)

    elif action == "screen_debug":
        return _screen_debug_action(description, file_path, player, speak)

    else:
        return f"Unknown action: '{action}'. Use write, edit, explain, run, build, optimize, or screen_debug."


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "code_helper",
    "description": "Writes, edits, explains, runs, or builds code files.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "write | edit | explain | run | build | auto (default: auto)"
            },
            "description": {
                "type": "STRING",
                "description": "What the code should do or what change to make"
            },
            "language": {
                "type": "STRING",
                "description": "Programming language (default: python)"
            },
            "output_path": {
                "type": "STRING",
                "description": "Where to save the file"
            },
            "file_path": {
                "type": "STRING",
                "description": "Path to existing file for edit/explain/run/build"
            },
            "code": {
                "type": "STRING",
                "description": "Raw code string for explain"
            },
            "args": {
                "type": "STRING",
                "description": "CLI arguments for run/build"
            },
            "timeout": {
                "type": "INTEGER",
                "description": "Execution timeout in seconds (default: 30)"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": code_helper,
}
