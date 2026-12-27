"""FRIDAY's old names (Aether, Mayk, Mark HUD) are gone from the project (user, 15.12.2026).

What may still carry an old name is only what cannot change without losing the user's data or
breaking an installed device, and each such place is listed here on purpose:

* the user's existing stores, found 'old folder first' (core/identity.py LEGACY_*),
* the Android app's package id (an installed app can only update to the same id),
* the update records an older version may have left half-way (the updater must still read them),
* wire formats shared with devices that update separately (presence/relay topics, APK asset),
* a third-party provider that is itself called "Aether API" (aetherapi.dev) — not FRIDAY's name,
* the lines that carry an old name only to read or move it (they say so: "before the rename").

JARVIS stays: it is one of the two voices in the debate room, a separate character the user asked for.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = re.compile(r"aether|mayk|mark[-_ ]?hud", re.I)

ALLOWED = (
    # a third-party provider's own name
    "aetherapi", "Aether API", "openai_compat@aether", "aether_role", "aether_auto_models", "aether_allow_paid",
    "AETHER_FREE_ROLES", "Aether's", "_aether", "non-Aether", "Aether IDs", 'eid != "aether"', '("aether", "', '"aether": "https://api.aetherapi',
    'row["id"] == "aether"', "Aether gateway", "AetherAPI",
    # Android: package id, deep link, signed download name, old signing key file (history)
    "com.aether.alici", "com/aether/alici", "aetheralici", "aether-alici",
    # updater records and branches an older version may have left
    ".aether-update", ".aether-backups", "aether-backup/", "AETHER/1", "AETHER/2", "AETHER/3",
    ".aether-new", "aether-dev/",
    # identity's legacy stores, wire salts and discovery
    "LEGACY_", "AETHER-DASHBOARD-v1", "OLD_BRAND", "AetherMurat", "AetherDevelopment", "AetherProjects", "'Aether' if logs", "AetherUI", "AetherLive",
    # device wire formats shared with separately updated devices
    "aether-presence", "aether-p-", "aether-v1-", "'aether-' + hex", '"aether-" + digestHex', "aether-https-relay",
    # lines that only read or move an old name
    "before the rename", "old name", "older version", "eski ad", "aether_')", "aether_…",
    "AETHER_MANAGED_RESTART", "AETHER_RESTART_RECEIPT", "AETHER_BLENDER", "AETHER_ROUTER_URL", "AETHER_GEOCODER_URL",
    '"AETHER_GameUpdater")', '"com.aether.gameupdater")', '"AETHER_AI")', '"com.aether.assistant.plist")',
    '"aether.desktop")', '(certs / "aether.key", certs / "aether.crt")', 'folder / "aether_live.py"',
    'o.get("aether_floor")', 'o.get("aether_hangs")', '"aether" + "_agent"', "speaker === 'aether'",
    'act in ("friday", "aether")', 'case "aether"', '"aether".equals(back)', "OLD_PREFIX = 'aether-web:",
    '("/opt/aether-cloud")', 'SERVICE_USER = "aether"', 'SERVICE = "aether-cloud"', 'LEGACY_SCHEME = "aether-cloud"',
    '"shutdown_aether"', "/.aether_backup/", "'.aether')", "'.aether_profiles'", "'.aether_backup'", "= '.aether'",
)
SKIP_DIRS = ("tests/", "docs/")          # tests name old values to prove they are read; docs keep history
TEXT = (".py", ".js", ".html", ".css", ".json", ".txt", ".md", ".yml", ".yaml", ".java", ".xml", ".gradle",
        ".sh", ".bat", ".cmd", ".ps1", ".webmanifest", ".toml", ".cfg", ".ini")


class NoOldNames(unittest.TestCase):
    def test_old_names_only_where_they_must_stay(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
        bad = []
        for rel in files:
            if rel.startswith(SKIP_DIRS) or not rel.endswith(TEXT) and rel != ".gitignore":
                continue
            try:
                text = (ROOT / rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for n, line in enumerate(text.splitlines(), 1):
                if OLD.search(line) and not any(a in line for a in ALLOWED):
                    bad.append(f"{rel}:{n}: {line.strip()[:120]}")
        self.assertEqual(bad, [], "old names left:\n" + "\n".join(bad[:60]))

    def test_no_file_is_named_after_an_old_name(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
        named = [f for f in files if OLD.search(Path(f).name) and not f.startswith("tests/test_aether_")
                 and "com/aether/alici" not in f]
        self.assertEqual(named, [])


if __name__ == "__main__":
    unittest.main()
