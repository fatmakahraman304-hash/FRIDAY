"""FRIDAY'ın kendi testleri, sistem denetiminin içinde.

FRIDAY ships with 2,000+ automatic tests (tests/). The system audit runs all of them, so a small mistake —
a picture lost on the way to a model, a debug line in the chat, a settings hint naming a page that does not
exist — shows up in the audit with the test's name instead of in front of the user.

They never run in the user's own folder:
    • a local `git clone` of the installed FRIDAY goes into a throw-away folder: the same code, the git
      history the update tests need, and none of the user's keys, memory or settings (those are git-ignored);
    • HOME / USERPROFILE / APPDATA point into that folder, so no test can touch the user's own files;
    • TMP / TEMP point to a folder of their own, so test leftovers go nowhere else;
    • Qt runs off-screen, so no test window flashes up;
    • the folder is deleted afterwards.
"""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
GUARD = "FRIDAY_SELF_TEST"                  # set inside the run: the audit's own tests never start it again
_IGNORE = shutil.ignore_patterns(".git", "__pycache__", "api_keys.json*", "certs", "whatsapp_web", "token*.json",
                                 "client_secret*.json", "*credentials*.json", "long_term.json*", "routines.json*",
                                 "tasks", "*.db", "*.db-*", "*.log", "night_shift_report.*")


def _copy(dest: Path) -> str:
    """The installed FRIDAY, without the user's data. Returns how it was copied."""
    git = shutil.which("git")
    if git and (ROOT / ".git").exists():
        r = subprocess.run([git, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.longpaths=true", "clone",
                            "--quiet", "--local", "--no-hardlinks", str(ROOT), str(dest)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, **_HIDE)
        if r.returncode == 0 and (dest / "tests").is_dir():
            return "git"
        shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT, dest, ignore=_IGNORE)
    return "kopya"


def _reasons(output: str) -> dict:
    """{test label: the last line of its traceback} — why each test broke."""
    out = {}
    blocks = re.split(r"^={50,}\s*$", output, flags=re.M)
    for block in blocks:
        m = re.search(r"^(FAIL|ERROR): (\S+) \(([\w.]+)\)", block, re.M)
        if not m:
            continue
        name, where = m.group(2), m.group(3)
        full = where if where.endswith("." + name) else f"{where}.{name}"
        label = full[len("tests."):] if full.startswith("tests.") else full
        body = block[m.end():]
        stop = re.search(r"^-{50,}\s*$\n(?:Ran |\Z)", body, re.M)
        lines = [ln.strip() for ln in (body[:stop.start()] if stop else body).splitlines()
                 if ln.strip() and not set(ln.strip()) <= set("-=")]
        why = next((ln for ln in reversed(lines) if re.match(r"[\w.]+(Error|Exception|Exit|Failure)\b|AssertionError",
                                                             ln)), lines[-1] if lines else "")
        out[label] = why[:240]
    return out


def console_python(exe: str | None = None) -> str:
    """The console Python beside the one FRIDAY runs on. FRIDAY runs on pythonw.exe (no console, no stdin):
    tests started from it could not run console programs (git → "WinError 50 İstek desteklenmiyor") and
    a test's own `pythonw app.py` printed nothing — 29 tests broke on the user's laptop for that alone.
    python.exe with CREATE_NO_WINDOW still shows no window."""
    exe = Path(exe or sys.executable)
    if exe.name.lower() == "pythonw.exe":
        twin = exe.with_name("python.exe")
        if twin.is_file():
            return str(twin)
    return str(exe)


