"""Build the PCB from design.py, hand it to Freerouting and import the result.

Run with KiCad's bundled python:
  gen_pcb.py place  <netlist.net> <out.dsn>   place parts, zones, fixed LED wiring, export Specctra DSN
  gen_pcb.py finish <routed.ses>              import routes, fill zones, check keep-outs
"""
import math
import os
import re
import subprocess
import sys

import pcbnew

import design
import gen_sch
from gen_sch import parse, uq

KICAD_CLI = os.environ.get('KICAD_CLI', '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli')

HW = gen_sch.HW
BOARD = os.path.join(HW, 'light-ring.kicad_pcb')
KFP = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/'
CX, CY = 100.0, 100.0
F, B, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
mm = pcbnew.FromMM


def V(x, y):
    """Design coordinates (mm, y up) -> KiCad board point."""
    return pcbnew.VECTOR2I(mm(CX + x), mm(CY - y))


def D(p):
    return (pcbnew.ToMM(p.x) - CX, CY - pcbnew.ToMM(p.y))


def netlist_nets(path):
    tree = parse(open(path).read())
    out = {}
    for net in [c for c in tree if isinstance(c, list) and c[0] == 'nets'][0][1:]:
        name = [uq(c[1]) for c in net if isinstance(c, list) and c[0] == 'name'][0]
        for node in [c for c in net if isinstance(c, list) and c[0] == 'node']:
            d = {c[0]: uq(c[1]) for c in node[1:] if isinstance(c, list)}
            out[(d['ref'], d['pin'])] = name
    return out


def pads_of(fp, num):
    return [p for p in fp.Pads() if p.GetNumber() == num]


def center_of(fp, num):
    pts = [D(p.GetPosition()) for p in pads_of(fp, num)]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def orient_by(fp, score):
    """Pick the right-angle rotation that maximises score(fp)."""
    best = []
    for ang in (0, 90, 180, 270):
        fp.SetOrientationDegrees(ang)
        best.append((round(score(fp), 3), -ang))
    fp.SetOrientationDegrees(-max(best)[1])


def direction(fp, a, b):
    pa, pb = center_of(fp, a), center_of(fp, b)
    n = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
    return ((pb[0] - pa[0]) / n, (pb[1] - pa[1]) / n)


def place_footprint(board, part, nets, netcache):
    lib, name = part['fp'].split(':')
    libdir = os.path.join(HW, 'lib', lib + '.pretty') if lib == 'light-ring' else KFP + lib + '.pretty'
    fp = pcbnew.FootprintLoad(libdir, name)
    assert fp, part['fp']
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    fp.SetReference(part['ref'])
    fp.SetValue(part['value'])
    fp.SetPath(pcbnew.KIID_PATH('/' + gen_sch.uid('sym', part['ref'])))
    board.Add(fp)
    fp.SetPosition(V(*part['pos']))
    if part['side'] == 'B':
        fp.Flip(V(*part['pos']), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(part['rot'])
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    if part['dnp']:
        fp.SetDNP(True)
    if part['lcsc']:
        fp.SetField('LCSC', part['lcsc'])
        fp.GetField('LCSC').SetVisible(False)
    for pad in fp.Pads():
        net = nets.get((part['ref'], pad.GetNumber()))
        if net:
            if net not in netcache:
                netcache[net] = pcbnew.NETINFO_ITEM(board, net)
                board.Add(netcache[net])
            pad.SetNet(netcache[net])
    return fp


def circle(cx, cy, r, n=180):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def zone(board, layer, pts, net=None, priority=0, keepout_pour=False):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(V(x, y))
    if keepout_pour:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowZoneFills(True)
        for f in (z.SetDoNotAllowTracks, z.SetDoNotAllowVias, z.SetDoNotAllowPads, z.SetDoNotAllowFootprints):
            f(False)
    else:
        z.SetNet(net)
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(mm(0.15))
        z.SetMinThickness(mm(0.127))
        z.SetThermalReliefGap(mm(0.2))
        z.SetThermalReliefSpokeWidth(mm(0.3))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    board.Add(z)
    return z


def track(board, a, b, net, layer, width):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(V(*a))
    t.SetEnd(V(*b))
    t.SetLayer(layer)
    t.SetWidth(mm(width))
    t.SetNet(net)
    t.SetLocked(True)
    board.Add(t)
    return t


def via(board, p, net, size=0.5, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(*p))
    v.SetWidth(mm(size))
    v.SetDrill(mm(drill))
    v.SetNet(net)
    v.SetLocked(True)
    board.Add(v)
    return v


class Obstacles:
    """Clearance test for the scripted fan-out vias (layer=None means a through via)."""

    def __init__(self, fps):
        self.pads = []
        for fp in fps:
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                reach = pcbnew.ToMM(max(bb.GetWidth(), bb.GetHeight())) / 2 + 1.0
                self.pads.append((D(bb.Centre()), reach, p, p.GetNetname() or '?'))
        self.segments = []  # (start, end, width, net, layer)

    def free(self, p, radius, net, clear=0.14, layer=None):
        for c, reach, pad, n in self.pads:
            if abs(c[0] - p[0]) > reach + radius or abs(c[1] - p[1]) > reach + radius:
                continue
            if layer is not None and (n == net or not pad.IsOnLayer(layer)):
                continue
            # own-net pads still need a small gap so the via is not in the solder pad
            if pad.HitTest(V(*p), mm(radius + (clear if n != net else 0.05))):
                return False
        for a, b, w, n, seg_layer in self.segments:
            # keep drills apart even on the same net
            if layer is None and a == b and n == net and math.hypot(p[0] - a[0], p[1] - a[1]) < 0.62:
                return False
            if n == net or (layer is not None and seg_layer not in (None, layer)):
                continue
            vx, vy = b[0] - a[0], b[1] - a[1]
            t = max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / (vx * vx + vy * vy or 1)))
            if math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy) < radius + clear + w / 2:
                return False
        return math.hypot(*p) + radius + 0.3 < design.PCB_RADIUS

    def add_route(self, pad, via_at, net, width, via_size, layer):
        self.segments.append((pad, via_at, width, net, layer))
        self.segments.append((via_at, via_at, via_size, net, None))

    def route_free(self, a, b, width, net, layer):
        n = max(8, int(math.dist(a, b) / 0.08))
        return all(self.free((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n), width / 2, net,
                             0.13, layer) for k in range(n + 1))


