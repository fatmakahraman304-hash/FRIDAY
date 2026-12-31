"""Trials of the tools that no other trial reached: watched topics, care notes, two windows side by side, transcripts, Blender work."""
from __future__ import annotations

import shutil
import subprocess
import time
import types
import wave
from datetime import datetime, timedelta
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Screen, patch, picture, use


def _until(cond, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.03)
    return bool(cond())


@trial("topics", "sahte haber")
def _topics(_tmp):
    """A followed subject: kept, its new headline told once, the old one not again, money subjects refused, let go when asked."""
    from actions import background_monitor as bm
    news = {"ışık tasarımı": "Yeni müze açıldı", "Αθήνα": "Αρχιτεκτονική"}
    need("Followed" in bm.add_monitor("ışık tasarımı") and "Followed" in bm.add_monitor("Αθήνα") and "Followed" in bm.add_monitor("Москва"), "konu eklenmedi")
    need("Already" in bm.add_monitor("Işık Tasarımı") and "not followed" in bm.add_monitor("kripto haberleri"), "aynı konu iki kez ya da kripto eklendi")
    need(len(bm.list_monitors()) == 3, f"konular karıştı: {bm.list_monitors()}")
    with patch("actions.web_search._ddg_news", lambda t, **_k: [{"title": news[t], "snippet": "", "source": "x"}] if t in news else []):
        first, again = bm.check_all(), bm.check_all()
        need(len(first) == 2 and "Yeni müze" in str(first) and again == [], f"yeni haber bir kez söylenmedi: {first} {again}")
        bm._change(lambda now: [v.update(last_check="2020-01-01") for v in now.values()])
        need(bm.check_all() == [], "ertesi gün aynı haberi yeniden söyledi")
    need("Stopped" in bm.remove_monitor("IŞIK TASARIMI") and len(bm.list_monitors()) == 2 and "Not among" in bm.remove_monitor("yok böyle"), "konu bırakılmadı")
    return True, "3 konu izlendi, yeni haber bir kez söylendi, bırakılan konu çıktı"


@trial("care")
def _care(_tmp):
    """The remark after hours of work: once, only when wanted, after the hours the owner chose."""
    from core import vigil
    need("off" in use("care_notes", {"action": "off"}) and "off" in use("care_notes", {"action": "status"}), "kapanmadı")
    wall, watch = datetime(2026, 5, 4, 14, 0), vigil.Vigil()

    def hours(n):
        for m in range(0, int(n * 60), 5):
            note = watch.due(m * 60.0, wall + timedelta(minutes=m), 10.0, 9e9)
            if note:
                return m, note
        return None
    need(hours(6) is None, "kapalıyken mola hatırlattı")
    need("2 h" in use("care_notes", {"action": "set", "hours": 2, "late_night": False}), "saat ayarlanmadı")
    watch = vigil.Vigil()
    got = hours(6)
    need(got and got[0] == 120 and got[1]["kind"] == "stretch", f"2 saatte söylemedi: {got}")
    watch.mark(got[1], got[0] * 60.0, wall)
    need(watch.due(300 * 60.0 - 170 * 60, wall, 10.0, 9e9) is None and "2 h" in vigil.instruction(got[1]), "aynı çalışmada ikinci kez söyleyecekti")
    need("on" in use("care_notes", {"action": "on"}), "açılmadı")
    return True, "kapalıyken sustu, seçilen 2 saatte bir kez söyledi"


@trial("two_windows", "sahte pencereler")
def _two(_tmp):
    """Design mode puts two open programs on two screens; game mode closes only what was named; the result is told either way."""
    from plugins import workspace_mode as wm
    screen, closed, placed = Screen(), [], []
    with patch.object(wm.sys, "platform", "win32"), patch.object(wm, "arrange", lambda a, b: placed.append((a, b)) or f"{a} ana ekrana"), \
            patch.object(wm, "_visible", lambda n: [types.SimpleNamespace(pid=1, name=n)] if n == "steam.exe" else []), \
            patch("core.appidentity.request_close", lambda e: closed.append(e.name) or (True, "")):
        use("workspace_mode", {"mode": "design", "main_app": "blender.exe", "reference_app": "firefox.exe"}, screen)
        need(_until(lambda: "ana ekrana" in str(screen.logs)) and placed == [("blender.exe", "firefox.exe")], f"pencereler yerleşmedi: {placed}")
        use("workspace_mode", {"mode": "game", "close_apps": ["steam.exe", "yok.exe"]}, screen)
        need(_until(lambda: "bulunamadı" in str(screen.logs)) and closed == ["steam.exe"], f"yanlış pencere: {closed}")
        n = len(closed)
        use("workspace_mode", {"mode": "game"}, screen)
        time.sleep(0.2)
        need(len(closed) == n, "adı söylenmeden pencere kapattı")
    return True, "iki program iki ekrana gitti; yalnız adı söylenen kapandı, bulunamayan söylendi"


