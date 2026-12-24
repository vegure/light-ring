"""Generate the KiCad schematic, project file and local libraries from design.py.

Usage: python3 hardware/scripts/gen_sch.py
"""
import json
import os
import re
import uuid

import design

HW = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KSYM = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/'
NAME = 'light-ring'
NS = uuid.UUID('6ba7b810-9dad-11d1-80b4-00c04fd430c8')


def uid(*key):
    return str(uuid.uuid5(NS, 'light-ring/' + '/'.join(str(k) for k in key)))


def parse(text):
    stack, cur = [], []
    for tok in re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', text):
        if tok == '(':
            stack.append(cur)
            cur = []
        elif tok == ')':
            parent = stack.pop()
            parent.append(cur)
            cur = parent
        else:
            cur.append(tok)
    return cur[0]


def dump(node, depth=0):
    if not isinstance(node, list):
        return node
    if not any(isinstance(c, list) for c in node):
        return '(' + ' '.join(node) + ')'
    pad = '\t' * (depth + 1)
    out = '(' + ' '.join(c for c in node if not isinstance(c, list))
    for c in node:
        if isinstance(c, list):
            out += '\n' + pad + dump(c, depth + 1)
    return out + '\n' + '\t' * depth + ')'


def q(s):
    return '"%s"' % str(s).replace('\\', '\\\\').replace('"', '\\"')


def uq(s):
    return s[1:-1] if s.startswith('"') else s


def custom_symbol(name, ref, footprint, pins):
    """Box symbol; pins = [(number, name, type, side)] with side 'L' or 'R'."""
    left = [p for p in pins if p[3] == 'L']
    right = [p for p in pins if p[3] == 'R']
    n = max(len(left), len(right))
    h = n * 2.54
    out = ['(symbol %s (in_bom yes) (on_board yes)' % q(name),
           '(property "Reference" %s (at 0 %.2f 0))' % (q(ref), h / 2 + 2.54),
           '(property "Value" %s (at 0 %.2f 0))' % (q(name), -h / 2 - 2.54),
           '(property "Footprint" %s (at 0 0 0) (hide yes))' % q(footprint),
           '(symbol %s (rectangle (start -7.62 %.2f) (end 7.62 %.2f) (stroke (width 0.254)) (fill (type background))))'
           % (q(name + '_0_1'), h / 2 + 1.27, -h / 2 - 1.27),
           '(symbol %s' % q(name + '_1_1')]
    for side, lst in (('L', left), ('R', right)):
        for i, (num, pname, ptype, _) in enumerate(lst):
            x, ang = (-10.16, 0) if side == 'L' else (10.16, 180)
            y = h / 2 - 1.27 - i * 2.54
            out.append('(pin %s line (at %.2f %.2f %d) (length 2.54) (name %s) (number %s))'
                       % (ptype, x, y, ang, q(pname), q(num)))
    out.append('))')
    return '\n'.join(out)


CUSTOM = {
    'TPS61023': ('U', 'Package_TO_SOT_SMD:SOT-563', [
        ('3', 'VIN', 'power_in', 'L'), ('2', 'EN', 'input', 'L'), ('4', 'GND', 'power_in', 'L'),
        ('5', 'SW', 'passive', 'R'), ('6', 'VOUT', 'power_out', 'R'), ('1', 'FB', 'input', 'R')]),
    'MAX17048': ('U', 'Package_DFN_QFN:TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm', [
        ('3', 'VDD', 'power_in', 'L'), ('2', 'CELL', 'passive', 'L'), ('1', 'CTG', 'passive', 'L'),
        ('6', 'QSTRT', 'input', 'L'), ('4', 'GND', 'power_in', 'L'), ('8', 'SDA', 'bidirectional', 'R'),
        ('7', 'SCL', 'input', 'R'), ('5', 'ALRT', 'open_collector', 'R'), ('9', 'EP', 'passive', 'R')]),
    'FS8205A': ('Q', 'Package_TO_SOT_SMD:SOT-23-6', [
        ('1', 'S1', 'passive', 'L'), ('6', 'G1', 'input', 'L'), ('2', 'D12', 'passive', 'L'),
        ('3', 'S2', 'passive', 'R'), ('4', 'G2', 'input', 'R'), ('5', 'D12', 'passive', 'R')]),
    'MMC5603NJ': ('U', 'light-ring:MMC5603NJ_WLP4', [
        ('B1', 'VDD', 'power_in', 'L'), ('A1', 'GND', 'power_in', 'L'),
        ('A2', 'SCL', 'input', 'R'), ('B2', 'SDA', 'bidirectional', 'R')]),
}

