# Copyright 2026 Pasindu Suraweera. All rights reserved.
# Not licensed for reuse. Do not copy, adapt or recreate this generator or its output for another profile.
"""The hero art: Pasindu's four project marks (Timeline, Basis, Biome, Citetax) as extruded 3D slabs,
ray-marched into the knot's ASCII grid and lighting, turning gently and morphing one into the next."""
import math, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "marks")

COLS, ROWS, SIZE = 40, 20, 9.6
T, FPS = 24.0, 6
RAMP = ".,-~:;=!*#$@"
PXU = 48.0
W = 2 * math.pi / T
LIGHT = np.array([-.4, .8, -1.0]); LIGHT /= np.linalg.norm(LIGHT)
HOLD, MORPH = 4.4, 1.6


def ease(x):
    x = min(1.0, max(0.0, x)); return x * x * x * (x * (x * 6 - 15) + 10)


class Mark:
    """A 2D signed distance field built from a logo mask, extruded to a slab."""
    def __init__(self, path, span=3.5, depth=.26, smooth=0):
        m = np.asarray(Image.open(path).convert("L")).astype(float) / 255
        if m.shape[0] < 256:
            m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((256, 256), Image.BICUBIC)).astype(float) / 255
        if smooth:
            m = ndi.gaussian_filter(m, smooth)
        m = m > .5
        ys, xs = np.where(m)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        self.ppu = max(x1 - x0, y1 - y0) / span                 # pixels per world unit
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.sd = (ndi.distance_transform_edt(~m) - ndi.distance_transform_edt(m)) / self.ppu
        self.depth = depth

    def __call__(self, p, t):
        px = self.cx + p[:, 0] * self.ppu; py = self.cy - p[:, 1] * self.ppu
        h, w = self.sd.shape
        cx = np.clip(px, 0, w - 1); cy = np.clip(py, 0, h - 1)
        d2 = ndi.map_coordinates(self.sd, [cy, cx], order=1, mode="nearest")
        d2 = d2 + np.hypot(px - cx, py - cy) / self.ppu               # outside the image: keep growing
        w0, w1 = d2, np.abs(p[:, 2]) - self.depth
        return np.minimum(np.maximum(w0, w1), 0) + np.hypot(np.maximum(w0, 0), np.maximum(w1, 0)) - .03


TL = [(1.5, 10.75), (4.5, 6.25), (7.5, 6.25), (10.5, 10.75), (13.5, 15.25), (16.5, 15.25), (19.5, 10.75)]


def timeline(p, t):
    """The week wave: seven rounded cubes, each bobbing on a travelling swell."""
    s = 4.0 / 21.0
    d = None
    for i, (x, y) in enumerate(TL):
        c = np.array([(x + 1.25 - 11.75) * s, -(y + 1.25 - 11.75) * s + .13 * math.sin(4 * W * t - i * .85), 0])
        q = np.abs(p - c) - np.array([.3, .3, .26])
        b = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - .07
        d = b if d is None else np.minimum(d, b)
    return d


SHAPES = [timeline,
          Mark(os.path.join(HERE, "basis.png"), 2.7),
          Mark(os.path.join(HERE, "biome.png"), 2.62, smooth=2.5),
          Mark(os.path.join(HERE, "citetax.png"), 2.36)]


def blend(t):
    t %= T
    seg = HOLD + MORPH; k = int(t // seg); u = t - k * seg
    return k % 4, (k + 1) % 4, ease((u - HOLD) / MORPH) if u > HOLD else 0.0


def rot(t):
    a = .45 * math.sin(2 * W * t); b = .1 * math.sin(3 * W * t + .6)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    return np.array([[1, 0, 0], [0, cb, -sb], [0, sb, cb]]) @ np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])


def render(t):
    i, j, s = blend(t); M = rot(t)
    def sdf(pw):
        p = pw @ M
        return SHAPES[i](p, t) if s <= 0 else (1 - s) * SHAPES[i](p, t) + s * SHAPES[j](p, t)
    sub = np.array([.25, .75])
    c, r, a, b = np.meshgrid(np.arange(COLS), np.arange(ROWS), sub, sub, indexing="ij")
    x = (c + a - COLS / 2) * SIZE * .6 / PXU; y = (6.9 - r - b) * SIZE / PXU
    o = np.stack([x.ravel(), y.ravel(), np.full(x.size, -4.0)], 1)
    tt = np.zeros(len(o)); hit = np.zeros(len(o), bool); live = np.ones(len(o), bool)
    for _ in range(90):
        idx = np.where(live)[0]
        if not len(idx): break
        q = o[idx].copy(); q[:, 2] += tt[idx]
        dist = sdf(q); tt[idx] += dist * .85
        hit[idx[dist < .006]] = True; live[idx[(dist < .006) | (tt[idx] > 8)]] = False
    lum = np.zeros(len(o)); hi = np.where(hit)[0]
    if len(hi):
        p = o[hi].copy(); p[:, 2] += tt[hi]; e = .01
        g = np.stack([sdf(p + v * e) - sdf(p - v * e) for v in np.eye(3)], 1)
        n = g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-9)
        lum[hi] = np.clip((n @ LIGHT + 1) / 2, 0, 1) ** 1.6
    lum = lum.reshape(COLS, ROWS, 4); cov = hit.reshape(COLS, ROWS, 4).sum(2)
    v = lum.sum(2) / np.maximum(cov, 1)
    return ["".join(RAMP[min(11, int(v[cc, rr] * 12))] if cov[cc, rr] >= 2 else " " for cc in range(COLS)) for rr in range(ROWS)]


def frame(k):
    return render(k / FPS)


NAMES = ["Timeline", "Basis", "Biome", "Citetax"]
