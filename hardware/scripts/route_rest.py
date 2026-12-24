"""Finish what Freerouting leaves open (run with KiCad's python, after `gen_pcb.py finish`).

A plain grid A* on F.Cu / In2.Cu / B.Cu with rip-up and reroute: it joins the remaining pieces
of every signal and power net, then removes dangling stubs reported by DRC.
Pads, the board edge and the scripted GND/VLED fan-out are hard obstacles; other tracks and vias
may be crossed at a penalty, in which case they are removed and their net is queued again.
"""
import collections
import heapq
import json
import math
import os
import subprocess
import tempfile

import pcbnew

import design
import gen_sch
from gen_pcb import B, BOARD, D, F, IN2, KICAD_CLI, track, via

STEP = 0.1
HALF = 38.0
N = int(2 * HALF / STEP) + 1
LAYERS = (F, IN2, B)
CLEAR = 0.129
EDGE = design.PCB_RADIUS - 0.2
VIA_COST = 12.0
RIP_COST = 8.0
NECK = 1.6   # how far from a pad a power track may stay narrow (mm)
POWER = ('VBUS', 'VSYS', 'VBAT', 'VLED', 'VLED_SW', 'BATN', 'PROT_D', 'V5', 'BOOST_SW')
# (wide, narrow) track widths
WIDTHS = {'power': (0.4, 0.15), 'rail': (0.3, 0.127), 'signal': (0.15, 0.127)}
FIXED = ('GND', 'VLED')


def kind(net):
    return 'power' if net in POWER else 'rail' if net == '+3V3' else 'signal'


def cell(v):
    return int(round((v + HALF) / STEP))


def coord(i):
    return i * STEP - HALF


def seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    u = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / (vx * vx + vy * vy or 1.0)))
    return math.hypot(p[0] - a[0] - u * vx, p[1] - a[1] - u * vy)


def poly_dist(p, poly):
    """Distance from p to a polygon, zero inside."""
    inside, best = False, 1e9
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
        best = min(best, seg_dist(p, a, b))
    return 0.0 if inside else best


class Item:
    def __init__(self, obj, net, layers, shape, radius=0.0):
        self.obj, self.net, self.layers, self.shape, self.radius = obj, net, layers, shape, radius

    @property
    def is_pad(self):
        return isinstance(self.obj, pcbnew.PAD)

    def dist(self, p):
        s = self.shape
        if len(s) == 1:
            d = math.hypot(p[0] - s[0][0], p[1] - s[0][1])
        elif len(s) == 2:
            d = seg_dist(p, *s)
        else:
            return poly_dist(p, s)
        return max(0.0, d - self.radius)

    def cells(self, grow):
        xs, ys = [q[0] for q in self.shape], [q[1] for q in self.shape]
        pad = grow + self.radius
        for j in range(max(0, cell(min(ys) - pad) - 1), min(N, cell(max(ys) + pad) + 2)):
            for i in range(max(0, cell(min(xs) - pad) - 1), min(N, cell(max(xs) + pad) + 2)):
                if self.dist((coord(i), coord(j))) <= grow:
                    yield j * N + i


def pad_item(p):
    layers = [l for l in LAYERS if p.IsOnLayer(l)]
    if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
        return Item(p, '', list(LAYERS), [D(p.GetPosition())], pcbnew.ToMM(p.GetDrillSize().x) / 2 + 0.1)
    poly = pcbnew.SHAPE_POLY_SET()
    p.TransformShapeToPolygon(poly, layers[0], 0, 5000, pcbnew.ERROR_OUTSIDE)
    o = poly.Outline(0)
    pts = [D(o.CPoint(k)) for k in range(o.PointCount())]
    return Item(p, p.GetNetname(), layers, pts)


def track_item(t):
    if t.Type() == pcbnew.PCB_VIA_T:
        return Item(t, t.GetNetname(), list(LAYERS), [D(t.GetPosition())], pcbnew.ToMM(t.GetWidth(F)) / 2)
    return Item(t, t.GetNetname(), [t.GetLayer()], [D(t.GetStart()), D(t.GetEnd())],
                pcbnew.ToMM(t.GetWidth()) / 2)


