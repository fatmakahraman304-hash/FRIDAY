"""What a program wrote, as letters. Modern ones write UTF-8; Windows' own (PowerShell, netsh, schtasks) write the console's old page, which on
a Turkish computer is cp857: read as UTF-8, "Erişim engellendi" loses exactly the letters that make it Turkish."""
from __future__ import annotations

import os


def decode(raw: bytes) -> str:
    pages = ["utf-8"]
    if os.name == "nt":
        import ctypes
        pages.append(f"cp{ctypes.windll.kernel32.GetOEMCP()}")
    for page in (*pages, "cp857", "cp1254"):
        try:
            return (raw or b"").decode(page)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")
