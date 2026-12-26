"""İnternet kontrolü: bağlantı var mı, ne kadar hızlı yanıt veriyor, DNS çalışıyor mu."""
from __future__ import annotations

import socket
import time

PLUGIN = {
    "name": "network_check",
    "description": (
        "İnternet bağlantısını kontrol et: 'internet çalışıyor mu', 'internet neden yavaş', 'ping kaç', "
        "'ağ durumunu kontrol et'. Gecikme, DNS, Wi-Fi çekimi ve yerel IP'yi ölçer ve ne yapılabileceğini söyler. 'İnternet hızım kaç' → speed=true (en çok 15 saniye sürer)."
    ),
    "parameters": {"type": "OBJECT", "properties": {"speed": {"type": "BOOLEAN", "description": "İndirme ve yükleme hızını da ölç"}}},
}

TARGETS = (("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443))


def tcp_ms(host: str, port: int, timeout: float = 2.0):
    t = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t) * 1000)
    except OSError:
        return None


def dns_ms(name: str = "www.google.com"):
    t = time.perf_counter()
    try:
        socket.getaddrinfo(name, 443)
        return round((time.perf_counter() - t) * 1000)
    except OSError:
        return None


def local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ""


def verdict(pings: list, dns, ip: str) -> str:
    ok = [p for p in pings if p is not None]
    if not ip:
        return "Bu bilgisayar hiçbir ağa bağlı değil: Wi-Fi'yi ya da kabloyu kontrol et."
    if not ok:
        return f"Ağa bağlısın (IP {ip}) ama internete çıkılamıyor: modemi kapatıp açmayı dene."
    best = min(ok)
    lost = len(pings) - len(ok)
    dns_part = "DNS çalışmıyor — adresler çözülemiyor; DNS'i 1.1.1.1 yapmak işe yarayabilir. " if dns is None else \
               f"DNS yavaş ({dns} ms). " if dns > 300 else ""
    if best < 40:
        q = "İnternet iyi"
    elif best < 120:
        q = "İnternet normal"
    else:
        q = "İnternet yavaş"
    tail = " Modeme yaklaşmak ya da kablo kullanmak yardımcı olur." if best >= 120 or lost else ""
    loss = f", {lost}/{len(pings)} hedef yanıt vermedi" if lost else ""
    return f"{q}: gecikme {best} ms{loss}. {dns_part}Yerel IP {ip}.{tail}".replace("  ", " ")


def _rate(way: str, seconds: float = 5.0, chunk: int = 4_000_000) -> float | None:
    """Mbit/s, from Cloudflare's own speed-test address: as many pieces as fit into `seconds`; the first one only warms the line up."""
    import urllib.request

    from core import tls
    done, began, first = 0, 0.0, True
    end = time.perf_counter() + seconds + 3
    try:
        while time.perf_counter() < end and (first or time.perf_counter() - began < seconds):
            size = 200_000 if first else chunk
            url = "https://speed.cloudflare.com/" + (f"__down?bytes={size}" if way == "down" else "__up")
            req = urllib.request.Request(url, data=None if way == "down" else bytes(size // (1 if first else 4)), headers={"User-Agent": "Mozilla/5.0 FRIDAY"})
            with urllib.request.urlopen(req, timeout=10, context=tls.context()) as r:
                while piece := r.read(65536):
                    done += len(piece) if way == "down" else 0
                    if not first and time.perf_counter() - began > seconds:
                        break
            if first:
                done, began, first = 0, time.perf_counter(), False
            elif way == "up":
                done += size // 4
    except OSError:
        if first or not done:
            return None
    took = time.perf_counter() - began
    return done * 8 / 1e6 / took if done and took > 0 else None


def speed_line(down, up) -> str:
    if down is None:
        return " Hız ölçülemedi."

    def n(v):
        return f"{v:.0f}" if v >= 10 else f"{v:.1f}".replace(".", ",")
    use = "4K video ve büyük render dosyaları için yeterli" if down >= 50 else "HD video ve görüşme için yeterli" if down >= 10 else "sayfa ve mesaj için yeter, video takılabilir" if down >= 2 else "çok yavaş"
    return f" İndirme {n(down)} Mbit/sn" + (f", yükleme {n(up)} Mbit/sn" if up is not None else "") + f": {use}. 1 GB dosya yaklaşık {_long(8000 / down)} iner."


def _long(s: float) -> str:
    return f"{s:.0f} saniyede" if s < 90 else f"{s / 60:.0f} dakikada" if s < 5400 else f"{s / 3600:.1f} saatte".replace(".", ",")


def wifi_line() -> str:
    """The Wi-Fi's name and strength; a weak one is most often the whole explanation."""
    import os
    if os.name != "nt":
        return ""
    try:
        from plugins.pc_extra import _on_air
        name, signal = _on_air()
        n = int("".join(c for c in signal if c.isdigit()) or -1)
    except Exception:                     # by cable, or no wireless in this computer
        return ""
    return f" Wi-Fi “{name}” çekimi %{n}" + (": zayıf, modeme yaklaş." if n < 45 else ".") if name and n >= 0 else ""


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        text = verdict([tcp_ms(h, p) for h, p in TARGETS], dns_ms(), local_ip()) + wifi_line()
        if (parameters or {}).get("speed") in (True, "true", "True", 1) and "çıkılamıyor" not in text and "hiçbir ağa" not in text:
            text += speed_line(_rate("down"), _rate("up", 4.0))
        return text
    except Exception as exc:
        return f"Ağ kontrol edilemedi: {exc}"