def parse(output: str) -> dict:
    """unittest's summary → counts, the tests that broke and why, grouped by cause."""
    ran = re.findall(r"^Ran (\d+) tests? in ([\d.]+)s", output, re.M)
    failed = re.findall(r"^(FAIL|ERROR): (\S+) \(([\w.]+)\)", output, re.M)
    skipped = re.search(r"skipped=(\d+)", output)
    reasons = _reasons(output)
    names, seen = [], set()
    for kind, name, where in failed:
        full = where if where.endswith("." + name) else f"{where}.{name}"     # 3.11+: module.Class.test
        label = full[len("tests."):] if full.startswith("tests.") else full
        if label in seen:
            continue
        seen.add(label)
        names.append(("hata" if kind == "ERROR" else "başarısız", label))
    causes: dict = {}
    for _kind, label in names:
        why = re.sub(r"(/|\\)[^ '\"]*(tmp|Temp|friday-testler)[^ '\"]*", "<geçici>", reasons.get(label, "?"))
        causes.setdefault(why, []).append(label)
    return {"ran": int(ran[-1][0]) if ran else 0, "seconds": float(ran[-1][1]) if ran else 0.0,
            "broken": names, "skipped": int(skipped.group(1)) if skipped else 0, "reasons": reasons,
            "causes": sorted(causes.items(), key=lambda kv: -len(kv[1])),
            "ok": bool(ran) and not names and re.search(r"^OK\b", output, re.M) is not None}


def log_path() -> Path:
    return Path.home() / "FRIDAY" / "denetim" / "testler-son.log"


ONE_JOB = 600.0                              # seconds one process may take: a stuck test must not use up everybody's time
BATCH = 6                                    # test files per process: few starts, and a stuck one holds up little
MOST_WORKERS = 2
IN_THE_AUDIT = ("test_trials", "test_feature_catalog")      # they run every trial again, which the audit does in rows of its own
LONGEST = ("test_trials", "test_feature_catalog", "test_ui_tour", "test_video_studio", "test_web_hardening", "test_smart_home", "test_talk_over",
           "test_assistant_eight", "test_whatsapp_call", "test_smart_web_browser", "test_arch_doors", "test_arch_modern", "test_arch_levels", "test_arch_campus")


def _workers() -> int:
    """Side by side on a big computer, one after the other on a small one (Blender and Chrome want room too)."""
    try:
        import psutil
        battery = psutil.sensors_battery()
    except Exception as exc:                                   # noqa: BLE001 - a computer that does not say
        from core.swallowed import note
        note(exc)
        battery = None
    if battery is not None and not battery.power_plugged:      # it runs slower there, and the owner sits in front of it
        return 1
    return max(1, min(MOST_WORKERS, (os.cpu_count() or 1) // 4))


def _place(work: Path, name: str, source: Path | None) -> tuple[Path, dict, str]:
    """One worker's own FRIDAY, home and temp folder, so that two test files running at once never meet."""
    spot = work / name
    repo, home, temp = spot / "friday", spot / "ev", spot / "gecici"     # the temp folder is not inside FRIDAY's copy,
    spot.mkdir()                                                        # as on the user's computer
    how = "kopya"
    if source is None:
        how = _copy(repo)
    else:
        shutil.copytree(source, repo, symlinks=True)
    for sub in ("AppData/Roaming", "AppData/Local", ".config"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    temp.mkdir()
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
               HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "AppData/Roaming"),
               LOCALAPPDATA=str(home / "AppData/Local"), XDG_CONFIG_HOME=str(home / ".config"),
               TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp), **{GUARD: "1"})
    if os.name == "nt":                                  # an unseen window has no letters of its own on Windows
        env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    # git behaves the same on every computer inside the tests: an identity for the test repositories,
    # no CRLF conversion, long Windows paths, no "dubious ownership" refusal in the throw-away folders
    env.update(GIT_AUTHOR_NAME="FRIDAY test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="FRIDAY test", GIT_COMMITTER_EMAIL="test@example.invalid",
               GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT="5",
               GIT_CONFIG_KEY_0="core.autocrlf", GIT_CONFIG_VALUE_0="false",
               GIT_CONFIG_KEY_1="core.longpaths", GIT_CONFIG_VALUE_1="true",
               GIT_CONFIG_KEY_2="safe.directory", GIT_CONFIG_VALUE_2="*",
               GIT_CONFIG_KEY_3="init.defaultBranch", GIT_CONFIG_VALUE_3="main",
               GIT_CONFIG_KEY_4="core.eol", GIT_CONFIG_VALUE_4="lf")
    return repo, env, how


