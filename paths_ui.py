"""paths_ui.py - le look "Paths" de la fenetre principale de Ymir.

A mettre A COTE de main.py, avec la grande image du fond dans le dossier image/ sous le nom
ymir_bg.jpg. Dans main.py, juste au-dessus de `def main():`, il faut seulement :

    try:
        import paths_ui
        paths_ui.install(globals())
    except Exception as e:      # la fenetre classique reste si quoi que ce soit echoue
        print("paths_ui not loaded:", e)

CPU : le fond, le "verre" flou des cartes, la lueur et les etats des boutons sont peints UNE SEULE
FOIS au lancement (numpy / cv2) dans quelques images. Ensuite, pendant que le macro tourne, seuls le
texte de quelques elements du canvas change : aucune animation, aucun flou en direct.
Si quelque chose echoue ici, la fenetre classique est construite a la place.
"""
import base64
import math
import sys
import traceback
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import cv2
import numpy as np

BG_FILE = "ymir_bg.jpg"

# ---------------------------------------------------------------- mise en page (pixels a 100 %)
W, H = 900, 670
SB = 190                                   # largeur de la barre laterale
CX1, CX2 = SB + 22, W - 20                 # colonne de contenu
CXB = 452                                  # axe du faisceau de lumiere (le tronc de l'arbre)
CARDS = {"status": (CX1, 112, CX2, 186), "stats": (CX1, 198, CX2, 270),
         "loot": (CX1, 282, CX2, 378), "act": (CX1, 390, CX2, 552)}
_TW = (CX2 - CX1 - 12) / 3
TILES = [(CX1 + i * (_TW + 6), 562, CX1 + i * (_TW + 6) + _TW, 620) for i in range(3)]
INSET = (CX1 + 14, 430, CX2 - 14, 540)     # zone du journal
NAV_BOX = (12, 132, SB - 12, 174)          # onglet actif (Dashboard)
NAV_Y = (153, 207)                         # centre vertical des deux entrees
PILL = (W - 20 - 112, 30, W - 20, 58)
FOOT_Y = 630

# ---------------------------------------------------------------- couleurs
TEXT = (226, 236, 252)
SUB = (128, 150, 188)
ACC = (88, 156, 255)
ACC_SOFT = (150, 195, 255)
GREEN = (52, 211, 153)


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def _bgr(rgb):
    return np.array(rgb[::-1], np.float32)


G = {}          # l'espace de noms de main.py (rempli par install)


# ---------------------------------------------------------------- peinture (numpy, une seule fois)
def _sdf(wt, ht, w, h, r):
    """Distance a un rectangle arrondi (w x h, coins r) centre dans un tableau wt x ht (negatif dedans)."""
    yy, xx = np.mgrid[0:ht, 0:wt].astype(np.float32)
    qx = np.abs(xx + 0.5 - wt / 2) - (w / 2 - r)
    qy = np.abs(yy + 0.5 - ht / 2) - (h / 2 - r)
    return (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
            + np.minimum(np.maximum(qx, qy), 0) - r)


def _cov(d):
    return np.clip(0.5 - d, 0, 1)


def _ring(d, bw):
    """Un trait de largeur bw juste a l'interieur du bord."""
    return np.clip(bw / 2 + 0.5 - np.abs(d + bw / 2), 0, 1)


def _png(arr):
    ok, buf = cv2.imencode(".png", np.clip(arr, 0, 255).astype(np.uint8))
    if not ok:
        raise RuntimeError("png encode failed")
    return buf.tobytes()


