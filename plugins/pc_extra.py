"""
Bilgisayar kontrolünün computer_control / computer_settings'te olmayan kısmı:

  windows    açık pencereleri listele; adıyla öne getir, küçült, büyüt, kapat
  processes  en çok işlemci/bellek kullanan programlar; adıyla kapat
  clipboard  panodakini oku ya da panoya yaz
  wifi       Wi-Fi ağlarını listele, bir ağa bağlan, bağlı ağı söyle (Windows)
  power      zamanlı kapat / yeniden başlat / uyku, ya da iptal — confirm=true şart
  info       işletim sistemi, işlemci, bellek, disk, pil, açık kalma süresi
"""
from core.swallowed import note as _swallowed

import platform
import subprocess
import sys
import time

PLUGIN = {
    "name": "pc_extra",
    "description": (
        "Bilgisayarı daha derin kontrol: "
        "windows (op: list | focus | minimize | maximize | close; name: pencere başlığından bir parça) | "
        "processes (op: top | kill; name) | clipboard (op: read | write; text) | "
        "wifi (op: list | connect | status; ssid, password) | "
        "power (op: shutdown | restart | sleep | cancel; minutes) | "
        "info. Kapatma, uyku, yeniden başlatma ve program sonlandırma onayı ekranda sorulur; çağırman yeterli."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "windows | processes | clipboard | wifi | power | info"},
            "op": {"type": "STRING"}, "name": {"type": "STRING"}, "text": {"type": "STRING"},
            "ssid": {"type": "STRING"}, "password": {"type": "STRING"},
            "minutes": {"type": "NUMBER"},
        },
        "required": ["action"],
    },
}

WIN = sys.platform == "win32"
JOIN_TRIES = 12                                                  # seconds a network is given to let the computer in
NOTHING_WAITING = 1116                                           # Windows: "no shutdown was in progress"
_NOWIN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if WIN else {}


def _sh(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, **_NOWIN)
        raw = r.stdout + r.stderr
        for enc in ("utf-8", "cp857", "cp1254", "latin-1"):
            try:
                return r.returncode, raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return r.returncode, raw.decode("utf-8", "replace")
    except Exception as exc:
        return 1, str(exc)


# ── windows ──────────────────────────────────────────────────────────────────

def _windows() -> list[tuple[int, str]]:
    if not WIN:
        return []
    import win32gui
    out = []

    def cb(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h).strip()
            if t and t not in ("Program Manager", "Windows Input Experience"):
                out.append((h, t))
    win32gui.EnumWindows(cb, None)
    return out


def windows(op: str, name: str) -> str:
    if not WIN:
        return "Pencere yönetimi şimdilik yalnızca Windows'ta."
    import win32con
    import win32gui
    wins = _windows()
    if op in ("", "list"):
        return "Açık pencereler: " + "; ".join(t[:60] for _, t in wins[:25]) if wins else "Açık pencere yok."
    n = str(name or "").casefold()
    hit = next(((h, t) for h, t in wins if n and n in t.casefold()), None)
    if not hit:
        return f"'{name}' başlıklı pencere bulamadım."
    h, t = hit
    if op == "focus":
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(h)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        return f"Öne getirildi: {t[:60]}"
    if op == "minimize":
        win32gui.ShowWindow(h, win32con.SW_MINIMIZE)
        return f"Küçültüldü: {t[:60]}"
    if op == "maximize":
        win32gui.ShowWindow(h, win32con.SW_MAXIMIZE)
        return f"Büyütüldü: {t[:60]}"
    if op == "close":
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
        return f"Kapatılıyor: {t[:60]} (kaydedilmemiş iş varsa program soracak)."
    return "Bilinmeyen pencere işlemi."


# ── processes ────────────────────────────────────────────────────────────────

_PROTECTED = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
              "lsass.exe", "svchost.exe", "explorer.exe", "dwm.exe", "python.exe", "pythonw.exe", "fontdrvhost.exe"}