def _blender(env: dict) -> None:
    if os.environ.get("FRIDAY_BLENDER_EXE"):    # keep Blender if the user pointed at it
        env["FRIDAY_BLENDER_EXE"] = os.environ["FRIDAY_BLENDER_EXE"]
    try:                                        # the Blender tests look for `blender` on PATH; on Windows the
        from plugins import blender_studio      # installer does not put it there, so they were all skipped
        exe = Path(blender_studio.executable())
        env["FRIDAY_BLENDER_EXE"] = str(exe)
        env["PATH"] = str(exe.parent) + os.pathsep + env.get("PATH", "")
    except Exception as _no_blender:
        print(f"[Testler] Blender bulunamadı, Blender testleri atlanacak: {_no_blender}")


def _unittest(repo: Path, env: dict, modules: list[str], seconds: float) -> tuple[str, bool]:
    """(output, finished) of these test files in one process."""
    from core import audit_mode
    try:
        proc = audit_mode.child([console_python(), "-m", "unittest", *modules],
                              cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=max(1.0, seconds), **_HIDE)
    except (subprocess.TimeoutExpired, audit_mode.Stopped):
        return "", False
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if not re.search(r"^Ran \d+ tests?", output, re.M):       # the process died: say so in unittest's own words
        output += (f"\n{'=' * 70}\nERROR: {modules[0]} ({modules[0]})\n{'-' * 70}\n"
                   f"ProcessError: çıkış kodu {proc.returncode}: {' '.join(output.split())[-160:]}\n\n{'-' * 70}\nRan 0 tests in 0.000s\n")
    return output, True


def _add(total: dict, part: dict) -> None:
    for key in ("ran", "seconds", "skipped"):
        total[key] += part[key]
    total["broken"] += part["broken"]
    total["reasons"].update(part["reasons"])
    causes = dict(total["causes"])
    for why, labels in part["causes"]:
        causes.setdefault(why, []).extend(labels)
    total["causes"] = sorted(causes.items(), key=lambda kv: -len(kv[1]))


def _jobs(names: list[str], leave_out=()) -> list[list[str]]:
    """The long files on their own and first: started last, one of them would keep the whole run waiting."""
    names = [n for n in names if n not in leave_out]
    alone = [n for n in LONGEST if n in names]
    rest = [n for n in names if n not in alone]
    return [[f"tests.{n}" for n in job] for job in [[n] for n in alone] + [rest[i:i + BATCH] for i in range(0, len(rest), BATCH)]]


def run(timeout: float = 1500.0, leave_out=()) -> dict:
    """Every test of FRIDAY (but the files left out), once, in clean copies, several files at a time. Never raises.

    What ran is counted even when the time is up. A file that breaks is tried once more on its own: beside a
    busy computer and three other processes a test may only have been too slow."""
    if os.environ.get(GUARD):
        return {"skipped_run": True}
    from core import audit_cover
    started = time.monotonic()
    work = Path(tempfile.mkdtemp(prefix="friday-testler-"))
    try:
        first, env, how = _place(work, "1", None)
        _blender(env)
        jobs = _jobs([p.stem for p in sorted((first / "tests").glob("test_*.py"))], leave_out)
        modules = [m for job in jobs for m in job]
        waiting: queue.SimpleQueue = queue.SimpleQueue()
        for job in jobs:
            waiting.put(job)
        workers = min(_workers(), max(1, len(jobs)))
        places = [(first, env)]
        for n in range(2, workers + 1):
            repo, own, _how = _place(work, str(n), first)
            _blender(own)
            places.append((repo, own))
        reach = work / "ulasilan"
        reach.mkdir()
        for _repo, own in places:
            own[audit_cover.REACHED] = str(reach)
        total = {"ran": 0, "seconds": 0.0, "skipped": 0, "broken": [], "reasons": {}, "causes": []}
        lock, outputs, unfinished, again = threading.Lock(), [], [], []

        def left() -> float:
            return timeout - (time.monotonic() - started)

        def work_through(repo, own):
            while True:
                try:
                    job = waiting.get_nowait()
                except queue.Empty:
                    return
                output, done = _unittest(repo, own, job, min(ONE_JOB, left())) if left() > 5 else ("", False)
                part = parse(output)
                with lock:
                    outputs.append(output)
                    if not done:
                        unfinished.extend(job)
                    elif part["broken"]:
                        again.append(job)
                    else:
                        _add(total, part)
        threads = [threading.Thread(target=work_through, args=place, daemon=True) for place in places]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for job in again:                        # alone, one file at a time
            for module in job:
                output, done = _unittest(first, env, [module], min(ONE_JOB, left())) if left() > 5 else ("", False)
                outputs.append(output)
                if done:
                    _add(total, parse(output))
                else:
                    unfinished.append(module)
        output = "\n".join(outputs)
        res = dict(total, how=how, timed_out=bool(unfinished), unfinished=sorted(unfinished), files=len(modules), reached=audit_cover.gathered(reach),
                   ok=bool(total["ran"]) and not total["broken"] and not unfinished,
                   total_seconds=round(time.monotonic() - started, 1), workers=workers,
                   tail="\n".join(output.strip().splitlines()[-40:]))
        try:                                     # the whole run, for the coding agent and for the user
            from core.redact import clean
            log_path().parent.mkdir(parents=True, exist_ok=True)
            log_path().write_text(clean(output), encoding="utf-8")
            res["log"] = str(log_path())
        except OSError as exc:
            print(f"[Testler] Günlük yazılamadı: {exc}")
        return res
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "ran": 0, "broken": [], "ok": False}
    finally:
        shutil.rmtree(work, ignore_errors=True)