LOCAL_SYMBOLS = {name: custom_symbol(name, *spec) for name, spec in CUSTOM.items()}

# J12 is bare copper. Its odd/even layout matches the existing schematic labels.
LOCAL_SYMBOLS['ExpPads_2x5'] = """(symbol "ExpPads_2x5" (pin_names (offset 1.016) (hide yes)) (in_bom no) (on_board yes)
(property "Reference" "J" (at 1.27 8.89 0))
(property "Value" "ExpPads_2x5" (at 1.27 -8.89 0))
(property "Footprint" "light-ring:ExpPads_2x5_P2.0mm" (at 0 0 0) (hide yes))
(property "ki_fp_filters" "light-ring:ExpPads_2x5_P2.0mm" (at 0 0 0) (hide yes))
(symbol "ExpPads_2x5_0_1"
(rectangle (start -2.54 6.35) (end 5.08 -6.35) (stroke (width 0.254)) (fill (type background))))
(symbol "ExpPads_2x5_1_1"
""" + '\n'.join(
    f'(pin passive line (at {x} {5.08 - row * 2.54:.2f} {angle}) (length 2.54) (name "Pin_{row * 2 + col}") (number "{row * 2 + col}"))'
    for row in range(5) for col, x, angle in ((1, -5.08, 0), (2, 7.62, 180))
) + '))'

# U8 uses I2C Mode 1 only (ST DocID030071 Rev 3, Tables 2, 18 and section 6.3).
# CS is high. SA0 selects address 0x6A, and SDx/SCx are grounded inputs.
# Keep the existing pin locations, including the stacked GND pins.
LOCAL_SYMBOLS['LSM6DS3TR-C_I2C_Mode1'] = """(symbol "LSM6DS3TR-C_I2C_Mode1" (in_bom yes) (on_board yes)
(property "Reference" "U" (at -11.43 15.24 0))
(property "Value" "LSM6DS3TR-C" (at -11.43 12.7 0))
(property "Footprint" "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y" (at 0 0 0) (hide yes))
(property "Datasheet" "https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf" (at 0 0 0) (hide yes))
(property "Description" "LSM6DS3TR-C, I2C Mode 1, no external sensor hub" (at 0 0 0) (hide yes))
(property "ki_keywords" "Accelerometer Gyroscope MEMS" (at 0 0 0) (hide yes))
(property "ki_fp_filters" "LGA*3x2.5mm*P0.5mm*LayoutBorder3x4y*" (at 0 0 0) (hide yes))
(symbol "LSM6DS3TR-C_I2C_Mode1_0_1"
(rectangle (start -12.7 12.7) (end 12.7 -12.7) (stroke (width 0.254)) (fill (type background))))
(symbol "LSM6DS3TR-C_I2C_Mode1_1_1"
(pin input line (at -15.24 7.62 0) (length 2.54) (name "SDO/SA0") (number "1"))
(pin input line (at -15.24 5.08 0) (length 2.54) (name "SDX") (number "2"))
(pin input line (at -15.24 2.54 0) (length 2.54) (name "SCX") (number "3"))
(pin output line (at 15.24 7.62 180) (length 2.54) (name "INT1") (number "4"))
(pin power_in line (at 0 15.24 270) (length 2.54) (name "VDDIO") (number "5"))
(pin power_in line (at 0 -15.24 90) (length 2.54) (name "GND") (number "6"))
(pin passive line (at 0 -15.24 90) (length 2.54) (hide yes) (name "GND") (number "7"))
(pin power_in line (at 2.54 15.24 270) (length 2.54) (name "VDD") (number "8"))
(pin output line (at 15.24 5.08 180) (length 2.54) (name "INT2") (number "9"))
(pin no_connect line (at 12.7 -5.08 180) (length 3.81) (hide yes) (name "NC") (number "10"))
(pin no_connect line (at 12.7 -2.54 180) (length 3.81) (hide yes) (name "NC") (number "11"))
(pin input line (at -15.24 -7.62 0) (length 2.54) (name "CS") (number "12"))
(pin input line (at -15.24 -5.08 0) (length 2.54) (name "SCL") (number "13"))
(pin bidirectional line (at -15.24 -2.54 0) (length 2.54) (name "SDA") (number "14"))
))"""

_libcache = {}


