"""Installed envelopes of four removable dielectric thermal interfaces, in mm.

Not printed parts. Angles are CCW about +Z, seen from the LED side. Volumes
are per occupied cavity, with neither squeeze allowance nor entrained air.
"""

import math

import cadquery as cq

ARCS = ((22, 28), (50, 71), (200, 207), (328, 336))
NAMES = tuple(f"edge_{i}" for i in range(1, len(ARCS) + 1))
BOARD_R, WALL_R = 37.0, 38.0
BOARD_T, REVEAL = 1.60, 0.30
LAP, HEEL = 0.80, 0.80


def profile():
    """Closed by the caller in the radial/Z plane, without end overhang."""
    bottom = -BOARD_T - HEEL
    return (
        (BOARD_R - LAP, bottom),
        (WALL_R, bottom),
        (WALL_R, -REVEAL),
        (BOARD_R, -REVEAL),
        (BOARD_R, -BOARD_T),
        (BOARD_R - LAP, -BOARD_T),
    )


def quantities(
    start,
    stop,
    gap=WALL_R - BOARD_R,
    radius=BOARD_R,
    thickness=BOARD_T,
    reveal=REVEAL,
    lap=LAP,
    heel=HEEL,
):
    """Exact annular sectors for a locally concentric fit. 1 mm³ = 1 µL."""
    theta = math.radians(stop - start)
    edge = thickness - reveal
    height = edge + heel
    if not (
        0 < theta < math.pi
        and gap > 0
        and 0 < lap < radius
        and edge > 0
        and reveal > 0
        and heel > 0
    ):
        raise ValueError("Invalid dimensions for side interface")
    end = theta * gap * (radius + gap / 2) * height
    underside = theta * lap * (radius - lap / 2)
    return {
        "edge_length_mm": theta * radius,
        "wall_mm2": theta * (radius + gap) * height,
        "edge_mm2": theta * radius * edge,
        "back_mm2": underside,
        "back_uL": underside * heel,
        "side_uL": end,
        "total_uL": end + underside * heel,
    }


def assembly() -> dict[str, cq.Shape]:
    """Four independent, nominally seated solids in assembly coordinates."""
    parts = {}
    for name, (a, b) in zip(NAMES, ARCS):
        shape = (
            cq.Workplane("XZ")
            .polyline(profile())
            .close()
            .revolve(b - a, (0, 0), (0, 1))
            .val()
            .rotate((0, 0, 0), (0, 0, 1), a)
        )
        (single,) = shape.Solids()
        parts[name] = single
    return parts