# Mechanically or electrically position-critical: never moved by legalize()
FIXED = {'J1', 'U6', 'SW1', 'U7', 'U8', 'U9', 'J12'}


def extent(fp):
    """Courtyard (or pad) bounding box in design coordinates: x0, y0, x1, y1."""
    fp.BuildCourtyardCaches()
    poly = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    if poly.OutlineCount():
        boxes = [poly.BBox()]
    else:
        boxes = [p.GetBoundingBox() for p in fp.Pads()]
    pts = [D(q) for b in boxes for q in (b.GetPosition(), b.GetEnd())]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def overlap(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def fits(box, back, placed):
    x0, y0, x1, y1 = box
    if max(math.hypot(x, y) for x in (x0, x1) for y in (y0, y1)) > design.PCB_RADIUS - 0.35:
        return False
    if back and overlap(box, (-26, -17, 26, 17)):
        return False
    for sx, sy in design.SCREWS:
        if math.hypot(max(x0 - sx, 0, sx - x1), max(y0 - sy, 0, sy - y1)) < 3.05:
            return False
    return not any(overlap(box, other, 0.02) for side, other in placed if side is None or side == back)


def legalize(fps):
    """Nudge movable parts from their target to the nearest spot without courtyard conflicts."""
    placed = []
    movable = []
    for part in design.PARTS:
        ref = part['ref']
        fp = fps[ref]
        if ref.startswith('H'):
            continue
        is_led = ref[0] in 'CD' and ref[1:].isdigit() and int(ref[1:]) > 100
        if ref in FIXED or is_led:
            placed.append((fp.IsFlipped(), extent(fp)))
            # through-hole pads block both sides
            for p in fp.Pads():
                if p.HasHole():
                    bb = p.GetBoundingBox()
                    x0, y1 = D(bb.GetPosition())
                    x1, y0 = D(bb.GetEnd())
                    placed.append((None, (x0, y0, x1, y1)))
        else:
            movable.append(fp)
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    movable.sort(key=lambda f: -area(extent(f)))
    steps = sorted([(i * 0.2, j * 0.2) for i in range(-50, 51) for j in range(-50, 51)],
                   key=lambda d: math.hypot(*d))
    for fp in movable:
        box = extent(fp)
        x, y = D(fp.GetPosition())
        for dx, dy in steps:
            moved = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
            if fits(moved, fp.IsFlipped(), placed):
                fp.SetPosition(V(x + dx, y + dy))
                placed.append((fp.IsFlipped(), moved))
                if math.hypot(dx, dy) > 2:
                    print('moved %s by %.1f mm to (%.1f, %.1f)' % (fp.GetReference(), math.hypot(dx, dy), x + dx, y + dy))
                break
        else:
            print('WARNING: cannot legalize', fp.GetReference())
            placed.append((fp.IsFlipped(), box))


def fanout(board, obstacles, fp, num, net, out_sign):
    """Short stub + via from an LED/cap pad, radially outward (+1) or inward (-1)."""
    pad = center_of(fp, num)
    r = math.hypot(*pad)
    ux, uy = pad[0] / r, pad[1] / r
    for dist in (0.65, 0.75, 0.9, 1.05, 1.2, 1.4, 1.6, 0.55, 1.85, 2.1):
        for side in (0, 0.25, -0.25, 0.5, -0.5, 0.8, -0.8, 1.1, -1.1, 1.4, -1.4, 1.7, -1.7):
            p = (pad[0] + out_sign * ux * dist - uy * side, pad[1] + out_sign * uy * dist + ux * side)
            if obstacles.free(p, 0.25, net.GetNetname()) and obstacles.route_free(pad, p, 0.25, net.GetNetname(), F):
                track(board, pad, p, net, F, 0.25)
                via(board, p, net)
                obstacles.add_route(pad, p, net.GetNetname(), 0.25, 0.5, F)
                return
    print('WARNING: no fan-out room for', fp.GetReference(), num)


def fanout_other(board, obstacles, fps, nets_by_name):
    """Give every remaining SMD GND/VLED pad its own via, so the router can ignore those planes."""
    missed = []
    for ref, fp in fps.items():
        if ref[0] in 'CDH' and ref[1:].isdigit() and (ref[0] == 'H' or int(ref[1:]) > 100):
            continue
        layer = B if fp.IsFlipped() else F
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name not in ('GND', 'VLED') or pad.HasHole() or (ref in ('R15', 'R18') and name == 'VLED'):
                continue
            c = D(pad.GetPosition())
            bb = pad.GetBoundingBox()
            w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
            width = round(min(0.4 if name == 'VLED' else 0.25, w, h), 3)
            found = None
            for extra in (0.35, 0.45, 0.6, 0.8, 1.05, 1.4, 1.8):
                for k in range(16):
                    ang = math.radians(22.5 * k)
                    ux, uy = math.cos(ang), math.sin(ang)
                    reach = min(w / 2 / abs(ux) if abs(ux) > 1e-6 else 99, h / 2 / abs(uy) if abs(uy) > 1e-6 else 99)
                    p = (c[0] + ux * (reach + extra), c[1] + uy * (reach + extra))
                    if obstacles.free(p, 0.25, name) and obstacles.route_free(c, p, width, name, layer):
                        found = p
                        break
                if found:
                    break
            if not found:
                missed.append('%s.%s' % (ref, pad.GetNumber()))
                continue
            track(board, c, found, nets_by_name[name], layer, width)
            via(board, found, nets_by_name[name])
            obstacles.add_route(c, found, name, width, 0.5, layer)
    print('no via for (relying on copper pour):', ' '.join(missed) or 'none')


def strip_planes(dsn):
    """Remove pours from the DSN and take GND/VLED out of the routing job.

    Their pads keep one pin per net and their fan-out stubs/vias become net-less fixed copper,
    so the autorouter only treats them as obstacles; finish() restores them afterwards.
    """
    text = open(dsn).read()
    while True:
        i = text.find('(plane ')
        if i < 0:
            break
        depth, j = 0, i
        while True:
            depth += {'(': 1, ')': -1}.get(text[j], 0)
            j += 1
            if not depth:
                break
        text = text[:i] + text[j:]
    for name in ('GND', 'VLED'):
        text, n = re.subn(r'(\(net %s\s+\(pins\s+)([^\s)]+)[^)]*\)' % name, r'\1\2)', text)
        assert n == 1, name
    head, sep, wiring = text.partition('(wiring')
    wiring = re.sub(r'\(net (GND|VLED)\)', '', wiring)
    open(dsn, 'w').write(head + sep + wiring)


def silk(board, text, p, layer=pcbnew.B_SilkS, size=1.0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(*p))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetMirrored(layer == pcbnew.B_SilkS)
    board.Add(t)


def place(netlist, dsn):
    nets = netlist_nets(netlist)
    board = pcbnew.NewBoard(BOARD)
    board.SetCopperLayerCount(4)
    board.GetDesignSettings().SetBoardThickness(mm(1.6))
    board.SetLayerType(IN1, pcbnew.LT_POWER)
    board.SetLayerType(IN2, pcbnew.LT_SIGNAL)  # VLED pour, also used for some signals

    edge = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_CIRCLE)
    edge.SetCenter(V(0, 0))
    edge.SetEnd(V(design.PCB_RADIUS, 0))
    edge.SetLayer(pcbnew.Edge_Cuts)
    edge.SetWidth(mm(0.1))
    board.Add(edge)

    netcache, fps = {}, {}
    for part in design.PARTS:
        fps[part['ref']] = place_footprint(board, part, nets, netcache)

    # orientations that depend on pad geometry
    orient_by(fps['J1'], lambda f: center_of(f, 'A6')[1])                      # contacts towards the centre
    orient_by(fps['U8'], lambda f: (center_of(f, '1')[0] - 31.0) + (center_of(f, '1')[1] - 0.0))
    orient_by(fps['U9'], lambda f: direction(f, 'A2', 'A1')[1])                # chip +X to 12 o'clock
    assert direction(fps['U9'], 'A1', 'B1')[0] > 0.9                           # chip +Y to 3 o'clock
    # mic: put the port hole, not the package centre, on the specified point
    u7 = fps['U7']
    hole = [D(p.GetPosition()) for p in u7.Pads() if p.GetNumber() == ''][0]
    pos = D(u7.GetPosition())
    u7.SetPosition(V(pos[0] + design.MIC_PORT[0] - hole[0], pos[1] + design.MIC_PORT[1] - hole[1]))

    legalize(fps)

    # planes
    disc = circle(0, 0, design.PCB_RADIUS - 0.4)
    gnd, vled = netcache['GND'], netcache['VLED']
    zone(board, F, circle(0, 0, 36.3), vled)
    zone(board, F, circle(0, 0, 12.6), gnd, priority=2)
    zone(board, IN1, disc, gnd)
    # Keep the two In2 GND zones disjoint so KiCad's iterative refill converges.
    outer_gnd = zone(board, IN2, disc, gnd)
    outline = outer_gnd.Outline()
    cutout = outline.NewHole(0)
    for x, y in circle(0, 0, 13.0):
        outline.Append(V(x, -y), 0, cutout)  # opposite winding to the outer contour
    zone(board, IN2, circle(0, 0, 36.3), vled, priority=1)
    zone(board, B, disc, gnd)
    for layer, r in ((F, 4.5), (IN2, 5.0)):
        zone(board, layer, circle(*design.MAG_POS, r, 72), keepout_pour=True)
    zone(board, IN2, circle(0, 0, 12.6), keepout_pour=False, net=gnd, priority=2)

    obstacles = Obstacles(fps.values())

    # LED data chain: fixed tracks that pass between the two pads of the next LED's capacitor
    for i, radius, ang, step in design.LEDS[:-1]:
        j, r2, ang2, _ = design.LEDS[i + 1]
        if r2 != radius:
            continue
        a, b = fps['D%d' % (101 + i)], fps['D%d' % (101 + j)]
        net = pads_of(a, '1')[0].GetNet()
        mid = ang + step / 2
        delta = math.degrees(0.75 / radius)
        pts = [center_of(a, '1'), design.polar(radius, mid - delta), design.polar(radius, mid),
               design.polar(radius, mid + delta), center_of(b, '3')]
        for p0, p1 in zip(pts, pts[1:]):
            track(board, p0, p1, net, F, 0.127)
            obstacles.segments.append((p0, p1, 0.127, net.GetNetname(), F))

    for i, *_ in design.LEDS:
        led, cap = fps['D%d' % (101 + i)], fps['C%d' % (101 + i)]
        fanout(board, obstacles, led, '2', gnd, -1)
        fanout(board, obstacles, cap, '2', gnd, -1)
        fanout(board, obstacles, cap, '1', vled, +1)

    # via farm from the 0R supply selector down to the VLED planes
    for ref in ('R15', 'R18'):
        pad = center_of(fps[ref], '2')
        placed = 0
        for dx, dy in sorted([(x * 0.35, y * 0.35) for x in range(-18, 19) for y in range(-18, 19)],
                             key=lambda d: math.hypot(*d)):
            p = (pad[0] + dx, pad[1] + dy)
            if placed < 4 and obstacles.free(p, 0.3, 'VLED') and obstacles.route_free(pad, p, 0.6, 'VLED', B):
                via(board, p, vled, 0.6, 0.3)
                track(board, pad, p, vled, B, 0.6)
                obstacles.add_route(pad, p, 'VLED', 0.6, 0.6, B)
                placed += 1
        print(ref, 'VLED vias', placed)

    fanout_other(board, obstacles, fps, netcache)

    silk(board, 'BAT+', (3.2, -17.4))
    silk(board, 'BAT-', (6.4, -16.6), size=0.8)
    silk(board, 'NTC', (-1.3, -17.7), size=0.8)
    silk(board, 'light-ring rev A', (0, 16.0), size=1.2)
    silk(board, 'R15/R18: FIT ONE ONLY', (13.0, 13.5), size=0.8)
    # B.SilkS is read from the back. J12 is on the +X side of the front view.
    silk(board, '<- CELL TABS (J12 SIDE)', (0, 0))

    pcbnew.SaveBoard(BOARD, board)
    gen_sch.write_project()
    board = pcbnew.LoadBoard(BOARD)
    assert pcbnew.ExportSpecctraDSN(board, dsn)
    strip_planes(dsn)


