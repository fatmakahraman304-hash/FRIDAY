"""Packages that are loaded when they are first used, and not when the app starts.

Every tool file is read at every start. One that says `import pyautogui` at its top makes each start 0.3 seconds longer, also on a day nobody asks for a key to be
pressed. With this the name stands in the file as before and the package comes with its first use:

    _PYAUTOGUI = installed("pyautogui")
    pyautogui = LazyModule("pyautogui", settings)

(A module's own `__getattr__` would not do: Python does not ask it for a bare name used inside that module.)
"""
from __future__ import annotations

import importlib
import importlib.util


def installed(name: str) -> bool:
    """Whether a package is there, without loading it. One left half installed counts as not there."""
    try:
        found = importlib.util.find_spec(name)
    except (ValueError, ImportError):
        found = None
    return found is not None


class LazyModule:
    """Stands for a package until something of it is asked for.

    `settings(package)` is called at every use and not only the first. The package is one for the whole app, and the files want different things of it (how long to
    wait between two keys): this way each has its own wish in force when it uses it, whoever used it before.
    """

    __slots__ = ("_LazyModule__held",)

    def __init__(self, name: str, settings=None):
        object.__setattr__(self, "_LazyModule__held", [name, settings, None])

    def __real(self):
        held = self.__held
        if held[2] is None:
            held[2] = importlib.import_module(held[0])
        if held[1]:
            held[1](held[2])
        return held[2]

    def __getattr__(self, name):
        return getattr(self.__real(), name)

    def __setattr__(self, name, value):
        setattr(self.__real(), name, value)

    def __dir__(self):
        return dir(self.__real())

    def __repr__(self):
        name, _settings, package = self.__held
        return f"<LazyModule {name}, {'loaded' if package else 'not loaded yet'}>"
