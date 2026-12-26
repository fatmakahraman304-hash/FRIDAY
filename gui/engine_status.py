"""How the voice session stands, in words. Ready means the session was opened; nothing here asks the network."""
PHASES = {
    "initial": ("beklemede", "TEXT_DIM"),
    "connecting": ("bağlanıyor", "PRI"),
    "ready": ("hazır", "GREEN"),
    "retry": ("yeniden bağlanıyor", "ACC"),
    "configuration": ("anahtar gerekli", "ACC"),
    "error": ("bağlantı hatası", "RED"),
    "offline": ("bağlı değil", "TEXT_DIM"),
}


def engine_status(phase):
    return PHASES.get(phase, PHASES["initial"])
