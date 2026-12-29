"""Transient finite-volume model of the assembled Light Ring.

Each reciprocal link is in W/K. Coordinates from assembly in mm. Thermal math
uses SI. T is temperature rise over a fixed ambient. No K/W fit to old runs.
"""

from __future__ import annotations
import math
from functools import lru_cache

import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu
from scipy.sparse.csgraph import connected_components
import json
from config import HERE
import desk
from positions import positions

PI = np.pi
SIGMA = 5.670374419e-8
LED = [f"D{i}" for i in range(101, 177)]
SIDES = ("front", "rear", "rim")
FIELDS = (
    "front",
    "front_in",
    "upper",
    "baffle",
    "L1",
    "L2",
    "L3",
    "L4",
    "skinA",
    "core",
    "skinB",
    "pcm",
    "rear_in",
    "rear",
)
SCALARS = (
    "U2",
    "RT2",
    "RT1",
    "TS",
    "CE",
    "U4",
    "U6",
    "U15",
    "Q1",
    "Q2",
    "R15",
    "speaker",
)
PAIRS = [(np.s_[:-1, :], np.s_[1:, :]), (np.s_[:, :-1], np.s_[:, 1:])]


def harmonic(a, b):
    return 2 * a * b / np.maximum(a + b, 1e-30)


@lru_cache(maxsize=3)
def supplied(n):
    with np.load(HERE / "inputs" / f"thermal-{n}.npz") as z:
        return dict(z.items())


def artwork(n):
    q = supplied(n)
    holes = np.column_stack((q["via_cells"], q["perimeter_mm"]))
    return (
        dict(parts=positions()),
        q["frac"],
        (q["cross_y"], q["cross_x"]),
        holes,
        q["lands"],
    )


def grid(n):
    pitch = 84.0 / n
    axis = (np.arange(n) + 0.5) * pitch - 42
    return pitch, *np.meshgrid(axis, axis)


def natural_h(delta, upward, vertical=False):
    """Horizontal disc free convection, Jaffer (2023), fixed 300 K air.
    The rim is an effective coefficient specified separately.
    """
    g = 9.81
    a = 2.25e-5
    nu = 1.59e-5
    pr = nu / a
    k = 0.0263
    if vertical:
        # Churchill and Chu, laminar vertical plate.
        L = 0.084
        ra = g * max(abs(delta), 0.05) * L**3 / (300 * nu * a)
        return (
            k / L * (0.68 + 0.67 * ra**0.25 / (1 + (0.492 / pr) ** (9 / 16)) ** (4 / 9))
        )
    L = 0.021 if upward else 0.084 / PI
    ra = g * max(abs(delta), 0.05) * L**3 / (300 * nu * a)
    if upward:
        return k / L * (0.642 + 0.370 * ra ** (1 / 6)) ** 2
    xi = (1 + (0.50 / pr) ** (1 / math.sqrt(3))) ** math.sqrt(3)
    return k / L * (0.341 + 0.550 * (ra / xi) ** 0.2)


