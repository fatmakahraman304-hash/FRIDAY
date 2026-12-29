"""Kod Ajanı as a window of its own:  python -m code_chat [project folder]

Without a window, for scripts:  python -m code_chat -p "istek"  (cli.py)

It may stand anywhere: FRIDAY's folder (its engine, its saved model keys) is looked for in FRIDAY_KLASORU, beside this
package, and in the usual install folders. Nothing in that folder is changed."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def friday_folder() -> Path | None:
    places = [os.environ.get("FRIDAY_KLASORU"), HERE, Path.home() / "FRIDAY"]
    return next((Path(p) for p in places if p and (Path(p) / "core" / "friday_agent.py").is_file()), None)


def main() -> int:
    if any(a in ("-p", "--print", "-h", "--help") for a in sys.argv[1:]):      # no window: for scripts
        home = friday_folder()
        if home is None:
            print("FRIDAY'in klasörü bulunamadı. FRIDAY_KLASORU ortam değişkenine klasörün yolunu yaz.", file=sys.stderr)
            return 2
        for p in (str(home), str(HERE)):
            if p not in sys.path:
                sys.path.append(p)
        from code_chat import cli
        return cli.main(sys.argv[1:])
    from PyQt6.QtCore import QCoreApplication, Qt
    from PyQt6.QtWidgets import QApplication, QMessageBox
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)      # the preview's browser needs it, and only before the first window
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Kod Ajanı")
    home = friday_folder()
    if home is None:
        QMessageBox.critical(None, "Kod Ajanı", "FRIDAY'in klasörü bulunamadı. FRIDAY_KLASORU ortam değişkenine klasörün yolunu yaz.")
        return 1
    for p in (str(home), str(HERE)):
        if p not in sys.path:
            sys.path.append(p)
    from code_chat import engine, hub
    log = engine.data_dir() / "hata.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:             # pythonw has no console: what goes wrong must land somewhere
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)      # noqa: SIM115 - lives as long as the window

    def broke(kind, value, tb):
        text = "".join(traceback.format_exception(kind, value, tb))
        with open(log, "a", encoding="utf-8") as f:
            f.write(text)
        QMessageBox.warning(None, "Kod Ajanı", f"Beklenmeyen hata: {value}\n\nAyrıntı: {log}")
    sys.excepthook = broke
    from PyQt6.QtGui import QIcon
    from code_chat.view import CodeChatView

    class Window(CodeChatView):
        def closeEvent(self, e):
            if hub.busy() and QMessageBox.question(
                    self, "Kod Ajanı", "Ajan hâlâ çalışıyor. Durdurup kapatayım mı?") != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.shutdown()
            e.accept()
    win = Window()
    win.setWindowTitle("Kod Ajanı")
    win.setWindowIcon(QIcon(str(home / "config" / "friday.ico")))
    win.resize(1320, 860)
    win.show()
    if len(sys.argv) > 1:
        win.open_folder(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