def touches(a, b):
    """Electrical contact between two copper items of one net."""
    if not set(a.layers) & set(b.layers):
        return False
    if len(b.shape) > 2:
        a, b = b, a
    if len(b.shape) > 2:
        return False
    if len(a.shape) > 2:
        return any(a.dist(q) <= b.radius * 0.8 for q in b.shape)
    return any(b.dist(q) <= 0.01 for q in a.shape) or any(a.dist(q) <= 0.01 for q in b.shape)


def clusters(items):
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(items):
        for j in range(i):
            if find(i) != find(j) and touches(a, items[j]):
                parent[find(i)] = find(j)
    groups = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)
    return list(groups.values())


class Grid:
    """Per-inflation maps. hard: 0 free, a net name, or '*'. soft: cell -> {item id: net}."""

    def __init__(self, hard_items):
        self.hard_items = hard_items
        self.soft_items = {}
        self.maps = {}
        self.next_id = 0
        self.history = collections.Counter()

    def get(self, grow):
        if grow not in self.maps:
            hard = [[0] * (N * N) for _ in LAYERS]
            limit = EDGE - (grow - CLEAR)
            for j in range(N):
                for i in range(N):
                    if math.hypot(coord(i), coord(j)) > limit:
                        for layer in hard:
                            layer[j * N + i] = '*'
            soft = [collections.defaultdict(dict) for _ in LAYERS]
            self.maps[grow] = (hard, soft, {})
            for it in self.hard_items:
                name = it.net or '*'
                cells = list(it.cells(grow))
                for l in it.layers:
                    layer = hard[LAYERS.index(l)]
                    for c in cells:
                        layer[c] = name if layer[c] in (0, name) else '*'
            for key, it in self.soft_items.items():
                self._paint(grow, key, it)
        return self.maps[grow]

    def _paint(self, grow, key, it):
        _, soft, owned = self.maps[grow]
        cells = list(it.cells(grow))
        owned[key] = cells
        for l in it.layers:
            layer = soft[LAYERS.index(l)]
            for c in cells:
                layer[c][key] = it.net

    def add(self, it):
        key = self.next_id
        self.next_id += 1
        self.soft_items[key] = it
        for grow in self.maps:
            self._paint(grow, key, it)

    def remove(self, key):
        it = self.soft_items.pop(key)
        for _, soft, owned in self.maps.values():
            for c in owned.pop(key):
                for l in it.layers:
                    soft[LAYERS.index(l)][c].pop(key, None)


