"""FRIDAY display identity and narrowly scoped, read-only legacy compatibility.

Legacy names here are identifiers, never UI labels. Do not delete or rename
existing user stores, Android identities, updater journals or third-party APIs.
"""
import os
from pathlib import Path

NAME = 'FRIDAY'
LEGACY_DATA_DIR = 'AetherMurat'
LEGACY_WORKSPACE = 'Murat'
LEGACY_RESULTS = 'AETHER'
LEGACY_LOGS = 'Aether'


def linked(path):
    """A link to a folder elsewhere (core/one_home.py leaves one where a folder used to be)."""
    return path.is_symlink() or path.is_junction()


def _in_use(new, olds):
    """An old folder that is still a real one stays in use until core/one_home.py has moved it whole; else the new place."""
    return next((o for o in olds if o.is_dir() and not linked(o)), new)


def home():
    """The one folder of everything FRIDAY makes and keeps on this computer."""
    return Path.home() / 'FRIDAY'


def system_home():
    """What FRIDAY needs herself. The dot keeps her own file searches out of it."""
    return home() / '.sistem'


def _default_base():
    return Path.home() / 'AppData' / 'Local' if os.name == 'nt' else Path.home() / '.local' / 'share'


def local_base():
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME')
    return Path(base) if base else _default_base()


def usual_base():
    """False when the data folder was put somewhere else on purpose (a test, a portable copy): then it stays there."""
    return os.path.normcase(local_base()) == os.path.normcase(_default_base())


# where older versions kept each of them, the one they used first standing first
def OLD_DATA():
    return local_base() / LEGACY_DATA_DIR, local_base() / 'FridayAssistant'


def OLD_LOGS():
    return local_base() / LEGACY_LOGS / 'logs', local_base() / 'Friday' / 'logs'


def OLD_WORKSPACES():
    return Path.home() / 'AetherDevelopment', Path.home() / 'FridayDevelopment'


def OLD_PROJECTS():
    return Path.home() / 'Desktop' / 'AetherProjects', Path.home() / 'Desktop' / 'FridayProjects'


def OLD_REMINDERS():
    return Path.home() / LEGACY_HOME_DIR / 'reminders', Path.home() / '.friday' / 'reminders'


def OLD_PLUGINS():
    return (Path.home() / '.friday' / 'user_plugins',)


def OLD_TRUST():
    """The updater's trust store: whose signature an update must carry."""
    base = local_base() if os.name == 'nt' else Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return (base / 'FRIDAY' / 'update-trust',)


def OLD_PICTURES():
    return tuple(Path.home() / folder / name for folder in ('Pictures', 'Resimler') for name in (LEGACY_RESULTS, 'FRIDAY'))


def data_home():
    olds = OLD_DATA()
    return _in_use(system_home() / 'veri' if usual_base() else olds[1], olds)


def logs_home():
    olds = OLD_LOGS()
    return _in_use(system_home() / 'kayitlar' if usual_base() else olds[1], olds)


def coder_home():
    old = local_base() / 'FRIDAY-KodAjani'
    return _in_use(system_home() / 'kod-ajani' if usual_base() else old, (old,))


def usual_trust():
    default = _default_base() if os.name == 'nt' else Path.home() / '.config'
    return os.path.normcase(OLD_TRUST()[0].parents[1]) == os.path.normcase(default)


def trust_home():
    old = OLD_TRUST()
    return _in_use(system_home() / 'guncelleme-guven' if usual_trust() else old[0], old)


def workspace_parent():
    return _in_use(system_home() / 'gelistirme', OLD_WORKSPACES())


def projects_home():
    return _in_use(home() / 'Projeler', OLD_PROJECTS())


def pictures_home():
    return _in_use(home() / 'Resimler', OLD_PICTURES())


def plugins_home():
    return _in_use(system_home() / 'eklentiler', OLD_PLUGINS())


def works_home():
    """Where results go ("Belgeler/FRIDAY" in older versions)."""
    return _in_use(home(), (Path.home() / 'Documents' / 'FRIDAY',))


def artifact_home(base):
    base = Path(base)
    return _in_use(base / 'FRIDAY', (base / LEGACY_RESULTS,))


DEV_BRANCH_PREFIX = 'friday-dev/'
LEGACY_DEV_BRANCH_PREFIX = 'aether-dev/'


def is_development_branch(name):
    return name.startswith((DEV_BRANCH_PREFIX, LEGACY_DEV_BRANCH_PREFIX))


LEGACY_PROFILES_DIR = '.aether_profiles'
LEGACY_HOME_DIR = '.aether'
LEGACY_BACKUP_DIR = '.aether_backup'


def reminders_home():
    return _in_use(system_home() / 'hatirlaticilar', OLD_REMINDERS())



BACKUP_DIR = '.friday_backup'
# a project's backups written before the rename are still skipped and still restorable
BACKUP_DIRS = (BACKUP_DIR, LEGACY_BACKUP_DIR)
# hidden working files of the coding agents, today's and those left by older versions
HIDDEN_PREFIXES = ('.friday', '.aether')
