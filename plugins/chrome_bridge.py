"""FRIDAY Köprüsü — FRIDAY'in senin kendi Chrome'unu (açık oturumlarınla) kullanması.

"Chrome köprüsü bağlı mı", "köprüyü kur". Uzantı browser_bridge/ klasöründe;
Chrome'a bir kez 'Paketlenmemiş öğe yükle' ile eklenir (core/chrome_bridge.py).
"""

PLUGIN = {
    "name": "chrome_bridge",
    "description": (
        "The FRIDAY Köprüsü Chrome extension that lets FRIDAY work in the user's OWN Chrome with all their "
        "sign-ins (Gemini pictures use it automatically when connected). action='status' says whether it "
        "is connected; action='setup' opens the extension folder and Chrome's extensions page and explains "
        "the three clicks to add it."
    ),
    "parameters": {"type": "OBJECT",
                   "properties": {"action": {"type": "STRING", "description": "status | setup"}},
                   "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import chrome_bridge
        action = str((parameters or {}).get("action") or "status").strip().lower()
        if action != "setup":
            return chrome_bridge.status()
        if chrome_bridge.available():
            return "FRIDAY Köprüsü zaten bağlı."
        import subprocess
        import webbrowser
        webbrowser.open(chrome_bridge.FOLDER.as_uri())
        try:
            from core import friday_chrome
            exe = None
            import shutil
            import platform
            if platform.system() == "Windows":
                import os
                for base in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""),
                             os.environ.get("LOCALAPPDATA", "")):
                    cand = os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
                    if base and os.path.isfile(cand):
                        exe = cand
                        break
            exe = exe or shutil.which("google-chrome") or shutil.which("chrome") or friday_chrome.chrome_exe()
            if exe:
                subprocess.Popen([exe, "chrome://extensions/"])     # the owner's everyday profile
        except Exception as e:
            print(f"[Köprü] Chrome açılamadı: {e}")
        return ("Chrome'un uzantılar sayfasını ve uzantı klasörünü açtım. Sağ üstten 'Geliştirici modu'nu aç, "
                "'Paketlenmemiş öğe yükle'ye bas ve açılan klasörü (browser_bridge) seç. Bir kez yeter; "
                "sonra FRIDAY senin Chrome'unu kullanır.")
    except Exception as e:
        return f"Köprü işinde hata: {e}"