@trial("transcripts", "sahte model")
def _transcripts(tmp):
    """A recording and a video become text beside the file; silence is not saved as a transcript."""
    sound = tmp / "toplanti.wav"
    with wave.open(str(sound), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((b"\x00\x20" * 20 + b"\x00\xe0" * 20) * 800)     # a tone: a silent file is not even sent to the model
    said = ["Avluyu büyütelim."]
    with patch("core.gemini.call", lambda *_a, **_k: types.SimpleNamespace(text=said[0])):
        out = use("file_processor", {"file_path": str(sound), "action": "transcribe"})
        made = [p for p in tmp.glob("*.txt") if "Avluyu" in p.read_text(encoding="utf-8")]
        need(len(made) == 1 and "saved" in out, f"yazıya dökülmedi: {out}")
        said[0] = ""
        need("no speech" in use("file_processor", {"file_path": str(sound), "action": "transcribe"}) and len(list(tmp.glob("*.txt"))) == 1, "sessiz kaydı 'yazdım' diye kaydetti")
        said[0] = "Videodaki söz."
        if not shutil.which("ffmpeg"):
            return True, "ses kaydı yazıya döküldü; sessiz kayıt için 'söz yok' dedi (video: ffmpeg yok)"
        film = tmp / "gezi.mp4"
        subprocess.run(["ffmpeg", "-v", "quiet", "-f", "lavfi", "-i", "color=s=64x64:d=1", "-i", str(sound), "-shortest", "-y", str(film)], stdin=subprocess.DEVNULL, timeout=60)
        need(film.is_file(), "deneme videosu yapılamadı")
        # A long recording goes in pieces, each under its own time; the one the model could not do is named, not passed over.
        from core import media
        calls = []

        def model(*_a, **_k):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError("503")
            return types.SimpleNamespace(text=f"Bölüm {len(calls)}")
        with patch("core.gemini.call", model), patch.object(media, "PIECE", 0.6):
            out = use("file_processor", {"file_path": str(sound), "action": "transcribe"})
        text = sorted(tmp.glob("toplanti*.txt"), key=lambda p: p.stat().st_mtime)[-1].read_text(encoding="utf-8")
        need(len(calls) == 3 and "Bölüm 3" in text and "dökülemedi" in text and "NOT complete" in out, f"uzun kayıt: {len(calls)} parça, {out[:200]}")
        hush = tmp / "sessiz.wav"
        with wave.open(str(hush), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * 16000)
        said[0] = "Uydurulmuş söz."
        need("no speech" in use("file_processor", {"file_path": str(hush), "action": "transcribe"}), "sessiz kayıttan söz çıkardı")
        said[0] = "Videodaki söz."
        use("file_processor", {"file_path": str(film), "action": "transcribe"})
        need(any("Videodaki" in p.read_text(encoding="utf-8") for p in tmp.glob("gezi*.txt")), "videonun yazısı yanına konmadı")
    return True, "ses ve video yazıya döküldü; uzun kayıt parça parça, olmayan bölümü söyleyerek; sessiz kayıt için 'söz yok' dedi"


@trial("blender_make", "sahte Blender programı ve model")
def _blender(tmp):
    """New scene, a change to it, a written script: all in the same project, how it was is kept, a failed one leaves nothing behind."""
    from plugins import _blender_brain as brain, _blender_live as live, blender_studio as bs
    asked, screen, broken = [], Screen(), []

    def invoke(_b, _source, folder, mode, *_a, **_k):
        if mode == "render":
            picture(Path(folder) / "render.png")
        return {"objects": [["Masa", "MESH"]], "count": 1, "camera": "Kamera", "version": "5.0"}

    def write(request, *_a, **_k):
        if broken:
            raise RuntimeError("betik olmadı")
        asked.append(request)
        (max(bs.ROOT.glob("proje-*"), key=lambda p: p.stat().st_mtime_ns) / "scene.blend").write_bytes(b"BLENDER " + request.encode())
        return "kod", 1
    with patch.object(bs, "ROOT", tmp / "B"), patch.object(bs, "executable", lambda: "blender"), patch.object(bs, "invoke", invoke), patch.object(bs, "ensure_live", lambda *_a, **_k: None), patch.object(bs, "_watch", lambda *_a: False), \
            patch.object(live, "available", lambda *_a, **_k: False), patch.object(brain, "run_with_fixes", write), patch.object(bs, "brain_is_building", lambda _r: False), \
            patch.object(bs, "make_it_match", lambda _b, _s, _f, out, _r: out), patch.object(bs, "refine", lambda _b, _f, out, _r, **_k: (out, 8.0)), \
            patch.object(bs, "views_sheet", lambda *_a: (None, None)):
        def go(action, request):
            said = use("blender_studio", {"action": action, "request": request}, screen)
            need(_until(lambda: not bs._lock.locked(), 30), f"{action} bitmedi: {said}")
            return bs._status
        need("hazır" in go("new", "ahşap masa modelle"), f"yeni sahne: {bs._status}")
        first = (bs.ROOT / "latest.txt").read_text(encoding="utf-8")
        was = (bs.ROOT / first / "scene.blend").read_bytes()
        need("Aynı projenin" in go("edit", "masayı büyüt") and "Change ONLY" in asked[-1], f"değişiklik: {bs._status}")
        second = (bs.ROOT / "latest.txt").read_text(encoding="utf-8")
        need(first == second and len(list(bs.ROOT.glob("proje-*"))) == 1, "değişiklik aynı projeye değil yeni bir projeye yapıldı")
        need(was in [p.read_bytes() for p in (bs.ROOT / first).glob("onceki/*/scene.blend")], "değişiklikten önceki hâl saklanmadı")
        need("Aynı projenin" in go("script", "masaya kamera ekle"), f"betik: {bs._status}")
        now, before = (bs.ROOT / "latest.txt").read_text(encoding="utf-8"), len(list(bs.ROOT.glob("proje-*")))
        broken.append(1)
        told = go("new", "sandalye modelle")
        need("hazır" not in bs._status and (bs.ROOT / "latest.txt").read_text(encoding="utf-8") == now and len(list(bs.ROOT.glob("proje-*"))) == before, f"olmayan iş 'hazır' dendi ya da yarım kaldı: {told[:150]} {broken} {asked[-1][:80]} {before}→{len(list(bs.ROOT.glob('proje-*')))}")
    return True, "yeni sahne, değişiklik ve betik aynı projede, önceki hâli saklı; olmayan iş iz bırakmadı"
