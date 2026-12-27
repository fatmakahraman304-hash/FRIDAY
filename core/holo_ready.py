"""Models that are on the Holo Masa at once, without the internet: drawn here, part by part, to real proportions."""
from __future__ import annotations

import math


def _jet() -> dict:
    lie = [0, 0, -90]                                                     # a profile turned around y, laid along x

    def ring(points, mat, **more):
        return {"type": "lathe", "points": points, "rot": lie, "mat": mat, **more}

    def stage(x, hub, tip, n, chord, mat="titanium", twist=28, pitch=38, wide=.07):
        return [ring([[hub * .55, x - wide / 2], [hub, x - wide / 2], [hub, x + wide / 2], [hub * .55, x + wide / 2], [hub * .55, x - wide / 2]], "dark_steel"),
                {"type": "blade", "len": tip - hub, "chord": chord, "tip": chord * .82, "twist": twist, "pitch": pitch, "thick": .1, "at": [x, hub - .005, 0], "mat": mat,
                 "repeat": {"n": n, "around": "x"}}]
    turn, core = {"axis": "x", "speed": 3.2}, {"axis": "x", "speed": -5.5}
    low = [s for i in range(3) for s in stage(-.78 + i * .13, .27 - i * .012, .47 - i * .02, 34, .075)]
    high = [s for i in range(7) for s in stage(-.33 + i * .092, .2 + i * .008, .365 - i * .016, 38, .056, "steel")]
    lpt = [s for i in range(4) for s in stage(.93 + i * .125, .27 - i * .006, .43 + i * .03, 44, .075, "steel", -30, -32)]
    return {"title": "Turbofan uçak motoru", "info": "Havanın çoğu çekirdeğin çevresinden geçer; itişin büyük bölümünü öndeki fan verir", "size_m": 4.6, "turn": 38, "parts": [
        {"name": "Kaporta", "info": "Havayı fana düzgün verir ve gürültüyü keser.", "explode": [0, 1.75, 0], "shapes": [
            ring([[1.0, -1.62], [1.06, -1.7], [1.14, -1.68], [1.2, -1.5], [1.235, -1.1], [1.22, -.5], [1.15, .15], [1.06, .55], [1.04, .55], [1.07, .1], [1.08, -.5], [1.06, -1.1], [1.0, -1.45], [1.0, -1.62]], "white"),
            ring([[.995, -1.6], [1.05, -1.71], [1.15, -1.69], [1.195, -1.52], [1.201, -1.5], [1.15, -1.7], [1.05, -1.725], [.99, -1.61], [.995, -1.6]], "chrome")]},
        {"name": "Fan", "info": "Tek başına itişin yaklaşık yüzde 80'ini üretir.", "explode": [-1.75, 0, 0], "spin": turn, "shapes": [
            {"type": "blade", "len": .76, "chord": .27, "tip": .33, "twist": 34, "pitch": 26, "thick": .07, "at": [-1.17, .275, 0], "mat": "titanium", "repeat": {"n": 22, "around": "x"}},
            ring([[0, -1.3], [.29, -1.3], [.29, -1.02], [0, -1.02]], "dark_steel")]},
        {"name": "Burun konisi", "info": "Havayı kanatlara yayar, buz tutmasını önler.", "explode": [-2.35, 0, 0], "spin": turn, "shapes": [
            ring([[0, -1.72], [.05, -1.7], [.13, -1.6], [.21, -1.46], [.285, -1.31], [0, -1.31]], "black"),
            {"type": "tube", "points": [[-1.69, .06, 0], [-1.6, .1, .09], [-1.5, 0, .19], [-1.42, -.17, .165], [-1.36, -.26, .02]], "r": .012, "mat": "white"}]},
        {"name": "Fan çıkış kanatçıkları", "info": "Dönen havayı düzeltir; gövdeyi de taşır.", "explode": [-1.1, 0, 0], "shapes": [
            {"type": "blade", "len": .53, "chord": .16, "tip": .17, "twist": 6, "pitch": 8, "thick": .09, "at": [-.62, .545, 0], "mat": "aluminium", "repeat": {"n": 40, "around": "x"}},
            ring([[.52, -.74], [.55, -.74], [.55, -.5], [.52, -.5], [.52, -.74]], "aluminium"), ring([[1.055, -.74], [1.08, -.74], [1.08, -.5], [1.055, -.5], [1.055, -.74]], "aluminium")]},
        {"name": "Alçak basınç kompresörü", "info": "Çekirdeğe giren havayı ilk kez sıkıştırır; fanla aynı milde döner.", "explode": [-.75, 0, 0], "spin": turn, "shapes": low},
        {"name": "Yüksek basınç kompresörü", "info": "Havayı 30-40 kat sıkıştırır; sıcaklık 600 dereceyi geçer.", "explode": [-.15, 0, 0], "spin": core, "shapes": high},
        {"name": "Yanma odası", "info": "Yakıt burada yanar; alev 2000 dereceye yaklaşır.", "explode": [.45, 0, 0], "shapes": [
            ring([[.2, .4], [.24, .36], [.4, .36], [.44, .42], [.45, .62], [.4, .74], [.385, .73], [.43, .61], [.42, .43], [.39, .38], [.25, .38], [.215, .42], [.22, .62], [.26, .73], [.245, .74], [.2, .62], [.2, .4]], "copper"),
            {"type": "torus", "r": .325, "wire": .045, "at": [.55, 0, 0], "rot": lie, "mat": "glow_orange"},
            {"type": "cylinder", "r": .022, "h": .16, "at": [.33, .325, 0], "rot": lie, "mat": "brass", "repeat": {"n": 20, "around": "x"}},
            {"type": "tube", "points": [[.27, .325, 0], [.25, .42, 0], [.27, .5, .01]], "r": .01, "mat": "steel", "repeat": {"n": 20, "around": "x"}}]},
        {"name": "Yakıt halkası", "info": "Yakıtı yirmi püskürtücüye eşit dağıtır.", "explode": [.3, .95, 0], "shapes": [{"type": "torus", "r": .505, "wire": .017, "at": [.27, 0, 0], "rot": lie, "mat": "steel"}]},
        {"name": "Yüksek basınç türbini", "info": "En sıcak dönen parça; kanatları tek kristalden dökülür ve içinden hava geçirilir.", "explode": [.85, 0, 0], "spin": core, "shapes": stage(.81, .27, .415, 48, .075, "brass", -34, -34)},
        {"name": "Alçak basınç türbini", "info": "Kalan enerjiyi alıp fanı döndürür.", "explode": [1.25, 0, 0], "spin": turn, "shapes": lpt},
        {"name": "İç mil", "info": "Arkadaki türbini öndeki fana bağlar; dış milin içinden geçer.", "explode": [0, -1.35, 0], "spin": turn, "shapes": [
            {"type": "cylinder", "r": .062, "h": 2.45, "hole": .04, "at": [.14, 0, 0], "rot": lie, "mat": "chrome"},
            {"type": "gear", "r": .085, "teeth": 28, "h": .1, "hole": .05, "at": [-1.02, 0, 0], "rot": lie, "mat": "steel"}, {"type": "gear", "r": .085, "teeth": 28, "h": .1, "hole": .05, "at": [1.3, 0, 0], "rot": lie, "mat": "steel"}]},
        {"name": "Dış mil", "info": "Yüksek basınç türbinini kompresörüne bağlar.", "explode": [.1, -.95, 0], "spin": core, "shapes": [{"type": "cylinder", "r": .105, "h": 1.18, "hole": .08, "at": [.24, 0, 0], "rot": lie, "mat": "steel"}]},
        {"name": "Çekirdek gövdesi", "info": "Basıncı ve sıcaklığı içeride tutar.", "explode": [0, -1.95, 0], "shapes": [
            ring([[.54, -.86], [.55, -.86], [.52, -.45], [.46, .1], [.475, .4], [.5, .7], [.52, 1.0], [.56, 1.36], [.55, 1.36], [.51, 1.0], [.49, .7], [.465, .4], [.45, .1], [.51, -.45], [.54, -.86]], "steel"),
            *[ring([[.47 + d, x - .02], [.515 + d, x - .02], [.515 + d, x + .02], [.47 + d, x + .02], [.47 + d, x - .02]], "dark_steel") for x, d in ((-.42, .035), (.12, -.012), (.78, .025))],
            {"type": "cylinder", "r": .009, "h": .06, "at": [.12, .487, 0], "rot": lie, "mat": "chrome", "repeat": {"n": 36, "around": "x"}}]},
        {"name": "Lüle ve arka koni", "info": "Sıcak gazı hızlandırıp geriye atar.", "explode": [2.0, 0, 0], "shapes": [
            ring([[.55, 1.36], [.565, 1.36], [.53, 1.7], [.44, 1.98], [.43, 1.98], [.515, 1.7], [.55, 1.36]], "dark_steel"),
            ring([[0, 1.42], [.26, 1.42], [.27, 1.55], [.2, 1.85], [.08, 2.15], [0, 2.22]], "titanium")]}]}


