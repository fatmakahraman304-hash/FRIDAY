"""Bilgisayar güvenliği: 'bilgisayarım güvende mi', 'açılışta ne çalışıyor', 'kopyaladığım parola sızmış mı', 'güçlü parola üret'."""
from __future__ import annotations

PLUGIN = {
    "name": "pc_security",
    "description": (
        "Bilgisayarın güvenliğine bakar, hiçbir ayarı değiştirmez: 'bilgisayarım güvende mi' → status (virüs koruması, güvenlik duvarı, açılış programları, ağa açık programlar); "
        "'bu parola sızmış mı' → password_check (kullanıcı parolayı KOPYALAR, söylemez; sen görmezsin); 'güçlü parola üret' → password_new (panoya konur, söylenmez); "
        "'bu dosya güvenli mi', 'indirdiğim son dosyaya bak' → file_check (file; boşsa son indirilen); 'bu bağlantı güvenli mi', 'bu mesajdaki link gerçek mi' → link_check (link; boşsa kopyalanan). "
        "Dosyayı açmaz, bağlantıya gitmez."
        "Parolayı asla sorma, tekrar etme, başka araçla panodan okuma. Virüs taraması ya da FRIDAY'ın kendi denetimi değildir (self_check)."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | password_check | password_new | file_check | link_check"},
        "file": {"type": "STRING", "description": "file_check: dosya adı ya da yolu"},
        "link": {"type": "STRING", "description": "link_check: adres, olduğu gibi"},
        "length": {"type": "NUMBER", "description": "password_new: kaç karakter (varsayılan 20)"},
    }, "required": ["action"]},
}


def _file(ps, text: str) -> str:
    from pathlib import Path

    from actions import file_controller as fc
    from core import file_trust as ft
    if text.strip():
        path = fc._resolve_path(text)
        if not path.is_file() and not path.is_absolute():
            path = fc._resolve_path("indirilenler/" + text)
    else:
        box = fc._resolve_path("indirilenler")
        files = [p for p in box.iterdir() if p.is_file() and p.suffix.lower() not in (".ini", ".crdownload", ".part", ".tmp")] if box.is_dir() else []
        if not files:
            return "İndirilenler'de bakacak dosya yok."
        path = max(files, key=lambda p: p.stat().st_mtime)
    if not path.is_file() or not fc._is_safe_path(path):
        return f"Bu dosyayı bulamadım: {Path(text).name or text}."
    bad, care, good = ft.look(path)
    if path.suffix.lower() in ft.RUNS:
        try:
            state, who = ft.signature(path)
        except Exception as exc:
            print(f"[Güvenlik] imza: {type(exc).__name__}")
            state, who = "", ""
        if state == "Valid":
            good.append(f"Geçerli imza: {who or 'imzalayan okunamadı'}")
        elif state == "NotSigned":
            care.append("İmzasız; kimin yaptığı belli değil")
        elif state in ("HashMismatch", "NotTrusted"):
            bad.append("İmzası bozuk: imzalandıktan sonra değiştirilmiş ya da güvenilmeyen biri imzalamış")
        elif state:
            care.append("İmzası doğrulanamadı")
    found = ft.scan(path)
    if found:
        bad.insert(0, "Windows'un virüs koruması bu dosyada tehdit buldu")
    elif found is False:
        good.append("Windows'un virüs koruması bir şey bulmadı")
    else:
        care.append("Virüs taraması yapılamadı")
    return _verdict(path.name, bad, care, good, "Dosyayı açmadım, silmedim.")


def _verdict(name: str, bad: list, care: list, good: list, end: str) -> str:
    head = f"{name}: AÇMA." if bad else f"{name}: dikkat edilecek yeri var." if care else f"{name}: şüpheli bir şey görmedim."
    return "\n".join([head, *(f"• {t}." for t in [*bad, *care, *good]), end + " Bu bir garanti değildir."])


