"""Step 3: light the head from the front and pack the one sheet FRIDAY ships. See README.md.

The sheet holds no colours: red is brightness, green the light along the edge, blue the strength of the
light lines and alpha how much is there. `core.friday_face.colour` turns it into the chosen core's colours."""
import json
import os
import sys

import cv2
import numpy as np

W, H, S = 470, 680, 3
MO, EY = (85, 226, 300, 280), (75, 146, 320, 96)          # lower face and eyes: x, y, w, h
def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
Y, X = np.mgrid[0:H, 0:W].astype('f4')
yy, xx = np.mgrid[0:H * S, 0:W * S].astype('f4') / S
def dn(a): return cv2.resize(a.astype('f4'), (W, H), interpolation=cv2.INTER_AREA)
def nz(v): return np.array(v, 'f4') / np.linalg.norm(v)
def picture(name):
    g = np.load(f'q_{name}.npz'); n, Z, M = g['n'], g['Z'], g['M']
    on = M > 0; n = n * on[..., None]; eye = M == 2
    z = np.where(on, Z, -1.2).astype('f4'); ao = np.ones_like(z)
    for r, k in ((5, 2.2), (14, 1.5), (34, .8)):
        ao *= 1 - np.clip((cv2.GaussianBlur(z, (0, 0), r * S) - z - .004) * k * 3, 0, .55)
    dif = lambda l, w=0: np.clip((n @ nz(l) + w) / (1 + w), 0, 1)
    spec = lambda l, p: np.clip(n @ nz(nz(l) + np.array([0, 0, 1], 'f4')), 0, 1) ** p
    L = (.05 + .46 * dif([-.32, .62, .72]) ** 1.35 + .12 * dif([.7, .25, .5]) + .20 * spec([-.35, .75, .65], 34)
         + .10 * spec([.35, .75, .65], 40) + .05 * n[..., 2].clip(0, 1)) * ao
    edge = np.clip(1 - n[..., 2], 0, 1) ** 2.4
    rim = edge * np.clip(n[..., 0] * .9 + .15, 0, 1) * 1.5 * ao; L = L + edge * np.clip(-n[..., 0] * .9 + .15, 0, 1) * .98 * ao
    # the hollow between the brow and the lid stays soft, and a dark line sits on the upper lid
    soft = np.clip((np.exp(-(((xx - 158) / 58) ** 2 + ((yy - 192) / 34) ** 2) ** 2) + np.exp(-(((xx - 312) / 58) ** 2 + ((yy - 192) / 34) ** 2) ** 2)) * 1.2, 0, 1)
    L = L * (1 - .45 * soft) + cv2.GaussianBlur(L, (0, 0), 4 * S) * .45 * soft
    e = eye.astype('f4'); lid = np.roll(cv2.GaussianBlur(e, (0, 0), 1.7 * S), -3 * S, 0) * (1 - e); L = L * (1 - .88 * np.clip(lid * 1.9, 0, 1)); rim *= 1 - np.clip(lid * 2, 0, 1)
    cav = M >= 3; teeth = (M == 3) | (M == 4); L = np.where(cav, np.where(teeth, .30, .03) * sm(34, 8, np.abs(xx - 235)), L); rim = np.where(cav, 0, rim)
    rim = np.where(eye, 0, rim); L = np.where(eye, 0, L)
    shade = .25 + .75 * sm(.45, .95, cv2.GaussianBlur(e, (0, 0), 1.6 * S)); hole = dn(e * shade)
    L, rim, z, on = dn(L), dn(rim), dn(z), dn(on)
    # brows: two soft strokes of shade
    for s, ex in ((-1, 158), (1, 312)):
        t = s * (X - ex); c = 157 - 9 * np.sin(np.clip((t + 48) / 96, 0, 1) * 2.3) + 5 * np.clip(t / 48, 0, 1) ** 2
        w = np.interp(t, [-50, -36, 10, 52], [0, 5.2, 4.2, .6]); b = np.exp(-((Y - c) / np.maximum(w, .3)) ** 2) * (np.abs(t) < 52) * sm(-52, -40, t); L = L * (1 - .55 * b); rim *= 1 - .5 * b
    d = X - 235; neck = sm(455, 475, Y + .0013 * d * d); L = L * (1 - .5 * neck); rim = rim * (1 - .7 * neck)
    lo = cv2.GaussianBlur(L, (0, 0), 11); L = np.clip(L + (L - lo) * .35, 0, 1)
    ph = (d + cv2.GaussianBlur(z, (0, 0), 4) * np.sign(d) * np.minimum(np.abs(d) / 60, 1) * 9) / 5.6; ln = .5 + .5 * np.cos(ph * 2 * np.pi)
    dis = np.maximum.reduce([sm(140, 55, Y), sm(92, 140, np.abs(d)), sm(462, 505, Y)])
    fade = (sm(1.0, .50, np.hypot(d / (172 - 62 * sm(400, 520, Y)), np.maximum(235 - Y, 0) / 228)) * sm(560, 462, Y)
            * sm(172, 132, np.abs(d) + sm(330, 460, Y) * 34) * on)
    near = np.clip(np.exp(-(np.hypot(X - 158, Y - 196) / 46) ** 6) + np.exp(-(np.hypot(X - 312, Y - 196) / 46) ** 6), 0, 1)      # her eyeball is never seen through the skin
    alpha = fade * ((1 - dis) * .97 + dis * ln ** 3); alpha = np.maximum(alpha, near) * (1 - hole)
    lines = (.64 + .58 * ln) * (1 + dis * .35) / 1.65
    return np.dstack([L, np.clip(rim, 0, .8), lines, alpha])
