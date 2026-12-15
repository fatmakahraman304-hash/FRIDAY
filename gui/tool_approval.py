"""The one approval dialog for code FRIDAY did not ship: a learned tool or a user plugin.

Only a person clicking "Onayla" here approves anything; the conversation model has no path to
it. The dialog says plainly what the tool is, who wrote it, what it may do, its limits and its
risks — and that the description is the author's claim.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox


def text(report: dict) -> str:
    perms = report.get("permissions") or {}
    lim = perms.get("limits") or {}
    isolated, how = report.get("isolation") or (False, "")
    lines = [f"Araç: {report.get('name', '?')}  (sürüm {report.get('version', 1)})",
             f"Yazan: {report.get('agent', 'kullanıcı')}"]
    if report.get("request"):
        lines.append(f"İstek: {report['request'][:200]}")
    if report.get("description"):
        lines.append(f"Açıklama (yazanın iddiası, doğrulanmadı): {report['description'][:300]}")
    lines += [f"SHA-256: {report.get('sha256', '')}", "", "Kod özeti: " + report.get("summary", ""), "",
              f"Çalışacağı yer: ayrı, yalıtılmış süreç ({how}). FRIDAY'in anahtarlarını, dosyalarını, "
              "belleğini göremez; yalnız aşağıdakileri FRIDAY'den isteyebilir:"]
    lines += ["  • " + line for line in report.get("lines", [])]
    if lim:
        lines.append(f"  • İşlemci {lim.get('cpu_seconds')} sn, bellek {lim.get('memory_mb')} MB, "
                     f"süre {lim.get('timeout_seconds')} sn")
    risks = report.get("risks") or []
    lines += ["", "Riskler: " + ("; ".join(risks) if risks else "statik incelemede belirgin risk yok "
                                 "(inceleme sandbox'ın yerini tutmaz)")]
    lines += ["", "Kod ya da izinler değişirse yeniden onay istenir. Onayı Eklentiler'den geri çekebilirsin."]
    if not isolated:
        lines.insert(0, "UYARI: bu bilgisayarda yalıtım yok; araç onaylansa da çalıştırılmaz.\n")
    return "\n".join(lines)


def ask(parent, report: dict) -> bool:
    if report.get("problem"):
        QMessageBox.warning(parent, "Araç onaylanamaz", f"{report.get('name')}: {report['problem']}")
        return False
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("Yeni araç onayı" if report.get("learned") else "Python eklentisi onayı")
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text(report))
    yes = box.addButton("Onayla", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Onaylama", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(box.buttons()[-1])
    box.exec()
    return box.clickedButton() is yes
