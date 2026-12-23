"""Bilgisayar güvenliği: 'bilgisayarım güvende mi', 'açılışta ne çalışıyor', 'kopyaladığım parola sızmış mı', 'güçlü parola üret'."""
from __future__ import annotations

PLUGIN = {
    "name": "pc_security",
    "description": (
        "Bilgisayarın güvenliğine bakar, hiçbir ayarı değiştirmez: 'bilgisayarım güvende mi' → status (virüs koruması, güvenlik duvarı, açılış programları, ağa açık programlar); "
        "'bu parola sızmış mı' → password_check (kullanıcı parolayı KOPYALAR, söylemez; sen görmezsin); 'güçlü parola üret' → password_new (panoya konur, söylenmez). "
        "Parolayı asla sorma, tekrar etme, başka araçla panodan okuma. Virüs taraması ya da FRIDAY'ın kendi denetimi değildir (self_check)."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | password_check | password_new"},
        "length": {"type": "NUMBER", "description": "password_new: kaç karakter (varsayılan 20)"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import pc_security as ps
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        if action not in ("status", "password_check", "password_new"):
            return "status, password_check ya da password_new."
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
        lines = ["BAKILMASI GEREKEN" if bad else "SORUN GÖRÜNMÜYOR", *(f"• {b}." for b in bad)]
        lines += ["", "İYİ", *(f"• {g}." for g in good)] if good else []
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
