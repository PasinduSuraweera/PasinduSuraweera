"""Build Pasindu's GitHub profile README assets: a terminal-style hero card with a
spinning ASCII knot and the contribution wave, four dot-matrix stat cards, a stack
row and link chips. Fonts are subset and embedded, so every SVG renders on its own."""
import base64, io, json, math, os, re, urllib.request
from datetime import date, datetime, timedelta, timezone
import numpy as np
from PIL import Image
from fontTools import subset
from fontTools.ttLib import TTFont

OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(f"{OUT}/assets", exist_ok=True)
MODULES = os.environ.get("NODE_MODULES", "node_modules")
FONTS = os.environ.get("GEIST_FONTS", f"{MODULES}/geist/dist/fonts")
DOTO = os.environ.get("DOTO_FONT", f"{MODULES}/@fontsource/doto/files/doto-latin-800-normal.woff2")
ICONS = os.environ.get("SIMPLE_ICONS", f"{MODULES}/simple-icons/icons")
LOGIN = "PasinduSuraweera"

# ---------- palette (swap ACCENT to recolour everything) ----------
BG, BAR, LINE, FRAME, EDGE = "#0c0c0c", "#161616", "#262626", "#3a3a3a", "#575757"
P, T, M = "#ededed", "#a1a1a1", "#6b6b6b"
ACCENT, ACCENT_BG, DIM = "#FF6A3D", "#2A130C", "#262626"

# ---------- what the cards say ----------
ABOUT = ["Data engineering student and builder.",
         "Contributes to open source, works on AI."]
PROMPT = 'Try "pip install altr-oss"'
STACK = [("python", "Python"), ("databricks", "Databricks"), ("apachespark", "Apache Spark"),
         ("apacheairflow", "Apache Airflow"), ("apachekafka", "Apache Kafka"), ("nextdotjs", "Next.js")]
HIDE_LANGS = {"Jupyter Notebook", "HTML", "CSS", "SCSS", "Dockerfile", "Makefile", "Procfile", "Batchfile"}

CHARS = "".join(chr(c) for c in range(32, 127)) + "↗²·•—'’"


def font_b64(path, text=CHARS):
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    f = TTFont(path)
    s = subset.Subsetter(opts)
    s.populate(text=text)
    s.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff2"
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


GM500 = font_b64(f"{FONTS}/geist-mono/GeistMono-Medium.woff2")
GM700 = font_b64(f"{FONTS}/geist-mono/GeistMono-Bold.woff2")
DOTO800 = font_b64(DOTO, "".join(chr(c) for c in range(32, 127)) + "·")


def style(doto=False, medium=True):
    s = f"@font-face{{font-family:GM;font-weight:500;src:url(data:font/woff2;base64,{GM500}) format('woff2')}}"
    if medium:
        s += f"@font-face{{font-family:GM;font-weight:700;src:url(data:font/woff2;base64,{GM700}) format('woff2')}}"
    if doto:
        s += f"@font-face{{font-family:DT;font-weight:800;src:url(data:font/woff2;base64,{DOTO800}) format('woff2')}}"
    return (f"<style>{s}"
            f"text{{font-family:GM,'Geist Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-weight:500;fill:{T};white-space:pre}}"
            f".p{{fill:{P}}}.m{{fill:{M}}}.a{{fill:{ACCENT}}}.w{{font-weight:700}}"
            ".kd{fill:#4d4d4d}.km{fill:#9b9b9b}.kh{fill:#f4f4f4}"
            ".d{font-family:DT,'Doto',GM,monospace;font-weight:800;letter-spacing:.5px}"
            "image{image-rendering:pixelated}</style>")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def t(x, y, s, size=13, cls="p", anchor=None, extra=""):
    a = f' text-anchor="{anchor}"' if anchor else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" class="{cls}"{a} xml:space="preserve"{extra}>{esc(s)}</text>'


def hline(x1, x2, y, c=LINE):
    return f'<line x1="{x1}" y1="{y+.5}" x2="{x2}" y2="{y+.5}" stroke="{c}"/>'


def vline(x, y1, y2, c=LINE):
    return f'<line x1="{x+.5}" y1="{y1}" x2="{x+.5}" y2="{y2}" stroke="{c}"/>'


def card(x, y, w, h, r=10, fill=BG, stroke="#2a2a2a"):
    return f'<rect x="{x+.5}" y="{y+.5}" width="{w-1}" height="{h-1}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'


def svg(w, h, title, body, css="", doto=False, medium=True):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img"><title>{esc(title)}</title>'
            f'{style(doto, medium)}{"<style>" + css + "</style>" if css else ""}{body}</svg>')


