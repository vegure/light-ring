"""All override keys use section.name and fail closed on unknown names."""

from copy import deepcopy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = json.loads((HERE / "parameters.json").read_text(encoding="utf-8"))


def parameters(changes=None):
    m = deepcopy(MODEL)
    for key, value in (changes or {}).items():
        group, k = key.split(".")
        if k not in m[group]:
            raise KeyError(key)
        m[group][k] = value
    a, b, c, d = [m[k] for k in ("pack", "pcb", "case", "drive")]
    f = m["mount"]
    a["center_z_mm"] = f["floor_z_mm"] + f["base"] + 0.5 * a["thickness_mm"]
    btm = m["desk"]
    assert (
        0 <= f["bond"] <= 1
        and 0 < f["base"] < 1
        and 0 < f["k"]
        and f["extra_edge"] >= 0
    )
    assert set(f["probes"]) == {"TS", "CE"}
    assert not btm["enabled"] or c["pose"] == "flat"
    if not (
        0 < a["thickness_mm"] <= 6.4
        and 0 < a["pcm_length_mm"] < a["length_mm"] <= 53
        and 0 < a["width_mm"] <= 34
        and a["capacity_Ah"] > 0
        and abs(a["center_x_mm"] + 1.25) + a["length_mm"] / 2 <= 27
        and abs(a["center_y_mm"] - 0.4) + a["width_mm"] / 2 <= 17.5
        and -a["center_z_mm"] - 1.6 - a["thickness_mm"] / 2 >= a["film_mm"]
        and -a["center_z_mm"] - 1.6 - a["thickness_mm"] / 2 + f["hdelta"] > a["film_mm"]
        and a["cell_DC_ohm"] > 0
    ):
        raise ValueError(
            "Review dimensions, electrical model and fit before simulation."
        )
    if not (
        0 <= d["external_light"]
        and 0 <= d["absorbed_front"]
        and d["external_light"] + d["absorbed_front"] <= 1
        and 0 < d["amp_efficiency"] <= 1
        and d["ce_lo"] < d["ce_lo_resume"] < d["ce_hi_resume"] < d["ce_hi"]
        and 0 < c["emissivity"] <= 1
        and 0 < c["solid_fraction"] <= 1
        and all(0 <= c[s + "_exposure"] <= 1 for s in ("front", "rear", "rim"))
        and len(b["copper_um"]) == 4
        and len(b["diel_mm"]) == 3
    ):
        raise ValueError("Invalid heat fraction, comparator hysteresis or stack.")
    if (
        c["variant"] != "closed"
        or c["pose"] not in ("flat", "standing")
        or any(
            c[k] <= 0
            for k in (
                "k",
                "k_white",
                "k_black",
                "cp_J_kgK",
                "black_cp",
                "white_cp",
                "rho_kg_m3",
                "white_rho",
                "black_rho",
            )
        )
    ):
        raise ValueError("Invalid case, pose or material property")
    return m
