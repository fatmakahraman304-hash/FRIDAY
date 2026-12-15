"""FRIDAY display identity and narrowly scoped, read-only legacy compatibility.

Legacy names here are identifiers, never UI labels. Do not delete or rename
existing user stores, Android identities, updater journals or third-party APIs.
"""
import os
from pathlib import Path

NAME = 'FRIDAY'
LEGACY_UI_CLASS = 'AetherUI'
LEGACY_LIVE_CLASS = 'AetherLive'
LEGACY_DATA_DIR = 'AetherMurat'
LEGACY_WORKSPACE = 'Murat'


def data_home():
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME')
    base = Path(base) if base else Path.home() / '.local' / 'share'
    legacy = base / LEGACY_DATA_DIR
    # Existing stores stay exactly where they are. Fresh installs use FRIDAY.
    return legacy if legacy.is_dir() else base / 'FridayAssistant'


def workspace_parent():
    legacy = Path.home() / 'AetherDevelopment'
    return legacy if legacy.is_dir() else Path.home() / 'FridayDevelopment'


def projects_home():
    desktop = Path.home() / 'Desktop'
    legacy = desktop / 'AetherProjects'
    return legacy if legacy.is_dir() else desktop / 'FridayProjects'


LEGACY_DISCOVERY_MAGIC = 'AETHER-DEVICE-1'
LEGACY_AES_SALT = b'AETHER-DASHBOARD-v1'


def artifact_home(base, *, logs=False):
    base = Path(base)
    legacy = base / ('Aether' if logs else 'AETHER')
    return legacy if legacy.is_dir() else base / ('Friday' if logs else 'FRIDAY')



DEV_BRANCH_PREFIX = 'friday-dev/'
LEGACY_DEV_BRANCH_PREFIX = 'aether-dev/'


def is_development_branch(name):
    return name.startswith((DEV_BRANCH_PREFIX, LEGACY_DEV_BRANCH_PREFIX))


LEGACY_PROFILES_DIR = '.aether_profiles'
LEGACY_HOME_DIR = '.aether'
LEGACY_BACKUP_DIR = '.aether_backup'


def _first_existing(legacy, fresh):
    """The folder a store already lives in (kept where it is, never moved), else the FRIDAY name."""
    return legacy if legacy.is_dir() else fresh


def profiles_home():
    """Browser profiles (FRIDAY's own Chrome with its Google sign-in) — an existing one is never moved."""
    return _first_existing(Path.home() / LEGACY_PROFILES_DIR, Path.home() / '.friday_profiles')


def reminders_home():
    return _first_existing(Path.home() / LEGACY_HOME_DIR / 'reminders', Path.home() / '.friday' / 'reminders')


BACKUP_DIR = '.friday_backup'
# a project's backups written before the rename are still skipped and still restorable
BACKUP_DIRS = (BACKUP_DIR, LEGACY_BACKUP_DIR)
TEMP_PREFIX = 'friday-'
# hidden working files of the coding agents, today's and those left by older versions
HIDDEN_PREFIXES = ('.friday', '.aether')