def astar(net, sources, goals, grid, no_via, ends):
    wide, narrow = WIDTHS[kind(net)]
    size = 0.6 if kind(net) == 'power' else 0.5
    wmap, nmap, vmap = (grid.get(round(r + CLEAR, 4)) for r in (wide / 2, narrow / 2, size / 2))
    near = set()
    for it in ends:
        near.update(it.cells(NECK))
    mx, my = design.MAG_POS
    goal_xy = [(c % N, c // N) for _, c in goals]
    gx0, gx1 = min(x for x, _ in goal_xy), max(x for x, _ in goal_xy)
    gy0, gy1 = min(y for _, y in goal_xy), max(y for _, y in goal_xy)

    def h(c):
        x, y = c % N, c // N
        dx, dy = max(gx0 - x, 0, x - gx1), max(gy0 - y, 0, y - gy1)
        return max(dx, dy) + 0.414 * min(dx, dy)

    def conflicts(m, l, c):
        entry = m[1][l].get(c)
        return bool(entry) and any(n != net for n in entry.values())

    for strict in (True, False):
        def pick(l, c):
            """(width, map) usable at this cell, or None."""
            if wmap[0][l][c] in (0, net):
                return wide, wmap
            if nmap[0][l][c] in (0, net) and (c in near or not strict):
                return narrow, nmap
            return None

        g = {s: 0.0 for s in sources}
        prev = {}
        queue = [(h(c), 0.0, l, c) for l, c in sources]
        heapq.heapify(queue)
        while queue:
            _, cost, l, c = heapq.heappop(queue)
            if cost > g[(l, c)]:
                continue
            if (l, c) in goals:
                path = [(l, c)]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                return path[::-1], pick, size, vmap
            x, y = c % N, c // N
            steps = []
            for dx, dy, d in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1),
                              (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
                if 0 <= x + dx < N and 0 <= y + dy < N:
                    k = c + dy * N + dx
                    usable = pick(l, k)
                    if usable:
                        w, m = usable
                        if w != wide:
                            d *= 1.3
                        if conflicts(m, l, k):
                            d += RIP_COST + grid.history[(l, k)]
                        steps.append((l, k, d))
            if c not in no_via and all(vmap[0][k][c] in (0, net) for k in range(3)) \
                    and not (kind(net) == 'power' and math.hypot(coord(x) - mx, coord(y) - my) < 5.3):
                crossed = sum(conflicts(vmap, k, c) for k in range(3))
                extra = VIA_COST + crossed * (RIP_COST * 4 + grid.history[(0, c)])
                steps.extend((k, c, extra) for k in range(3) if k != l)
            for nl, nc, d in steps:
                new = cost + d
                if new < g.get((nl, nc), 1e18):
                    g[(nl, nc)] = new
                    prev[(nl, nc)] = (l, c)
                    heapq.heappush(queue, (new + h(nc), new, nl, nc))
    return None


class Router:
    def __init__(self, board):
        self.board = board
        self.pads = [pad_item(p) for fp in board.GetFootprints() for p in fp.Pads()
                     if any(p.IsOnLayer(l) for l in LAYERS)]  # skips paste-only pads
        fixed = [track_item(t) for t in board.GetTracks() if t.GetNetname() in FIXED]
        self.grid = Grid(self.pads + fixed)
        for t in board.GetTracks():
            if t.GetNetname() not in FIXED:
                self.grid.add(track_item(t))
        self.no_via = set()
        for it in self.pads:
            self.no_via.update(it.cells(0.3))
        for it in fixed:
            if len(it.shape) == 1:
                self.no_via.update(it.cells(0.3))

    def items(self, net):
        return [p for p in self.pads if p.net == net] + [i for i in self.grid.soft_items.values() if i.net == net]

    def rip(self, key):
        it = self.grid.soft_items[key]
        self.board.RemoveNative(it.obj)
        self.grid.remove(key)
        return it.net

    def emit(self, net, info, path, pick, size, vmap):
        """Add the path to the board; return the nets that had to be ripped up."""
        crossed = set()
        for n, (l, c) in enumerate(path):
            moves_layer = n + 1 < len(path) and path[n + 1][0] != l
            maps = [(l, pick(l, c)[1])] + ([(k, vmap) for k in range(3)] if moves_layer else [])
            for k, m in maps:
                hit = [key for key, other in m[1][k].get(c, {}).items() if other != net]
                if hit:
                    crossed.update(hit)
                    self.grid.history[(k, c)] += 4
        ripped = {self.rip(key) for key in crossed}

        pt = lambda c: (coord(c % N), coord(c // N))
        width = lambda i: pick(*path[i])[0]
        i = 0
        while i < len(path) - 1:
            (l, c), (l2, c2) = path[i], path[i + 1]
            if l != l2:
                self.grid.add(track_item(via(self.board, pt(c), info, size, 0.3)))
                i += 1
                while i < len(path) - 1 and path[i + 1][1] == c:
                    i += 1
                continue
            delta, w = c2 - c, min(width(i), width(i + 1))
            j = i + 1
            while j < len(path) - 1 and path[j + 1][0] == l and path[j + 1][1] - path[j][1] == delta \
                    and min(width(j), width(j + 1)) == w:
                j += 1
            self.grid.add(track_item(track(self.board, pt(c), pt(path[j][1]), info, LAYERS[l], w)))
            i = j
        return ripped

    @staticmethod
    def cells_of(group):
        return {(LAYERS.index(l), c) for it in group for c in it.cells(0.0) for l in it.layers}

    def connect(self, net, a, b):
        found = astar(net, self.cells_of(a), self.cells_of(b), self.grid, self.no_via,
                      [i for i in a + b if i.is_pad])
        if not found:
            return None
        return self.emit(net, self.board.FindNet(net), *found)

    def route(self):
        nets = {p.net for p in self.pads if p.net and p.net not in FIXED and not p.net.startswith('unconnected-')}
        order = sorted(nets, key=lambda n: ({'power': 0, 'signal': 1, 'rail': 2}[kind(n)], len(self.items(n)), n))
        queue = collections.deque(order)
        failed = set()
        budget = 1500
        while queue and budget:
            net = queue.popleft()
            groups = clusters(self.items(net))
            if len(groups) < 2:
                continue
            groups.sort(key=len, reverse=True)
            main_group = groups[0]
            centre = lambda g: g[0].shape[0]
            small = min(groups[1:], key=lambda g: min(math.dist(centre(g), i.shape[0]) for i in main_group))
            budget -= 1
            ripped = self.connect(net, small, main_group)
            if ripped is None:
                failed.add((net, tuple(round(v, 1) for v in centre(small))))
                continue
            queue.extend(r for r in sorted(ripped) if r not in queue)
            queue.appendleft(net)
        print('failed:', sorted(failed), 'connections made:', 1500 - budget, 'unprocessed:', list(queue))


def drc(refill=False):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'drc.json')
        args = [KICAD_CLI, 'pcb', 'drc', '--severity-all', '--format', 'json', '-o', out]
        if refill:
            args += ['--refill-zones', '--save-board']
        subprocess.run(args + [BOARD], check=True, capture_output=True)
        with open(out) as f:
            return json.load(f)


def save(board):
    pcbnew.SaveBoard(BOARD, board)
    gen_sch.write_project()


def main():
    board = pcbnew.LoadBoard(BOARD)
    for t in list(board.GetTracks()):
        it = track_item(t)
        if t.GetNetname() not in FIXED and any(math.hypot(*q) + it.radius > EDGE for q in it.shape):
            board.RemoveNative(t)
    Router(board).route()
    save(board)

    # VLED pads that the pour cannot reach get their own track to a nearby VLED via
    report = drc(refill=True)
    gen_sch.write_project()
    stranded = {item['uuid'] for u in report['unconnected_items'] for item in u['items']
                if '[VLED]' in item['description']}
    board = pcbnew.LoadBoard(BOARD)
    router = Router(board)
    vias = [track_item(t) for t in board.GetTracks()
            if t.GetNetname() == 'VLED' and t.Type() == pcbnew.PCB_VIA_T]
    for p in router.pads:
        if p.net == 'VLED' and p.obj.m_Uuid.AsString() in stranded:
            goals = sorted(vias, key=lambda v: math.dist(v.shape[0], p.shape[0]))
            goals = [v for v in goals if math.dist(v.shape[0], p.shape[0]) > 1.0][:6]
            ripped = router.connect('VLED', [p], goals)
            print('VLED bridge', p.shape[0], 'failed' if ripped is None else 'ok, ripped %s' % (ripped or 'nothing'))
    router.route()
    save(board)

    # delete dangling stubs until DRC no longer reports any
    for _ in range(12):
        report = drc(refill=True)
        gen_sch.write_project()
        dead = {v['items'][0]['uuid'] for v in report['violations']
                if v['type'] in ('track_dangling', 'via_dangling')}
        if not dead:
            break
        board = pcbnew.LoadBoard(BOARD)
        for t in list(board.GetTracks()):
            if t.m_Uuid.AsString() in dead and t.GetNetname() != 'GND':
                board.RemoveNative(t)
        save(board)
    print('violations:', collections.Counter(v['type'] for v in report['violations']),
          'unconnected:', len(report['unconnected_items']))


if __name__ == '__main__':
    main()
