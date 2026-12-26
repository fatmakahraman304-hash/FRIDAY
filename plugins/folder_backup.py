"""Klasör yedeği: 'villa klasörünü yedekle', 'her gün yedekle', 'dünkü hâlini geri getir', 'hangi yedekler var'."""
from __future__ import annotations

PLUGIN = {
    "name": "folder_backup",
    "description": (
        "Proje klasörünün o anki hâlini tarihli yedek olarak saklar: 'villa klasörünü yedekle' → now; 'her gün yedekle' → daily; 'günlük yedeği bırak' → daily_off; "
        "'hangi yedekler var' → list; 'dünden beri klasörde ne değişti', 'hangi dosya silinmiş' → changes (date); 'dünkü hâlini geri getir', 'silinen planı yedekten çıkar' → restore (date, file). Geri getirme klasörün üstüne yazmaz, yanına koyar. "
        "to: başka disk ya da klasör (USB, OneDrive). Tek bir işlemi geri almak için undo."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "now | daily | daily_off | list | changes | restore"},
        "folder": {"type": "STRING", "description": "Klasörün adı ya da yolu"},
        "to": {"type": "STRING", "description": "now / daily: yedeğin konacağı disk ya da klasör (boş: Belgeler)"},
        "date": {"type": "STRING", "description": "restore / changes: hangi günün hâli, YYYY-AA-GG (boş: en yenisi)"},
        "file": {"type": "STRING", "description": "restore: yalnız bu dosya"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        import threading
        import zipfile
        from datetime import date
        from pathlib import Path

        from core import folder_backup as fb
        from core.deadlines import parse_day
        from core.pdf_tools import size
        from plugins.my_documents import _too_wide
        from plugins.pdf_tools import folder_named
        p = parameters or {}

        def text(key):
            return str(p.get(key) if p.get(key) is not None else "").strip().replace("\x00", "")[:300]
        action = text("action").lower() or "list"
        if action not in ("now", "daily", "daily_off", "list", "changes", "restore"):
            return "now, daily, daily_off, list, changes ya da restore."
        every = fb.watched()
        if action == "list" and not text("folder"):
            lines = [f"{Path(w['folder']).name}: her gün" + (f", son deneme olmadı ({w['failed']})" if w.get("failed") else "")
                     + "".join(f"; son yedek {fb.when(b)}" for b in fb.backups(Path(w["folder"]), Path(w["to"]) if w.get("to") else None)[:1]) for w in every]
            return "\n".join(lines) or "Günlük yedeklenen klasör yok. Bir klasörün yedekleri için adını söyle."
        folder = folder_named(text("folder"))
        if folder is None:                                       # gone, which is when a backup is wanted most
            found = fb.known(text("folder"))
            if len(found) > 1:
                return "Bu adla birden çok klasörün yedeği var: " + ", ".join(str(f) for f in found[:5]) + ". Tam yolunu söyle."
            folder = found[0] if found else None
        if folder is None:
            return "Hangi klasör? Adını ya da yolunu söyle." if not text("folder") else f"'{text('folder')[:80]}' diye bir klasör ya da yedek bulamadım."
        mine = next((w for w in every if Path(w["folder"]) == folder), {})
        if action == "daily_off":
            return f"{folder.name} artık her gün yedeklenmiyor; eldeki yedekler duruyor." if fb.unwatch(folder) else f"{folder.name} zaten günlük yedeklenmiyordu."
        to = None
        if text("to") or mine.get("to"):
            to = Path(text("to") or mine["to"]).expanduser()
            try:
                found = to.is_absolute() and to.is_dir()
            except (OSError, ValueError):
                found = False
            if not found:
                return "Yedeğin konacağı yeri bulamadım; disk takılı mı? Tam yolunu söyle (örneğin E:\\Yedek)."
        if action in ("list", "changes", "restore"):
            items = fb.backups(folder, to)
            if not items:
                return f"{folder.name} için yedek yok."
            if action == "list":
                return f"{folder.name}: {len(items)} yedek.\n" + "\n".join(f"{fb.when(b)} · {size(b.stat().st_size)}{' · günlük' if b.stem.endswith(fb.AUTO) else ''}" for b in items[:15])
            day = parse_day(text("date")) if text("date") else None
            if text("date") and day is None:
                return "Hangi günün hâli? YYYY-AA-GG olarak söyle."
            chosen = fb.choose(items, day.isoformat() if isinstance(day, date) else "")
            if chosen is None:
                return f"O günden önce yedek yok; en eskisi {fb.when(items[-1])}."
            if action == "changes":
                if not folder.is_dir():
                    return f"{folder.name} klasörü artık yok; istersen {fb.when(chosen)} yedeğini geri getireyim."
                try:
                    diff = fb.changes(folder, chosen)
                except fb.BackupError as exc:
                    return f"Karşılaştıramadım: {exc}."
                except (OSError, zipfile.BadZipFile):
                    return f"{fb.when(chosen)} yedeği açılamadı; başka bir günü deneyebilirim."
                rows = [f"{word}: {len(diff[k])} — " + ", ".join(diff[k][:12]) + (f" ve {len(diff[k]) - 12} dosya daha" if len(diff[k]) > 12 else "") for k, word in (("changed", "Değişen"), ("new", "Yeni"), ("gone", "Artık olmayan")) if diff[k]]
                if not rows:
                    return f"{folder.name} klasöründe {fb.when(chosen)} yedeğinden beri değişen bir şey yok."
                said = f"{folder.name}, {fb.when(chosen)} yedeğine göre:\n" + "\n".join(rows)
                if player and hasattr(player, "show_content"):
                    player.show_content("KLASÖRDE DEĞİŞENLER", said)
                return said
            try:
                target, n = fb.restore(folder, chosen, text("file"))
            except fb.BackupError as exc:
                return f"Geri getiremedim: {exc}."
            except (OSError, zipfile.BadZipFile):
                return f"{fb.when(chosen)} yedeği açılamadı; başka bir günü deneyebilirim."
            return f"{fb.when(chosen)} tarihli yedekten {n} dosya çıktı. Şimdiki klasöre dokunmadım; yeri: {target}"
        if not folder.is_dir():
            return f"{folder.name} klasörü artık yok; istersen son yedeğini geri getireyim."
        if _too_wide(folder):
            return "Bütün diski ya da kullanıcı klasörünün tamamını yedeklemem; içinden bir klasör seç."

        def make() -> str:
            got = fb.make(folder, to, stop=stop)
            near = " Yedek aynı diskte: disk bozulursa ikisi birden gider; USB ya da OneDrive klasörü söylersen oraya koyarım." if fb.same_disk(folder, got["path"].parent) and not to else ""
            if got["same"]:
                return f"{folder.name} son yedekten beri değişmemiş ({fb.when(got['path'])}); yenisini yazmadım."
            left = f" Alınamayan {len(got['missed'])} dosya: {', '.join(got['missed'][:5])} (açık ya da buluttadır)." if got["missed"] else ""
            return f"{folder.name} yedeklendi: {got['files']} dosya, {size(got['bytes'])}, geri okunup doğrulandı.{left}{near} Yeri: {got['path']}"
        stop, box, done = threading.Event(), {}, threading.Event()
        if action == "daily":
            fb.watch(folder, to)

        def work():
            from core import jobs
            try:
                with jobs.running(f"{folder.name} yedeği", stop.set):
                    box["said"] = make()
            except fb.BackupError as exc:
                box["said"] = f"Yedek alınamadı: {exc}."
            except Exception as exc:
                print(f"[Yedek] {type(exc).__name__}: {exc}")
                box["said"] = f"Yedek alınamadı ({type(exc).__name__})."
            with lock:
                done.set()
                late = box.get("late")
            if late and player is not None:
                if hasattr(player, "write_log"):
                    player.write_log("SYS: " + box["said"])
                if hasattr(player, "request_say"):
                    player.request_say("[Yedek işi bitti — kullanıcıya bir cümleyle söyle] " + box["said"])
        lock = threading.Lock()
        threading.Thread(target=work, daemon=True, name="friday-backup-now").start()
        done.wait(6)
        with lock:
            box["late"] = not done.is_set()
        head = f"{folder.name} her gün yedeklenecek; son {fb.KEEP_AUTO} günlük yedek tutulur. " if action == "daily" else ""
        return head + ("[STARTED] Büyük bir klasör, yedeği sürüyor; bitince haber veririm." if box["late"] else box["said"])
    except Exception as exc:
        return f"error: yedek: {exc}"
