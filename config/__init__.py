"""The settings as they are saved (memory/config_manager.py), and which system this is, in the words the tools use."""
import platform


def get_config() -> dict:
    from memory.config_manager import load_api_keys          # not before it is asked for: that file reads this package
    try:
        return load_api_keys()
    except Exception as exc:                     # noqa: BLE001 - a vault that does not open: the tools go on with what they can know themselves
        from core.swallowed import note
        note(exc)
        return {}


def get_os() -> str:
    """"windows", "mac" or "linux": what the user chose at the first start, else what the computer says."""
    here = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
    return str(get_config().get("os_system") or here).lower()


def is_windows() -> bool:
    return get_os() == "windows"


def is_mac() -> bool:
    return get_os() == "mac"


def is_linux() -> bool:
    return get_os() == "linux"