def _link(ps, text: str) -> str:
    from core import file_trust as ft
    if not text.strip():
        try:
            text = ps.clipboard_read()
        except Exception as exc:
            print(f"[Güvenlik] pano: {type(exc).__name__}")
            return "Panoyu okuyamadım; bağlantıyı söyle ya da yaz."
    text = text.strip()
    if not text or len(text) > 4000 or any(c.isspace() for c in text):
        return "Kopyalanan bir bağlantı görmedim. Bağlantıyı açmadan sağ tıklayıp kopyala, sonra 'bu bağlantı güvenli mi' de."
    try:
        bad, care, host = ft.link(text)
    except ValueError:
        return "Bu bir web adresine benzemiyor."
    return _verdict(host, bad, care, [] if bad or care else ["Adres düzgün yazılmış, taklit izi yok"], f"Bağlantıya gitmedim; gideceği yer: {host}.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import pc_security as ps
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        if action == "file_check":
            return _file(ps, str(p.get("file") or ""))
        if action == "link_check":
            return _link(ps, str(p.get("link") or ""))
        if action not in ("status", "password_check", "password_new"):
            return "status, password_check, password_new, file_check ya da link_check."
        if action == "password_new":
            try:
                n = int(float(p.get("length") or 20))
            except (TypeError, ValueError, OverflowError):
                n = 0
            if not 12 <= n <= 64:
                return "Parola 12 ile 64 karakter arasında olsun."
            word = ps.new_password(n)
            try:
                ps.clipboard_write_secret(word)
            except Exception as exc:
                print(f"[Güvenlik] pano: {type(exc).__name__}")
                return "Panoya yazamadım; parola üretilmedi sayılır."
            ps.forget_later(word)
            return f"{n} karakterlik parola panoda; şimdi yapıştır ve parola yöneticine kaydet. Bir buçuk dakika sonra panodan silinir, bende kalmaz."
        if action == "password_check":
            try:
                word = ps.clipboard_read()
            except Exception as exc:
                print(f"[Güvenlik] pano: {type(exc).__name__}")
                return "Panoyu okuyamadım."
            if not word.strip():
                return "Pano boş. Parolayı kopyala, sonra 'kontrol et' de; bana söyleme."
            if len(word) > 128 or "\n" in word.strip():
                return "Panodaki bir parolaya benzemiyor. Yalnız parolayı kopyalayıp yeniden söyle."
            try:
                n = ps.leaked(word.strip("\r\n"))
            except Exception as exc:
                print(f"[Güvenlik] sızıntı sorgusu: {type(exc).__name__}")
                return "Sızıntı listesine ulaşamadım; internet gelince yeniden dene."
            return (f"Bu parola bilinen sızıntılarda {n:,} kez geçiyor. Kullandığın her yerde değiştir; istersen yenisini üretirim.".replace(",", ".") if n else
                    "Bu parola bilinen sızıntılarda yok. Bu, güçlü olduğu anlamına gelmez; her sitede ayrı parola kullan.")
        bad, good, starts = [], [], []
        if ps.platform_ok():
            try:
                state = ps.windows_state()
                bad, good = ps.judge(state)
                starts = ps.startup(state)
            except Exception as exc:
                print(f"[Güvenlik] {type(exc).__name__}: {exc}")
                bad = ["Windows'un güvenlik durumu okunamadı; Windows Güvenliği'ni açıp bakabilirsin"]
        else:
            bad = ["virüs koruması ve güvenlik duvarına yalnız Windows'ta bakabiliyorum"]
        odd = [n for n, look in starts if look]
        if odd:
            bad.append(f"Açılışta alışılmadık yerden başlayan: {', '.join(odd[:5])}. Tanımıyorsan söyle, birlikte bakalım (kötü olduğu kanıtlanmış değil)")
        try:
            net = ps.listening()
        except Exception as exc:
            print(f"[Güvenlik] ağ: {type(exc).__name__}")
            net = None
        since = ps.since_last([n for n, _ in starts], [n for n, _p, _o in net] if net else [])
        lines = ["BAKILMASI GEREKEN" if bad else "SORUN GÖRÜNMÜYOR", *(f"• {b}." for b in bad)]
        lines += ["", "İYİ", *(f"• {g}." for g in good)] if good else []
        if since:
            lines += ["", "SON BAKIŞTAN BERİ", *(f"• {t}." for t in since)]
        if starts:
            lines += ["", f"AÇILIŞTA BAŞLAYAN {len(starts)} PROGRAM", ", ".join(n for n, _ in starts[:40])]
        if net:
            lines += ["", "AĞDAN ULAŞILABİLEN PROGRAMLAR", *(f"{n}: {', '.join(map(str, ports[:6]))}{'…' if len(ports) > 6 else ''}" for n, ports, _o in net[:25])]
        elif net is None:
            lines += ["", "Ağa açık programlara bakamadım."]
        if player is not None and hasattr(player, "show_content"):
            player.show_content("BİLGİSAYAR GÜVENLİĞİ", "\n".join(lines))
        return "\n".join(lines) + "\nHiçbir ayarı değiştirmedim. Bu bir virüs taraması değil."
    except Exception as exc:
        return f"error: güvenlik: {type(exc).__name__}"
