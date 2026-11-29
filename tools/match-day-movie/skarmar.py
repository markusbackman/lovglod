"""
Arenans LED-skärmar: sargen runt isen och bandet på läktarkanten. Bilderna
räknas fram ruta för ruta i numpy och läggs på skärmarna av tv.py.

Under spelet visar de reklam — påhittade märken, bara former och färger,
inga riktiga loggor. Under intåget gör sargen samma sak som lampan: block i
grönt och guld som byter på takten (LED_WALKON_BLOCKS), sedan ett grönt
streck som växer ut från mitten (LED_WALKON_LINE). Vid målet blixtrar den
och jagar ut från målet, och efter slutsignalen dansar den i grönt och guld
som lampans segerdans.
"""

import math

import numpy as np

import arenan as A
import bas

LS = bas.ljusspar
M = bas.M

GRON = np.array(bas.GRON_STICK, np.float32) * 0.6 + np.array((0.05, 0.75, 0.25), np.float32) * 0.4
GULD = np.array(bas.GULD, np.float32)
VIT = np.array((1, 1, 1), np.float32)

INTAG = (38.0, 44.0)          # lampans block (manus.LJUS)
LINJE = (44.0, 46.0)
MAL_T = 58.05
DANS = (66.0, 73.0)
SEGER = (73.0, 76.0)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class Skarmar:
    def __init__(self, seed=7):
        self.r = np.random.default_rng(seed)
        # Sargens kolumner i världen.
        self.sx, self.sy, _, _, self.s_tot = A.omkrets_punkter(A.SARG_PX, 0.0)
        o, _ = A.lakt_rader()[1]
        self.kx, self.ky, _, _, self.k_tot = A.omkrets_punkter(A.KANT_PX, o)
        self.s_lang = (np.arange(A.SARG_PX) + 0.5) / A.SARG_PX * self.s_tot
        self.k_lang = (np.arange(A.KANT_PX) + 0.5) / A.KANT_PX * self.k_tot
        self.s_mitt = self._fran_mitten(self.sx, self.sy, self.s_lang, self.s_tot)
        self.k_mitt = self._fran_mitten(self.kx, self.ky, self.k_lang, self.k_tot)
        self.reklam_sarg = self._reklam(A.SARG_PX, A.SARG_PY, self.s_tot)
        self.reklam_kant = self._reklam(A.KANT_PX, A.KANT_PY, self.k_tot, rubrik=True)
        self.gnistor = self.r.random(A.SARG_PX)

    @staticmethod
    def _fran_mitten(x, y, lang, tot):
        """Avståndet längs sargen till närmaste långsidas mitt (x = 0)."""
        mitt = []
        for s in (1, -1):
            k = np.argmin(np.hypot(x, y - s * 30))
            mitt.append(lang[k])
        d = np.min([np.minimum(np.abs(lang - m), tot - np.abs(lang - m)) for m in mitt], axis=0)
        return d

    def _reklam(self, w, h, tot, rubrik=False):
        """Reklamskyltar: paneler på 4–9 m med en bakgrund och ett påhittat
        märke — ett ord som streck, ibland en symbol, ibland en slogan."""
        img = np.zeros((h, w, 3), np.float32)
        ppm = w / tot
        bakgrunder = [((0.95, 0.95, 0.95), 5), ((0.05, 0.12, 0.35), 3), ((0.75, 0.08, 0.10), 2),
                      ((0.04, 0.04, 0.05), 3), (tuple(bas.GRON), 3), ((0.95, 0.50, 0.08), 1),
                      ((0.10, 0.45, 0.75), 2), ((0.95, 0.80, 0.10), 1), ((0.30, 0.30, 0.32), 1)]
        tot_w = sum(v for _, v in bakgrunder)
        x = 0
        r = self.r
        while x < w:
            bredd = int(r.uniform(4, 9) * ppm)
            v = r.random() * tot_w
            for bg, vv in bakgrunder:
                v -= vv
                if v <= 0:
                    break
            bg = np.array(bg, np.float32)
            ljus = bg.mean() > 0.5
            fg = np.array((0.05, 0.08, 0.2) if ljus else (1, 1, 1), np.float32)
            if r.random() < 0.3:
                fg = np.array([(0.8, 0.1, 0.1), (0.1, 0.3, 0.7), (0.95, 0.75, 0.1), (0.1, 0.5, 0.25)][r.integers(4)],
                              np.float32)
                if np.abs(fg - bg).sum() < 0.6:
                    fg = np.array((1, 1, 1), np.float32)
            panel = np.empty((h, bredd, 3), np.float32)
            panel[:] = bg
            # Märket: en symbol (ring eller ruta) och ett "ord" av streck.
            cy = h // 2
            th = max(3, int(h * r.uniform(0.28, 0.45)))
            ordlangd = int(bredd * r.uniform(0.35, 0.65))
            x0 = (bredd - ordlangd) // 2
            if r.random() < 0.55:
                rad = th * 0.75
                sx0 = max(2, x0 - int(rad * 2.4))
                yy, xx = np.mgrid[0:h, 0:bredd]
                d = np.hypot(xx - (sx0 + rad), yy - cy)
                if r.random() < 0.5:
                    mask = d < rad
                else:
                    mask = (d < rad) & (d > rad * 0.55)
                panel[mask] = fg
            # Ordet: bokstavsblock med små luckor, versaler eller gemener.
            xx = x0
            while xx < x0 + ordlangd:
                b = int(th * r.uniform(0.45, 0.8))
                hh = th if r.random() < 0.85 else int(th * 1.3)
                panel[cy - hh // 2:cy - hh // 2 + hh, xx:xx + b] = fg
                xx += b + max(1, th // 5)
                if r.random() < 0.12:
                    xx += th // 2
            if rubrik and r.random() < 0.5:
                # Bandet på läktarkanten: en smal rad under ordet.
                panel[h - 4:h - 2, x0:x0 + ordlangd // 2] = fg * 0.8
            # Panelens kanter: en mörk fog.
            panel[:, :1] = bg * 0.3
            img[:, x:x + bredd] = panel[:, :max(0, min(bredd, w - x))]
            x += bredd
        return img

    # ── Lägena ───────────────────────────────────────────────────────────────
    def _block(self, lang, t):
        """Grönt och guld i block om 4 m, alla byter samtidigt på takten."""
        flip = int((t - INTAG[0]) * 1000 / LS.WALKON_SWAP_MS) & 1
        blk = (np.floor(lang / 4.0).astype(int) & 1) ^ flip
        rad = np.where(blk[:, None] == 1, GRON[None], GULD[None])
        return rad, 1.0

    def _linje(self, mitt, t):
        """Grönt växer ut från långsidornas mitt med en ljus front."""
        cykel = (LS.WALKON_LINE_MS + LS.WALKON_LINE_HOLD_MS + LS.WALKON_LINE_FADE_MS + LS.WALKON_LINE_GAP_MS) / 1000
        u = ((t - LINJE[0]) % cykel)
        maxd = mitt.max() + 2
        if u < LS.WALKON_LINE_MS / 1000:
            reach = float(smooth(u / (LS.WALKON_LINE_MS / 1000))) * maxd
        else:
            reach = maxd
        fade = 1.0
        h0 = (LS.WALKON_LINE_MS + LS.WALKON_LINE_HOLD_MS) / 1000
        if u >= h0:
            fade = 1 - min(1.0, (u - h0) / (LS.WALKON_LINE_FADE_MS / 1000))
        d = reach - mitt
        v = np.clip(d / 2.0, 0, 1) * fade
        rad = GRON[None] * v[:, None]
        if u < LS.WALKON_LINE_MS / 1000:
            front = np.clip(1 - np.abs(d - 0.5) / 2.5, 0, 1) * (d > -2)
            rad = rad + np.array((0.6, 1.0, 0.55), np.float32)[None] * front[:, None]
        return np.clip(rad, 0, 1), 1.0

    def _mal(self, x, y, lang, t):
        """Strobe i en sekund, sedan grönt och guld som jagar ut från målet."""
        u = t - MAL_T
        if u < 1.0:
            pa = int(u * 12) % 2 == 0
            c = VIT if int(u * 6) % 2 == 0 else GRON
            return np.repeat((c * (1.0 if pa else 0.15))[None], len(x), 0), 1.0
        d = np.hypot(x - 30, y)
        ph = np.floor((d - (u - 1.0) * 22) / 5.0).astype(int) & 1
        rad = np.where(ph[:, None] == 1, GULD[None], GRON[None])
        return rad, 1.0

    def _dans(self, mitt, t):
        u = t - DANS[0]
        ph = np.floor((mitt - u * 12) / 5.0).astype(int) & 1
        rad = np.where(ph[:, None] == 1, GULD[None], GRON[None])
        return rad, 1.0

    def _seger(self, n, t):
        rad = np.repeat((GRON * 0.85)[None], n, 0)
        g = (np.sin(self.gnistor[:n] * 50 + t * 9) > 0.93)
        rad[g] = GULD
        return rad, 1.0

    def lage(self, t):
        if t < 37.6:
            return "reklam", 1.0
        if t < INTAG[0]:
            return "reklam", 1 - (t - 37.6) / 0.4
        if t < INTAG[1]:
            return "block", 1.0
        if t < LINJE[1]:
            return "linje", 1.0
        if t < MAL_T:
            return "reklam", min(1.0, (t - LINJE[1]) / 0.3)
        if t < MAL_T + 4.0:
            return "mal", 1.0
        if t < DANS[0]:
            return "reklam", 1.0
        if t < DANS[1]:
            return "dans", 1.0
        if t < SEGER[1]:
            return "seger", 1.0
        return "reklam", 1.0

    def _rad(self, t, x, y, lang, mitt):
        lage, v = self.lage(t)
        if lage == "block":
            return self._block(lang, t)[0], lage
        if lage == "linje":
            return self._linje(mitt, t)[0], lage
        if lage == "mal":
            return self._mal(x, y, lang, t)[0], lage
        if lage == "dans":
            return self._dans(mitt, t)[0], lage
        if lage == "seger":
            return self._seger(len(x), t)[0], lage
        return None, lage

    def sarg(self, t):
        """(bild h × w × 3 i sRGB 0–1, läge). Reklamen är en hel bild; de andra
        lägena är en färg per kolumn, utsträckt över höjden med en svag
        LED-ton i kanterna."""
        rad, lage = self._rad(t, self.sx, self.sy, self.s_lang, self.s_mitt)
        _, v = self.lage(t)
        if rad is None:
            return self.reklam_sarg * v, lage
        img = np.repeat(rad[None], A.SARG_PY, 0)
        return img, lage

    def kant(self, t):
        rad, lage = self._rad(t, self.kx, self.ky, self.k_lang, self.k_mitt)
        _, v = self.lage(t)
        if rad is None:
            # Bandet rullar sakta, som i arenan.
            steg = int(t * 40) % A.KANT_PX
            return np.roll(self.reklam_kant, -steg, axis=1) * v, lage
        return np.repeat(rad[None], A.KANT_PY, 0), lage

    def projektion(self, t):
        """Bilden som projektorerna lägger på isen: märket mitt på isen som
        pulsar med blocken, och breda band i grönt och guld som byter på
        samma takt. Under strecket växer grönt ut från mittlinjen."""
        lage, _ = self.lage(t)
        if lage not in ("block", "linje"):
            return None
        if not hasattr(self, "_pX"):
            ppm = A.PROJ_PX / A.L
            xs = (np.arange(A.PROJ_PX) + 0.5) / ppm - A.L / 2
            ys = A.B / 2 - (np.arange(A.PROJ_PY) + 0.5) / ppm
            self._pX, self._pY = np.meshgrid(xs.astype(np.float32), ys.astype(np.float32))
            self._pmask = np.clip(-A.sdf(self._pX, self._pY, A.L / 2, A.B / 2, A.HORN) / 0.5, 0, 1)
            mk = bas.marke(512)
            bredd = int(13 * ppm)
            sub = np.zeros((int(bredd * mk["lov"].shape[0] / mk["lov"].shape[1]) + 2, bredd, 4), np.float32)
            bas.lagg_pa(sub, mk["lov"], (0.05, 0.55, 0.22), 0, 0, bredd)
            bas.lagg_pa(sub, mk["guld"], GULD, 0, 0, bredd)
            self._marke = np.zeros((A.PROJ_PY, A.PROJ_PX, 3), np.float32)
            y0 = A.PROJ_PY // 2 - int(sub.shape[0] * 0.53)
            x0 = A.PROJ_PX // 2 - bredd // 2
            self._marke[y0:y0 + sub.shape[0], x0:x0 + bredd] = sub[..., :3] * sub[..., 3:]
            self._marke_a = np.zeros((A.PROJ_PY, A.PROJ_PX), np.float32)
            self._marke_a[y0:y0 + sub.shape[0], x0:x0 + bredd] = sub[..., 3]
        X, Y = self._pX, self._pY
        img = np.zeros((A.PROJ_PY, A.PROJ_PX, 3), np.float32)
        if lage == "block":
            u = t - INTAG[0]
            flip = int(u * 1000 / LS.WALKON_SWAP_MS) & 1
            band = (np.floor((X + 100) / 6.0).astype(int) & 1) ^ flip
            yttre = np.clip((np.abs(X) - 9) / 2, 0, 1)
            img += np.where(band[..., None] == 1, GRON, GULD) * (0.13 * yttre)[..., None]
            # Märket tänds i takt med bytena, med en ring som växer ut.
            fas = (u * 1000 % LS.WALKON_SWAP_MS) / LS.WALKON_SWAP_MS
            puls = 0.65 + 0.35 * math.exp(-fas * 4)
            img = img * (1 - self._marke_a[..., None]) + self._marke * puls
            r = np.hypot(X, Y)
            ring = np.exp(-((r - (4 + fas * 14)) / 0.6) ** 2) * (1 - fas)
            img += np.array((0.7, 1.0, 0.7), np.float32) * ring[..., None]
        else:
            rad, _ = self._linje(np.abs(X[0]), t)
            img += np.repeat(rad[None], A.PROJ_PY, 0) * 0.35
            img = img * (1 - self._marke_a[..., None] * 0.6) + self._marke * 0.5
        return np.clip(img, 0, 1) * self._pmask[..., None]

    def sken(self, img_sarg):
        """Medelfärgen per sida (n, s, o, v), för ljuset som faller på isen."""
        x, y = self.sx, self.sy
        rad = img_sarg.mean(0)
        ut = {}
        for nm, mask in (("n", (y > 10) & (np.abs(x) < 22)), ("s", (y < -10) & (np.abs(x) < 22)),
                         ("o", x > 22), ("v", x < -22)):
            ut[nm] = rad[mask].mean(0)
        return ut


def lagg_i_bild(img_blender, rgb, styrka=1.0):
    """numpy (h, w, 3), rad 0 överst → Blenderbildens pixlar."""
    h, w = rgb.shape[:2]
    a = np.ones((h, w, 4), np.float32)
    a[..., :3] = np.clip(rgb * styrka, 0, 1)
    img_blender.pixels.foreach_set(np.ascontiguousarray(a[::-1]).ravel())
    img_blender.update()