def png_b64(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def fmt(n):
    return "—" if n is None else f"{n:,}"


# ---------- data: one GraphQL call, everything optional ----------
QUERY = """query($login:String!){user(login:$login){
contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{contributionCount date}}}}
repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{
  languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
pullRequests(first:100,states:MERGED,orderBy:{field:CREATED_AT,direction:DESC}){nodes{
  repository{name nameWithOwner stargazerCount owner{login}}}}}}"""


def fetch():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("data: no GITHUB_TOKEN, drawing without live numbers")
        return None
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-readme"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        user = data["data"]["user"]
    except Exception as e:
        print(f"data: GraphQL failed ({e}), drawing without live numbers")
        return None
    return user


def stats_from(user):
    s = {"total": None, "active": None, "days": [], "langs": [], "notable": [],
         "streak": None, "longest": None, "weeks": []}
    if not user:
        return s
    try:
        cal = user["contributionsCollection"]["contributionCalendar"]
        s["total"] = cal["totalContributions"]
        days = [(d["date"], d.get("contributionCount") or 0) for w in cal["weeks"] for d in w["contributionDays"]]
        today = date.today().isoformat()
        days = [d for d in days if d[0] <= today]
        s["days"] = days
        counts = [c for _, c in days]
        if counts:
            s["active"] = round(100 * sum(1 for c in counts if c > 0) / len(counts))
            run = best = 0
            for c in counts:
                run = run + 1 if c > 0 else 0
                best = max(best, run)
            cur, i = 0, len(counts) - 1
            if counts[i] == 0:      # today not started yet
                i -= 1
            while i >= 0 and counts[i] > 0:
                cur += 1
                i -= 1
            s["streak"], s["longest"] = cur, best
            n = len(counts) - len(counts) % 7
            tail = counts[len(counts) - n:]
            s["weeks"] = [sum(tail[k:k + 7]) for k in range(0, n, 7)]
    except Exception as e:
        print(f"data: calendar unreadable ({e})")
    try:
        sizes = {}
        for repo in user["repositories"]["nodes"]:
            for e in repo["languages"]["edges"]:
                name = e["node"]["name"]
                if name not in HIDE_LANGS:
                    sizes[name] = sizes.get(name, 0) + e["size"]
        tot = sum(sizes.values())
        if tot:
            s["langs"] = [(k, 100 * v / tot) for k, v in sorted(sizes.items(), key=lambda kv: -kv[1])[:4]]
    except Exception as e:
        print(f"data: languages unreadable ({e})")
    try:
        repos = {}
        for pr in user["pullRequests"]["nodes"]:
            r = pr["repository"]
            if r["owner"]["login"].lower() == LOGIN.lower():
                continue
            k = r["nameWithOwner"]
            if k not in repos:
                repos[k] = {"name": r["name"], "owner": r["owner"]["login"], "stars": r["stargazerCount"], "prs": 0}
            repos[k]["prs"] += 1
        s["notable"] = sorted(repos.values(), key=lambda r: (-r["stars"], -r["prs"]))[:3]
    except Exception as e:
        print(f"data: pull requests unreadable ({e})")
    return s


# ---------- the contribution wave (same look as Timeline) ----------
def wave_profile(weeks, cols):
    if not weeks or len(weeks) < 8:
        return None
    y = np.asarray(weeks, float)
    if y.max() - y.min() < 1:
        return None
    n = len(y)
    win = min(5, n // 5)
    target = 0.5 * (y[0] + y[-1])
    ramp = 0.5 * (1 - np.cos(np.linspace(0, np.pi, win)))
    pull = 1 - ramp
    y = y.copy()
    y[:win] = y[:win] * (1 - pull) + target * pull
    y[-win:] = y[-win:] * (1 - pull[::-1]) + target * pull[::-1]
    sampled = np.interp(np.linspace(0, n, cols, endpoint=False), np.arange(n + 1), np.r_[y, y[0]])
    sigma = cols / n * 1.8
    radius = max(1, int(round(sigma * 3)))
    kx = np.arange(-radius, radius + 1)
    k = np.exp(-0.5 * (kx / sigma) ** 2)
    k /= k.sum()
    smooth = np.convolve(np.r_[sampled[-radius:], sampled, sampled[:radius]], k, "valid")
    span = float(smooth.max() - smooth.min())
    if span < 1e-6:
        return None
    return (smooth - smooth.min()) / span


def sine_wave(cols):
    x = np.arange(cols)
    t_ = 2 * np.pi * x / cols
    w = np.sin(2 * t_ + 0.4) + 0.36 * np.sin(t_) + 0.16 * np.sin(3 * t_ + 2.1)
    return (w - w.min()) / (w.max() - w.min())


def band_png(weeks, cols, rows, cell=4):
    wave = wave_profile(weeks, cols)
    print("wave:", "contribution weeks" if wave is not None else "sine fallback")
    if wave is None:
        wave = sine_wave(cols)
    line_row = (rows - 5) - wave * (rows - 12)     # crest near the top, trough near the bottom
    bg, acc, hot = hex2rgb(BG), hex2rgb(ACCENT), hex2rgb("#FF9A58")
    inten = np.zeros((rows, cols))
    cores = np.empty(cols, np.int16)
    for c in range(cols):
        lr = float(line_row[c])
        core = int(round(lr))
        cores[c] = core
        for r in range(rows):
            d = r - lr
            if abs(d) < 0.8:
                v = 1.35 if r == core else 1.0
            elif -1.7 < d < -0.8:
                v = 0.34
            elif d >= 0.8 and r < rows - 1:
                v = 0.56 * math.exp(-(d - 0.8) / 3.5)
            else:
                v = 0.0
            inten[r, c] = v
    img = np.zeros((rows * cell, cols * cell * 2, 3), np.uint8)
    img[:] = bg
    for r in range(rows):
        for c in range(cols):
            v = inten[r, c]
            if v < 0.04:                    # no faint dot grid behind the wave
                continue
            col = hot if v > 1 else bg + (acc - bg) * v
            for rep in (0, cols):
                xx = (c + rep) * cell
                img[r * cell:r * cell + cell - 1, xx:xx + cell - 1] = col
    return Image.fromarray(img).convert("P", palette=Image.ADAPTIVE, colors=64), cores


def wave_group(weeks, x, y, cols, rows, dur=33):
    im, cores = band_png(weeks, cols, rows)
    b64 = png_b64(im)
    w, h = cols * 4, rows * 4
    phases, gdur = 22, 5.5
    buckets = [[] for _ in range(phases)]
    for c, core in enumerate(cores):
        for rep in (0, 1):
            buckets[(c * phases) // cols].append(f'<rect x="{(c + rep * cols) * 4}" y="{int(core) * 4}" width="3" height="3"/>')
    glints = "".join(f'<g class="gl" fill="#FFD0AE" style="animation-delay:{i * gdur / phases:.2f}s">{"".join(r)}</g>'
                     for i, r in enumerate(buckets))
    pale, hotc = "#FFD0AE", "#FF9A58"
    cells = [(2, 0, pale), (3, 0, pale), (1, 1, pale), (2, 1, pale), (3, 1, ACCENT), (4, 1, pale),
             (2, 2, ACCENT), (3, 2, ACCENT), (4, 2, ACCENT), (5, 2, pale), (1, 3, ACCENT), (2, 3, ACCENT),
             (3, 3, ACCENT), (2, 4, ACCENT), (4, 4, ACCENT), (0, 5, pale), (1, 5, pale), (2, 5, pale),
             (3, 5, pale), (4, 5, pale), (5, 5, pale), (6, 4, hotc), (3, 6, pale)]
    left, board = int(cols * 0.42), 5
    contact = left + 3

    def y_of(core):
        return (int(core) - 1 - board) * 4
    frames, i = [f"0%{{transform:translateY({y_of(cores[contact])}px)}}"], 0
    while i < cols:
        yy = y_of(cores[(contact + i) % cols])
        j = i + 1
        while j < cols and y_of(cores[(contact + j) % cols]) == yy:
            j += 1
        if j < cols:
            frames.append(f"{100 * j / cols:.4f}%{{transform:translateY({y_of(cores[(contact + j) % cols])}px)}}")
        i = j
    frames.append(f"100%{{transform:translateY({y_of(cores[contact])}px)}}")
    css = (f"@keyframes tape{{from{{transform:translateX(0)}}to{{transform:translateX(-{w}px)}}}}"
           f".tape{{animation:tape {dur}s steps({w},end) infinite}}"
           "@keyframes gleam{0%{opacity:0}3%{opacity:1}16%{opacity:1}30%{opacity:0}100%{opacity:0}}"
           ".gl{opacity:0;animation:gleam 5.5s linear infinite}"
           f"@keyframes bob{{{''.join(frames)}}}.rd{{animation:bob {dur}s steps(1,end) infinite}}")
    rider = "".join(f'<rect x="{(left + c) * 4}" y="{r * 4}" width="3" height="3" fill="{f}"/>' for c, r, f in cells)
    body = (f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" overflow="hidden">'
            f'<g class="tape"><image x="0" y="0" width="{w * 2}" height="{h}" href="data:image/png;base64,{b64}" '
            f'xlink:href="data:image/png;base64,{b64}"/>{glints}</g><g class="rd">{rider}</g></svg>')
    return css, body


# ---------- the spinning ASCII knot ----------
ART = {"cols": 40, "rows": 18, "size": 9.6}
_KNOT = None


def knot_points():
    """Sample a (2,3) torus knot tube once: points and their normals."""
    global _KNOT
    if _KNOT is None:
        U, V, e, tube = 1500, 44, 1e-3, 0.42
        t = np.arange(U) / U * 2 * np.pi

        def curve(t):
            r = np.cos(3 * t) + 2.1
            return np.stack([r * np.cos(2 * t), r * np.sin(2 * t), -np.sin(3 * t) * 1.15], -1)

        def norm(v):
            return v / np.linalg.norm(v, axis=-1, keepdims=True)
        c = curve(t)
        T = norm(curve(t + e) - curve(t - e))
        N = norm(norm(curve(t + 2 * e) - c) - T)
        B = np.cross(T, N)
        a = np.arange(V) / V * 2 * np.pi
        n = N[:, None, :] * np.cos(a)[None, :, None] + B[:, None, :] * np.sin(a)[None, :, None]
        _KNOT = ((c[:, None, :] + tube * n).reshape(-1, 3), n.reshape(-1, 3))
    return _KNOT


def knot_frame(i, n):
    cols, rows = ART["cols"], ART["rows"]
    th = 2 * math.pi * i / n
    # a slow wander: overlapping swings on three axes that ease, drift and turn back.
    # Cosines only, so frame i matches frame n - i and the second half of the loop reuses the first.
    A = 0.72 + 0.3 * math.cos(th) + 0.08 * math.cos(3 * th)     # tilt stays between Leon's limits, never face-on
    B = 0.4 * math.cos(2 * th) - 0.1 * math.cos(th)
    C = 0.15 * math.cos(3 * th)
    cA, sA, cB, sB, cC, sC = math.cos(A), math.sin(A), math.cos(B), math.sin(B), math.cos(C), math.sin(C)

    def rot(v):
        x, y, z = v[:, 0], v[:, 1] * cA - v[:, 2] * sA, v[:, 1] * sA + v[:, 2] * cA
        x, z = x * cB - z * sB, x * sB + z * cB
        return np.stack([x * cC - y * sC, x * sC + y * cC, z], -1)
    pts, nrm = knot_points()
    P, Nn = rot(pts), rot(nrm)
    ooz = 1 / (P[:, 2] + 7.2)
    col = np.rint(cols / 2 + 15.4 * P[:, 0] * ooz / 0.6).astype(int)
    row = np.rint(rows / 2 - 15.4 * P[:, 1] * ooz).astype(int)
    ok = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
    k, z = (row * cols + col)[ok], ooz[ok]
    L = np.array([-0.4, 0.8, -1.0]); L /= np.linalg.norm(L)
    lum = (Nn[ok] @ L + 1) / 2
    ramp = ".,-~:;=!*#$@"
    ch = np.minimum(len(ramp) - 1, np.floor(lum ** 1.6 * len(ramp)).astype(int))
    order = np.lexsort((z, k))                     # nearest point last in each cell
    last = np.r_[k[order][1:] != k[order][:-1], True]
    grid = np.full(cols * rows, " ", dtype="<U1")
    grid[k[order][last]] = np.array(list(ramp))[ch[order][last]]
    return ["".join(grid[r * cols:(r + 1) * cols]) for r in range(rows)]


def shade(line):
    """Group a knot line into runs of dark, mid and bright characters (dark is the text's own fill)."""
    ramp = ".,-~:;=!*#$@"

    def cls(ch):
        i = ramp.index(ch)
        return "kd" if i <= 3 else ("km" if i <= 7 else "kh")
    out, run, cur = [], "", None
    for ch in line:
        c = cur if ch == " " else cls(ch)
        if c != cur and run:
            out.append(esc(run) if cur in (None, "kd") else f'<tspan class="{cur}">{esc(run)}</tspan>')
            run = ""
        cur = c
        run += ch
    if run:
        out.append(esc(run) if cur in (None, "kd") else f'<tspan class="{cur}">{esc(run)}</tspan>')
    return "".join(out)


def knot(n=120, step=0.1):
    """The tumbling knot as a flipbook, drawn from its top-left corner. The wander is mirrored, so
    only n/2 + 1 drawings are needed: each shows at step i on the way out and at step n - i on the way back."""
    size = ART["size"]
    adv = size * 0.6
    pct = lambda k: f"{100 * k / n:.4f}%"
    frames, keys = [], []
    for i in range(n // 2 + 1):
        lines = knot_frame(i, n)
        txt = "".join(f'<tspan x="{(len(l) - len(l.lstrip())) * adv:.1f}" y="{(r + 1) * size - 2:.1f}">{shade(l.strip())}</tspan>'
                      for r, l in enumerate(lines) if l.strip())
        shows = sorted({i, (n - i) % n})
        kf = "".join(f"{pct(k)}{{opacity:1}}{pct(k + 1)}{{opacity:0}}" for k in shows)
        keys.append(f"@keyframes k{i}{{0%{{opacity:0}}{kf}100%{{opacity:0}}}}")
        frames.append(f'<text class="kn kd" xml:space="preserve" style="animation-name:k{i}">{txt}</text>')
    css = "".join(keys) + f".kn{{font-size:{size}px;opacity:0;animation:k0 {n * step:.3f}s steps(1,end) infinite}}"
    return css, "".join(frames)


# ---------- hero card, laid out to Leon's measurements ----------
# the load-in: a warp of ASCII streaks, the knot flies in, the card draws itself
EASE = "cubic-bezier(.2,.8,.2,1)"


def warp(cx, cy, n=90, seed=7):
    """ASCII characters streaming out of the centre, turned along their path and stretched as they pass."""
    rnd = np.random.default_rng(seed)
    css, body = [], []
    for i in range(n):
        a, reach = rnd.uniform(0, 2 * math.pi), 360 + rnd.uniform(0, 260)
        dx, dy = math.cos(a) * reach, math.sin(a) * reach * 0.62
        deg = math.degrees(math.atan2(dy, dx))
        dur = 0.5 + rnd.uniform(0, 0.55)
        delay = 0.1 + rnd.uniform(0, dur)
        streak = i % 3 != 0
        ch = "-" if streak else [".", "+", "*"][2 if i % 9 == 0 else i % 2]
        end = "scale(5,1.1)" if streak else "scale(2.4)"
        css.append(f"@keyframes w{i}{{0%{{opacity:0;transform:translate({cx}px,{cy}px) rotate({deg:.0f}deg) scale(.3)}}"
                   f"30%{{opacity:1}}100%{{opacity:0;transform:translate({cx + dx:.0f}px,{cy + dy:.0f}px) rotate({deg:.0f}deg) {end}}}}}"
                   f".w{i}{{animation:w{i} {dur:.2f}s cubic-bezier(.6,0,1,.5) {delay:.2f}s {math.ceil((3.1 - delay) / dur)} both}}")
        body.append(f'<text class="w{i}" font-size="14" text-anchor="middle" fill="{T if i % 4 else P}">{esc(ch)}</text>')
    css.append("@keyframes wo{0%,87.5%{opacity:1}100%{opacity:0}}.warp{animation:wo 3.2s linear both}")
    return "".join(css), f'<g class="warp">{"".join(body)}</g>'


def reveal(start, kind="up", origin=None, dur=.22):
    """Style for an element that fades into place `start` seconds after load."""
    o = f"transform-origin:{origin};" if origin else ""
    return f' style="{o}animation:{kind} {dur}s {EASE} {start:.2f}s both"'


def hero(stats):
    W, H, L, R, TOP = 846, 378, 5, 841, 30
    BX, BY, BW, BH = 24, 46, 798, 248
    DIV = 330
    b = [f'<defs><clipPath id="win"><rect x="{L}" y="0" width="{R - L}" height="{H - 4}" rx="12"/></clipPath></defs>',
         f'<rect x="{L}" y="0" width="{R - L}" height="{H - 4}" rx="12" fill="{BG}"/><g clip-path="url(#win)">']
    cx, cy = W / 2, (H + 8) / 2
    wcss_intro, wbody_intro = warp(cx, cy)
    b.append(wbody_intro)
    # the panel draws its own border, then everything fades up in reading order
    b.append(f'<rect class="dr" x="{BX}" y="{BY}" width="{BW}" height="{BH}" rx="8" fill="none" stroke="{FRAME}" '
             f'stroke-width="1.2" pathLength="1"/>')
    b.append(f'<g{reveal(3.55, "fade")}><rect x="{BX + 14}" y="{BY - 8}" width="{len(LOGIN) * 13 * 0.6 + 14:.1f}" height="16" fill="{BG}"/>'
             f'{t(BX + 21, BY + 4.5, LOGIN, 13, "")}</g>')
    b.append(f'<path d="M{DIV} {BY + 22}V{BY + BH - 22}" stroke="{FRAME}" stroke-width="1.2"'
             f'{reveal(3.6, "sy", f"{DIV}px {BY + BH / 2:.0f}px")}/>')
    # the knot: a dot in the middle, swells to centre stage, then settles into its slot
    kcss, kbody = knot()
    artW, artH = ART["cols"] * ART["size"] * 0.6, ART["rows"] * ART["size"]
    mid = BX + (DIV - BX) / 2
    at = lambda x, y, s: f"translate({x:.1f}px,{y:.1f}px) scale({s})"
    deep = at(cx - artW * .02, cy - artH * .02, .04)
    centre = at(cx - artW * .9, cy - artH * .9, 1.8)
    land = at(mid - artW / 2, BY + 40, 1)
    fly = (f"@keyframes kg{{0%{{opacity:0;transform:{deep}}}9%{{opacity:0;transform:{deep};animation-timing-function:cubic-bezier(.16,1,.3,1)}}"
           f"34%{{opacity:1;transform:{centre}}}64%{{opacity:1;transform:{centre};animation-timing-function:cubic-bezier(.7,0,.25,1)}}"
           f"79%{{opacity:1;transform:{land}}}100%{{opacity:1;transform:{land}}}}}"
           ".kg{animation:kg 5s linear both;transform-origin:0 0}")
    b.append(f'<g class="kg" style="transform:{land}">{kbody}</g>')
    # window chrome, faded in over the warp
    bar = [f'<path d="M{L} 12a12 12 0 0 1 12-12h{R - L - 24}a12 12 0 0 1 12 12v{TOP - 12}H{L}z" fill="{BAR}"/>']
    bar += [f'<circle cx="{L + 20 + i * 18}" cy="15" r="5.5" fill="{FRAME}"/>' for i in range(3)]
    bar.append(t(W / 2, 19.5, f"~/{LOGIN}", 12, "m", "middle"))
    b.append(f'<g{reveal(2.85, "fade", dur=.3)}>{"".join(bar)}</g>')
    # left column: name above the knot, the stack as plain logos below it
    b.append(f'<g{reveal(3.9)}>{t(mid, BY + 30, "Pasindu Suraweera", 14.5, "p w", "middle")}</g>')
    for k, (slug, _) in enumerate(STACK):
        b.append(f'<g{reveal(4.0 + k * .04)}>{icon(slug, BX + 24 + k * 24, BY + BH - 30, 14, M)}</g>')
    # right column: About, then the Timeline wave
    RX, RR = DIV + 24, BX + BW - 24
    y = BY + 34
    b.append(f'<g{reveal(3.95)}>{t(RX, y, "About", 13, "p w")}</g>')
    y += 22
    for k, line in enumerate(ABOUT):
        b.append(f'<g{reveal(3.95 + (k + 1) * .055)}>{t(RX, y, line, 13, "")}</g>')
        y += 20
    when = 3.95 + (len(ABOUT) + 1) * .055
    b.append(f'<path d="M{RX} {y - 6}H{RR}" stroke="{FRAME}" stroke-width="1"{reveal(when, "sx", f"{RX}px 0")}/>')
    y += 22
    total = stats["total"]
    b.append(f'<g{reveal(when + .055)}>{t(RX, y, "Timeline", 13, "p w")}'
             f'{t(RR, y, f"{fmt(total)} contributions", 12, "m", "end")}</g>')
    wy, rows = y + 12, 20
    cols = (RR - RX) // 4
    wcss, wbody = wave_group(stats["weeks"], RX, wy, cols, rows)
    b.append(f'<g{reveal(when + .11, "fade")}><rect x="{RX - .5}" y="{wy - .5}" width="{cols * 4 + 1}" height="{rows * 4 + 1}" '
             f'rx="3" fill="none" stroke="{LINE}"/>{wbody}</g>')
    cap = BY + BH - 18
    b.append(f'<g{reveal(when + .165)}>{t(RX, cap, "drawn by Timeline ↗", 12, "m")}'
             f'{t(RR, cap, "yes, that's me surfing on my contributions", 11, "m", "end")}</g>')
    # prompt box with the cursor waiting and a suggestion
    PY, PH = BY + BH + 14, 38
    b.append(f'<g{reveal(4.45)}><rect x="{BX}" y="{PY}" width="{BW}" height="{PH}" rx="6" fill="none" stroke="{EDGE}" stroke-width="1.2"/>'
             f'{t(BX + 14, PY + 24, ">", 13.5, "p")}<rect class="cr" x="{BX + 32}" y="{PY + 12}" width="8.1" height="16" fill="{P}"/>'
             f'{t(BX + 44, PY + 24, PROMPT, 13.5, "m")}</g>')
    b.append(f'<g{reveal(4.6)}>{t(BX + 14, PY + PH + 18, "? for shortcuts", 12, "m")}</g>')
    b.append("</g>")
    css = (kcss + wcss + wcss_intro + fly +
           "@keyframes up{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}"
           "@keyframes fade{from{opacity:0}to{opacity:1}}"
           "@keyframes sx{from{opacity:0;transform:scaleX(0)}to{opacity:1;transform:none}}"
           "@keyframes sy{from{opacity:0;transform:scaleY(0)}to{opacity:1;transform:none}}"
           ".dr{stroke-dasharray:1;animation:dr .8s cubic-bezier(.65,0,.35,1) 3.05s both}"
           "@keyframes dr{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
           "@keyframes cr{50%{opacity:0}}.cr{animation:cr 1.05s steps(1) infinite}"
           "@media(prefers-reduced-motion:reduce){.tape,.rd,.gl,.cr,.kg,.dr,g[style],path[style]{animation:none!important}"
           ".warp{display:none}}")
    title = (f"Pasindu Suraweera. A terminal-style card with a spinning ASCII knot. "
             f"About: {' '.join(ABOUT)} Stack: {', '.join(n for _, n in STACK)}. Timeline: {fmt(total)} contributions in the last year, "
             "drawn as a pixel wave with a surfer.")
    return svg(W, H, title, "".join(b), css)


# ---------- dot-matrix stat cards ----------
def ring(cx, cy, r, pct, n=40, dot=2.4):
    on = round(n * (pct or 0) / 100)
    return "".join(
        f'<circle cx="{cx + r * math.cos(-math.pi / 2 + 2 * math.pi * i / n):.1f}" '
        f'cy="{cy + r * math.sin(-math.pi / 2 + 2 * math.pi * i / n):.1f}" r="{dot}" '
        f'fill="{ACCENT if i < on else DIM}"/>' for i in range(n))


def fit(s, width, big, small=12):
    """Largest font size (dot-matrix, ~0.62em a glyph) that keeps s inside width."""
    return max(small, min(big, int(width / (max(1, len(s)) * 0.62))))


def cycle(slides, key, secs=4.0):
    """Show slides one after another. Each is a <g> body; one slide needs no animation."""
    k = len(slides)
    if k <= 1:
        return "", "".join(slides)
    dur = k * secs
    css = (f"@keyframes {key}{{0%{{opacity:1}}{100 / k:.4f}%{{opacity:0}}100%{{opacity:0}}}}"
           f".{key}{{opacity:0;animation:{key} {dur:g}s steps(1,end) infinite}}")
    body = "".join(f'<g class="{key}" style="animation-delay:{i * secs - dur:g}s">{s}</g>'
                   for i, s in enumerate(slides))
    return css, body


def stat_cards(stats):
    W, H, gap, L = 846, 168, 10, 5          # same canvas as the hero, edges lined up with its window
    cw = (W - 2 * L - 3 * gap) / 4
    inner = cw - 32
    b, css = [], []
    xs = [L + i * (cw + gap) for i in range(4)]

    # 1. contributions
    x = xs[0]
    b.append(card(x, 0, cw, H, 12))
    b.append(t(x + 16, 30, "CONTRIBUTIONS", 13, "d m", extra=f' style="fill:{T}"'))
    b.append(ring(x + cw - 34, 30, 15, stats["active"], 32, 1.9))
    num = fmt(stats["total"])
    b.append(t(x + 16, 96, num, fit(num, inner, 36), "d p"))
    b.append(t(x + 16, 128, "LAST 12 MONTHS", 11, "d m"))
    act = "—" if stats["active"] is None else f"{stats['active']}% OF DAYS ACTIVE"
    b.append(t(x + 16, 148, act, 11, "d m"))

    # 2. languages, cycling through the top four
    x = xs[1]
    b.append(card(x, 0, cw, H, 12))
    langs = stats["langs"] or [("—", 0)]
    slides = []
    for i, (name, pct) in enumerate(langs):
        nm = name.upper()
        on = round(24 * pct / 100)
        bar = "".join(f'<rect x="{x + 16 + j * 7.0:.1f}" y="140" width="5" height="8" rx="1" '
                      f'fill="{ACCENT if j < on else DIM}"/>' for j in range(24))
        pct_s = "" if name == "—" else f"{pct:.1f}%"
        slides.append(t(x + cw - 16, 30, f"{i + 1}/{len(langs)}", 13, "d m", "end")
                      + t(x + 16, 84, nm, fit(nm, inner, 26), "d p")
                      + t(x + 16, 118, pct_s, 22, "d", extra=f' style="fill:#c8c8c8"') + bar)
    c, body = cycle(slides, "cl")
    css.append(c)
    b.append(t(x + 16, 30, "LANGUAGES", 13, "d", extra=f' style="fill:{T}"'))
    b.append(body)

    # 3. notable contributions to other people's repositories
    x = xs[2]
    b.append(card(x, 0, cw, H, 12))
    b.append(t(x + 16, 30, "NOTABLE", 13, "d", extra=f' style="fill:{T}"'))
    slides = []
    notable = stats["notable"]
    for i, r in enumerate(notable):
        nm = r["name"].upper()
        prs = f"{r['prs']} PR{'S' if r['prs'] != 1 else ''} MERGED"
        stars = f"★{r['stars']:,}" if r["stars"] else ""
        slides.append(t(x + cw - 16, 30, f"{i + 1}/{len(notable)}", 13, "d m", "end")
                      + t(x + 16, 88, nm, fit(nm, inner, 26), "d p")
                      + t(x + 16, 128, r["owner"].upper(), fit(r["owner"], inner, 11, 8), "d m")
                      + t(x + 16, 148, prs + (f"  {stars}" if stars else ""), 11, "d m"))
    if not slides:
        slides = [t(x + 16, 88, "OPEN SOURCE", 22, "d p") + t(x + 16, 148, "PRS ON THE WAY", 11, "d m")]
    c, body = cycle(slides, "cn", 5)
    css.append(c)
    b.append(body)

    # 4. streaks, over the last 24 weeks
    x = xs[3]
    b.append(card(x, 0, cw, H, 12))
    b.append(t(x + 16, 30, "STREAK", 13, "d", extra=f' style="fill:{T}"'))
    cur = "—" if stats["streak"] is None else f"{stats['streak']} DAY{'S' if stats['streak'] != 1 else ''}"
    b.append(t(x + 16, 84, cur, fit(cur, inner, 30), "d p"))
    lng = "" if stats["longest"] is None else f"LONGEST {stats['longest']} DAYS"
    b.append(t(x + 16, 106, lng, 11, "d m"))
    weeks = (stats["weeks"] or [0] * 24)[-24:]
    top = max(weeks) or 1
    for j, v in enumerate(weeks):
        hh = 3 + round(26 * v / top)
        b.append(f'<rect x="{x + 16 + j * 7.0:.1f}" y="{150 - hh}" width="4.6" height="{hh}" rx="1" '
                 f'fill="{ACCENT if j >= len(weeks) - 4 else FRAME}"/>')

    lang_txt = ", ".join(f"{n} {p:.0f}%" for n, p in stats["langs"]) or "unknown"
    note_txt = ", ".join(r["name"] for r in notable) or "none yet"
    title = (f"{fmt(stats['total'])} contributions in the last year. Top languages: {lang_txt}. "
             f"Merged pull requests to: {note_txt}. Current streak: {cur.lower()}.")
    return svg(W, H, title, "".join(b), "".join(css), doto=True, medium=False)


# ---------- logos and link chips ----------
def icon_path(slug):
    with open(f"{ICONS}/{slug}.svg") as f:
        return re.search(r' d="([^"]+)"', f.read()).group(1)


def icon(slug, x, y, size, color=T):
    s = size / 24
    return f'<path transform="translate({x} {y}) scale({s:g})" fill="{color}" d="{icon_path(slug)}"/>'


GLOBE = (f'<g transform="translate(11 11)" fill="none" stroke="#c8c8c8" stroke-width="1.3"><circle cx="7" cy="7" r="6.3"/>'
         f'<ellipse cx="7" cy="7" rx="2.7" ry="6.3"/><line x1=".7" y1="7" x2="13.3" y2="7"/></g>')


def chip(label, mark):
    """An icon-only link button; the label is its accessible title."""
    return svg(36, 36, label, card(0, 0, 36, 36, 8) + mark, medium=False)


def write(name, content):
    with open(f"{OUT}/assets/{name}", "w") as f:
        f.write(content)
    print(f"{name}: {len(content) / 1024:.0f} KB")


if __name__ == "__main__":
    st = stats_from(fetch())
    write("hero.svg", hero(st))
    write("stats.svg", stat_cards(st))
    write("link-site.svg", chip("pasindusuraweera.com", GLOBE))
    write("link-linkedin.svg", chip("pasindu-suraweera-03s",
                                    t(18, 23, "in", 14, "w", "middle", ' style="fill:#c8c8c8;font-weight:600"')))
    write("link-x.svg", chip("@pasindu__s", icon("x", 11, 11, 14, "#c8c8c8")))
    write("link-instagram.svg", chip("pasindu__suraweera", icon("instagram", 10, 10, 16, "#c8c8c8")))