def lashes(tile, stage):
    """The three pictures of a blink. A lit lid without lashes reads as a blank eyeball: the lids darken as they
    come down, and the closed one gets its lash line along the seam. `tile` is (96, 320, 4), 0..1."""
    y, x = np.mgrid[0:tile.shape[0], 0:tile.shape[1]].astype('f4')
    for side in (0, 1):
        u = x if side == 0 else 322 - x                       # the right eye mirrors the left one
        lid = np.exp(-(np.maximum(0, np.hypot((u - 84) / 40, (y - 48) / 19) - .62) / .30) ** 2)
        tile[..., 0] *= 1 - (.10, .22, .46)[stage] * lid
        if stage == 2:
            k = np.clip((u - 47) / 74, 0, 1)
            seam = 51 + 14.5 * np.sin(np.pi * np.clip(k, 0, 1) ** .85) + 5 * k
            inside = sm(-.02, .10, (u - 47) / 74) * (1 - sm(.90, 1.02, (u - 47) / 74))
            tile[..., 0] *= 1 - .93 * inside * np.exp(-((y - seam) / (1.3 + 1.5 * np.sin(np.pi * k))) ** 2)
    return tile


def pack(dst):
    from PIL import Image
    os.makedirs(dst, exist_ok=True); base = picture('open')
    sheet = np.zeros((H + 3 * MO[3] + EY[3], max(W, 3 * MO[2], 3 * EY[2]), 4), 'f4'); sheet[:H, :W] = base
    def patch(name, box, at, pad, sg):
        x, y, w, h = box; f = cv2.GaussianBlur(np.pad(np.ones((h - 2 * pad, w - 2 * pad), 'f4'), pad), (0, 0), sg); f = sm(.02, .9, f)[..., None]
        s = np.s_[y:y + h, x:x + w]; sheet[at[1]:at[1] + h, at[0]:at[0] + w] = base[s] * (1 - f) + picture(name)[s] * f
    for a in range(3):
        for b in range(3): patch(f'm{a}{b}', MO, (b * MO[2], H + a * MO[3]), 14, 6)
        patch(f'l{a}', EY, (a * EY[2], H + 3 * MO[3]), 8, 3.5)
    for k in range(3):
        lashes(sheet[1520:1616, k * 320:(k + 1) * 320], k)
    Image.fromarray((np.clip(sheet, 0, 1) * 255 + .5).astype('u1')).save(f'{dst}/face.webp', quality=92, alpha_quality=95, method=6, exact=True)
    n = 96; vy, vx = np.mgrid[0:n * 3, 0:n * 3].astype('f4'); dx = (vx + .5 - n * 1.5) / (n * 1.5); dy = -(vy + .5 - n * 1.5) / (n * 1.5); r = np.hypot(dx, dy)
    a = np.arcsin(np.clip(r, 0, 1)); an = np.arctan2(dy, dx); put = lambda L, A: cv2.resize(np.dstack([L, A]).astype('f4'), (n, n), interpolation=cv2.INTER_AREA)
    sclera = put(.46 * (.30 + .70 * sm(.30, -.30, dy)) * (1 - .55 * sm(.35, .85, np.abs(dx))), sm(1., .94, r))
    fib = .62 + .38 * np.sin(an * 31 + 3 * np.sin(an * 7)) * np.sin(a * 40); pupil = sm(.215, .185, a)
    ring = sm(.46, .38, a); glow = (.20 + .62 * fib * sm(.20, .36, a) * sm(.47, .40, a)) * (.45 + .85 * sm(.30, -.40, dy)) * (.25 + .75 * ring) * (1 - pupil)
    iris = put(.40 * (1 - pupil), sm(.48, .45, a)); tint, light = put(.58 * (1 - pupil), .66 * glow).transpose(2, 0, 1)
    hl = np.exp(-((dx + .16) ** 2 + (dy - .10) ** 2) / .0045); glint = put(np.ones_like(hl), hl)
    o = np.zeros((n, n), 'f4'); Image.fromarray((np.clip(np.hstack([np.dstack([sclera[..., 0], o, o + .50, sclera[..., 1]]), np.dstack([iris[..., 0], tint, light, iris[..., 1]]), np.dstack([glint[..., 0], o, o + .66, glint[..., 1]])]), 0, 1) * 255 + .5).astype('u1')).save(f'{dst}/eye.webp', quality=95, alpha_quality=95, method=6, exact=True)
    json.dump(dict(frame=[0, 0, W, H], sheet=[0, 0, sheet.shape[1], sheet.shape[0]], centre=235, middle=265, mouth=MO, mouths_at=[0, H],
                   lids=EY, lids_at=[0, H + 3 * MO[3]], eyes=json.load(open('eyes.json'))), open(f'{dst}/face.json', 'w'))
if __name__ == '__main__':
    pack(sys.argv[1])