def keepout_report(board):
    bad = []
    for fp in board.GetFootprints():
        if fp.GetReference().startswith('H'):
            continue
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            x0, y1 = D(bb.GetPosition())
            x1, y0 = D(bb.GetEnd())
            for sx, sy in design.SCREWS:
                d = math.hypot(max(x0 - sx, 0, sx - x1), max(y0 - sy, 0, sy - y1))
                if d < 3.0:
                    bad.append('screw keep-out: %s pad %s %.2f mm' % (fp.GetReference(), p.GetNumber(), d))
            if fp.IsFlipped() and x1 > -26 and x0 < 26 and y1 > -17 and y0 < 17:
                bad.append('battery area: %s' % fp.GetReference())
    closest = {}
    for t in board.GetTracks():
        name = t.GetNetname()
        if name not in ('VSYS', 'VBAT', 'VLED', 'VLED_SW', 'BATN'):
            continue
        a, b = D(t.GetStart()), D(t.GetEnd())
        vx, vy = b[0] - a[0], b[1] - a[1]
        px, py = design.MAG_POS
        u = max(0, min(1, ((px - a[0]) * vx + (py - a[1]) * vy) / (vx * vx + vy * vy or 1)))
        d = math.hypot(px - a[0] - u * vx, py - a[1] - u * vy)
        closest[name] = min(d, closest.get(name, 1e9))
    for line in sorted(set(bad)):
        print(line)
    print('closest power track/via to magnetometer (mm):', {k: round(v, 2) for k, v in closest.items()})


