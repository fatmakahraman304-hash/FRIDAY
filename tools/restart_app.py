"""Wait for the old process to release audio/Qt resources before relaunching."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import boot_watch  # noqa: E402

_READY_GRACE = 1.0  # Observe early shutdown after the Qt-ready receipt.


def restart(pid, project):
    try:
        psutil.Process(pid).wait(timeout=120)
    except psutil.NoSuchProcess:
        pass
    except psutil.TimeoutExpired:
        print('Restart cancelled: original FRIDAY did not exit.', flush=True)
        return 1
    # A version just installed that dies while opening is tried once more; then the one before it comes back.
    code = _launch(project)
    if code == 1 and boot_watch.unproven(project):
        print("Yeni sürüm açılamadı; bir kez daha deneniyor.", flush=True)
        code = _launch(project)
        if code == 1:
            text = boot_watch.rescue(project)
            if text:
                print(text, flush=True)
                code = _launch(project)
    return code


def _launch(project):
    with tempfile.TemporaryDirectory(prefix="friday-restart-") as directory:
        receipt = Path(directory) / "hud-ready"
        try:
            child = subprocess.Popen([sys.executable, str(Path(project) / 'main.py')], cwd=project,
                                     env=dict(os.environ, FRIDAY_RESTART_RECEIPT=str(receipt), AETHER_RESTART_RECEIPT=str(receipt)),
                                     stdout=sys.stdout, stderr=sys.stderr)
        except OSError as exc:
            print(f"FRIDAY başlatılamadı: {exc}", flush=True)
            return 1
        deadline = time.monotonic() + 90
        ready_since = None
        while time.monotonic() < deadline:
            code = child.poll()
            if code is not None:
                print(f"FRIDAY yeniden açılırken kapandı (kod {code}). Açılış doğrulanamadı. "
                      "ZIP kurulumunda geri dönüş için docs/guncelleme-tr.md dosyasına bakın.", flush=True)
                return 1 if code else 3                  # closed by the user, or handed over to a clean process: no crash
            if receipt.is_file():
                now = time.monotonic()
                if ready_since is None:
                    ready_since = now
                if now - ready_since >= _READY_GRACE:
                    print("Yeni FRIDAY penceresinin Qt olay döngüsü açıldı; süreç ilk açılış kontrolünde açık kaldı.",
                          flush=True)
                    return 0
            else:
                ready_since = None
            time.sleep(0.1)
        print("FRIDAY penceresinin açılışı 90 saniyede doğrulanamadı. Süreç çalışmaya devam edebilir.", flush=True)
        return 2


if __name__ == '__main__':
    if sys.stdout is not None and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(restart(int(sys.argv[1]), sys.argv[2]))
