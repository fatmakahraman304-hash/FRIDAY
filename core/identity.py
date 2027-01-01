"""FRIDAY's name, and where everything of hers stands on this computer.

Standard library only: it is read before her other modules may load.
"""
import os
from pathlib import Path

NAME = 'FRIDAY'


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


def _memory_elsewhere():
    """A folder beside the usual ones that holds her memory: known by what is in it, whatever it is called."""
    base = local_base()
    try:
        found = sorted(f.parent for f in base.glob('*/long_term.json') if not linked(f.parent))
    except OSError:
        return ()
    return tuple(p for p in found if p != base / 'FridayAssistant')


# where else each of them may stand, the one to be used first standing first
def OLD_DATA():
    return (*_memory_elsewhere(), local_base() / 'FridayAssistant')


def OLD_LOGS():
    return (local_base() / 'Friday' / 'logs',)


def OLD_WORKSPACES():
    return (Path.home() / 'FridayDevelopment',)


def OLD_PROJECTS():
    return (Path.home() / 'Desktop' / 'FridayProjects',)


def OLD_REMINDERS():
    return (Path.home() / '.friday' / 'reminders',)


def OLD_PLUGINS():
    return (Path.home() / '.friday' / 'user_plugins',)


def OLD_TRUST():
    """The updater's trust store: whose signature an update must carry."""
    base = local_base() if os.name == 'nt' else Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return (base / 'FRIDAY' / 'update-trust',)


def OLD_PICTURES():
    return tuple(Path.home() / folder / 'FRIDAY' for folder in ('Pictures', 'Resimler'))


def data_home():
    new, usual = system_home() / 'veri', local_base() / 'FridayAssistant'
    if not usual_base():
        new = usual
    if new.is_dir() and not (new != usual and usual.is_dir() and not linked(usual)):      # asked many times a second: no search when it stands there
        return new
    return _in_use(new, OLD_DATA())


def logs_home():
    olds = OLD_LOGS()
    return _in_use(system_home() / 'kayitlar' if usual_base() else olds[0], olds)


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
    return base / 'FRIDAY'


DEV_BRANCH_PREFIX = 'friday-dev/'


def is_development_branch(name):
    return name.startswith(DEV_BRANCH_PREFIX)


def reminders_home():
    return _in_use(system_home() / 'hatirlaticilar', OLD_REMINDERS())


BACKUP_DIR = '.friday_backup'          # a project's own backups
HIDDEN_PREFIX = '.friday'              # working files of the coding agents