def _engine() -> dict:
    gap, throw, length, speed = .62, .24, .86, 4.5
    at = [gap * (i - 1.5) for i in range(4)]
    phase = (0, 180, 180, 0)
    top = throw + length                                                  # the piston pin at the upper dead centre; the crank's axis is y = 0
    lie = [0, 0, 90]
    bore, half = .255, 1.3

    def round_hole(cx, r, n=40):
        return [[cx + math.cos(i / n * math.tau) * r, -math.sin(i / n * math.tau) * r] for i in range(n)]
    crank = [{"type": "cylinder", "r": .085, "h": .24, "at": [x, 0, 0], "rot": lie, "mat": "chrome"} for x in [gap * (i - 2) for i in range(5)]]
    crank += [{"type": "cylinder", "r": .085, "h": .3, "at": [half + .13, 0, 0], "rot": lie, "mat": "steel"}, {"type": "cylinder", "r": .085, "h": .36, "at": [-half - .16, 0, 0], "rot": lie, "mat": "steel"}]
    for x, ph in zip(at, phase):
        s = math.cos(math.radians(ph))
        crank.append({"type": "cylinder", "r": .08, "h": .2, "at": [x, throw * s, 0], "rot": lie, "mat": "chrome"})
        for d in (-.14, .14):
            crank.append({"type": "extrude", "points": [[-.11, .33], [.11, .33], [.13, .1], [.29, -.12], [.27, -.27], [.13, -.36], [-.13, -.36], [-.27, -.27], [-.29, -.12], [-.13, .1]],
                          "h": .075, "bevel": .015, "at": [x + d, 0, 0], "rot": [-90 if s > 0 else 90, 0, 90], "mat": "iron"})
    parts = [
        {"name": "Motor bloğu", "info": "Silindirleri taşır; yanma basıncını ve ısıyı karşılar.", "explode": [0, 0, -1.9], "shapes": [
            {"type": "extrude", "points": [[-half, -.36], [half, -.36], [half, .36], [-half, .36]], "holes": [round_hole(x, bore) for x in at], "h": .86, "bevel": .03, "at": [0, 1.06, 0], "mat": "aluminium"},
            {"type": "box", "size": [half * 2, .72, .07], "round": .02, "at": [0, .28, -.42], "rot": [-7, 0, 0], "mat": "aluminium"}, {"type": "box", "size": [half * 2, .72, .07], "round": .02, "at": [0, .28, .42], "rot": [7, 0, 0], "mat": "aluminium"},
            {"type": "box", "size": [.05, .8, .12], "round": .02, "at": [-half + .12, 1.05, .39], "mat": "aluminium", "repeat": {"n": 9, "step": [.295, 0, 0]}},
            {"type": "cylinder", "r": .055, "h": .1, "at": [-.93, 1.2, .4], "rot": [90, 0, 0], "mat": "brass", "repeat": {"n": 4, "step": [gap, 0, 0]}}]},
        {"name": "Silindir gömlekleri", "info": "Pistonun kaydığı sert ve pürüzsüz yüzey.", "explode": [0, 0, 1.7], "shapes": [
            {"type": "cylinder", "r": bore, "h": .84, "hole": bore - .02, "at": [at[0], 1.06, 0], "mat": "steel", "repeat": {"n": 4, "step": [gap, 0, 0]}}]},
        {"name": "Krank mili", "info": "Pistonların inip çıkmasını dönmeye çevirir.", "explode": [0, -.75, 0], "spin": {"axis": "x", "speed": speed}, "shapes": crank}]
    for i, (x, ph) in enumerate(zip(at, phase)):
        link = {"throw": throw, "len": length, "phase": ph, "speed": speed, "at": [x, 0, 0]}
        parts.append({"name": f"Piston {i + 1}", "group": "Pistonlar", "info": "Yanan gazın itişini biyele verir; dakikada binlerce kez inip çıkar.", "explode": [0, .85, 0], "link": {**link, "role": "piston"}, "shapes": [
            {"type": "lathe", "points": [[0, top + .1], [.19, top + .1], [.2, top + .13], [.226, top + .13], [.232, top + .12], [.232, top + .1], [.215, top + .1], [.215, top + .08], [.232, top + .08], [.232, top + .055], [.215, top + .055], [.215, top + .035],
                                         [.232, top + .035], [.232, top - .17], [.205, top - .17], [.205, top + .02], [0, top + .05]], "at": [x, 0, 0], "mat": "aluminium"},
            {"type": "torus", "r": .222, "wire": .009, "at": [x, top + .09, 0], "mat": "dark_steel"}, {"type": "torus", "r": .222, "wire": .009, "at": [x, top + .045, 0], "mat": "dark_steel"},
            {"type": "cylinder", "r": .05, "h": .4, "hole": .025, "at": [x, top, 0], "rot": lie, "mat": "chrome"}]})
        parts.append({"name": f"Biyel kolu {i + 1}", "group": "Biyeller", "info": "Pistonu krank miline bağlar.", "explode": [0, .1, 0], "link": {**link, "role": "rod"}, "shapes": [
            {"type": "cylinder", "r": .082, "h": .1, "hole": .052, "at": [x, top, 0], "rot": lie, "mat": "steel"}, {"type": "cylinder", "r": .135, "h": .15, "hole": .082, "at": [x, throw, 0], "rot": lie, "mat": "steel"},
            {"type": "extrude", "points": [[-.05, -.33], [.05, -.33], [.085, .33], [-.085, .33]], "h": .055, "bevel": .012, "at": [x, throw + .465, 0], "rot": [90, 0, 90], "mat": "steel"},
            {"type": "cylinder", "r": .02, "h": .2, "at": [x, throw, .115], "mat": "chrome"}, {"type": "cylinder", "r": .02, "h": .2, "at": [x, throw, -.115], "mat": "chrome"}]})
    valves = [(x + dx, z) for x in at for dx in (-.09, .09) for z in (-.1, .1)]
    parts += [
        {"name": "Silindir kapağı", "info": "Yanma odasının tavanı; hava ve egzoz kanalları içindedir.", "explode": [0, 1.75, 0], "shapes": [
            {"type": "box", "size": [half * 2, .3, .74], "round": .03, "at": [0, 1.66, 0], "mat": "aluminium"},
            {"type": "cylinder", "r": .095, "h": .16, "hole": .075, "at": [at[0], 1.66, .42], "rot": [90, 0, 0], "mat": "aluminium", "repeat": {"n": 4, "step": [gap, 0, 0]}}]},
        {"name": "Kapak contası", "info": "Blokla kapak arasını sızdırmaz yapar.", "explode": [0, 1.4, 0], "shapes": [
            {"type": "extrude", "points": [[-half, -.36], [half, -.36], [half, .36], [-half, .36]], "holes": [round_hole(x, bore + .005) for x in at], "h": .018, "at": [0, 1.5, 0], "mat": "copper"}]},
        {"name": "Supaplar", "info": "Silindir başına dört: ikisi havayı alır, ikisi egzozu bırakır.", "explode": [0, 2.35, 0], "shapes": [
            s for x, z in valves for s in ({"type": "lathe", "points": [[0, 1.515], [.07, 1.515], [.072, 1.525], [.03, 1.56], [.013, 1.6], [.013, 1.98], [0, 1.98]], "at": [x, 0, z], "mat": "steel"},
                                           {"type": "coil", "r": .035, "wire": .006, "h": .13, "turns": 5, "at": [x, 1.89, z], "mat": "dark_steel"})]},
        {"name": "Emme eksantrik mili", "info": "Hava supaplarını zamanında açar.", "group": "Eksantrikler", "explode": [0, 2.95, -.35], "spin": {"axis": "x", "speed": speed / 2, "at": [0, 2.06, -.1]}, "shapes": _cam(at, -.1)},
        {"name": "Egzoz eksantrik mili", "info": "Egzoz supaplarını zamanında açar.", "group": "Eksantrikler", "explode": [0, 2.95, .35], "spin": {"axis": "x", "speed": speed / 2, "at": [0, 2.06, .1]}, "shapes": _cam(at, .1)},
        {"name": "Bujiler", "info": "Sıkışan karışımı kıvılcımla ateşler.", "explode": [0, 3.5, 0], "shapes": [
            {"type": "lathe", "points": [[0, 1.5], [.008, 1.5], [.01, 1.54], [.02, 1.55], [.022, 1.68], [.036, 1.69], [.036, 1.75], [.02, 1.77], [.018, 1.95], [.01, 1.96], [.01, 2.0], [0, 2.0]], "at": [at[0], 0, 0], "mat": "white", "repeat": {"n": 4, "step": [gap, 0, 0]}},
            {"type": "cylinder", "r": .042, "h": .05, "sides": 6, "at": [at[0], 1.71, 0], "mat": "chrome", "repeat": {"n": 4, "step": [gap, 0, 0]}}]},
        {"name": "Üst kapak", "info": "Eksantriklerin üstünü örter, yağı içeride tutar.", "explode": [0, 4.1, 0], "shapes": [
            {"type": "box", "size": [half * 2, .05, .05], "round": .01, "at": [0, 1.86, .345], "mat": "paint_red"}, {"type": "box", "size": [half * 2, .05, .05], "round": .01, "at": [0, 1.86, -.345], "mat": "paint_red"},
            {"type": "box", "size": [half * 2, .4, .03], "round": .01, "at": [0, 2.04, .355], "mat": "paint_red"}, {"type": "box", "size": [half * 2, .4, .03], "round": .01, "at": [0, 2.04, -.355], "mat": "paint_red"},
            {"type": "box", "size": [half * 2, .04, .74], "round": .015, "at": [0, 2.25, 0], "mat": "paint_red"}, {"type": "box", "size": [half * 1.8, .02, .03], "round": .008, "at": [0, 2.278, -.2], "mat": "chrome", "repeat": {"n": 5, "step": [0, 0, .1]}},
            {"type": "cylinder", "r": .085, "h": .07, "round": .02, "at": [1.02, 2.3, 0], "mat": "black"}]},
        {"name": "Yağ karteri", "info": "Yağı toplar; pompa buradan bütün motora basar.", "explode": [0, -1.75, 0], "shapes": [
            {"type": "extrude", "points": [[-half, -.46], [half, -.46], [half, .46], [-half, .46]], "holes": [[[-half + .05, .41], [half - .05, .41], [half - .05, -.41], [-half + .05, -.41]]], "h": .32, "bevel": .015, "at": [0, -.22, 0], "mat": "iron"},
            {"type": "box", "size": [half * 2, .04, .92], "round": .015, "at": [0, -.4, 0], "mat": "iron"}, {"type": "cylinder", "r": .035, "h": .05, "sides": 6, "at": [.9, -.44, .2], "mat": "brass"}]},
        {"name": "Volan", "info": "Ağırlığıyla dönüşü düzgün tutar; marş dişlisi çevresindedir.", "explode": [1.35, 0, 0], "spin": {"axis": "x", "speed": speed}, "shapes": [
            {"type": "gear", "r": .52, "teeth": 110, "h": .05, "hole": .44, "tooth": .025, "at": [half + .2, 0, 0], "rot": lie, "mat": "steel"}, {"type": "cylinder", "r": .47, "h": .09, "hole": .085, "at": [half + .2, 0, 0], "rot": lie, "mat": "dark_steel"},
            {"type": "cylinder", "r": .022, "h": .13, "at": [half + .2, .17, 0], "rot": lie, "mat": "chrome", "repeat": {"n": 8, "around": "x"}}]},
        {"name": "Zamanlama dişlileri", "info": "Krankın iki turunda eksantrikler bir tur döner.", "explode": [-1.2, 0, 0], "shapes": [
            {"type": "gear", "r": .17, "teeth": 22, "h": .08, "hole": .085, "at": [-half - .2, 0, 0], "rot": lie, "mat": "steel"}, {"type": "gear", "r": .098, "teeth": 24, "h": .06, "hole": .04, "at": [-half - .2, 2.06, -.1], "rot": lie, "mat": "steel"},
            {"type": "gear", "r": .098, "teeth": 24, "h": .06, "hole": .04, "at": [-half - .2, 2.06, .1], "rot": lie, "mat": "steel"},
            {"type": "tube", "closed": True, "points": [[-half - .2, -.17, 0], [-half - .2, -.09, .15], [-half - .2, .3, .185], [-half - .2, 1.2, .2], [-half - .2, 2.02, .2], [-half - .2, 2.15, .12], [-half - .2, 2.16, -.12], [-half - .2, 2.02, -.2], [-half - .2, 1.2, -.2], [-half - .2, .3, -.185], [-half - .2, -.09, -.15]], "r": .016, "mat": "black"}]}]
    return {"title": "Dört silindirli motor", "info": "Sıralı dört silindir, üstten çift eksantrik, on altı supap", "size_m": .72, "turn": 14, "parts": parts}


