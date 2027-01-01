"""Kurulum: FRIDAY'in bilgisayarda ihtiyaç duyduğu paketler ve internette gezen tarayıcılar. Bir kez çalıştırılır:  python setup.py

One file of requirements serves all systems: what belongs to another one is skipped by pip itself. "Hey FRIDAY" is not installed here but by its own switch in the
settings, because its ears are large and not everybody wants them.
"""
import platform
import subprocess
import sys
from pathlib import Path

ROOT, SYSTEM, PYTHON = Path(__file__).resolve().parent, platform.system(), sys.version_info[:2]
OLDEST, TESTED = (3, 11), (3, 13)

NOTES = {
    "Linux": "Sesle yapılan bazı işler sistemin kendi araçlarını ister; kullanacaklarını paket yöneticinden kur:\n"
             "    mikrofon: libportaudio2 · ses düzeyi: pulseaudio-utils · parlaklık: brightnessctl\n"
             "    hatırlatıcı: systemd ya da at · sayfa açma: xdg-utils",
    "Darwin": "Ses, parlaklık ve hatırlatıcılar için ek bir şey gerekmez. Safari'yi de kullanacaksa:  python -m playwright install webkit",
}


def say(text: str) -> None:
    print("\n" + text, flush=True)


def pip(*what: str) -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", *what], check=True)


def packages() -> None:
    """requirements.lock holds every package's exact version and the SHA-256 of its file, for Python 3.13 on Windows, macOS and Linux: pip refuses a download that is not
    that very file (security audit M-10). Made anew whenever requirements.txt changes:
        uv pip compile requirements.txt --universal --generate-hashes --python-version 3.13 -o requirements.lock"""
    lock = ROOT / "requirements.lock"
    if PYTHON == TESTED and lock.exists():
        say("▶ Paketler kuruluyor (sürümleri sabit, dosyaları denetlenerek)…")
        pip("--require-hashes", "-r", str(lock))
    else:
        say("⚠️  requirements.lock yalnız Python 3.13 içindir; bu Python'da sürüm aralıklarıyla (hash denetimi olmadan) kuruluyor. Önerilen: Python 3.13.")
        pip("-r", str(ROOT / "requirements.txt"))


def browsers() -> None:
    """A few hundred megabytes that a company's network may refuse. Without them everything else works, so it is no reason to stop."""
    command = [sys.executable, "-m", "playwright", "install", "chromium", "firefox"]
    say("▶ Tarayıcılar indiriliyor…")
    try:
        subprocess.run(command, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        say(f"⚠️  Tarayıcılar inmedi ({exc}). FRIDAY'in geri kalanı çalışır; sonra yeniden denemek için:\n    " + " ".join(command))


def _pywin32_works() -> bool:
    """Asked in a new Python: the one running here started before pywin32 was installed and cannot see it yet, so a first
    installation always warned although everything was in order (seen on a real Windows, 25.12.2026)."""
    try:
        return subprocess.run([sys.executable, "-c", "import win32com.client, pythoncom"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def look_after() -> None:
    """What could still be missing, said with what to do about it."""
    face = ROOT / "core" / "friday_face_art"
    if missing := [name for name in ("face.json", "face.webp", "eye.webp") if not (face / name).exists()]:
        say(f"⚠️  Yüzünün dosyaları eksik ({', '.join(missing)}): FRIDAY yalnız çekirdekle görünür. Depoyu yeniden indir.")
    if SYSTEM == "Windows" and not _pywin32_works():
        here = Path(sys.executable).parent                      # in a .venv python.exe stands in Scripts itself
        postinstall = next((p for p in (here / "pywin32_postinstall.py", here / "Scripts" / "pywin32_postinstall.py") if p.exists()), here / "pywin32_postinstall.py")
        say("⚠️  pywin32 yerleşmedi: FRIDAY AutoCAD ve Photoshop'un içinde çalışamaz. Düzeltmek için:\n"
            f'    "{sys.executable}" -m pip install --force-reinstall pywin32\n'
            f'    "{sys.executable}" "{postinstall}" -install')
    if SYSTEM in NOTES:
        say("ℹ️  " + NOTES[SYSTEM])


def main() -> None:
    now, oldest, tested = (".".join(map(str, version)) for version in (PYTHON, OLDEST, TESTED))
    say(f"FRIDAY kuruluyor · {SYSTEM or 'bilinmeyen sistem'} · Python {now}")
    if PYTHON < OLDEST:
        sys.exit(f"❌ Python {now} yetmez; en az {oldest} gerekir. {tested} kurup kurulumu onunla çalıştır:  " + (f"py -{tested} setup.py" if SYSTEM == "Windows" else f"python{tested} setup.py"))
    if PYTHON > TESTED:                          # it may well work; if a package is not ready for it yet, pip says so
        say(f"⚠️  FRIDAY Python {tested} ile deneniyor, bu daha yeni. Bir paket kurulamazsa {tested} ile dene.")
    packages()
    browsers()
    look_after()
    say("✅ Hazır. Açmak için:  python main.py\n   İlk açılışta ücretsiz Gemini anahtarını sorar. 'Hey FRIDAY' istersen: Ayarlar → Ses.")


if __name__ == "__main__":
    main()