def finish(ses):
    board = pcbnew.LoadBoard(BOARD)
    plane_nets = ('GND', 'VLED')
    fixed = []
    for t in board.GetTracks():
        if t.GetNetname() in plane_nets:
            via_ = t.Type() == pcbnew.PCB_VIA_T
            fixed.append((via_, D(t.GetStart()), D(t.GetEnd()), t.GetNetname(), t.GetLayer(),
                          pcbnew.ToMM(t.GetWidth(F) if via_ else t.GetWidth())))
    assert pcbnew.ImportSpecctraSES(board, ses)
    nets = {name: board.FindNet(name) for name in plane_nets}
    for t in list(board.GetTracks()):
        if t.GetNetname() in plane_nets or not t.GetNetname():
            board.RemoveNative(t)
    for is_via, a, b, name, layer, width in fixed:
        if is_via:
            via(board, a, nets[name], width, 0.3)
        else:
            track(board, a, b, nets[name], layer, width)
    keepout_report(board)
    pcbnew.SaveBoard(BOARD, board)
    gen_sch.write_project()
    # Filling through SWIG after removing tracks segfaults in KiCad 10.0, so use the CLI.
    subprocess.run([KICAD_CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '-o', os.devnull, BOARD],
                   check=True)
    gen_sch.write_project()


if __name__ == '__main__':
    if sys.argv[1] == 'place':
        place(sys.argv[2], sys.argv[3])
    else:
        finish(sys.argv[2])