def processes(op: str, name: str) -> str:
    import psutil
    if op in ("", "top"):
        procs = []
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                procs.append((p, p.cpu_percent(None)))
            except Exception:
                continue
        time.sleep(0.6)
        rows = []
        for p, _ in procs:
            try:
                rows.append((p.cpu_percent(None) / (psutil.cpu_count() or 1), p.info["memory_info"].rss / 2**20, p.info["name"]))
            except Exception:
                continue
        by_cpu = sorted(rows, reverse=True)[:5]
        by_mem = sorted(rows, key=lambda r: -r[1])[:5]
        return ("En çok işlemci: " + ", ".join(f"{n} %{c:.0f}" for c, _, n in by_cpu)
                + ". En çok bellek: " + ", ".join(f"{n} {m:.0f} MB" for _, m, n in by_mem) + ".")
    if op == "kill":
        n = str(name or "").casefold().strip()
        if not n:
            return "Hangi program?"
        if n in _PROTECTED or n + ".exe" in _PROTECTED:
            return f"{name} sistemin ya da FRIDAY'ın bir parçası; kapatmıyorum."
        found = [p for p in psutil.process_iter(["name"])
                 if n in str(p.info.get("name") or "").casefold() and str(p.info.get("name") or "").casefold() not in _PROTECTED]
        if not found:
            return f"'{name}' adında çalışan program yok."

        def end():
            killed = 0
            for p in found:                                # the very processes shown, not whatever has the name later
                try:
                    p.terminate()
                    killed += 1
                except psutil.Error:
                    continue
            return f"{killed} işlem kapatıldı ({name})."
        shown = ", ".join(sorted({str(p.info["name"]) for p in found})[:8])
        return _ask("Program sonlandırılsın mı?", f"{len(found)} işlem: {shown}. Kaydedilmemiş işler kaybolur.", end)
    return "Bilinmeyen işlem."


# ── clipboard ────────────────────────────────────────────────────────────────

def clipboard(op: str, text: str) -> str:
    if WIN:
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            if op == "write":
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(str(text or ""), win32clipboard.CF_UNICODETEXT)
                return "Panoya yazıldı."
            try:
                data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            except Exception:
                data = ""
            return f"Panoda: {data[:3000]}" if data else "Pano boş (ya da yazı değil)."
        finally:
            win32clipboard.CloseClipboard()
    tool = ["pbcopy"] if sys.platform == "darwin" else ["xclip", "-selection", "clipboard"]
    if op == "write":
        try:
            subprocess.run(tool, input=str(text or "").encode(), timeout=5)
            return "Panoya yazıldı."
        except Exception as exc:
            return f"Panoya yazılamadı: {exc}"
    code, out = _sh(["pbpaste"] if sys.platform == "darwin" else tool + ["-o"])
    return f"Panoda: {out[:3000]}" if code == 0 and out else "Pano okunamadı."


# ── wi-fi (Windows: netsh) ───────────────────────────────────────────────────

def _on_air() -> tuple[str, str]:
    """(connected network, signal); raises when Windows does not say. Only the letters SSID are the same in every language."""
    code, out = _sh(["netsh", "wlan", "show", "interfaces"])
    if code != 0:
        raise RuntimeError(out.strip()[:200] or f"netsh {code}")
    said = [(k.strip(), v.strip()) for k, colon, v in (ln.partition(":") for ln in out.splitlines()) if colon]
    return next((v for k, v in said if k == "SSID"), ""), next((v for _k, v in said if "%" in v), "")


def _with_password(ssid: str, password: str) -> None:
    """Teach Windows the network. netsh only takes a file, and that file holds the password: it is gone the moment it has been read."""
    import os
    import tempfile
    from xml.sax.saxutils import escape
    prof = f"""<?xml version="1.0"?><WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
<name>{escape(ssid)}</name><SSIDConfig><SSID><name>{escape(ssid)}</name></SSID></SSIDConfig>
<connectionType>ESS</connectionType><connectionMode>auto</connectionMode><MSM><security><authEncryption>
<authentication>WPA2PSK</authentication><encryption>AES</encryption><useOneX>false</useOneX></authEncryption>
<sharedKey><keyType>passPhrase</keyType><protected>false</protected><keyMaterial>{escape(password)}</keyMaterial></sharedKey>
</security></MSM></WLANProfile>"""
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prof)
        _sh(["netsh", "wlan", "add", "profile", f"filename={path}", "user=current"])
    finally:
        os.unlink(path)


def wifi(op: str, ssid: str, password: str) -> str:
    if not WIN:
        return "Wi-Fi yönetimi şimdilik yalnızca Windows'ta."
    if op in ("", "status"):
        try:
            ss, sig = _on_air()
        except RuntimeError as exc:
            return f"Wi-Fi durumunu Windows söylemedi: {exc}\n(Windows 11'de Ayarlar → Gizlilik ve güvenlik → Konum açık olmalı.)"
        return f"Bağlı ağ: {ss} ({sig})." if ss else "Wi-Fi'ye bağlı değil."
    if op == "list":
        code, out = _sh(["netsh", "wlan", "show", "networks"])
        if code != 0:
            return f"Çevredeki ağları Windows söylemedi: {out.strip()[:200]}\n(Windows 11'de Ayarlar → Gizlilik ve güvenlik → Konum açık olmalı.)"
        names = [ln.split(":", 1)[1].strip() for ln in out.splitlines() if ln.strip().startswith("SSID") and ":" in ln and ln.split(":", 1)[1].strip()]
        return "Görünen ağlar: " + ", ".join(dict.fromkeys(names)) if names else "Ağ bulunamadı."
    if op == "connect":
        if not ssid:
            return "Hangi ağ?"
        code, out = _sh(["netsh", "wlan", "connect", f"name={ssid}"])
        if code != 0 and password:
            _with_password(ssid, password)
            code, out = _sh(["netsh", "wlan", "connect", f"name={ssid}"])
        if code != 0:
            return f"Bağlanamadı: {out.strip()[:200]}"
        for _ in range(JOIN_TRIES):                              # netsh's "done" is only that it was asked: a wrong password says the same
            try:
                if _on_air()[0] == ssid:
                    return f"'{ssid}' ağına bağlandı."
            except RuntimeError:
                return f"'{ssid}' ağına bağlanması istendi; bağlanıp bağlanmadığını Windows söylemedi."
            time.sleep(1)
        return f"'{ssid}' ağına bağlanamadı: Windows denedi ama ağa giremedi. Parola yanlış ya da ağ uzakta olabilir."
    return "Bilinmeyen Wi-Fi işlemi."


