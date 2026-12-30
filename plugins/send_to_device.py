"""
Bilgisayardan başka bir cihaza gönder: "bu resmi televizyonda göster", "haritayı
telefonuma aç", "kodu tablete at", "telefona 'çıkıyorum' yaz".

Gönderilen şey ortak gist'teki o cihazın gelen kutusuna gider (core/sync_hub.
send_to_device); telefondaki/TV'deki FRIDAY sayfası birkaç saniye içinde alır ve
açar, gösterir ya da söyler (web/app.js runInbox).
"""
from core.swallowed import note as _swallowed

import base64
import mimetypes
import re
from pathlib import Path

PLUGIN = {
    "name": "send_to_device",
    "description": (
        "Bilgisayardan telefona, tablete, TV'ye, projeksiyona ya da saate bir şey gönder veya orada aç: "
        "'resmi televizyonda göster', 'bu videoyu TV'de aç', 'kodu telefonuma gönder', 'tablete yaz', "
        "'telefona söyle', 'FRIDAY\'ı televizyona yansıt'. what: open (bağlantı/harita, url gerekli) | video (adı ya da YouTube bağlantısı text'te; aranıp orada açılır) | screen (bu bilgisayara HDMI ile bağlı TV'de FRIDAY ekranını açar) | image (son çizilen ya da "
        "verilen resim) | file (bilgisayardaki dosya; adı ya da adından bir parça name'de: 'masaüstündeki faturayı telefona gönder'; resim, yazı, kod) | "
        "clipboard ('panodakini / kopyaladığım linki telefona gönder': bağlantı orada açılır, yazı görünür) | code | text | say (o cihaz sesli söylesin) | ring (\'telefonumu bul\': o cihaz yüksek sesle çalar) | guard_on / guard_off (o cihazın "
        "kamerası güvenlik modunda odayı izlesin; hareket olunca fotoğraf gelir). device: cihazın adı ya da türü."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "device": {"type": "STRING", "description": "telefon, tablet, tv, projeksiyon, saat ya da cihazın adı"},
            "what": {"type": "STRING", "description": "open | video | screen | image | file | clipboard | code | text | say | ring | guard_on | guard_off"},
            "name": {"type": "STRING", "description": "file için dosyanın adı ya da adından bir parça"},
            "url": {"type": "STRING", "description": "open için adres"},
            "text": {"type": "STRING", "description": "code / text / say için içerik; video için aranacak ad"},
            "title": {"type": "STRING", "description": "kısa başlık ya da dosya adı"},
            "image_path": {"type": "STRING", "description": "image için dosya; boşsa son çizilen resim"},
        },
        "required": ["what"],
    },
}

MAX_IMAGE_BYTES, MAX_TEXT_BYTES = 2_500_000, 200_000
TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".html", ".css", ".java", ".kt", ".c", ".cpp", ".h",
            ".cs", ".go", ".rs", ".yml", ".yaml", ".ini", ".log", ".xml", ".sql", ".sh", ".ps1", ".bat"}
URL = re.compile(r"^\s*(https?://\S+)\s*$", re.I)
CODE_HINT = re.compile(r"(def |class |function |import |#include|\{\s*$|;\s*$|=>)", re.M)


def _image_cmd(path_text: str, title: str) -> tuple[dict | None, str]:
    from core import image_studio
    path = Path(path_text) if path_text else image_studio.last_image()
    if not path or not Path(path).is_file():
        return None, "Gönderilecek bir resim yok; önce bir resim çizeyim mi?"
    entry = image_studio.history_entry(path)
    cmd = {"kind": "image", "title": title or entry.get("prompt", "")[:80], "prompt": entry.get("prompt", ""),
           "en": entry.get("en", ""), "seed": entry.get("seed", 0)}
    if entry.get("url"):                       # free painter: the link is enough, and small
        cmd.update(url=entry["url"], mime="image/jpeg")
        return cmd, ""
    if not str(mimetypes.guess_type(str(path))[0]).startswith("image/"):
        return None, f"{Path(path).name} bir resim değil; yalnız resim gönderebilirim."
    data = Path(path).read_bytes()
    if len(data) > MAX_IMAGE_BYTES:
        return None, "Resim göndermek için çok büyük (2,5 MB üstü)."
    cmd.update(data=base64.b64encode(data).decode(), mime=mimetypes.guess_type(str(path))[0] or "image/png")
    return cmd, ""