class Mesh:
    def __init__(self, params, n=84, speaker=False):
        self.p = params
        self.sc = params["mount"]
        self.n = n
        if speaker:
            raise ValueError("The speaker version is excluded.")
        self.speaker = False
        self.variant = "closed"
        self.vertical = params["case"]["pose"] == "standing"
        self.geo = json.loads((HERE / "inputs/geometry.json").read_text())

        self.dx, self.x, self.y = grid(n)
        self.r = np.hypot(self.x, self.y)
        self.area = (self.dx * 0.001) ** 2
        self.grids = {}
        self.idx = {}
        self.size = 0
        self.edges = []
        self.cap = []
        self.src = {}
        self.boundaries = {s: [] for s in SIDES}
        self.audit = {}
        self.audit["n_xy"] = n
        self.audit["pitch_mm"] = self.dx
        self.pcb()
        self.plastics()
        self.battery()
        self.bridge_gaps()
        self.components()
        self.finish()

    def add(self, name, capacity):
        v = np.atleast_1d(capacity).astype(float)
        assert np.isfinite(v).all() and v.min() > 0, (name, v.min())
        ids = np.arange(self.size, self.size + len(v), dtype=np.int32)
        assert name not in self.idx
        self.size += len(v)
        self.cap.append(v)
        self.idx[name] = ids
        return ids

    def layer(self, name, mask, c):
        ids = np.full(self.x.shape, -1, dtype=np.int32)
        ids[mask] = self.add(name, np.broadcast_to(c, mask.shape)[mask])
        self.grids[name] = ids
        return ids

    def join(self, a, b, g):
        i, j, w = np.broadcast_arrays(a, b, g)
        good = (i >= 0) & (j >= 0) & (i != j)
        assert np.isfinite(w[good]).all() and (w[good] >= 0).all()
        good &= w > 0
        if np.any(good):
            self.edges.append((i[good], j[good], w[good]))

    def sheet(self, g, conductance, modifier=None):
        k = np.broadcast_to(conductance, g.shape)
        for dim, (s, t) in enumerate(PAIRS):
            h = harmonic(k[s], k[t])
            if modifier is not None:
                h = h * modifier(dim, s, t)
            self.join(g[s], g[t], h)

    def ambient(self, side, g, area):
        ok = (g >= 0) & (area > 0)
        if np.any(ok):
            self.boundaries[side].append((g[ok], area[ok]))

    def blob(self, layer, x, y, sigma, sy=None):
        g = self.grids[layer]
        r2 = ((self.x - x) / sigma) ** 2 + ((self.y - y) / (sy or sigma)) ** 2
        z = (g >= 0) & (r2 < max(10, (self.dx / sigma) ** 2))
        if not z.any():
            z = np.unravel_index(np.argmin(np.where(g >= 0, r2, np.inf)), g.shape)
            return np.array([g[z]]), np.array([1.0])
        w = np.exp(-r2[z] / 2)
        return g[z], w / w.sum()

    def spot(self, layer, key, sigma):
        return self.blob(layer, *self.pos[key][:2], sigma)

    def rectangle(self, x, y, w, h):
        def f(axis, ctr, length):
            return np.clip(
                (0.5 * (self.dx + length) - np.abs(axis - ctr)) / self.dx,
                0,
                min(1.0, length / self.dx),
            )

        return f(self.x, x, w) * f(self.y, y, h)

    def pcb(self):
        m, frac, cross, holes, lands = artwork(self.n)
        self.pos = m["parts"]
        p = self.p["pcb"]
        d = np.array(p["diel_mm"]) * 1e-3
        cu = np.array(p["copper_um"]) * 1e-6
        z = np.cumsum(np.r_[0.0, d + 0.5 * (cu[:-1] + cu[1:])])
        self.board_frac = f = frac[0]
        mask = f > 0.04
        mk = p["mask_um"] * 1e-6
        self.audit.update(
            annular_taps=lands.sum(0).tolist(),
            pcb_area_mm2=float(f[mask].sum() * self.dx**2),
            copper_mm2=(frac[1:].sum(axis=(1, 2)) * self.dx**2).tolist(),
            stack_mm=(2 * mk + d.sum() + cu.sum()) * 1e3,
        )
        prev = None
        for k in range(4):
            # Slabs split midway between copper layers. Resin fills etched copper.
            h = 0.5 * ((d[k - 1] if k else 0) + (d[k] if k < 3 else 0))
            resist = mk if k in (0, 3) else 0.0
            resin = h * f + cu[k] * np.maximum(f - frac[k + 1], 0)
            c = (
                p["fr4_J_m3K"] * (resin + resist * f)
                + p["cu_J_m3K"] * cu[k] * frac[k + 1]
            ) * self.area
            g = self.layer("L" + str(k + 1), mask, c)
            base = p["fr4_k"] * resin + p["mask_k"] * resist * f
            kcu = cu[k] * p["cu_k"] * p["cu_path_factor"]
            for dim, (a, b) in enumerate(PAIRS):
                path = harmonic(frac[k + 1][a], frac[k + 1][b])
                # Crossing copper and area both limit in-plane spreading.
                eff = np.sqrt(path * cross[dim][k + 1])
                self.join(g[a], g[b], harmonic(base[a], base[b]) + kcu * eff)
            if prev is not None:
                self.join(prev, g, f * self.area * p["fr4_k"] / d[k - 1])
            prev = g
        # Axial conductance of barrel walls, including four routed slots.
        jj, ii = holes[:, :2].astype(int).T
        through = holes[:, 2] * 1e-3 * p["barrel_um"] * 1e-6
        ids = np.stack([self.grids[f"L{k}"][ii, jj] for k in (1, 2, 3, 4)], axis=1)
        assert np.all(ids >= 0)
        for a in range(3):
            for b in range(a + 1, 4):
                u = lands[:, a] & lands[:, b] & ~lands[:, a + 1 : b].any(axis=1)
                self.join(
                    ids[u, a],
                    ids[u, b],
                    through[u] * p["cu_k"] * p["barrel_contact"] / (z[b] - z[a]),
                )
        self.barrels = (ids, through * p["cu_J_m3K"] * 0.0016 / 4)

    def plastics(self):
        p = self.p["case"]
        self.plastic = s = supplied(self.n)
        self.audit.update(variant=self.variant, pose=p["pose"], ventilation="closed")
        for side in ("front", "rear"):
            top = side == "front"
            if top:
                th = (s["front_mm"] + s["button_mm"]) * 0.001
                frac = s["face"]
                cp = p["rho_kg_m3"] * p["cp_J_kgK"]
                aux = 0
                k = p["k"]
            else:
                th = s["rear-" + self.variant + "_mm"] * 0.001
                frac = s[self.variant + "_face"]
                cp = p["black_rho"] * p["black_cp"]
                aux = (
                    (
                        sum(s[f"foot_{i}_mm"] for i in range(1, 5))
                        * self.p["desk"]["foot_mm"]
                        + s["retainers_mm"]
                    )
                    * 0.001
                    * 1.6e6
                )
                k = p["k_black"]
            use = th > 0
            mass = 0.5 * self.area * (cp * p["solid_fraction"] * th + aux)
            a = self.layer(side + "_in", use, mass)
            b = self.layer(side, use, mass)

            def key_seam(dim, i, j):
                if not top:
                    return 1
                return np.where(
                    (s["button"][i] > 0.75) ^ (s["button"][j] > 0.75),
                    0.12,
                    1.0,
                )

            self.sheet(a, th * k / 2, key_seam)
            self.sheet(b, th * k / 2, key_seam)
            axial = k * self.area * frac**2 / np.maximum(th, 1.0e-10)
            self.join(a, b, axial)
            self.ambient(side, b, self.area * frac)
            # Radial cooling of outer wall. Distribute its true cylindrical
            # area over the side columns, avoiding stair-step overcount.
            rim = use & (self.r > 40.6)
            area = th * rim
            height = 7.34 if top else 12.0
            A = (2 * PI * 42 * height - (0 if top else 11 * 4.8)) * 1e-6
            for u in a, b:
                self.ambient("rim", u, 0.5 * area * A / area.sum())
            self.audit[side + "_cm3"] = float(th[use].sum() * self.area * 1e6)
        for name, aux in [
            ("baffle", s["spacers_mm"] * 1.6e6 + s["tube_mm"] * 1.65e6),
            ("upper", s["cushions_mm"] * 2.5e5),
        ]:
            th = s[name + "_mm"] * 0.001
            mass = self.area * (
                th * p["white_cp"] * p["white_rho"] * p["solid_fraction"] + aux * 0.001
            )
            v = self.layer(name, th > 0, mass)
            self.sheet(v, th * p["k_white"])
            self.audit[name + "_cm3"] = float(th.sum() * self.area * 1e6)
        wall = s[self.variant + "_seam"]
        self.join(
            self.grids["front_in"], self.grids["rear_in"], wall * self.area / 0.012
        )
        rim = (self.r > 35) & (self.grids["L1"] >= 0)
        for pcb, skin in [("L1", "front_in"), ("L4", "rear_in")]:
            ids = np.nonzero(rim)
            mult = 40.75 / self.r[ids]
            ix = np.clip(
                np.floor((self.x[ids] * mult + 42) / self.dx).astype(int), 0, self.n - 1
            )
            iy = np.clip(
                np.floor((self.y[ids] * mult + 42) / self.dx).astype(int), 0, self.n - 1
            )
            self.join(
                self.grids[pcb][ids],
                self.grids[skin][iy, ix],
                0.5 * p["board_to_wall_W_K"] / rim.sum(),
            )
        for nr in range(1, 5):
            key = f"H{nr}"
            vol = self.geo["volume_mm3"]
            v = self.add(
                "screw" + str(nr), (vol["screws"] + vol["nuts"]) * 8.5e-3 * 0.38 / 4
            )
            for layer, factor in [
                ("L1", 0.5),
                ("L4", 0.5),
                ("baffle", 1.4),
                ("rear_in", 1.6),
            ]:
                ids, w = self.spot(layer, key, 1.40)
                self.join(v, ids, p["screw_W_K"] * factor * w)

        desk.build(self)
        self.edge_links()

    def edge_links(self):
        total = self.sc.get("extra_edge", 0.0)
        self.edge_pairs = []
        if not total:
            return
        arcs = self.sc["arcs"]
        assert total > 0 and all(0 <= a < b <= 360 for a, b in arcs)
        length = sum(b - a for a, b in arcs) * np.pi / 180 * 37
        u = np.concatenate(
            [
                a
                + (b - a) * (np.arange(round((b - a) * 10)) + 0.5) / round((b - a) * 10)
                for a, b in arcs
            ]
        )
        assert abs(len(u) - sum(b - a for a, b in arcs) * 10) < 1e-6
        assert len(set(u.round(3))) == len(u)
        xy = np.stack((np.sin(np.deg2rad(u)), np.cos(np.deg2rad(u))))

        # Nearest shell columns fully in the rim (R=38--42), and board cells
        # just inside R=37. The nominal 1 mm gap, contacts and edge spreading
        # are lumped into total. No mass credit for the prospective pads.
        def pick(r):
            return tuple(np.floor((42 + r * xy) / self.dx).astype(int))

        blk = pick(36.40)
        wall = pick(38.65)
        ids = self.grids["rear_in"][wall]
        assert (ids >= 0).all()
        assert np.min(self.r[wall]) > 37.78 and np.max(self.r[wall]) < 39.6
        # Edge goes through laminate, with both faces feeding it.
        for name in ("L4", "L1"):
            p = self.grids[name][blk]
            assert (p >= 0).all()
            self.join(p, ids, 0.5 * total / len(u))
            self.edge_pairs.append((p, ids, 0.5 * total / len(u)))
        self.audit["edge_link_W_K"] = total
        self.audit["edge_arc_mm"] = length

    def edge_flow(self, T):
        return sum(np.sum((T[x] - T[y]) * g) for x, y, g in self.edge_pairs)

    def battery(self):
        p = self.p["pack"]
        x, y = p["center_x_mm"], p["center_y_mm"]
        m = p["pcm_length_mm"]
        length = p["length_mm"]
        b = p["width_mm"]
        t = p["thickness_mm"] * 0.001
        self.body = body = self.rectangle(x - m / 2, y, length - m, b)
        self.module = pcm = self.rectangle(x + (length - m) / 2, y, m, b)
        self.audit.update(
            cell_mm2=body.sum() * self.dx**2, pcm_mm2=pcm.sum() * self.dx**2
        )
        # Nodes at both faces and centre, half control volumes at the faces.
        prev = None
        for name, r in [("skinA", 0.25), ("core", 0.5), ("skinB", 0.25)]:
            g = self.layer(
                name,
                body > 1e-6,
                r * p["cell_mass_g"] * p["cell_cp_J_gK"] * body / body.sum(),
            )
            self.sheet(g, p["k_parallel"] * r * t * body)
            if prev is not None:
                self.join(g, prev, 2 * p["k_normal"] * body * self.area / t)
            prev = g
        mc = self.layer(
            "pcm", pcm > 1e-6, p["pcm_mass_g"] * p["pcm_cp_J_gK"] * pcm / pcm.sum()
        )
        self.sheet(mc, 0.003 * pcm)
        # Edge/tab connection has an uncertain interface independent of PCM
        # projected thickness. Distribute along the package end, not over the cell.
        for j in np.where(body.max(axis=1) > 1e-6)[0]:
            a = np.nonzero(self.grids["core"][j] >= 0)[0][-1]
            k = np.nonzero(mc[j] >= 0)[0][0]
            self.join(
                self.grids["core"][j, a], mc[j, k], 0.020 * self.dx * body[j].max() / b
            )
        for name, (xprobe, yprobe, zprobe) in self.sc["probes"].items():
            q = self.p["pcb"]
            key = name.lower()
            idp = self.add(name, q[key + "_C_J_K"])
            # Independent glass beads bonded to the -Y cell edge. Leads
            # and radiation can couple them to the PCB and rear shell.
            # Blend to the local surface proportionally to the probe Z.
            a = (zprobe - p["center_z_mm"]) * (-2) / p["thickness_mm"]
            assert abs(a) <= 1
            for layer, weight in (
                ("core", 1.0 - abs(a)),
                ("skinB" if a >= 0 else "skinA", abs(a)),
            ):
                ids, w = self.blob(layer, xprobe, y - b / 2, 1.2, 0.55)
                self.join(idp, ids, w * q[key + "_W_K"] * weight)
            for layer in ("L4", "rear_in"):
                ids, w = self.blob(layer, xprobe, yprobe, 1.6)
                self.join(idp, ids, w * q["probe_stray_W_K"] * 0.5)

    def bridge_gaps(self):
        p = self.p["case"]
        b = self.p["pack"]
        q = self.p["pcb"]
        f = self.board_frac
        s = self.plastic
        g = self.grids
        # Effective sealed gap k/d with internal long-wave exchange.
        air = p["air_k"] * p["air_factor"]
        rad = p["cavity_rad_W_m2K"]
        mask_r = q["mask_um"] * 1e-6 / q["mask_k"]

        def local(a, b, coverage, r):
            self.join(g[a], g[b], self.area * coverage / np.nan_to_num(r, nan=1.0))

        # Integrate fine subcolumns. A pad and washer bridge selected
        # gaps with solid resistance and an imperfect contact.
        links = {}
        keymap = dict(
            pcb="L1",
            lower="baffle",
            upper="upper",
            front="front_in",
            washer="baffle",
            foam="upper",
        )
        for pair in (
            "pcb_lower",
            "pcb_washer",
            "pcb_upper",
            "pcb_front",
            "lower_upper",
            "lower_foam",
            "lower_front",
            "upper_front",
        ):
            start, finish = pair.split("_")
            j = s[pair + "_index"]
            d = s[pair + "_gap"].astype(float) * 0.001
            resin = s[pair + "_skin"].astype(float) * 0.001 / p["k_white"]
            rc = p["baffle_contact_m2K_W"]
            if finish in ("foam", "washer"):
                r = rc + d / (0.04 if finish == "foam" else 0.25)
            else:
                r = np.where(d < 1e-6, rc, 1 / (air / np.maximum(d, 0.00015) + rad))
            conductance = 1 / (r + resin + (mask_r if start == "pcb" else 0))
            h = np.bincount(j, weights=conductance, minlength=f.size).reshape(f.shape)
            G = self.area * h / (int(s["sub"]) ** 2)
            if start == "pcb":
                G *= f
            ga, gb = g[keymap[start]], g[keymap[finish]]
            self.join(ga, gb, G)
            links[pair] = float(G[(ga >= 0) & (gb >= 0)].sum())
        self.audit["front_links_W_K"] = links
        exposed = np.clip(1 - self.body - self.module, 0, 1)
        path = self.variant
        coeff = air * 1000 * s[path + "_gapinv"] + rad * s[path + "_free"]
        gh = coeff / (1 + mask_r * coeff)
        G = self.area * f * exposed * gh
        self.join(g["L4"], g["rear_in"], G)
        self.audit["rear_gap_W_K"] = float(G.sum())
        polymer = b["film_mm"] * 0.001 / b["film_k"]
        ta = -1.6 - b["center_z_mm"] - b["thickness_mm"] / 2
        ta += self.sc["hdelta"]
        tb = -self.sc["floor_z_mm"] + b["center_z_mm"] - b["thickness_mm"] / 2
        assert abs(tb - self.sc["base"]) < 1e-6 and ta > b["film_mm"]
        adhesive = s["bond"].copy()
        assert (adhesive <= self.body + 1e-6).all()
        self.adhesive = np.minimum(adhesive, self.body) * self.sc["bond"]
        self.audit["pad_mm2"] = float(self.adhesive.sum() * self.dx**2)
        self.audit["gaps_mm"] = [ta, tb]
        rem = ta - b["film_mm"]
        active = rem
        za = active * 0.001 / air
        zb = tb * 0.001 / air
        # Distinct board, bottom-air, and adhesive interface assumptions.
        ha = 1 / (za + polymer + self.sc["ra"]) + (
            self.sc["rad"] if active > 1e-7 else 0.0
        )
        hb = 1 / (zb + self.sc["rb"]) + rad
        had = 1 / (tb * 0.001 / self.sc["k"] + self.sc["rg"])
        self.audit["pack_h_W_m2K"] = [ha, hb, had]
        self.audit["front_air_mm"] = max(float(active), 0.0)
        foil = np.minimum(
            1.0, s["insulator"] / np.maximum(self.body + self.module, 1e-8)
        )
        bare = 1 / (ta * 0.001 / air + self.sc["ra"]) + self.sc["rad"]
        self.audit["insulator_area_mm2"] = float(
            (foil * (self.body + self.module)).sum() * self.dx**2
        )
        for fill, h in [(foil, ha), (1 - foil, bare)]:
            local("L4", "skinA", f * self.body * fill, mask_r + 1 / h)
            local("L4", "pcm", f * self.module * fill, mask_r + 1 / h + 0.005)
        # Exact local tape fraction. Adhesive replaces gas and radiation only there.
        assert np.all(g["rear_in"][self.adhesive > 0] >= 0)
        local("rear_in", "skinB", self.adhesive, 1 / had)
        local("rear_in", "skinB", self.body - self.adhesive, 1 / hb)
        local("rear_in", "pcm", self.module, 1 / hb + 0.005)
        # Small gas path from all four lateral cell edges to adjacent
        # retaining walls (not a solid bond).
        a = self.grids["core"]
        edge = np.zeros_like(f)
        for s0, s1 in PAIRS:
            edge[s0] += (a[s0] >= 0) & (a[s1] < 0)
            edge[s1] += (a[s1] >= 0) & (a[s0] < 0)
        edge[
            self.x
            > b["center_x_mm"] + b["length_mm"] / 2 - b["pcm_length_mm"] - self.dx
        ] = 0
        self.join(a, g["rear_in"], edge * 0.006 / edge.sum())

    def components(self):
        g = self.grids
        p = self.p["pcb"]
        # Body/wetted package proxies. Separate LED nodes preserve footprint
        # power and local board gradients. No semiconductor Tj claim.
        for key in LED:
            ids, w = self.spot("L1", key, 0.79)
            led = self.add(key, 0.0045)
            self.join(led, ids, 0.020 * w)
            self.src[key] = (led, np.ones(1))
            i, w = self.spot("front_in", key, 2.7)
            self.src["light" + key] = (i, w)
        for key, cap, spread, r in [
            ("U2", 0.014, 0.84, p["U2_contact_K_W"]),
            ("U6", 1.30, 4.6, 6.0),
            ("U4", 0.012, 0.94, 25.0),
            ("U15", 0.014, 0.93, 9.0),
            ("Q1", 0.012, 0.88, 21.0),
            ("Q2", 0.010, 1.0, 24.0),
            ("R15", 0.004, 0.70, 23.0),
            ("RT1", 0.0012, 0.62, 95.0),
        ]:
            node = self.add(key, cap)
            i, w = self.spot("L4", key, spread)
            self.join(node, i, w / r)
            self.src[key] = (node, np.ones(1))
        # RT2 is on the package, not the pcb pads or the silicon junction.
        rt2 = self.add("RT2", p["rt2_C_J_K"])
        self.join(rt2, self.idx["U2"], p["rt2_contact_W_K"])
        for layer in ("L4", "rear_in"):
            i, w = self.spot(layer, "U2", 2.4)
            self.join(rt2, i, w * p["rt2_stray_W_K"] / 2)
        # Module and USB connector effective capacitances and spreading.
        v = self.add("USB-C", 0.46)
        i, w = self.spot("L4", "J1", 2.45)
        self.join(v, i, 0.090 * w)
        # Heat via the leads, not an assumed PCM-to-Q1 metal pad.
        i, w = self.blob("pcm", 23.5, -13.0, 2.0)
        self.join(self.idx["Q1"], i, w * 0.0012)
        # Heat generation density proportional to volume.
        ids = []
        weights = []
        for key, r in [("skinA", 0.25), ("core", 0.50), ("skinB", 0.25)]:
            ids.extend(self.idx[key])
            weights.extend(r * self.body[g[key] >= 0] / self.body.sum())
        self.src["cell"] = (np.asarray(ids), np.asarray(weights))
        self.src["pcm"] = (
            self.idx["pcm"],
            self.module[g["pcm"] >= 0] / self.module.sum(),
        )
        # Passive parts and solder allocated by their positions, not hotspots.
        self.small = []
        for key, xy in self.pos.items():
            if key != "J1" and xy[2] in ("Top", "Bottom") and key not in self.idx:
                a, w = self.spot("L1" if xy[2] == "Top" else "L4", key, 0.85)
                self.small.append((a, w))

    def finish(self):
        n = self.size
        self.C = C = np.concatenate(self.cap)
        # Count adhesive heat storage in the adjacent inside surface, not the cell.
        # 1.6 MJ/m3-K proxy. No credit for any extra thermal capacitance of enclosure air.
        cap = (
            self.adhesive
            * self.area
            * self.sc["base"]
            * 0.001
            * self.sc["adhesive_capacity"]
        )
        self.audit["added_heat_J_K"] = float(cap.sum())
        np.add.at(C, self.grids["rear_in"].ravel(), cap.ravel())
        i, c = self.barrels
        np.add.at(C, i, c[:, None])
        for ids, w in self.small:
            C[ids] += w * self.p["pcb"]["smd_J_K"] / len(self.small)
        i, j, w = [np.concatenate(v) for v in zip(*self.edges)]
        L = coo_matrix(
            (np.r_[w, w, -w, -w], (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=(n, n)
        ).tocsc()
        L.sum_duplicates()
        assert np.max(np.abs(L @ np.ones(n))) < 1e-9
        n_cc, regions = connected_components(L, directed=False)
        if n_cc != 1:
            idx = np.bincount(regions).argmax()
            raise ValueError(
                (
                    "unconnected",
                    [
                        (k, int(sum(regions[v] != idx)))
                        for k, v in self.idx.items()
                        if np.any(regions[v] != idx)
                    ],
                )
            )
        self.L = L
        self.area_face = np.zeros((3, n))
        for j, k in enumerate(SIDES):
            for ids, ar in self.boundaries[k]:
                np.add.at(self.area_face[j], ids, ar)
        self.exposed = (self.area_face.sum(0) > 0).nonzero()[0]
        self.areas = self.area_face[:, self.exposed]
        self.face_areas = self.areas.sum(1)
        self.control = (
            self.idx["RT1"][0],
            self.idx["RT2"][0],
            self.idx["TS"][0],
            self.idx["CE"][0],
        )
        self.boards = np.concatenate([self.idx["L" + str(k)] for k in range(1, 5)])
        self.cells = self.src["cell"][0]
        self.cweights = self.src["cell"][1]
        self.build_cell_flows()
        self.leds = np.concatenate([self.idx[k] for k in LED])
        self.pcb_u2 = self.spot("L4", "U2", 0.84)
        self.joules = {k: float(C[v].sum()) for k, v in self.idx.items()}
        self.audit.update(
            nodes=n,
            links=len(w),
            nnz=L.nnz,
            capacity_J_K=C.sum(),
            faces_mm2=(self.face_areas * 1e6).tolist(),
            thermal_mass_J_K={k: round(self.joules[k], 6) for k in FIELDS},
        )
        self.keys = list(self.src)
        row = []
        col = []
        dat = []
        for j, (ids, w0) in enumerate(self.src.values()):
            row.extend(ids)
            col.extend([j] * len(ids))
            dat.extend(w0)
        self.S = coo_matrix((dat, (row, col)), shape=(n, len(self.src))).tocsc()
        assert np.max(np.abs(self.S.sum(0) - 1)) < 1e-8
        self.indices = {k: i for i, k in enumerate(self.keys)}
        self.photons = np.array([self.indices["light" + k] for k in LED])
        self.diodes = np.array([self.indices[k] for k in LED])
        self.coord = {}
        for k, g in self.grids.items():
            self.coord[k] = np.c_[self.x[g >= 0], self.y[g >= 0]]
        # Reporting coordinates of partially covered rectangular edge cells
        # are area centroids. The structured array retains its original indices.
        b = self.p["pack"]
        for name in ("skinA", "core", "skinB", "pcm"):
            xy = self.coord[name]
            x0 = b["center_x_mm"] - 0.5 * b["length_mm"]
            x1 = x0 + b["length_mm"] - b["pcm_length_mm"]
            y0 = b["center_y_mm"] - 0.5 * b["width_mm"]
            bounds = [
                (x1, x1 + b["pcm_length_mm"]) if name == "pcm" else (x0, x1),
                (y0, y0 + b["width_mm"]),
            ]
            for j, (a, b1) in enumerate(bounds):
                xy[:, j] = 0.5 * (
                    np.maximum(a, xy[:, j] - self.dx / 2)
                    + np.minimum(b1, xy[:, j] + self.dx / 2)
                )
        self.audit["rollup_J_K"] = {
            k: sum(self.joules[t] for t in v)
            for k, v in dict(
                battery=["core", "skinA", "skinB", "pcm"],
                polymer=["front", "front_in", "rear", "rear_in", "baffle", "upper"],
                board=["L1", "L2", "L3", "L4"],
            ).items()
        }
        self._cache = None
        self.edges.clear()

    def prepare(self, dt):
        if self._cache == dt:
            return
        self._cache = None
        self.lu = None
        self.dt = dt
        self.diag = self.C / dt
        c = self.p["case"]
        self.exposure = np.asarray([c[k + "_exposure"] for k in SIDES])
        if self.desk_h:
            self.exposure[1] = 0
        self.hconv = np.asarray([c["conv_" + k + "_W_m2K"] for k in SIDES])
        if self.vertical:
            self.hconv[:2] = natural_h(10, True, True)
        eps = np.full(self.size, c["emissivity"])
        self.em = eps[self.exposed]
        self.base_h = (self.hconv + 5.8) * self.exposure
        self.H0 = np.sum(self.base_h[:, None] * self.area_face, axis=0)
        for k, h in self.desk_h.items():
            self.H0[self.idx[k]] += h
        M = self.L + diags(self.diag + self.H0, format="csc")
        self.lu = splu(
            M,
            permc_spec="MMD_AT_PLUS_A",
            diag_pivot_thresh=0,
            options={"SymmetricMode": True},
        )
        self._cache = dt

    def build_cell_flows(self):
        """Reduce only paths crossing the cell boundary. No internal paths, no PCM mass."""
        cls = np.full(self.size, -2)
        cls[self.cells] = -1
        for k, names in enumerate((("L4",), ("rear_in",), ("pcm",), ("TS", "CE"))):
            for name in names:
                cls[self.idx[name]] = k
        links = self.L[self.cells, :].tocoo()
        ext = (cls[links.col] != -1) & (links.data != 0)
        a = self.cells[links.row[ext]]
        b = links.col[ext]
        h = -links.data[ext]
        label = cls[b]
        if (label < 0).any() or (h <= 0).any() or self.area_face[:, self.cells].any():
            raise ValueError("Unclassified cell boundary. Check the heat paths.")
        # Link current is positive from neighbor b into the cell at a.
        # Reverse the rear sign to show positive dissipation toward the cover.
        h = np.where(label == 1, -h, h)
        self.path_matrix = coo_matrix(
            (np.r_[-h, h], (np.r_[label, label], np.r_[a, b])), shape=(4, self.size)
        ).tocsr()
        if abs(self.path_matrix @ np.ones(self.size)).max() > 1.0e-10:
            raise ArithmeticError("Nonzero flow under uniform conditions")

    def cell_flows(self, T):
        """Signed net heat across four interfaces in W at the new implicit state."""
        board_in, back_out, tab_in, sensor_in = self.path_matrix @ T
        return dict(
            cell_from_pcb_W=board_in,
            cell_to_rear_W=back_out,
            cell_from_pcm_W=tab_in,
            cell_from_probes_W=sensor_in,
        )

    def step(self, T, P, ambient):
        # Backward Euler. Constant reference film implicit, nonlinear
        # correction at the prior state. Use the identical flux for the audit.
        u = T[self.exposed]
        delta = (self.areas @ u) / self.face_areas
        h = self.hconv.copy()
        for i in range(2):
            h[i] *= natural_h(delta[i], i == 0, self.vertical) / natural_h(
                10.0, i == 0, self.vertical
            )
        h[2] *= (max(0.2, abs(delta[2])) / 10) ** 0.20
        ta = ambient + 273.15
        tk = ta + u
        hr = self.em * SIGMA * (tk + ta) * (tk * tk + ta * ta)
        extra = (
            (self.exposure[:, None] * (h[:, None] + hr) - self.base_h[:, None])
            * self.areas
            * u
        )
        rhs = self.diag * T + self.S @ P
        rhs[self.exposed] -= extra.sum(0)

        t1 = self.lu.solve(rhs)
        flux = self.base_h * (self.areas @ t1[self.exposed]) + extra.sum(1)
        flux = np.r_[
            flux,
            [
                self.desk_h[k] @ t1[self.idx[k]] if k in self.desk_h else 0.0
                for k in ("desk",)
            ],
        ]
        residual = float(self.diag @ (t1 - T) + flux.sum() - P.sum())
        if not (
            np.isfinite(t1).all() and np.isfinite(flux).all() and np.isfinite(residual)
        ):
            raise ArithmeticError("Nonfinite node, flux or energy residual.")
        if abs(residual) > 1.0e-7:
            raise ArithmeticError("Instantaneous energy balance failed.")
        return t1, flux, residual
