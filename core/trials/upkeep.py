"""Trials of what keeps FRIDAY herself whole: the memory's copies, a version that does not open, a file and a link that lie."""
from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from datetime import date, timedelta
from pathlib import Path

from core.trials import need
from core.trials._kit import Mock, approve, patch, use
from core.trials.deep import trial


@trial("memory_care", "geçici hafıza")
def _memory(tmp):
    """A wrong correction comes back, by itself or with the whole day; what was forgotten on purpose never does."""
    from memory import memory_copies as mc
    from memory import memory_manager as mm
    box = Path(tmp) / "hafıza"
    box.mkdir()
    with patch.object(mm, "MEMORY_PATH", box / "long_term.json"), patch.object(mm, "BACKUP_PATH", box / "long_term.json.bak"), \
            patch.object(mm, "ARCHIVE_PATH", box / "arsiv.json"), patch.object(mm, "_LEGACY_MEMORY_PATH", box / "yok.json"):
        mm.update_memory({"identity": {"city": {"value": "Izmir"}}, "preferences": {"favorite_color": {"value": "lacivert"}}, "notes": {"secret_plan": {"value": "gizli kasa"}}})
        need(not mc.days(), "boş hafızayı yedekledi")
        mm.update_memory({"identity": {"city": {"value": "Ankara"}}})
        today = date.today()
        need(f"{today.day} " in use("memory_care", {"action": "copies"}), "yedeğin gününü söylemedi")
        need(mc.days() == [today.isoformat()] and mm._entry_value(mc.load(today.isoformat())["identity"]["city"]) == "Izmir", "günün yedeği yok ya da yeni değeri tutuyor")
        said = use("memory_care", {"action": "undo", "fact": "city"})
        need("'Izmir'" in said and mm.load_memory()["identity"]["city"]["value"] == "Izmir", f"eski değere dönmedi: {said}")
        mm.update_memory({"identity": {"city": {"value": "Bursa"}}, "preferences": {"favorite_color": {"value": "mor"}}, "projects": {"villa": {"value": "yeni villa"}}})
        mm.forget("secret_plan", "notes")
        need(all("gizli kasa" not in p.read_text("utf-8") for p in box.rglob("*.json*")), "unutulan bilgi bir kopyada duruyor")
        with approve() as asked:
            said = use("memory_care", {"action": "restore", "day": "dün"})
        now = mm.load_memory()
        need(asked and "Bursa → Izmir" in asked[0][1], f"sormadan ya da göstermeden döndürdü: {asked}")
        need(now["identity"]["city"]["value"] == "Izmir" and now["preferences"]["favorite_color"]["value"] == "lacivert" and "villa" in now["projects"] and "villa" in said, f"yanlış döndü: {said}")
        need("secret_plan" not in now["notes"], "unutulanı geri getirdi")
        with approve(False):
            mm.update_memory({"identity": {"city": {"value": "Van"}}})
            use("memory_care", {"action": "restore", "day": "bugün"})
        need(mm.load_memory()["identity"]["city"]["value"] == "Van", "hayır denince de döndürdü")
        need("yedeği yok" in use("memory_care", {"action": "restore", "day": (today + timedelta(days=9)).isoformat()}), "olmayan günü var sandı")
        need("lacivert" in mm.search_memory("lacivrt"), "bir harfi eksik adı bulamadı")
        store = mm.load_memory()
        store["notes"]["current_city"] = {"value": "Muş", "updated": "2026-01-01T00:00:00Z"}
        mm.save_memory(store)
        said = use("memory_care", {"action": "doubles"})
        need("çelişiyor" in said and "Muş" in said and "Van" in said, f"çelişkiyi görmedi: {said}")
        need("city = Van" in use("memory_care", {"action": "recent"}) and "Muş" not in use("memory_care", {"action": "recent", "days": 1}), "son öğrenilenler yanlış")
    return True, "yanlış düzeltmeyi geri aldı, hafızayı sorup dünkü hâline döndürdü, unutulanı hiçbir kopyada bırakmadı, çelişkiyi ve yanlış yazılan adı buldu"