def _cam(at, z):
    out = [{"type": "cylinder", "r": .035, "h": 2.75, "at": [-.06, 2.06, z], "rot": [0, 0, 90], "mat": "steel"}]
    for i, x in enumerate(at):
        turn = (0, 90, 270, 180)[i] + (40 if z > 0 else 0)
        for dx in (-.09, .09):
            out.append({"type": "extrude", "points": [[math.cos(a) * .055, math.sin(a) * .055] for a in [math.radians(20 + k * 20) for k in range(17)]] + [[.088, -.02], [.092, 0], [.088, .02]], "h": .06, "at": [x + dx, 2.06, z], "rot": [turn, 0, 90], "mat": "chrome"})
    return out


def _villa() -> dict:
    H, T = 3.0, .25

    def wall(a, b, y, holes=(), mat="plaster", h=H, t=T):
        """Boxes of a wall from a to b (metres) around its openings (from, width, sill, height); the panes come beside them."""
        (x1, z1), (x2, z2) = a, b
        long, turn = math.hypot(x2 - x1, z2 - z1), math.degrees(math.atan2(-(z2 - z1), x2 - x1))
        ux, uz = (x2 - x1) / long, (z2 - z1) / long
        solid, panes = [], []

        def piece(s, w, low, high, box=solid, thick=t, m=mat):
            if w > .01 and high > .01:
                box.append({"type": "box", "size": [w, high, thick], "at": [x1 + ux * (s + w / 2), y + low + high / 2, z1 + uz * (s + w / 2)], "rot": [0, turn, 0], "mat": m})
        pos = 0.0
        for s, w, sill, high in sorted(holes):
            piece(pos, s - pos, 0, h)
            piece(s, w, 0, sill)
            piece(s, w, sill + high, h - sill - high)
            piece(s, w, sill, high, panes, .03, "glass")
            n = max(1, round(w / 1.4))
            for k in range(n + 1):
                piece(s + (w - .06) * k / n, .06, sill, high, panes, .1, "black")
            piece(s, w, sill, .06, panes, .1, "black")
            piece(s, w, sill + high - .06, .06, panes, .1, "black")
            pos = s + w
        piece(pos, long - pos, 0, h)
        return solid, panes

    def level(y, walls):
        solid, panes = [], []
        for w in walls:
            s, p = wall(*w[:2], y, *w[2:])
            solid += s
            panes += p
        return solid, panes
    g_wall, g_glass = level(0, [((-6, -4), (6, -4), [(1, 1.6, .9, 1.4), (8.2, 2, .9, 1.4)]), ((6, -4), (6, 4), [(3.4, 4, .1, 2.6)]), ((6, 4), (-1.5, 4), [(.4, 6.6, .05, 2.65)]), ((-1.5, 4), (-1.5, 2.6)),
                                ((-1.5, 2.6), (-6, 2.6), [(1.2, 1.1, 0, 2.3)], "wood"), ((-6, 2.6), (-6, -4), [(2.2, 1.8, .9, 1.4)])])
    g_in = level(0, [((-1.5, 2.6), (-1.5, -.6), [(1.2, .9, 0, 2.1)], "plaster", H, .12), ((-6, -.6), (-1.5, -.6), [(1.6, .9, 0, 2.1)], "plaster", H, .12), ((1.6, -4), (1.6, -1.4), (), "plaster", H, .12)])[0]
    f = H + .3
    u_wall, u_glass = level(f, [((-3, -4), (7, -4), [(1.4, 1.6, .9, 1.4), (6.6, 1.8, .9, 1.4)], "wood"), ((7, -4), (7, 3), [(3.6, 2.8, .1, 2.5)], "wood"), ((7, 3), (-3, 3), [(.5, 4, .1, 2.5), (5.6, 3.8, .1, 2.5)], "wood"), ((-3, 3), (-3, -4), [(2.4, 2, .1, 2.5)], "wood")])
    u_in = level(f, [((2, 3), (2, -4), [(4.6, .9, 0, 2.1)], "plaster", H, .12), ((-3, -1), (.13, -1), [(1.9, .9, 0, 2.1)], "plaster", H, .12)])[0]
    rise, going = (H + .3) / 19, .27                                     # nineteen risers of 17,4 cm, 27 cm treads
    slope = math.degrees(math.atan2(rise, going))
    stair = [{"type": "box", "size": [1.05, .05, .3], "round": .01, "at": [.85, rise - .025, 1.9 - going / 2], "mat": "light_wood", "repeat": {"n": 18, "step": [0, rise, -going]}},
             *[{"type": "box", "size": [.05, .26, 5.9], "at": [x, 1.5, -.62], "rot": [slope, 0, 0], "mat": "dark_steel"} for x in (.35, 1.35)]]
    soft = [{"type": "box", "size": [2.6, .42, .95], "round": .1, "at": [3.6, .28, 1.0], "mat": "fabric"}, {"type": "box", "size": [2.6, .45, .25], "round": .1, "at": [3.6, .62, .62], "mat": "fabric"},
            {"type": "box", "size": [1.2, .08, .7], "round": .02, "at": [3.6, .4, 2.3], "mat": "wood"}, {"type": "box", "size": [2.4, .9, .65], "round": .02, "at": [4.4, .48, -3.45], "mat": "white"}, {"type": "box", "size": [2.4, .05, .7], "at": [4.4, .95, -3.45], "mat": "stone"},
            {"type": "box", "size": [2.0, .92, .8], "round": .02, "at": [4.3, .48, -1.7], "mat": "wood"}, {"type": "box", "size": [2.2, .05, .95], "at": [4.3, .96, -1.7], "mat": "stone"},
            {"type": "cylinder", "r": .17, "h": .05, "at": [3.7, .68, -.95], "mat": "leather", "repeat": {"n": 3, "step": [.6, 0, 0]}}, {"type": "cylinder", "r": .02, "h": .66, "at": [3.7, .35, -.95], "mat": "black", "repeat": {"n": 3, "step": [.6, 0, 0]}}]
    bed = [{"type": "box", "size": [1.9, .35, 2.1], "round": .06, "at": [4.6, f + .3, 1.2], "mat": "light_wood"}, {"type": "box", "size": [1.8, .22, 2.0], "round": .09, "at": [4.6, f + .55, 1.2], "mat": "white"},
           {"type": "box", "size": [2.1, 1.1, .1], "round": .03, "at": [4.6, f + .7, .1], "mat": "leather"}, {"type": "box", "size": [1.5, .3, 2.0], "round": .06, "at": [-.6, f + .3, 1.6], "mat": "light_wood"}, {"type": "box", "size": [1.4, .2, 1.9], "round": .08, "at": [-.6, f + .52, 1.6], "mat": "fabric"},
           {"type": "box", "size": [.6, 2.3, 2.4], "round": .02, "at": [2.45, f + 1.2, -2.5], "mat": "wood"}, {"type": "capsule", "r": .32, "h": .8, "at": [-1.8, f + .4, -3.0], "rot": [0, 0, 90], "mat": "white"}]
    trees = [s for x, z, k in ((-8.6, 5.4, 1.0), (-9, -4.4, 1.25), (9.4, -5.2, 1.1)) for s in (
        {"type": "tube", "points": [[x, 0, z], [x + .05, 1.2 * k, z], [x - .05, 2.4 * k, z + .05]], "r": .13 * k, "mat": "wood"},
        *[{"type": "sphere", "r": r * k, "scale": [1, .82, 1], "at": [x + dx * k, (2.9 + dy) * k, z + dz * k], "mat": "leaf"} for dx, dy, dz, r in ((0, 0, 0, 1.0), (.7, .35, .3, .72), (-.65, .3, -.35, .75), (.1, .85, .1, .7), (-.2, .2, .75, .62))])]
    pool = [[1.2, 5.6], [8.2, 5.6], [8.2, 8.4], [1.2, 8.4]]
    return {"title": "Modern villa", "info": "İki katlı; üst kat zeminin üzerinden konsol çıkar", "size_m": 21, "turn": 12, "parts": [
        {"name": "Bahçe", "info": "Arsa, çim ve ağaçlar.", "explode": [0, -2.6, 0], "shapes": [
            {"type": "extrude", "points": [[-10.5, -6.5], [10.5, -6.5], [10.5, 9.5], [-10.5, 9.5]], "holes": [pool[::-1]], "h": .5, "bevel": .04, "at": [0, -.56, 0], "mat": "grass"}, *trees]},
        {"name": "Havuz ve teras", "info": "Salonun önünde, taş kaplı teras ve havuz.", "explode": [0, -1.3, 2.5], "shapes": [
            {"type": "extrude", "points": [[-1.4, 4.2], [9.4, 4.2], [9.4, 9], [-1.4, 9]], "holes": [pool[::-1]], "h": .12, "at": [0, -.25, 0], "mat": "stone"},
            {"type": "box", "size": [7, .3, 2.8], "at": [4.7, -.5, 7], "mat": "water"}, {"type": "box", "size": [7, .05, 2.8], "at": [4.7, -.72, 7], "mat": "tile"},
            {"type": "box", "size": [.65, .12, 1.8], "round": .04, "at": [-.6, .12, 6.9], "mat": "white", "repeat": {"n": 2, "step": [1.0, 0, 0]}}]},
        {"name": "Temel döşemesi", "info": "Yapıyı zemine oturtur.", "explode": [0, -.9, 0], "shapes": [{"type": "box", "size": [12.6, .3, 8.6], "round": .02, "at": [0, -.16, 0], "mat": "concrete"}, {"type": "box", "size": [11.7, .02, 7.7], "at": [0, 0, 0], "mat": "light_wood"}]},
        {"name": "Zemin kat duvarları", "info": "Dış duvarlar 25 cm.", "explode": [0, 0, 0], "shapes": g_wall},
        {"name": "Zemin kat iç duvarları", "info": "Giriş, çalışma odası ve mutfağı ayırır.", "explode": [0, 1.2, 0], "shapes": g_in},
        {"name": "Zemin kat camları", "info": "Salon cephesi boydan boya cam.", "explode": [0, 0, 2.4], "shapes": g_glass},
        {"name": "Salon ve mutfak", "info": "Oturma, mutfak ve ada tezgâhı.", "explode": [0, 2.3, 0], "shapes": soft},
        {"name": "Merdiven", "info": "On dokuz basamak: rıht 17,4 cm, basamak 27 cm.", "explode": [0, 3.2, 0], "shapes": stair},
        {"name": "Ara döşeme", "info": "30 cm betonarme; merdiven boşluğu bırakılmış.", "explode": [0, 4.6, 0], "shapes": [
            {"type": "extrude", "points": [[-6.2, -4.2], [7.2, -4.2], [7.2, 4.4], [-6.2, 4.4]], "holes": [[[.25, .6], [1.45, .6], [1.45, -3.2], [.25, -3.2]]], "h": .3, "bevel": .02, "at": [0, H + .15, 0], "mat": "white"}]},
        {"name": "Üst kat duvarları", "info": "Ahşap kaplı üst kat, bir metre konsol.", "explode": [0, 6.6, 0], "shapes": u_wall},
        {"name": "Üst kat iç duvarları", "info": "İki yatak odası, banyo ve giyinme.", "explode": [0, 7.8, 0], "shapes": u_in},
        {"name": "Üst kat camları", "info": "Güney cephesi güneşi içeri alır.", "explode": [0, 6.6, 2.4], "shapes": u_glass},
        {"name": "Yatak odaları ve banyo", "info": "Ebeveyn odası, ikinci oda ve küvet.", "explode": [0, 9.0, 0], "shapes": bed},
        {"name": "Teras korkuluğu", "info": "Cam korkuluk, 1 metre yüksek.", "explode": [-2.4, 6, 0], "shapes": [
            {"type": "box", "size": [.02, 1, 8.2], "at": [-6.1, f + .5, .1], "mat": "glass"}, {"type": "box", "size": [3.1, 1, .02], "at": [-4.6, f + .5, 4.25], "mat": "glass"}, {"type": "box", "size": [3.1, 1, .02], "at": [-4.6, f + .5, -4.05], "mat": "glass"},
            {"type": "box", "size": [.06, .05, 8.3], "at": [-6.1, f + 1.02, .1], "mat": "black"}, {"type": "box", "size": [3.1, .05, .06], "at": [-4.6, f + 1.02, 4.25], "mat": "black"}, {"type": "box", "size": [3.1, .05, .06], "at": [-4.6, f + 1.02, -4.05], "mat": "black"}]},
        {"name": "Çatı", "info": "Düz çatı, çevresinde saçak ve güneş panelleri.", "explode": [0, 11.6, 0], "shapes": [
            {"type": "box", "size": [10.9, .32, 7.9], "round": .03, "at": [2, f + H + .16, -.5], "mat": "white"}, {"type": "box", "size": [10.3, .03, 7.3], "at": [2, f + H + .335, -.5], "mat": "stone"},
            {"type": "box", "size": [1.55, .05, 1.0], "at": [-1.2, f + H + .62, -1.6], "rot": [22, 0, 0], "mat": "dark_glass", "repeat": {"n": 4, "step": [1.7, 0, 0]}}, {"type": "box", "size": [1.6, .03, 1.05], "at": [-1.2, f + H + .59, -1.6], "rot": [22, 0, 0], "mat": "aluminium", "repeat": {"n": 4, "step": [1.7, 0, 0]}},
            {"type": "box", "size": [.05, .42, .05], "at": [-1.2, f + H + .52, -1.95], "mat": "aluminium", "repeat": {"n": 4, "step": [1.7, 0, 0]}}]}]}