def _bake(K, bg_bgr, logo):
    """Peint le fond complet (lumiere, barre laterale, cartes en verre, lueurs) a l'echelle K.
    Retourne les PNG du fond et des 4 etats de chaque bouton, plus deux couleurs moyennes."""
    k = lambda v: int(round(v * K))              # noqa: E731
    Wp, Hp = k(W), k(H)

    # --- l'image de fond, recouvrant la fenetre, un peu adoucie et assombrie
    h0, w0 = bg_bgr.shape[:2]
    sc = max(Wp / w0, Hp / h0)
    rw, rh = int(math.ceil(w0 * sc)), int(math.ceil(h0 * sc))
    img = cv2.resize(bg_bgr, (rw, rh), interpolation=cv2.INTER_CUBIC)
    x0, y0 = (rw - Wp) // 2, int((rh - Hp) * 0.73)
    c = img[y0:y0 + Hp, x0:x0 + Wp].astype(np.float32)
    c = cv2.GaussianBlur(c, (0, 0), 1.4 * K)
    c = c * 0.72 + _bgr((6, 12, 34)) * 0.28
    xs = np.arange(Wp, dtype=np.float32)[None, :]
    ys = np.arange(Hp, dtype=np.float32)[:, None]
    d = np.sqrt(((xs - Wp / 2) / (Wp * 0.62)) ** 2 + ((ys - Hp * 0.35) / (Hp * 0.85)) ** 2)
    c = c * np.clip(1.05 - 0.55 * d ** 2, 0.45, 1.0)[..., None]       # vignette

    # --- le faisceau de lumiere (le tronc) et le halo du haut ; les cartes le laissent passer
    cxb = CXB * K
    fade = np.clip(1.0 - ys / (Hp * 1.2), 0.32, 1.0)
    beam = (0.50 * np.exp(-((xs - cxb) / (52 * K)) ** 2)
            + 0.60 * np.exp(-((xs - cxb) / (15 * K)) ** 2)) * fade
    halo = np.exp(-(((xs - cxb) / (300 * K)) ** 2 + ((ys - 50 * K) / (170 * K)) ** 2))
    light = np.clip(beam + 0.34 * halo, 0, 1.4)[..., None]
    c = np.clip(c + light * _bgr((150, 200, 255)) * 0.55, 0, 255)
    blurred = cv2.GaussianBlur(c, (0, 0), 16 * K)                     # le "verre" : flou fait une fois

    # --- barre laterale : degrade sombre
    sbp = k(SB)
    a = (np.linspace(205, 140, sbp, dtype=np.float32) / 255)[None, :, None]
    c[:, :sbp] = c[:, :sbp] * (1 - a) + _bgr((4, 9, 26)) * a

    ops = []                                     # (boite, couleur, alpha) appliques apres la lueur
    gl_a = np.zeros((Hp, Wp), np.float32)        # lueurs
    hot_a = np.zeros((Hp, Wp), np.float32)       # bordures vives (plus fortes pres du faisceau)

    def bx(b):
        x1, y1, x2, y2 = (k(v) for v in b)
        return max(0, x1), max(0, y1), min(Wp, x2), min(Hp, y2)

    def over(box, rgb, alpha):
        x1, y1, x2, y2 = box
        reg = c[y1:y2, x1:x2]
        al = alpha[..., None] if np.ndim(alpha) == 2 else alpha
        reg *= (1 - al)
        reg += al * _bgr(rgb)

    def line(x1, y1, x2, y2, rgb, alpha):
        ops.append(((k(x1), k(y1), max(k(x2), k(x1) + 1), max(k(y2), k(y1) + 1)), rgb, alpha))

    def glass(b, r=14, alpha=0.62, glow=True):
        x1, y1, x2, y2 = bx(b)
        w, h = x2 - x1, y2 - y1
        dd = _sdf(w, h, w, h, k(r))
        cov = _cov(dd)[..., None]
        tinted = blurred[y1:y2, x1:x2] * (1 - alpha) + _bgr((7, 14, 38)) * alpha
        reg = c[y1:y2, x1:x2]
        reg[:] = reg * (1 - cov) + tinted * cov
        box = (x1, y1, x2, y2)
        ops.append((box, (105, 155, 235), _ring(dd, K) * (115 / 255)))
        hl = np.zeros((h, w), np.float32)
        hl[k(1):k(1) + max(1, k(1)), k(r):max(k(r) + 1, w - k(r))] = 50 / 255
        ops.append((box, (190, 220, 255), hl))
        if glow:
            g = gl_a[y1:y2, x1:x2]
            np.maximum(g, _ring(dd, 3 * K) * (80 / 255), out=g)
        hh = hot_a[y1:y2, x1:x2]
        np.maximum(hh, _ring(dd, 2 * K), out=hh)

    # trait lumineux a droite de la barre laterale + onglet actif (Dashboard)
    ops.append(((sbp, 0, sbp + max(1, k(1)), Hp), (110, 160, 240), 90 / 255))
    gl_a[:, max(0, sbp - k(2)):sbp + k(2)] = np.maximum(gl_a[:, max(0, sbp - k(2)):sbp + k(2)], 90 / 255)
    nb = bx(NAV_BOX)
    nw, nh = nb[2] - nb[0], nb[3] - nb[1]
    nd = _sdf(nw, nh, nw, nh, k(12))
    g = gl_a[nb[1]:nb[3], nb[0]:nb[2]]
    np.maximum(g, _cov(nd) * (175 / 255), out=g)
    ops.append((nb, (70, 130, 230), _cov(nd) * (60 / 255)))
    ops.append((nb, (130, 185, 255), _ring(nd, K) * (170 / 255)))
    line(20, H - 104, SB - 20, H - 104 + 1, (110, 160, 240), 60 / 255)

    # cartes de verre
    for name in ("status", "stats", "loot", "act"):
        glass(CARDS[name])
    for t in TILES:
        glass(t, r=12, alpha=0.62, glow=False)

    # zone du journal (plus sombre)
    ib = bx(INSET)
    iw, ih = ib[2] - ib[0], ib[3] - ib[1]
    ops.append((ib, (2, 6, 20), _cov(_sdf(iw, ih, iw, ih, k(8))) * (120 / 255)))

    # separateurs, barre d'accent, ligne du pied de page
    cw, lw3 = (CX2 - CX1) / 5, (CX2 - CX1) / 3
    for i in range(1, 5):
        line(CX1 + cw * i, 214, CX1 + cw * i + 1, 256, (60, 90, 150), 0.9)
    for i in range(1, 3):
        line(CX1 + lw3 * i, 292, CX1 + lw3 * i + 1, 332, (60, 90, 150), 0.9)
    line(CX1 + 16, 344, CX2 - 16, 345, (60, 90, 150), 0.55)
    line(CX1 + 18, 398, CX1 + 21, 414, ACC, 1.0)
    line(CX1, FOOT_Y, CX2, FOOT_Y + 1, (40, 62, 110), 1.0)

    # --- on applique : lueur, puis les traits, puis les bordures vives
    full = (0, 0, Wp, Hp)
    over(full, (70, 130, 255), cv2.GaussianBlur(gl_a, (0, 0), 5 * K))
    for box, rgb, al in ops:
        over(box, rgb, al)
    near = np.exp(-((xs - cxb) / (260 * K)) ** 2) * 0.85 + 0.12
    ha = hot_a * near
    for sg in (8, 3, 0.6):
        over(full, (175, 218, 255), cv2.GaussianBlur(ha, (0, 0), sg * K))

    # voile sombre sous le titre : le texte reste lisible sur la lueur
    sh_, x_s = k(125), sbp + k(1)
    vy = np.linspace(1.0, 0.0, sh_, dtype=np.float32)[:, None]
    hx = np.clip(1.0 - (np.arange(Wp - x_s, dtype=np.float32)[None, :] - 170 * K) / (300 * K), 0, 1)
    over((x_s, 0, Wp, sh_), (4, 9, 28), (175 / 255) * vy * hx)

    # logo
    if logo is not None:
        lw = k(162)
        lh = max(1, int(round(logo.shape[0] * lw / logo.shape[1])))
        lg = cv2.resize(logo, (lw, lh), interpolation=cv2.INTER_AREA).astype(np.float32)
        al = lg[..., 3:4] / 255 if lg.shape[2] == 4 else 1.0
        reg = c[k(22):k(22) + lh, k(22):k(22) + lw]
        reg[:] = reg * (1 - al) + lg[..., :3] * al

    c = np.clip(c, 0, 255)

    # --- les 4 etats de chaque bouton (images de la taille du bouton + une marge)
    m = k(8)
    tiles = []
    for t in TILES:
        x1, y1, x2, y2 = (k(v) for v in t)
        w, h = x2 - x1, y2 - y1
        X1, Y1, X2, Y2 = x1 - m, y1 - m, x2 + m, y2 + m
        base = c[Y1:Y2, X1:X2].copy()
        dd = _sdf(w + 2 * m, h + 2 * m, w, h, k(12))
        cov = _cov(dd)[..., None]

        def mix(rgb, al):
            return base * (1 - al) + _bgr(rgb) * al

        states = {"normal": base}
        states["hover"] = mix((150, 200, 255), _ring(dd, 1.5 * K)[..., None] * 0.5) * 1.0
        states["hover"] = states["hover"] * (1 - cov * 0.10) + _bgr((90, 150, 255)) * cov * 0.10
        glow = cv2.GaussianBlur(_ring(dd, 3 * K), (0, 0), 5 * K)[..., None] * 0.55
        act = base * (1 - glow) + _bgr((70, 130, 255)) * glow
        act = act * (1 - cov * (70 / 255)) + _bgr((60, 120, 235)) * cov * (70 / 255)
        rg = _ring(dd, 2 * K)[..., None] * (190 / 255)
        states["active"] = act * (1 - rg) + _bgr((130, 185, 255)) * rg
        states["disabled"] = base * (1 - cov * 0.35) + _bgr((3, 8, 22)) * cov * 0.35
        tiles.append({s: _png(a_) for s, a_ in states.items()})

    def mean_hex(box):
        x1, y1, x2, y2 = bx(box)
        b, g_, r = c[y1:y2, x1:x2].reshape(-1, 3).mean(axis=0)
        return _hex((r, g_, b))

    return {"bg": _png(c), "tiles": tiles, "m": m,
            "logbg": mean_hex(INSET), "footbg": mean_hex((CX1 - 6, 636, CX1 + 40, 662))}


