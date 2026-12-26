"""The three looks FRIDAY has, in one place: Kor (ember), Fırtına (storm) and Kristal (crystal).

Choosing a core chooses its colours everywhere: the core itself, the hologram face, the
window's palette (`gui.theme`) and, under the same names, the web pages (`web/friday-theme.css`,
`web/reactor.js`). Plain data, so anything may import it without Qt."""
from __future__ import annotations

DEFAULT = "kor"
NAMES = {"kor": "Kor", "buz": "Fırtına", "mor": "Kristal"}
ABOUT = {"kor": "Dönen metal halkaların içinde yanan ateş",
         "buz": "Mavi manyetik alan ve ışık diski",
         "mor": "İç içe dönen mor cam kristal"}

# Light, from white-hot down to the deepest glow, plus the opposite accent and the rings' metal.
LIGHT = {
    "kor": dict(hot=(255, 244, 222), a=(255, 178, 84), b=(255, 84, 62), c=(168, 26, 70), cool=(150, 214, 255), metal=(38, 20, 24)),
    "buz": dict(hot=(240, 252, 255), a=(128, 220, 255), b=(44, 140, 255), c=(40, 50, 190), cool=(255, 196, 120), metal=(14, 26, 44)),
    "mor": dict(hot=(255, 242, 255), a=(255, 150, 214), b=(178, 84, 255), c=(78, 40, 190), cool=(140, 236, 230), metal=(30, 20, 48)),
}

# The face: skin from shadow to highlight at these brightnesses, and the light along its edge.
SKIN_AT = (0.0, .16, .36, .56, .76, 1.0)
SKIN = {
    "kor": ("#14060a", "#4a1018", "#b8362c", "#ff8a42", "#ffd08a", "#fff6e6"),
    "buz": ("#050a18", "#0c2350", "#1f5fc0", "#4fb4ff", "#b0e8ff", "#f6fdff"),
    "mor": ("#0d0618", "#2c1260", "#7a36d0", "#c878ff", "#f6b8f4", "#fff4ff"),
}
EDGE = {"kor": "#9ad8ff", "buz": "#ffc890", "mor": "#9cf0e6"}

# The window's palette (gui.theme.C). GREEN means "listening / fine", RED "stop / danger" in every look.
WINDOW = {
    "kor": dict(BG="#07050a", PANEL="#120b10", PANEL2="#21131a", BORDER="#4b2a2e", BORDER_B="#ff8a4a", BORDER_A="#a4552f",
                PRI="#ffb254", PRI_DIM="#ffcf97", PRI_GHO="#3a1c1e", ACC="#ff7a4a", ACC2="#fff0d8", GREEN="#8fd8ff", GREEN_D="#2d5f7c",
                RED="#ff5262", MUTED_C="#93838a", TEXT="#f8efe6", TEXT_DIM="#b3a29f", TEXT_MED="#dccbc3", WHITE="#fffdfa",
                DARK="#040306", BAR_BG="#1d1117"),
    "buz": dict(BG="#04070d", PANEL="#0a111b", PANEL2="#112033", BORDER="#24425f", BORDER_B="#5cb8ff", BORDER_A="#2f74ab",
                PRI="#8adaff", PRI_DIM="#b9e9ff", PRI_GHO="#12304a", ACC="#4a9dff", ACC2="#eefaff", GREEN="#ffc878", GREEN_D="#7c5a2a",
                RED="#ff5f68", MUTED_C="#7f8f9f", TEXT="#eaf6ff", TEXT_DIM="#94aabd", TEXT_MED="#c3d8e8", WHITE="#fcfeff",
                DARK="#020408", BAR_BG="#0e1a29"),
    "mor": dict(BG="#07050d", PANEL="#100b1a", PANEL2="#1e1330", BORDER="#412a5e", BORDER_B="#c884ff", BORDER_A="#7c46b4",
                PRI="#eba6ff", PRI_DIM="#f5cfff", PRI_GHO="#321f4d", ACC="#b06cff", ACC2="#fff0ff", GREEN="#92eee4", GREEN_D="#2d7069",
                RED="#ff5c7a", MUTED_C="#8d839b", TEXT="#f6eeff", TEXT_DIM="#aa9bbd", TEXT_MED="#d5c6e6", WHITE="#fffcff",
                DARK="#040209", BAR_BG="#1a112a"),
}


def known(kind) -> str:
    """`kind` if it is one of the three, otherwise the default."""
    kind = str(kind or "").strip().lower()
    return kind if kind in NAMES else DEFAULT