def _repo(root: Path):
    def git(*a):
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    root.mkdir()
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    git("config", "core.autocrlf", "false")
    (root / ".gitignore").write_text(".aether-update*\n", encoding="utf-8")
    (root / "requirements.txt").write_text("a==1\n", encoding="utf-8")
    shas = []
    for text in ("eski", "bozuk"):
        (root / "main.py").write_text(text, encoding="utf-8")
        (root / "not.txt").write_text("depodaki", encoding="utf-8")
        git("add", ".")
        git("commit", "-qm", text)
        shas.append(git("rev-parse", "HEAD"))
    return git, shas


@trial("version_back", "geçici bir FRIDAY kopyası")
def _version(tmp):
    """The first start after a broken update dies, the second too: the third one runs the version before it."""
    from core import app_updater as u
    from core import boot_watch as bw
    if not shutil.which("git"):
        return None, "git yok; bu kurulum ZIP ile güncellenir"
    root = Path(tmp) / "friday"
    git, (old, new) = _repo(root)
    boot = Path(tmp) / "acilis.json"
    with patch.object(bw, "_boot_path", lambda _r: boot), patch.object(bw, "SAFE", False), patch.object(u, "ROOT", root):
        need("kayıtlı bir güncelleme yok" in use("self_update", {"action": "history"}), "olmayan geçmişi anlattı")
        bw.updated(root, old, new)
        (root / "not.txt").write_text("benim notum", encoding="utf-8")
        need(not bw.opening(root) and not bw.opening(root), "ilk çöküşte geri döndü")
        need(bw.opening(root), "iki çöküşten sonra geri dönmedi")
        need(git("rev-parse", "HEAD") == old and (root / "main.py").read_text("utf-8") == "eski", "önceki sürüm yerinde değil")
        need((root / "not.txt").read_text("utf-8") == "benim notum", "kullanıcının dosyasını ezdi")
        need(new in git("branch", "--format=%(objectname)", "--list", "aether-backup/*"), "bırakılan sürüm yedeklenmedi")
        need(bw.went_back(root, new) and not (root / ".aether-update.lock").exists(), "bozuk sürüm yeniden önerilebilir")
        need("kendim döndüm" in bw.take_note(root) and not bw.take_note(root), "ne yaptığını bir kez söylemedi")
        need("geri alındı" in use("self_update", {"action": "history"}) and "önceki sürüm yok" in use("self_update", {"action": "back"}, Mock()), "iki kez geri dönüyor")
        # nothing to go back to: a safe opening, and a normal one after she has stayed
        need(not bw.opening(root) and not bw.opening(root) and not bw.SAFE, "bir çöküşte güvenli açıldı")
        need(not bw.opening(root) and bw.SAFE, "güvenli açılış yok")
        bw.stayed(root)
        bw.SAFE = False
        need(not bw.opening(root) and not bw.SAFE, "sağlam açılıştan sonra da güvenli açıldı")
        git("checkout", "--", "not.txt")
        git("merge", "-q", "--ff-only", new)
        bw.updated(root, old, new)
        bw.stayed(root)
        need("sorunsuz" in use("self_update", {"action": "history"}), "çalışan sürümü denenmemiş saydı")
        scr = Mock()
        with approve(False):
            use("self_update", {"action": "back"}, scr)
        need(not scr.go_back_a_version.called, "hayır denince de döndü")
        with approve():
            use("self_update", {"action": "back"}, scr)
        need(scr.go_back_a_version.called, "pencereye iletmedi")
        (root / "main.py").write_text("benim değişikliğim", encoding="utf-8")
        try:
            u.roll_back(root)
            need(False, "kullanıcının değiştirdiği dosyayı ezdi")
        except RuntimeError as exc:
            need("korunuyor" in str(exc) and git("rev-parse", "HEAD") == new and (root / "main.py").read_text("utf-8") == "benim değişikliğim", f"yarım bıraktı: {exc}")
    return True, "iki kez çöken sürümden kendiliğinden öncekine döndü, kullanıcının dosyasını korudu, dönülecek yer yokken güvenli açıldı"