def _watch() -> dict:
    def wheel(name, info, x, z, y, r, teeth, speed, up, mat="brass", arm=5):
        inner = r * .78
        return {"name": name, "info": info, "explode": [0, up, 0], "spin": {"axis": "y", "speed": speed, "at": [x, 0, z]}, "shapes": [
            {"type": "gear", "r": r, "teeth": teeth, "h": .035, "hole": inner, "at": [x, y, z], "mat": mat}, {"type": "cylinder", "r": .075, "h": .045, "hole": .025, "at": [x, y, z], "mat": mat},
            *[{"type": "box", "size": [inner, .03, .05], "round": .008, "at": [x + math.cos(a) * inner / 2, y, z + math.sin(a) * inner / 2], "rot": [0, -math.degrees(a), 0], "mat": mat} for a in (k * math.tau / arm for k in range(arm))],
            {"type": "cylinder", "r": .022, "h": .3, "at": [x, y, z], "mat": "chrome"}, {"type": "gear", "r": .075, "teeth": 10, "h": .09, "hole": .02, "at": [x, y + .06, z], "mat": "steel"},
            {"type": "torus", "r": .038, "wire": .014, "at": [x, y + .14, z], "mat": "paint_red"}]}
    hair = [[.55 + math.cos(a) * (.05 + a * .0105), .36, .45 + math.sin(a) * (.05 + a * .0105)] for a in (k * .55 for k in range(48))]
    hour = lambda n: (math.sin(n * math.tau / 12), math.cos(n * math.tau / 12))
    return {"title": "Kol saati mekanizması", "info": "Zembereğin gücü dişlilerden geçer, balans saniyede sekiz kez keser", "size_m": .042, "parts": [
        {"name": "Kasa", "info": "Mekanizmayı toza ve suya karşı korur.", "explode": [0, -1.9, 0], "shapes": [
            {"type": "lathe", "points": [[1.36, -.3], [1.55, -.3], [1.68, -.12], [1.7, .2], [1.6, .4], [1.46, .5], [1.4, .5], [1.4, .36], [1.36, .3], [1.36, -.3]], "mat": "chrome"},
            *[{"type": "tube", "points": [[sx * .62, .06, sz * 1.5], [sx * .66, .02, sz * 1.85], [sx * .68, -.16, sz * 2.08]], "r": .13, "mat": "chrome"} for sx in (-1, 1) for sz in (-1, 1)]]},
        {"name": "Arka kapak", "info": "Camlı arka kapaktan mekanizma görünür.", "explode": [0, -2.7, 0], "shapes": [{"type": "cylinder", "r": 1.42, "h": .08, "hole": 1.1, "at": [0, -.34, 0], "mat": "steel"}, {"type": "cylinder", "r": 1.1, "h": .04, "at": [0, -.34, 0], "mat": "glass"},
                                                                                                          {"type": "cylinder", "r": .035, "h": .03, "at": [1.26, -.39, 0], "mat": "chrome", "repeat": {"n": 8, "around": "y"}}]},
        {"name": "Ana plaka", "info": "Bütün parçaların oturduğu taban.", "explode": [0, -1.1, 0], "shapes": [{"type": "cylinder", "r": 1.32, "h": .09, "round": .015, "at": [0, -.2, 0], "mat": "steel"},
                                                                                                    {"type": "torus", "r": .055, "wire": .02, "at": [-.62, -.15, -.35], "mat": "paint_red"}, {"type": "torus", "r": .055, "wire": .02, "at": [.05, -.15, .02], "mat": "paint_red"}]},
        {"name": "Zemberek kutusu", "info": "Kurulan yay burada; saati yaklaşık iki gün çalıştırır.", "explode": [0, -.5, 0], "spin": {"axis": "y", "speed": .15, "at": [-.62, 0, -.35]}, "shapes": [
            {"type": "gear", "r": .6, "teeth": 80, "h": .05, "hole": .1, "at": [-.62, -.1, -.35], "mat": "brass"}, {"type": "cylinder", "r": .5, "h": .16, "hole": .46, "at": [-.62, 0, -.35], "mat": "brass"},
            {"type": "tube", "points": [[-.62 + math.cos(a) * (.08 + a * .0118), .0, -.35 + math.sin(a) * (.08 + a * .0118)] for a in (k * .6 for k in range(52))], "r": .009, "mat": "chrome"}]},
        wheel("Merkez dişlisi", "Saatte bir tur döner; yelkovanı taşır.", .05, .02, .02, .42, 64, .5, .05),
        wheel("Üçüncü dişli", "Hızı artırıp gücü saniye dişlisine aktarır.", .0, .72, .08, .36, 60, -.9, .4),
        wheel("Saniye dişlisi", "Dakikada bir tur döner.", -.62, .62, .13, .34, 58, 1.4, .75),
        wheel("Eşapman çarkı", "Balansın her vuruşunda bir diş ilerler; tik tak sesi buradan.", .55, -.55, .1, .24, 20, -2.2, .55, "steel", 4),
        {"name": "Balans çarkı", "info": "Saatin kalbi: ileri geri sallanıp zamanı ölçer.", "explode": [0, 1.25, 0], "spin": {"axis": "y", "speed": 4, "at": [.55, 0, .45]}, "shapes": [
            {"type": "torus", "r": .4, "wire": .025, "at": [.55, .27, .45], "mat": "gold"}, {"type": "box", "size": [.8, .025, .045], "at": [.55, .27, .45], "mat": "gold"}, {"type": "cylinder", "r": .02, "h": .28, "at": [.55, .27, .45], "mat": "chrome"},
            *[{"type": "cylinder", "r": .024, "h": .06, "at": [.55 + math.cos(a) * .425, .27, .45 + math.sin(a) * .425], "rot": [0, 0, 90], "mat": "gold"} for a in (k * math.tau / 10 for k in range(10))]]},
        {"name": "Balans yayı", "info": "Saç telinden ince; balansı her seferinde geri çeker.", "explode": [0, 1.6, 0], "shapes": [{"type": "tube", "points": hair, "r": .006, "mat": "paint_blue"}]},
        {"name": "Kadran", "info": "Saat başı çizgileri altın kaplama.", "explode": [0, 2.3, 0], "shapes": [{"type": "cylinder", "r": 1.38, "h": .025, "hole": .03, "at": [0, .4, 0], "mat": "dark_glass"},
            *[{"type": "box", "size": [.055 if n % 3 else .09, .025, .2 if n % 3 else .28], "round": .008, "at": [hour(n)[0] * 1.17, .425, -hour(n)[1] * 1.17], "rot": [0, -n * 30, 0], "mat": "gold"} for n in range(12)]]},
        {"name": "Akrep", "info": "Saatleri gösterir.", "group": "İbreler", "explode": [0, 2.75, 0], "spin": {"axis": "y", "speed": -.04}, "shapes": [{"type": "extrude", "points": [[-.035, .14], [.035, .14], [.06, -.45], [0, -.72], [-.06, -.45]], "h": .018, "bevel": .005, "at": [0, .45, 0], "rot": [0, 60, 0], "mat": "gold"}]},
        {"name": "Yelkovan", "info": "Dakikaları gösterir.", "group": "İbreler", "explode": [0, 3.05, 0], "spin": {"axis": "y", "speed": -.5}, "shapes": [{"type": "extrude", "points": [[-.03, .18], [.03, .18], [.045, -.75], [0, -1.08], [-.045, -.75]], "h": .018, "bevel": .005, "at": [0, .48, 0], "rot": [0, -60, 0], "mat": "gold"}]},
        {"name": "Saniye ibresi", "info": "Saniyeleri gösterir.", "group": "İbreler", "explode": [0, 3.35, 0], "spin": {"axis": "y", "speed": -1.5}, "shapes": [{"type": "box", "size": [.014, .012, 1.4], "at": [0, .51, -.42], "mat": "paint_red"}, {"type": "cylinder", "r": .045, "h": .03, "at": [0, .51, 0], "mat": "paint_red"}]},
        {"name": "Safir cam", "info": "Neredeyse elmas kadar serttir, çizilmez.", "explode": [0, 4.0, 0], "shapes": [{"type": "cylinder", "r": 1.4, "h": .07, "round": .03, "at": [0, .56, 0], "mat": "glass"}]},
        {"name": "Kurma kolu", "info": "Zembereği kurar, çekilince saati ayarlar.", "explode": [1.5, 0, 0], "shapes": [{"type": "gear", "r": .17, "teeth": 28, "h": .2, "tooth": .015, "at": [1.88, .06, 0], "rot": [0, 0, 90], "mat": "chrome"}, {"type": "cylinder", "r": .04, "h": .75, "at": [1.5, .06, 0], "rot": [0, 0, 90], "mat": "steel"}]}]}