# ---------------------------------------------------------------- petits objets du canvas
class _Text:
    """Se comporte comme un tk.Label (configure / cget) mais ecrit dans un element du canvas."""

    def __init__(self, cv, item, text="", fmt=None):
        self.cv, self.item, self._t, self.fmt = cv, item, text, fmt

    def configure(self, cnf=None, **kw):
        if cnf:
            kw.update(cnf)
        if "text" in kw:
            t = str(kw["text"])
            if t != self._t:
                self._t = t
                self.cv.itemconfigure(self.item, text=self.fmt(t) if self.fmt else t)
        if "fg" in kw:
            self.cv.itemconfigure(self.item, fill=kw["fg"])
        if "image" in kw and kw["image"] is not None:
            self.cv.itemconfigure(self.item, image=kw["image"])

    config = configure

    def cget(self, key):
        if key == "text":
            return self._t
        raise KeyError(key)


class _Pill:
    """La pastille de statut (Idle / Running / ...)."""

    def __init__(self, cv, K, box, font):
        k = lambda v: int(round(v * K))          # noqa: E731
        x1, y1, x2, y2 = (k(v) for v in box)
        self.cv = cv
        self.bg = G["rounded_rect"](cv, x1, y1, x2, y2, (y2 - y1) / 2, fill="#222", outline="")
        self.dot = cv.create_oval(x1 + k(14), (y1 + y2) // 2 - k(4), x1 + k(22), (y1 + y2) // 2 + k(4),
                                  fill="#999", outline="")
        self.txt = cv.create_text(x1 + k(32), (y1 + y2) // 2, text="", anchor="w", fill="#999", font=font)
        self._last = None

    def update_pill(self, text, bg, fg):
        if self._last == (text, bg, fg):
            return
        self._last = (text, bg, fg)
        self.cv.itemconfigure(self.bg, fill=bg)
        self.cv.itemconfigure(self.dot, fill=fg)
        self.cv.itemconfigure(self.txt, text=text, fill=fg)


class _Stepper:
    """Les segments d'etapes (une seule image du canvas par segment, recolores quand l'etape change)."""
    DONE, CUR, PEND = "#2f55b8", "#96c3ff", "#1c2848"

    def __init__(self, cv, K, n):
        self.cv, self.K, self.cur, self.ids = cv, K, -1, []
        self.set_count(n)

    def set_count(self, n):
        for it in self.ids:
            self.cv.delete(it)
        self.ids = []
        k = lambda v: int(round(v * self.K))     # noqa: E731
        x0, x1, gap = CX1 + 20, CX2 - 20, 5
        seg = ((x1 - x0) - gap * (n - 1)) / n
        for i in range(n):
            xa = x0 + i * (seg + gap)
            self.ids.append(self.cv.create_rectangle(k(xa), k(168), k(xa + seg), max(k(172), k(168) + 2),
                                                     fill=self.PEND, outline=""))
        self.cur_drawn = None
        self.draw()

    def set_index(self, idx):
        self.cur = idx
        self.draw()

    def draw(self):
        if self.cur_drawn == self.cur and self.cur_drawn is not None:
            return
        self.cur_drawn = self.cur
        for i, it in enumerate(self.ids):
            col = self.PEND if (self.cur < 0 or i > self.cur) else self.DONE if i < self.cur else self.CUR
            self.cv.itemconfigure(it, fill=col)


class _Tile:
    """Bouton Start / Pause / Stop : une image par etat (peinte au lancement) + icone, nom, touche."""

    def __init__(self, cv, K, box, imgs, margin, kind, label, key_text, icon_color, on_click):
        self.cv, self.K, self.box, self.imgs = cv, K, box, imgs
        self.kind, self.icol, self.on_click = kind, icon_color, on_click
        self.enabled = self.active = self.hover = False
        self.enabled = True
        k = lambda v: int(round(v * K))          # noqa: E731
        x1, y1, x2, y2 = box
        self.tag = "tile_%s" % kind
        t = (self.tag,)
        self.img = cv.create_image(k(x1) - margin, k(y1) - margin, image=imgs["normal"], anchor="nw", tags=t)
        cx, cy = x1 + 24, y1 + 20
        self.icon_ids = []
        if kind == "play":
            self.icon_ids.append(cv.create_polygon(k(cx - 5), k(cy - 8), k(cx - 5), k(cy + 8), k(cx + 8), k(cy),
                                                   fill=icon_color, outline="", tags=t))
        elif kind == "pause":
            for dx in (-6, 2):
                self.icon_ids.append(cv.create_rectangle(k(cx + dx), k(cy - 8), k(cx + dx + 5), k(cy + 8),
                                                         fill=icon_color, outline="", tags=t))
        else:
            self.icon_ids.append(cv.create_rectangle(k(cx - 7), k(cy - 7), k(cx + 7), k(cy + 7),
                                                     fill=icon_color, outline="", tags=t))
        fam = G["App"].FONT
        self.label = cv.create_text(k(x1 + 18), k(y2 - 16), text=label, anchor="w", fill="#fafcff", tags=t,
                                    font=(fam, -max(8, k(13.5)), "bold"))
        bx2, by1 = x2 - 12, y1 + 10
        self.badge = G["rounded_rect"](cv, k(bx2 - 30), k(by1), k(bx2), k(by1 + 17), k(5),
                                       fill="", outline="#5a82d2", width=1, tags=t)
        self.key = cv.create_text(k(bx2 - 15), k(by1 + 8.5), text=key_text, fill=_hex(ACC_SOFT), tags=t,
                                  font=(fam, -max(8, k(10)), "bold"))
        cv.tag_bind(self.tag, "<Enter>", self._enter)
        cv.tag_bind(self.tag, "<Leave>", self._leave)
        cv.tag_bind(self.tag, "<ButtonRelease-1>", self._release)
        self._draw()

    def _inside(self, e):
        k = lambda v: int(round(v * self.K))     # noqa: E731
        x1, y1, x2, y2 = self.box
        return k(x1) <= e.x <= k(x2) and k(y1) <= e.y <= k(y2)

    def _enter(self, e):
        if self._inside(e):
            self.hover = True
            self._draw()

    def _leave(self, _e):
        self.hover = False
        self._draw()

    def _release(self, e):
        if self.enabled and self.on_click and self._inside(e):
            self.on_click()

    def _draw(self):
        st = ("disabled" if not self.enabled else "active" if self.active
              else "hover" if self.hover else "normal")
        cv = self.cv
        cv.itemconfigure(self.img, image=self.imgs[st])
        on = self.enabled
        for it in self.icon_ids:
            cv.itemconfigure(it, fill=self.icol if on else "#3c4a6c")
        cv.itemconfigure(self.label, fill="#fafcff" if on else "#4f6288")
        cv.itemconfigure(self.badge, outline="#5a82d2" if on else "#32456c")
        cv.itemconfigure(self.key, fill=_hex(ACC_SOFT) if on else "#4f6288")
        cv.configure(cursor="hand2" if (on and self.hover) else "")

    def update_tile(self, label=None, enabled=None, active=None, key_text=None):
        if label is not None:
            self.cv.itemconfigure(self.label, text=label)
        if key_text is not None:
            self.cv.itemconfigure(self.key, text=key_text)
        if enabled is not None:
            self.enabled = enabled
        if active is not None:
            self.active = active
        self._draw()


# ---------------------------------------------------------------- la fenetre
def _photo(png):
    return tk.PhotoImage(data=base64.b64encode(png))


def _read_logo(path):
    try:
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception:  # noqa: BLE001
        return None
    if img is None:
        return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def _build(app):
    root = app.root
    A = G["App"]
    root.update_idletasks()
    dpi = root.winfo_fpixels("1i") / 96.0
    K = max(0.7, min(dpi, (root.winfo_screenwidth() - 40) / W, (root.winfo_screenheight() - 110) / H))
    K = round(K * 20) / 20
    k = lambda v: int(round(v * K))              # noqa: E731
    Wp, Hp = k(W), k(H)

    bg_bgr = G["_read_image"](G["asset_path"](BG_FILE))
    if bg_bgr is None:
        raise FileNotFoundError("image/" + BG_FILE + " not found")
    baked = _bake(K, bg_bgr, _read_logo(G["asset_path"](G["LOGO_FILE"])))

    app.apply_styles()
    refs = app._paths_refs = []                  # garde les images en vie (tkinter les jette sinon)
    cv = tk.Canvas(root, width=Wp, height=Hp, bg="#060c22", highlightthickness=0, bd=0)
    cv.pack(fill="both", expand=True)
    root.resizable(False, False)
    app._paths = {"W": Wp, "H": Hp, "K": K}

    bg_ph = _photo(baked["bg"])
    refs.append(bg_ph)
    cv.create_image(0, 0, image=bg_ph, anchor="nw")

    sans, mono = A.FONT, A.MONO
    serif = G["_font_or"]("Georgia", "Times New Roman")

    def fnt(px, bold=False, italic=False, fam=None):
        style = " ".join(s for s, on in (("bold", bold), ("italic", italic)) if on)
        return (fam or sans, -max(8, k(px)), style)

    def text(x, y, s, px, fill, anchor="center", bold=False, italic=False, fam=None, fmt=None):
        it = cv.create_text(k(x), k(y), text=fmt(s) if fmt else s, fill=_hex(fill) if isinstance(fill, tuple)
                            else fill, anchor=anchor, font=fnt(px, bold, italic, fam))
        return _Text(cv, it, s, fmt)

    def hit_area(x1, y1, x2, y2):
        ph = tk.PhotoImage(width=max(1, k(x2 - x1)), height=max(1, k(y2 - y1)))     # transparente
        refs.append(ph)
        return cv.create_image(k(x1), k(y1), image=ph, anchor="nw")

    def clickable(ids, cmd, enter=None, leave=None):
        for it in ids:
            cv.tag_bind(it, "<Enter>", lambda _e: (cv.configure(cursor="hand2"), enter and enter()))
            cv.tag_bind(it, "<Leave>", lambda _e: (cv.configure(cursor=""), leave and leave()))
            cv.tag_bind(it, "<Button-1>", lambda _e: cmd())

    # ----- barre laterale : Dashboard (actif) et Settings
    def home_icon(cx, cy, col):
        ids = [cv.create_polygon(k(cx - 11), k(cy), k(cx), k(cy - 10), k(cx + 11), k(cy), fill=col, outline=""),
               cv.create_rectangle(k(cx - 8), k(cy - 1), k(cx + 8), k(cy + 10), fill=col, outline=""),
               cv.create_rectangle(k(cx - 2.5), k(cy + 4), k(cx + 2.5), k(cy + 10), fill="#0e1c3e", outline="")]
        return ids

    def gear_icon(cx, cy, col):
        ids = []
        for n in range(8):
            a = n * math.pi / 4
            ids.append(cv.create_line(k(cx + 8 * math.cos(a)), k(cy + 8 * math.sin(a)),
                                      k(cx + 12 * math.cos(a)), k(cy + 12 * math.sin(a)),
                                      fill=col, width=max(2, k(3))))
        ids.append(cv.create_oval(k(cx - 7), k(cy - 7), k(cx + 7), k(cy + 7), outline=col, width=max(1, k(2))))
        ids.append(cv.create_oval(k(cx - 2.5), k(cy - 2.5), k(cx + 2.5), k(cy + 2.5), outline=col,
                                  width=max(1, k(2))))
        return ids

    home_icon(38, NAV_Y[0], _hex(ACC_SOFT))
    text(64, NAV_Y[0], "Dashboard", 14.5, TEXT, anchor="w")
    gear_col_off, gear_col_on = "#7088be", _hex(ACC_SOFT)
    gear = gear_icon(38, NAV_Y[1], gear_col_off)
    set_txt = text(64, NAV_Y[1], "Settings", 14.5, (150, 170, 205), anchor="w")
    area = hit_area(12, NAV_Y[1] - 21, SB - 12, NAV_Y[1] + 21)

    def gear_color(col, txt_col):
        for it in gear:
            cv.itemconfigure(it, **({"fill": col} if cv.type(it) == "line" else {"outline": col}))
        set_txt.configure(fg=txt_col)

    clickable(gear + [set_txt.item, area], lambda: app.open_settings(),
              enter=lambda: gear_color(gear_col_on, _hex(TEXT)),
              leave=lambda: gear_color(gear_col_off, _hex((150, 170, 205))))
    text(SB / 2, H - 74, "All paths", 13.5, (120, 150, 205), italic=True, fam=serif)
    text(SB / 2, H - 56, "are connected.", 13.5, (120, 150, 205), italic=True, fam=serif)

    # ----- en-tete (avec une ombre douce, dessinee une fois)
    text(CX1 + 1, 26 + 22 + 2, "Welcome back,", 30, "#050b24", anchor="w", fam=serif)      # ombre portee douce
    text(CX1 + 3, 72 + 10 + 2, "May the paths guide you...", 15.5, "#050b24", anchor="w", italic=True, fam=serif)
    text(CX1, 26 + 22, "Welcome back,", 30, (240, 246, 255), anchor="w", fam=serif)
    text(CX1 + 2, 72 + 10, "May the paths guide you...", 15.5, (185, 215, 255), anchor="w", italic=True, fam=serif)
    app.pill = _Pill(cv, K, PILL, fnt(12.5, bold=True))

    # ----- carte de statut + etapes
    app.now_title = text(CX1 + 20, 132, "Not running", 17, TEXT, anchor="w", bold=True)
    app.step_count = text(CX2 - 20, 132, "", 11.5, SUB, anchor="e")
    app.now_detail = text(CX1 + 20, 152, app.idle_hint(), 12, SUB, anchor="w")
    app.stepper = _Stepper(cv, K, len(G["step_names"]()))

    # ----- stats
    app.stat_labels, app.stat_captions = {}, {}
    cols = (("missions", "Missions"), ("completed", "Completed"), ("failed", "Failed"),
            ("mission_time", "Mission time"), ("run_time", "Run time"))
    colors = {"completed": GREEN, "failed": (248, 113, 113)}
    cw = (CX2 - CX1) / 5
    for i, (key, caption) in enumerate(cols):
        mx = CX1 + cw * (i + 0.5)
        word = G["ui_word"](key) if key in ("missions", "mission_time") else caption
        app.stat_labels[key] = text(mx, 226, "--:--" if key.endswith("_time") else "0", 25,
                                    colors.get(key, TEXT), bold=True)
        app.stat_captions[key] = text(mx, 253, word, 11.5, SUB, fmt=str.capitalize)

    # ----- loot : trois totaux, puis le detail de chaque sorte sur une ligne
    px = max(18, k(24))
    app.loot_imgs = {name: G["emoji_icon"](f"emoji_{name}.png", px)
                     for name in ("scroll", "vessel", "fragments", "serums")}
    blank = tk.PhotoImage(width=px, height=px)
    refs.append(blank)
    refs.extend(v for v in app.loot_imgs.values() if v is not None)
    app.loot_labels, app.loot_captions, app.loot_icon_labels = {}, {}, {}
    raid = G["raid_counting"]()
    tops = (("scrolls", "vessel" if raid else "scroll"), ("fragments", "fragments"), ("serums", "serums"))
    lw3 = (CX2 - CX1) / 3
    for i, (key, icon) in enumerate(tops):
        mx = CX1 + lw3 * (i + 0.5)
        it = cv.create_image(k(mx - 30), k(306), image=app.loot_imgs.get(icon) or blank)
        app.loot_icon_labels[key] = _Text(cv, it)
        app.loot_labels[key] = text(mx - 14, 306, "0", 20, TEXT, anchor="w", bold=True)
        cap = G["ui_word"]("scrolls") if key == "scrolls" else key
        app.loot_captions[key] = text(mx, 326, cap, 11, SUB, fmt=str.capitalize)
    chips = list(A.LOOT_CHIPS) + list(A.SERUM_CHIPS)
    cw9 = (CX2 - CX1 - 20) / len(chips)
    measure = tkfont.Font(root=root, font=fnt(9.5)).measure
    for i, (key, caption, color) in enumerate(chips):
        mx = CX1 + 10 + cw9 * (i + 0.5)
        start = mx - (10 * K + measure(caption)) / 2 / K
        cv.create_oval(k(start), k(353) - k(3), k(start) + k(6), k(353) + k(3), fill=color, outline="")
        text(start + 10, 353, caption, 9.5, SUB, anchor="w")
        app.loot_labels[key] = text(mx, 367, "0", 12, TEXT, bold=True)

    # ----- activite : le journal (un vrai widget Text, sur la zone sombre peinte)
    text(CX1 + 30, 406, "Activity", 16, TEXT, anchor="w", fam=serif)
    logbg = baked["logbg"]
    style = ttk.Style(root)
    style.configure("Paths.Vertical.TScrollbar", troughcolor=logbg, background="#27375e", bordercolor=logbg,
                    arrowcolor="#7a8fb8", lightcolor="#27375e", darkcolor="#27375e", gripcount=0)
    style.map("Paths.Vertical.TScrollbar", background=[("active", "#3a4f82")])
    frame = tk.Frame(cv, bg=logbg)
    txt = tk.Text(frame, bg=logbg, fg=_hex(TEXT), bd=0, highlightthickness=0, font=(mono, -max(8, k(11))),
                  wrap="word", state="disabled", padx=10, pady=6, spacing1=1, spacing3=1)
    sb = ttk.Scrollbar(frame, style="Paths.Vertical.TScrollbar", command=txt.yview)
    txt.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    txt.pack(side="left", fill="both", expand=True)
    cv.create_window(k(INSET[0]), k(INSET[1]), window=frame, anchor="nw",
                     width=k(INSET[2] - INSET[0]), height=k(INSET[3] - INSET[1]))
    txt.tag_configure("ts", foreground="#586e9f")
    txt.tag_configure("err", foreground="#f87171")
    txt.tag_configure("good", foreground="#34d399")
    txt.tag_configure("info", foreground=_hex(ACC_SOFT))
    app.log_text = txt

    # ----- boutons Start / Pause / Stop
    m = baked["m"]
    tile_imgs = []
    for states in baked["tiles"]:
        d = {s: _photo(p) for s, p in states.items()}
        tile_imgs.append(d)
        refs.extend(d.values())
    app.btn_start = _Tile(cv, K, TILES[0], tile_imgs[0], m, "play", "Start", G["START_KEY"].upper(),
                          _hex(ACC), lambda: G["start_macro"]())
    app.btn_pause = _Tile(cv, K, TILES[1], tile_imgs[1], m, "pause", "Pause", G["PAUSE_KEY"].upper(),
                          "#f5b942", lambda: G["toggle_pause"]())
    app.btn_stop = _Tile(cv, K, TILES[2], tile_imgs[2], m, "stop", "Stop", G["QUIT_KEY"].upper(),
                         "#ef5350", lambda: G["request_stop"]())

    # ----- pied de page
    app.topmost = tk.BooleanVar(value=bool(G["settings"].get("always_on_top")))
    root.attributes("-topmost", app.topmost.get())
    sw = G["ToggleSwitch"](cv, app.topmost, app.on_topmost_toggle, parent_bg=baked["footbg"])
    cv.create_window(k(CX1 - 4), k(649), window=sw, anchor="w")
    aot = text(CX1 + 44, 649, "Always on top", 11, SUB, anchor="w")
    clickable([aot.item], sw.flip)
    text(CX1 + 150, 649, G["VERSION"], 11, SUB, anchor="w")
    upd = text(CX1 + 205, 649, "\u21bb  Updates", 11, SUB, anchor="w")
    clickable([upd.item], lambda: G["start_update_check"](manual=True),
              enter=lambda: upd.configure(fg=_hex(TEXT)), leave=lambda: upd.configure(fg=_hex(SUB)))
    app.reset_btn = text(CX2, 649, "Reset stats", 11, SUB, anchor="e")
    clickable([app.reset_btn.item], app.on_reset_click,
              enter=lambda: app.reset_btn.configure(fg="#f87171" if app.reset_armed else _hex(TEXT)),
              leave=lambda: app.reset_btn.configure(fg="#f87171" if app.reset_armed else _hex(SUB)))
    app.settings_btn = set_txt


# ---------------------------------------------------------------- branchement sur App
def install(ns):
    """Remplace la construction de la fenetre principale. A appeler une fois, depuis main.py."""
    global G
    G = ns
    A = ns["App"]
    orig_build, orig_restore = A.build_ui, A.restore_geometry

    def build_ui(self):
        try:
            _build(self)
        except Exception:  # noqa: BLE001 - on ne laisse jamais l'utilisateur sans fenetre
            traceback.print_exc(file=sys.stderr)
            for child in list(self.root.winfo_children()):
                if child is not getattr(self, "settings_win", None):
                    child.destroy()
            self._paths = None
            self.root.resizable(True, True)
            orig_build(self)

    def restore_geometry(self, w, h, min_h):
        p = getattr(self, "_paths", None)
        if not p:
            return orig_restore(self, w, h, min_h)
        win = ns["settings"].get("window")
        x, y = 20, 20
        if win:
            r = self.root
            vx, vy = r.winfo_vrootx(), r.winfo_vrooty()
            vw = max(r.winfo_vrootwidth(), r.winfo_screenwidth())
            vh = max(r.winfo_vrootheight(), r.winfo_screenheight())
            x = min(max(win["x"], vx - p["W"] + 120), vx + vw - 120)
            y = min(max(win["y"], vy), vy + vh - 80)
        return p["W"], p["H"], x, y

    A.build_ui = build_ui
    A.restore_geometry = restore_geometry