@trial("file_trust", "zararsız sahte dosyalar ve adresler")
def _trust(tmp):
    from core import file_trust as ft
    from core import pc_security as ps
    box = Path(tmp) / "inenler"
    box.mkdir()
    with patch("actions.file_controller._SAFE_ROOTS", [Path(tmp)]), patch.object(ft, "signature", lambda _p: ("NotSigned", "")), patch.object(ft, "scan", lambda _p: False):
        def check(name, data):
            (box / name).write_bytes(data)
            return use("pc_security", {"action": "file_check", "file": str(box / name)})
        said = check("Vaziyet planı.pdf.exe", b"MZ" + b"\0" * 60)
        need("AÇMA" in said and "çalışan bir dosya" in said, f"çift uzantıyı görmedi: {said}")
        need("AÇMA" in check("fatura.pdf", b"MZ" + b"\0" * 60), "PDF adlı programı görmedi")
        need("şüpheli bir şey görmedim" in check("kat planı.pdf", b"%PDF-1.7 x"), "sağlam PDF'ye şüpheli dedi")
        need("AÇMA" in check("resim\u202egnp.exe", b"MZ" + b"\0" * 60), "ters yazılmış adı görmedi")
        with zipfile.ZipFile(box / "proje.zip", "w") as z:
            z.writestr("cizimler/plan.dwg", "x")
            z.writestr("cizimler/kurulum.exe", "x")
        need("kurulum.exe" in use("pc_security", {"action": "file_check", "file": str(box / "proje.zip")}), "arşivdeki programı görmedi")
        with patch.object(ft, "scan", lambda _p: True):
            need("tehdit buldu" in check("temiz.pdf", b"%PDF-1.7"), "virüs korumasının bulduğunu söylemedi")
    wrong = [a for a in ("http://turkiye.gov.tr@kotu.example/giris", "https://garantibbva.guvenli-giris.example", "https://g00gle.com", "https://\u0430pple.com", "javascript:alert(1)")
             if "AÇMA" not in use("pc_security", {"action": "link_check", "link": a})]
    wrong += [a for a in ("https://www.turkiye.gov.tr/", "https://www.google.com/maps", "https://pineapple.org", "sahibinden.com/ilan", "https://www.csb.gov.tr/yonetmelik", "https://örnek.com.tr")
              if "AÇMA" in use("pc_security", {"action": "link_check", "link": a})]
    need(not wrong, f"adresi yanlış değerlendirdi: {wrong}")
    with patch.object(ps, "clipboard_read", lambda: "Kediler 1453!"):
        need("Kediler" not in use("pc_security", {"action": "link_check"}), "panodaki yazıyı tekrar etti")
    with patch.object(ps, "_seen_path", lambda: Path(tmp) / "son.json"):
        need(ps.since_last(["OneDrive"], ["Windows"]) == [], "ilk bakışta her şeye yeni dedi")
        said = ps.since_last(["OneDrive", "Tuhaf"], [])
        need(len(said) == 1 and "Tuhaf" in said[0] and "OneDrive" not in said[0], f"yeni programı ayırmadı: {said}")
        need(ps.since_last(["OneDrive"], ["Windows"]) == [] == ps.since_last(["Tuhaf"], ["Windows"]), "aynı programı ikinci kez yeni saydı")
        need(json.loads((Path(tmp) / "son.json").read_text("utf-8"))["net"] == ["Windows"], "okunamayan listeyi boş sandı")
    return True, "belge kılığındaki programları, ters yazılmış adı ve taklit adresleri buldu; gerçek adreslere ve sağlam dosyaya dokunmadı; açılışa yeni ekleneni ayırdı"
