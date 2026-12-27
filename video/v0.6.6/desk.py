"""Desk still life. Procedural ceramic, coffee, sketch pad and drafting pencil."""

import numpy as np


def turn(profile, n=96):
    points = np.array(profile)
    r, z = points.T
    a = np.arange(n) * np.pi * 2 / n
    x = np.outer(r, np.cos(a))
    y = np.outer(r, np.sin(a))
    grid = np.dstack([x, y, np.broadcast_to(z[:, None], x.shape)])
    return skin(grid)


def skin(grid):
    r = np.roll(grid, -1, axis=1)
    a, b, c, d = grid[:-1], r[:-1], r[1:], grid[1:]
    return np.stack([a, b, c, a, c, d], axis=2).reshape((-1, 3, 3))


def block(x, y, z0, z1, dx=0, dy=0):
    sign = np.array([[1.0, 1], [-1.0, 1], [-1.0, -1], [1.0, -1]])
    xy = sign * (x / 2, y / 2) + (dx, dy)
    layers = []
    for pts, z in [(xy * 0 + (dx, dy), z0), (xy, z0), (xy, z1), (xy * 0 + (dx, dy), z1)]:
        layers.append(np.column_stack((pts, np.full(4, z))))
    return skin(np.array(layers))


def book():
    # Illustration is ink on the open top sheet, not a second Light Ring.
    yield "journal", block(93, 119, 0, 1), "2A383F", 0.05, 0.41, 0
    yield "pages", block(90.5, 116.5, 1, 6.8), "DED4BB", 0.02, 0.72, 0
    yield "ivory", block(90, 116, 6.8, 7.05), "F4E9D6", 0.01, 0.78, 9
    ink = []
    for rad in (25, 23.3, 6.1, 5.8, 11.5, 17.95):
        ink.append(turn([(rad, 7.065), (rad - 0.20, 7.065)]) + [9, -19, 0])
    yield "diagram", np.concatenate(ink), "495C67", 0, 0.89, 0


def scene(leds):
    sets = list(book())
    z = 7.07
    m = []
    for x, y in leds:
        p = np.array([x, y]) * 0.605 + (9, -19)
        m.append(turn([(0.67, z), (0.44, z)], 18) + [*p, 0])
    for a in [-1, 1]:
        m.append(block(2.6, 0.18, 7.07, 7.08, 9 + 25 * a, -19))
        m.append(block(0.18, 2.6, 7.07, 7.08, 9, -19 + 25 * a))
    for line in [
        (32, 0.88, 3, 26),
        (21, 0.36, 9, 22),
        (40, 0.33, 3, 15),
        (40, 0.33, 3, 12),
        (40, 0.33, 3, 9),
    ]:
        w, h, x, y = line
        m.append(block(w, h, 7.07, 7.08, x, y))
    sets.append(("draft", np.concatenate(m), "5E6E75", 0, 0.63, 0))
    # The drawing on the cup is a fine metallic rim above coffee.
    cup = turn(
        [
            (0, 0),
            (18, 0),
            (20, 0.62),
            (21.5, 2.8),
            (22.3, 7.6),
            (23.5, 37.8),
            (23.35, 39.2),
            (22.85, 39.8),
            (21.99, 40.03),
            (21.6, 40.0),
            (20.8, 39.31),
            (20.7, 38.6),
            (20, 5.3),
            (18, 3.7),
            (0, 3.7),
        ],
        144,
    )
    t = np.linspace(-np.pi * 0.63, np.pi * 0.63, 68)
    a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    h = np.dstack(
        [
            25 + 12 * np.cos(t[:, None]) + 2.4 * np.outer(np.cos(t), np.cos(a)),
            np.broadcast_to(3.35 * np.sin(a), (len(t), len(a))),
            20 - 14 * np.sin(t[:, None]) - 2.4 * np.outer(np.sin(t), np.cos(a)),
        ]
    )
    sets.append(("cup", np.concatenate([cup, skin(h)]), "FCF6E7", 0.02, 0.25, 0))
    sets.append(("rim", turn([(23.48, 37.9), (23.40, 38.33)], 144), "C1914A", 0.8, 0.18, 0))
    sets.append(
        (
            "coffee",
            turn([(20.70, 35.56), (19.57, 35.14), (17.1, 35.05), (0, 35.05)], 144),
            "462315",
            0.12,
            0.12,
            0,
        )
    )
    sets.append(
        ("foam", turn([(20.41, 35.60), (19.8, 35.45), (19.3, 35.23)], 144), "C08753", 0.12, 0.3, 0)
    )

    def pen(prof, n=64):
        p = turn(prof, n)[:, :, [0, 2, 1]]
        p[:, :, 2] *= -1.0
        return p

    sets.append(("shaft", pen([(0, -42), (2.65, -42), (2.65, 30), (0, 30)], 6), "365052", 0.24, 0.35, 0))
    sets.append(
        ("wood", pen([(0, -50), (0.64, -49.8), (2.65, -42), (0, -42)], 6), "DAAC72", 0.01, 0.71, 0)
    )
    sets.append(("graphite", pen([(0, -52), (0.63, -49.8), (0, -49.8)]), "242C32", 0.23, 0.39, 0))
    sets.append(
        (
            "brass",
            pen([(0, 30), (2.68, 30), (2.69, 35.7), (2.22, 36.6), (0, 36.6)]),
            "E6B462",
            0.83,
            0.23,
            0,
        )
    )
    sets.append(
        (
            "rubber",
            pen([(0, 36.6), (2.2, 36.6), (2.2, 41), (1.85, 41.45), (0, 41.45)]),
            "DFA48D",
            0.1,
            0.54,
            0,
        )
    )
    return sets