def _planets() -> dict:
    rows = (("Merkür", "#9c8f86", .07, .8, 1.6, "En küçük gezegen; bir yılı 88 gün."), ("Venüs", "#d9b77a", .12, 1.1, 1.2, "En sıcak gezegen: yüzeyi 465 derece."), ("Dünya", "#3f78c2", .13, 1.45, 1.0, "Bildiğimiz tek yaşam."),
            ("Mars", "#b5512f", .09, 1.8, .8, "Güneş sisteminin en yüksek dağı burada: 21,9 km."), ("Jüpiter", "#c9a27c", .34, 2.45, .43, "Bütün öteki gezegenlerin toplamının iki buçuk katı kütlede."),
            ("Satürn", "#dcc391", .28, 3.2, .32, "Halkaları buz ve kaya parçalarından."), ("Uranüs", "#9fd3d8", .19, 3.85, .23, "Yan yatmış döner; ekseni 98 derece eğik."), ("Neptün", "#3f62c9", .185, 4.4, .18, "Rüzgârları saatte 2000 kilometreyi bulur."))
    looks = {f"g{i}": {"color": r[1], "metal": 0, "rough": .75} for i, r in enumerate(rows)}
    looks.update(yol={"color": "#6f7a8a", "metal": 0, "rough": 1, "glow": .35}, bulut={"color": "#f3f6f8", "metal": 0, "rough": .9, "glass": .5}, halka={"color": "#c8b48c", "metal": 0, "rough": .9, "glass": .3}, kara={"color": "#4f7a3c", "metal": 0, "rough": .9})
    parts = [{"name": "Güneş", "info": "Sistemin kütlesinin yüzde 99,8'i; yüzeyi 5500 derece.", "explode": [0, 0, 0], "shapes": [{"type": "sphere", "r": .5, "mat": "glow_orange"}]},
             {"name": "Yörüngeler", "info": "Uzaklıklar ve boylar görünsün diye ölçeksizdir.", "explode": [0, -.6, 0], "shapes": [{"type": "torus", "r": r[3], "wire": .005, "mat": "yol"} for r in rows]}]
    for i, (name, _c, r, far, speed, info) in enumerate(rows):
        a = i * 2.4
        x, z = math.cos(a) * far, math.sin(a) * far
        s = [{"type": "sphere", "r": r, "at": [x, 0, z], "mat": f"g{i}"}]
        if name == "Dünya":
            s += [{"type": "sphere", "r": r * 1.03, "at": [x, 0, z], "mat": "bulut"}, {"type": "sphere", "r": .035, "at": [x + .24, .03, z], "mat": "stone"}, *[{"type": "sphere", "r": r * .55, "scale": [1, 1, .5], "at": [x + dx * r * .62, dy * r * .5, z + dz * r * .62], "mat": "kara"} for dx, dy, dz in ((.8, .3, .4), (-.6, .5, .5))]]
        if name == "Satürn":
            s += [{"type": "cylinder", "r": r * q, "h": .008, "hole": r * p, "at": [x, 0, z], "rot": [24, 0, 8], "mat": "halka"} for p, q in ((1.3, 1.68), (1.74, 2.15))]
        if name == "Jüpiter":
            s += [{"type": "torus", "r": r * math.sqrt(1 - h * h) * .985, "wire": .022, "at": [x, h * r, z], "mat": m} for h, m in ((.22, "tile"), (-.2, "tile"), (.5, "stone"), (-.5, "stone"))]
        parts.append({"name": name, "info": info, "explode": [0, .35 + i * .12, 0], "spin": {"axis": "y", "speed": speed * .6}, "shapes": s})
    return {"title": "Güneş sistemi", "info": "Sekiz gezegen, Güneş'in çevresinde", "size_m": 0, "materials": looks, "parts": parts}


