"""Quasi-steady stack flow, with a viscous and an idealised upper boundary."""

import math


class Duct:
    def __init__(self, geo, case):
        geom = geo["geometry"]
        a, b = geom["vents"]
        length, width = geom["slot_mm"]
        self.A = ((length - width) * width + math.pi * width**2 / 4) * 1e-6
        self.H = (
            abs(a["z"] - b["z"]) * 0.001
            if case["pose"] == "flat"
            else 0.040
            * abs(
                math.sin(math.radians(a["angle"])) - math.sin(math.radians(b["angle"]))
            )
        )
        gap = (38 - geom["shield_radii_mm"][1]) * 0.001
        run = 0.0367 * math.radians(geom["shield_half_angle_deg"])

        # Rectangular laminar duct in Pa per (m^3/s), long-side approximation.
        def loss(L, w, b):
            return 12 * 1.85e-5 * L / (w * b**3 * (1 - 0.63 * b / w))

        self.R = 2 * (
            loss(0.004, self.A / (width * 0.001), width * 0.001)
            + loss(run, 0.003, gap) / 2
        )
        self.K = 2 * (0.60**-2 + 1.5)
        self.mode = case["flow_model"] if case["variant"] == "vent" else "none"
        if self.mode == "ideal":
            self.R = 0.0
            self.K = 2.0
        if self.mode == "restricted":
            self.R *= 3
            self.K *= 3
        if self.mode not in ("none", "ideal", "duct", "restricted"):
            raise ValueError(self.mode)

    def info(self):
        return dict(
            mode=self.mode,
            height_mm=self.H * 1000,
            opening_mm2=self.A * 1e6,
            quadratic_K=self.K,
            viscous_Pa_s_m3=self.R,
        )

    def prepare(self, idx, area):
        self.idx = idx
        self.w = area / area.sum()
        self.UA = 2 * area.sum()

    def apply(self, rhs, T, ta):
        self.mean = delta = float(self.w @ T[self.idx])
        self.flow = self.power = self.dp = 0.0
        if self.mode == "none" or abs(delta) < 1e-10:
            return
        rho = 1.18
        self.dp = dp = rho * 9.81 * self.H * abs(delta) / ta
        self.flow = (
            2 * dp / (self.R + math.sqrt(self.R**2 + 2 * rho * self.K * dp / self.A**2))
        )
        mcp = self.flow * rho * 1006
        self.power = mcp * (-math.expm1(-self.UA / mcp)) * delta
        rhs[self.idx] -= self.w * self.power
