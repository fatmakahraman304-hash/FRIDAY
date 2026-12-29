"""Kod Ajanı without a window, for scripts and other programs:

    python -m code_chat -p "testleri çalıştır, bozuk olanı düzelt" [--folder PROJE] [--mode plan|edits|full] [--model AD] [--continue] [--json]

The answer goes to the output, the steps to the error stream. Nobody is there to be asked, so what needs a yes is refused, unless --mode full
was given or a rule of the owner allows it; sending to GitHub is refused always. Exit code 0 when the work ended by itself.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path


def main(argv: list[str], brains=None, store: Path | None = None) -> int:
    from code_chat import control, engine, hub
    a = argparse.ArgumentParser(prog="python -m code_chat", description="Kod Ajanı, penceresiz")
    a.add_argument("-p", "--print", dest="request", required=True, metavar="İSTEK", help="ne yapılacağı; - ise standart girdiden okunur")
    a.add_argument("--folder", default=".", help="proje klasörü (varsayılan: bulunduğun yer)")
    a.add_argument("--mode", choices=("plan", "edits", "full"), default="edits")
    a.add_argument("--model", default="", help="modelin adı ya da adının bir parçası")
    a.add_argument("--continue", dest="go_on", action="store_true", help="bu klasördeki son sohbeti sürdür")
    a.add_argument("--json", action="store_true", help="sonucu JSON olarak yaz")
    given = a.parse_args(argv)
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(given.folder).resolve()
    why = engine.refusal(folder) if folder.is_dir() else f"{folder} bir klasör değil."
    if why:
        print(why, file=sys.stderr)
        return 2
    s = hub.for_folder(folder, store, brains) if given.go_on else engine.Session(folder, None, store, brains)
    s.mode = {"plan": engine.PLAN, "edits": engine.EDITS, "full": engine.FULL}[given.mode]
    if given.model:
        names = [b.name for b in (brains() if brains else engine.load_agent().brains())]
        s.model = next((n for n in names if given.model.lower() in n.lower()), "")
        if not s.model:
            print(f"“{given.model}” yok. Olanlar: " + ", ".join(names), file=sys.stderr)
            return 2
    ended, start = threading.Event(), len(s.items)

    def heard(kind, data):
        if kind == "item" and data.get("status") == "ask":
            print(f"  izin verilmedi: {data['tool']} {data.get('target', '')}", file=sys.stderr)
            s.answer(data["id"], "no")
        elif kind == "item" and data["kind"] == "tool" and data.get("status") in ("ok", "fail"):
            print(f"  {'✓' if data['status'] == 'ok' else '✗'} {data['tool']} {str(data.get('target', ''))[:120]}", file=sys.stderr)
        elif kind == "item" and data["kind"] in ("notice", "error"):
            print("  " + data["text"], file=sys.stderr)
    s.on_event = heard
    s.done.append(lambda _s: ended.set())
    request = sys.stdin.read() if given.request == "-" else given.request
    if not s.send(request):
        print("İstek boş.", file=sys.stderr)
        return 2
    try:
        while not ended.wait(0.2):
            pass
    except KeyboardInterrupt:
        s.stop()
        ended.wait(20)
    finally:
        control.stop_jobs()
    mine = s.items[start:]
    bad = next((i["text"] for i in reversed(mine) if i["kind"] == "error"), "")
    end = next((i for i in reversed(mine) if i["kind"] == "end"), {})
    said = next((i["text"] for i in reversed(mine) if i["kind"] == "assistant"), "")
    ok = not bad and not end.get("stopped")
    if given.json:
        print(json.dumps({"ok": ok, "result": said, "error": bad, "session_id": s.id, "model": end.get("brain", ""), "seconds": end.get("secs", 0), "untested": bool(end.get("unproven")),
                          "files": [{k: f[k] for k in ("path", "new", "add", "del")} for f in end.get("files") or []]}, ensure_ascii=False))
    else:
        print(said or bad)
    return 0 if ok else 1