def load_symbol(lib, name):
    """Return the parsed symbol, with `extends` flattened, renamed to lib:name."""
    path = KSYM + lib + '.kicad_symdir/' + name + '.kicad_sym'
    if not os.path.exists(path):
        path = KSYM + lib + '.kicad_sym'
    if path not in _libcache:
        _libcache[path] = parse(open(path).read())
    for node in _libcache[path]:
        if isinstance(node, list) and node[0] == 'symbol' and uq(node[1]) == name:
            ext = [c for c in node if isinstance(c, list) and c[0] == 'extends']
            if not ext:
                return node
            base_name = uq(ext[0][1])
            base = load_symbol(lib, base_name)
            own = {uq(c[1]): c for c in node if isinstance(c, list) and c[0] == 'property'}
            merged = ['symbol', q(name)]
            for c in base[2:]:
                if isinstance(c, list) and c[0] == 'property' and uq(c[1]) in own:
                    merged.append(own.pop(uq(c[1])))
                elif isinstance(c, list) and c[0] == 'symbol':
                    merged.append(['symbol', q(uq(c[1]).replace(base_name, name, 1))] + c[2:])
                else:
                    merged.append(c)
            merged.extend(own.values())
            return merged
    raise KeyError(lib + ':' + name)


def symbol_for(lib_id):
    lib, name = lib_id.split(':')
    if lib == NAME:
        node = parse(LOCAL_SYMBOLS[name])
    else:
        node = load_symbol(lib, name)
    return ['symbol', q(lib_id)] + node[2:]


def symbol_pins(node):
    """[(number, x, y, angle, hidden)] across all sub-units of unit 1."""
    out = []

    def walk(n):
        for c in n:
            if isinstance(c, list):
                if c[0] == 'pin':
                    at = [x for x in c if isinstance(x, list) and x[0] == 'at'][0]
                    num = [x for x in c if isinstance(x, list) and x[0] == 'number'][0]
                    out.append((uq(num[1]), float(at[1]), float(at[2]), int(float(at[3]))))
                elif c[0] == 'symbol':
                    walk(c)
    walk(node)
    return out


def prop(name, value, x, y, hide=False, size=1.27):
    h = ' (hide yes)' if hide else ''
    return '(property %s %s (at %.2f %.2f 0) (effects (font (size %.2f %.2f))%s))' % (q(name), q(value), x, y, size,
                                                                                     size, h)


def glabel(net, x, y, ang, key):
    just = 'right' if ang in (180, 270) else 'left'
    return ('(global_label %s (shape passive) (at %.2f %.2f %d) (fields_autoplaced yes) '
            '(effects (font (size 1.0 1.0)) (justify %s)) (uuid %s))' % (q(net), x, y, ang, just, q(uid('lbl', *key))))