# ── power ────────────────────────────────────────────────────────────────────

def _ask(title: str, detail: str, do) -> str:
    """The yes is a press on the screen (or Tam Yetki), never the model's word that the user agreed."""
    from core import action_risk, confirm
    return confirm.request("pc-extra", title, detail, do, risk=action_risk.Risk(action_risk.SYSTEM, detail))


def power(op: str, minutes) -> str:
    op = str(op or "").lower()
    if op == "cancel":
        code, out = _sh(["shutdown", "/a"] if WIN else ["shutdown", "-c"])
        if code == NOTHING_WAITING:
            return "İptal edilecek bir kapatma yok; bilgisayar kapanmak üzere değil."
        return "Zamanlı kapatma iptal edildi." if code == 0 else f"İptal edilemedi: {out.strip()[:200]}"
    names = {"sleep": "uykuya geçsin", "shutdown": "kapansın", "restart": "yeniden başlasın"}
    if op not in names:
        return "Bilinmeyen güç işlemi."
    secs = max(0, int(float(minutes or 0) * 60))
    when = f"{secs // 60} dakika sonra" if secs >= 60 else "hemen"
    return _ask(f"Bilgisayar {names[op]} mi?", f"Bilgisayar {when} {names[op]}. Kaydedilmemiş işler kaybolabilir.", lambda: _power_now(op, secs))


def _power_now(op: str, secs: int) -> str:
    if op == "sleep":
        if WIN:
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], **_NOWIN)
        return "Bilgisayar uykuya geçiyor."
    if op in ("shutdown", "restart"):
        if WIN:
            code, out = _sh(["shutdown", "/s" if op == "shutdown" else "/r", "/t", str(max(secs, 30))])
        else:
            code, out = _sh(["shutdown", "-h" if op == "shutdown" else "-r", f"+{max(1, secs // 60)}"])
        what = "kapanacak" if op == "shutdown" else "yeniden başlayacak"
        return (f"Bilgisayar {max(secs, 30) // 60 or 'yarım'} dakika sonra {what}; iptal için 'kapatmayı iptal et' de."
                if code == 0 else f"Olmadı: {out[:200]}")
    return "Bilinmeyen güç işlemi."


def info() -> str:
    import psutil
    from plugins._pc_kit import battery
    vm = psutil.virtual_memory()
    up = time.time() - psutil.boot_time()
    bat = battery()
    try:
        disk = psutil.disk_usage("C:\\" if WIN else "/")
        dtxt = f"disk {disk.used / 2**30:.0f}/{disk.total / 2**30:.0f} GB"
    except Exception:
        dtxt = ""
    return (f"{platform.system()} {platform.release()}, işlemci {platform.processor() or platform.machine()} "
            f"({psutil.cpu_count()} çekirdek, şu an %{psutil.cpu_percent(0.3):.0f}), bellek {vm.used / 2**30:.1f}/"
            f"{vm.total / 2**30:.1f} GB, {dtxt}" + (f", pil %{bat.percent:.0f}{' şarjda' if bat.power_plugged else ''}" if bat else "")
            + f", {int(up // 3600)} saattir açık.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = parameters or {}
        a = str(p.get("action") or "info").lower()
        op = str(p.get("op") or "").lower()
        if a == "windows":
            return windows(op, str(p.get("name") or ""))
        if a == "processes":
            return processes(op, str(p.get("name") or ""))
        if a == "clipboard":
            got = clipboard(op, str(p.get("text") or ""))
            if op == "write":
                return got
            from core import outcome
            return outcome.untrusted("clipboard", got)
        if a == "wifi":
            return wifi(op, str(p.get("ssid") or ""), str(p.get("password") or ""))
        if a == "power":
            return power(op, p.get("minutes"))
        return info()
    except Exception as exc:
        return f"Olmadı: {exc}"