_row_lock = threading.Lock()                     # held while the tests run: whoever asks what they reached waits for them
_last: dict = {}


def reached() -> dict[str, list[str]]:
    """{file: the functions the last run started}, after a run that is on now; {} when there was none."""
    with _row_lock:
        return dict(_last.get("reached") or {})


def audit_row():
    """(status, detail, fix) for the system audit."""
    with _row_lock:
        res = run(leave_out=IN_THE_AUDIT)
        _last.clear()
        _last.update(reached=res.get("reached") or {})
    if res.get("skipped_run"):
        return "skip", "Testlerin içindeyken testler yeniden başlatılmaz", ""
    if res.get("error"):
        return "fail", f"Testler başlatılamadı: {res['error']}", "Git kurulu mu? İNDİRİLMESİ GEREKENLER → Git."
    if res.get("timed_out") and not res["broken"]:
        late = res.get("unfinished") or []
        return "warn", (f"{res['ran']} test geçti; {len(late)} test dosyası {res.get('total_seconds', 0):.0f} sn içinde bitmedi"
                        + (f" ({', '.join(m.removeprefix('tests.test_') for m in late[:4])}{'…' if len(late) > 4 else ''})" if late else "")), \
            "Bilgisayar yoğunken uzun sürebilir; denetimi yeniden çalıştır."
    if not res["ran"]:
        return "fail", "Hiç test çalışmadı: " + res.get("tail", "")[-200:], "tests klasörü eksik olabilir; FRIDAY'ı güncelle."
    minutes = res["total_seconds"] / 60
    if res["broken"]:
        parts = []
        for why, labels in res.get("causes", [])[:6]:            # one line per cause: the common one first
            who = ", ".join(labels[:4]) + (f" +{len(labels) - 4}" if len(labels) > 4 else "")
            parts.append(f"{len(labels)} test → «{why}» ({who})")
        rest = len(res.get("causes", [])) - 6
        detail = (f"{res['ran']} testten {len(res['broken'])} tanesi kırık ({minutes:.1f} dk). Nedenleri: "
                  + " | ".join(parts) + (f" | +{rest} başka neden" if rest > 0 else ""))
        return "fail", detail, \
            ("Kod ajanına 'kırık testleri düzelt' de. Tam günlük: " + res["log"]) if res.get("log") else \
            "Kod ajanına 'kırık testleri düzelt' de."
    return "ok", f"{res['ran']} testin hepsi geçti ({res['skipped']} test bu bilgisayarda gereken program olmadığı " \
                 f"için atlandı) · {minutes:.1f} dk · temiz kopyada, senin dosyalarına dokunmadan; denemeler bu denetimin kendi satırlarında", ""