def _core() -> dict:
    tilt = ((0, 0, 0), (64, 0, 0), (0, 0, 64), (55, 40, 20))
    rings = [{"name": f"Halka {i + 1}", "group": "Halkalar", "info": "Alanı bir yönde sıkıştırır.", "explode": [[0, 1.6, 0], [0, 0, 1.9], [1.9, 0, 0], [-1.6, -.9, -.9]][i], "spin": {"axis": "xyzy"[i], "speed": (.9, -.7, .8, -.5)[i]}, "shapes": [
        {"type": "torus", "r": 1.25 - i * .13, "wire": .035, "rot": list(t), "mat": "dark_steel"}, {"type": "torus", "r": 1.25 - i * .13, "wire": .014, "rot": list(t), "at": [0, .0, 0], "mat": "copper"}]} for i, t in enumerate(tilt)]
    wind = {"name": "Bobinler", "info": "On iki bobin alanı üretir.", "explode": [0, -1.5, 0], "shapes": [{"type": "coil", "r": .1, "wire": .012, "h": .34, "turns": 13, "at": [1.42, 0, 0], "rot": [90, 0, 0], "mat": "copper", "repeat": {"n": 12, "around": "y"}},
                                                                                                         {"type": "cylinder", "r": .075, "h": .4, "at": [1.42, 0, 0], "rot": [90, 0, 0], "mat": "iron", "repeat": {"n": 12, "around": "y"}}, {"type": "torus", "r": 1.42, "wire": .035, "mat": "steel"}]}
    return {"title": "Çekirdek", "info": "FRIDAY'in enerji çekirdeği", "size_m": 0, "parts": [
        {"name": "Öz", "info": "Enerjinin toplandığı yer.", "explode": [0, 0, 0], "shapes": [{"type": "sphere", "r": .3, "mat": "glow_orange"}]},
        {"name": "Cam küre", "info": "Özü boşlukta tutar.", "explode": [0, .85, 0], "shapes": [{"type": "sphere", "r": .52, "mat": "glass"}]}, *rings, wind]}


READY = {"cekirdek": ("Çekirdek", _core, ("çekirdek", "reaktör", "reactor", "core")), "jet": ("Turbofan uçak motoru", _jet, ("jet motoru", "uçak motoru", "turbofan", "jet engine", "aircraft engine")),
         "motor": ("Dört silindirli motor", _engine, ("araba motoru", "otomobil motoru", "dört silindirli motor", "içten yanmalı motor", "car engine", "four cylinder engine", "inline four engine")),
         "villa": ("Modern villa", _villa, ("modern villa", "villa")), "saat": ("Kol saati mekanizması", _watch, ("saat mekanizması", "kol saati mekanizması", "watch movement", "mechanical watch movement")),
         "gunes": ("Güneş sistemi", _planets, ("güneş sistemi", "gezegenler", "solar system"))}


def plan(key: str) -> dict:
    from core.holo_blueprint import check
    return check(READY[key][1]())


def match(said: str) -> str:
    """The ready model whose name was said, and nothing more than its name ("" when it is something else)."""
    from core.turkish import fold
    words = " ".join(fold(said).split())
    return next((key for key, (title, _f, names) in READY.items() if words in {fold(n) for n in (title, *names)}), "")