# Schematic sheet: groups of parts laid out in boxes (title, refs, x, y, columns, cell w, cell h)
def groups():
    led = [p['ref'] for p in design.PARTS if re.match(r'D1\d\d$', p['ref'])]
    caps = [p['ref'] for p in design.PARTS if re.match(r'C1\d\d$', p['ref'])]
    return [
        ('USB-C input / ESD', ['J1', 'U1', 'D1', 'R1', 'R2', 'TP9'], 30, 40, 3, 55, 45),
        ('Charger and power path (BQ24074)', ['U2', 'C1', 'C2', 'C3', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8', 'R9'],
         215, 40, 4, 50, 35),
        ('Battery, protection, fuel gauge (DNP)', ['J2', 'J3', 'J4', 'J5', 'U3', 'Q1', 'R10', 'C4', 'R11', 'U11',
                                                   'C5', 'TP10'], 435, 40, 4, 50, 35),
        ('3V3 LDO', ['U4', 'C6', 'C7', 'TP7', 'TP8', 'TP12'], 30, 180, 3, 50, 30),
        ('LED supply switch / data buffer', ['Q2', 'Q3', 'R12', 'C8', 'R13', 'R14', 'R15', 'C9', 'C10', 'C11', 'U5',
                                             'C15', 'R19', 'R20', 'TP11'], 215, 180, 5, 40, 30),
        ('5 V boost option (DNP)', ['U12', 'L1', 'C12', 'C13', 'C14', 'R16', 'R17', 'R18'], 435, 180, 4, 45, 30),
        ('MCU ESP32-S3-MINI-1U', ['U6', 'C16', 'C17', 'R21', 'C18', 'R22', 'R23', 'R24', 'R25', 'C19', 'R26',
                                  'TP1', 'TP2', 'TP3', 'TP4', 'TP5'], 30, 290, 4, 55, 40),
        ('Sensors: mic, IMU, magnetometer, ALS', ['U7', 'C21', 'R30', 'U8', 'C22', 'C23', 'TP6', 'U9', 'C24', 'U10',
                                                  'C25'], 280, 290, 4, 50, 40),
        ('Button, NTC, FSR, touch, haptic', ['SW1', 'RT1', 'R27', 'C20', 'J6', 'J7', 'R28', 'J8', 'J9', 'Q4', 'D2',
                                             'R29', 'J10', 'J11'], 500, 290, 3, 45, 30),
        ('Expansion pads / mounting holes', ['J12', 'R31', 'R32', 'R33', 'R34', 'R35', 'H1', 'H2', 'H3', 'H4'],
         650, 40, 2, 50, 30),
        ('LED chain: outer 0-35, middle 36-59, inner 60-75', led, 30, 505, 16, 48, 28),
        ('LED decoupling', caps, 30, 660, 26, 28, 22),
    ]


def snap(v):
    return round(v / 1.27) * 1.27


def build():
    parts = {p['ref']: p for p in design.PARTS}
    libs, pinmap, body, placed = {}, {}, [], set()

    def lib(lib_id):
        if lib_id not in libs:
            libs[lib_id] = symbol_for(lib_id)
            pinmap[lib_id] = symbol_pins(libs[lib_id])
        return libs[lib_id]

    root = uid('sheet')

    def place(ref, value, lib_id, x, y, nets, fp, lcsc, dnp, power_flag=False):
        lib(lib_id)
        # Bare pads (including the J-series wire connections) are part of the PCB.
        board_feature = (lib_id in ('Mechanical:MountingHole', 'Connector:TestPoint')
                         or fp == 'light-ring:ExpPads_2x5_P2.0mm')
        out = ['(symbol (lib_id %s) (at %.2f %.2f 0) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board %s) '
               '(dnp %s) (uuid %s)' % (q(lib_id), x, y, 'no' if power_flag or board_feature else 'yes',
                                       'no' if power_flag else 'yes', 'yes' if dnp else 'no', q(uid('sym', ref)))]
        out.append(prop('Reference', ref, x, y - 6.35, hide=power_flag))
        out.append(prop('Value', value, x, y - 3.81, hide=power_flag or lib_id == 'Device:C' and ref[1] == '1'))
        out.append(prop('Footprint', fp, x, y, hide=True))
        if lcsc:
            out.append(prop('LCSC', lcsc, x, y, hide=True))
        seen_xy = {}
        numbers = set()
        for num, px, py, ang in pinmap[lib_id]:
            numbers.add(num)
            out.append('(pin %s (uuid %s))' % (q(num), q(uid('pin', ref, num))))
            sx, sy = x + px, y - py
            net = nets.get(num)
            key = (round(sx, 2), round(sy, 2))
            if key in seen_xy:
                assert seen_xy[key] == net, (ref, num, 'stacked pins on different nets')
                continue
            seen_xy[key] = net
            if net is None:
                body.append('(no_connect (at %.2f %.2f) (uuid %s))' % (sx, sy, q(uid('nc', ref, num))))
            else:
                body.append(glabel(net, sx, sy, (ang + 180) % 360, (ref, num)))
        missing = set(nets) - numbers
        assert not missing, (ref, 'nets on unknown pins', missing)
        out.append('(instances (project %s (path %s (reference %s) (unit 1)))))'
                   % (q(NAME), q('/' + root), q(ref)))
        body.append('\n'.join(out))

    for title, refs, gx, gy, cols, cw, ch in groups():
        body.append('(text %s (exclude_from_sim no) (at %.2f %.2f 0) (effects (font (size 2.5 2.5)) (justify left)) '
                    '(uuid %s))' % (q(title), snap(gx), snap(gy - 15), q(uid('title', title))))
        col = row = 0
        row_h = ch
        for ref in refs:
            p = parts[ref]
            big = ref in ('U6',)
            x, y = snap(gx + col * cw + 20), snap(gy + row * row_h + (25 if ref == 'U6' else 5))
            place(ref, p['value'], p['sym'], x, y, p['nets'], p['fp'], p['lcsc'], p['dnp'])
            placed.add(ref)
            col += 1
            if col >= cols or big:
                col, row = 0, row + (2 if big else 1)
    assert placed == set(parts), set(parts) - placed

    # nets fed only through passives or connectors need an explicit power flag for ERC
    for i, net in enumerate(['VBUS', 'GND', 'BATN', 'VLED', 'PROT_VCC']):
        place('#FLG%02d' % (i + 1), 'PWR_FLAG', 'power:PWR_FLAG', snap(40 + i * 25), snap(10), {'1': net}, '', '', False,
              power_flag=True)

    sch = ['(kicad_sch (version 20250114) (generator "light-ring-gen") (generator_version "1.0") (uuid %s) (paper "A1")'
           % q(root),
           '(title_block (title "light-ring main board") (date "2026") (rev "A") '
           '(comment 1 "Generated by hardware/scripts/gen_sch.py - edit design.py, not this file"))',
           '(lib_symbols %s)' % '\n'.join(dump(libs[k], 1) for k in sorted(libs))]
    sch += body
    sch.append('(sheet_instances (path "/" (page "1")))')
    sch.append(')')
    with open(os.path.join(HW, NAME + '.kicad_sch'), 'w') as f:
        f.write('\n'.join(sch) + '\n')


def write_libs():
    with open(os.path.join(HW, 'lib', NAME + '.kicad_sym'), 'w') as f:
        f.write('(kicad_symbol_lib (version 20241209) (generator "light-ring-gen")\n')
        f.write('\n'.join(LOCAL_SYMBOLS.values()))
        f.write('\n)\n')
    def table(kind, var, ext, mine, libs):
        rows = [(NAME, mine)]
        for n in sorted(libs - {NAME}):
            suffix = '.kicad_symdir' if ext == '.kicad_sym' and os.path.isdir(KSYM + n + '.kicad_symdir') else ext
            rows.append((n, '${%s}/%s%s' % (var, n, suffix)))
        with open(os.path.join(HW, kind.replace('_lib_table', '-lib-table')), 'w') as f:
            f.write('(%s (version 7)\n' % kind)
            for n, uri in rows:
                f.write(' (lib (name "%s") (type "KiCad") (uri "%s") (options "") (descr ""))\n' % (n, uri))
            f.write(')\n')

    syms = {p['sym'].split(':')[0] for p in design.PARTS} | {'power'}
    fps = {p['fp'].split(':')[0] for p in design.PARTS}
    table('sym_lib_table', 'KICAD10_SYMBOL_DIR', '.kicad_sym', '${KIPRJMOD}/lib/light-ring.kicad_sym', syms)
    table('fp_lib_table', 'KICAD10_FOOTPRINT_DIR', '.pretty', '${KIPRJMOD}/lib/light-ring.pretty', fps)


def netclass(name, track, clearance, via=0.5, drill=0.3):
    return dict(name=name, track_width=track, clearance=clearance, via_diameter=via, via_drill=drill,
                diff_pair_gap=0.15, diff_pair_width=0.15, microvia_diameter=0.3, microvia_drill=0.1,
                bus_width=12, wire_width=6, line_style=0, pcb_color='rgba(0, 0, 0, 0.000)',
                schematic_color='rgba(0, 0, 0, 0.000)', priority=2147483647 if name == 'Default' else 0)


def write_project():
    power = ['VBUS', 'VSYS', 'VBAT', 'VLED', 'VLED_SW', 'BATN', 'PROT_D', 'V5', 'BOOST_SW']
    pro = {
        'meta': {'filename': NAME + '.kicad_pro', 'version': 3},
        'board': {'design_settings': {
            'rules': {'min_clearance': 0.127, 'min_track_width': 0.127, 'min_via_diameter': 0.45,
                      'min_via_annular_width': 0.075, 'min_through_hole_diameter': 0.2,
                      'min_copper_edge_clearance': 0.2, 'min_hole_clearance': 0.2, 'min_hole_to_hole': 0.25},
            'rule_severities': {'silk_overlap': 'ignore', 'silk_over_copper': 'ignore', 'silk_edge_clearance': 'ignore',
                                'lib_footprint_issues': 'ignore', 'lib_footprint_mismatch': 'ignore'},
        }},
        'net_settings': {
            'meta': {'version': 4},
            'classes': [netclass('Default', 0.15, 0.127), netclass('Power', 0.4, 0.127, 0.6, 0.3),
                        netclass('Rail', 0.3, 0.127)],
            'netclass_patterns': [{'netclass': 'Power', 'pattern': n} for n in power]
            + [{'netclass': 'Rail', 'pattern': '+3V3'}],
        },
        'sheets': [[uid('sheet'), 'Root']],
    }
    with open(os.path.join(HW, NAME + '.kicad_pro'), 'w') as f:
        json.dump(pro, f, indent=2)


if __name__ == '__main__':
    os.makedirs(os.path.join(HW, 'lib'), exist_ok=True)
    write_libs()
    write_project()
    build()
    print('parts:', len(design.PARTS))