def file_cmd(path: Path) -> tuple[dict | None, str]:
    """A picture is shown there, words and code are opened on its screen."""
    ext = path.suffix.lower()
    if str(mimetypes.guess_type(path.name)[0]).startswith("image/"):
        return _image_cmd(str(path), path.name)
    if ext not in TEXT_EXT:
        return None, f"{path.name} türündeki dosyaları ({ext or 'uzantısız'}) gönderemiyorum; resim ya da yazı/kod dosyası olmalı."
    if path.stat().st_size > MAX_TEXT_BYTES:
        return None, f"{path.name} çok büyük; 200 KB'a kadar yazı dosyası gönderebiliyorum."
    return {"kind": "text" if ext in {".txt", ".md", ".log", ".csv"} else "code", "text": path.read_text(encoding="utf-8", errors="replace"),
            "title": path.name, "filename": path.name}, ""


def clipboard_cmd(text: str) -> dict | None:
    """A copied address is opened there; copied words or code are shown."""
    text = (text or "").strip()
    if not text:
        return None
    m = URL.match(text)
    if m:
        return {"kind": "open", "url": m.group(1), "title": "Panodaki bağlantı"}
    kind = "code" if CODE_HINT.search(text) and "\n" in text else "text"
    return {"kind": kind, "text": text[:200_000], "title": "Bilgisayarın panosu", "filename": "pano.txt" if kind == "text" else "kod.txt"}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import sync_hub
        p = parameters or {}
        device = str(p.get("device") or "").strip()
        what = str(p.get("what") or "open").strip().lower()
        title = str(p.get("title") or "").strip()
        text = str(p.get("text") or "")
        if what in ("screen", "open_screen"):
            from core import remote_control
            return remote_control.open_screen_page(sync_hub.web_url() + "?kind=tv")[1] + "."
        if not device and what in ("file", "clipboard"):
            device = "telefon"
        if not device:
            return "Hangi cihaza göndereyim?"
        url = str(p.get("url") or "").strip()
        if not url and what == "open" and re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", text.strip()):
            url, text = text.strip(), ""                                  # the address came as the text
        if url and "://" not in url and "." in url and " " not in url:
            url = "https://" + url
        if what == "open" and not url:
            what = "image" if p.get("image_path") else "text" if text.strip() else what
        if what == "image":
            cmd, err = _image_cmd(str(p.get("image_path") or "").strip(), title)
            if cmd is None:
                return err
        elif what in ("video", "youtube"):
            from core import youtube_find
            wanted = url or text.strip() or title
            if not wanted:
                return "Hangi videoyu açayım?"
            vid, found = youtube_find.first(wanted)
            if not vid:
                return f"'{wanted}' için video bulamadım."
            cmd = {"kind": "open", "url": f"https://www.youtube.com/watch?v={vid}", "title": found or wanted}
        elif what == "open":
            if not url.lower().startswith(("http://", "https://")):
                return "Açmak için geçerli bir adres lazım."
            cmd = {"kind": "open", "url": url, "title": title}
        elif what == "file":
            from core import my_files
            name = str(p.get("name") or p.get("image_path") or title or text).strip()
            path = my_files.find_file(name, my_files.roots())
            if not path:
                return f"'{name}' adında bir dosya bulamadım (Masaüstü, İndirilenler, Belgeler, Resimler'e baktım)."
            cmd, err = file_cmd(path)
            if cmd is None:
                return err
        elif what == "clipboard":
            from core import this_pc
            cmd = clipboard_cmd(this_pc.clipboard_read())
            if cmd is None:
                return "Pano boş; önce bir şey kopyala."
        elif what in ("ring", "find", "bul"):
            cmd = {"kind": "ring"}
        elif what in ("guard_on", "guard_off", "guard"):
            cmd = {"kind": "guard", "on": what != "guard_off"}
        elif what in ("code", "text", "say"):
            if not text.strip():
                return "Ne göndereyim?"
            cmd = {"kind": what, "text": text[:200_000], "title": title, "filename": title or ("kod.txt" if what == "code" else "not.txt")}
        else:
            return "Ne göndereceğimi anlamadım: open, video, screen, image, file, clipboard, code, text, say, guard_on ya da guard_off olmalı."
        ok, msg = sync_hub.send_to_device(device, cmd)
        if player and ok:
            try:
                player.write_log(f"FRIDAY: {msg}")
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        return msg
    except Exception as exc:
        return f"Cihaza gönderemedim: {exc}"
