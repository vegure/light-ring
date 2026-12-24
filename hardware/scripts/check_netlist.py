"""Compare the netlist KiCad extracts from the schematic with design.py, pin by pin.

Usage: kicad-cli sch export netlist -o X.net light-ring.kicad_sch && python3 scripts/check_netlist.py X.net
"""
import sys

import design
from gen_sch import parse, uq


def children(node, tag):
    return [c for c in node if isinstance(c, list) and c[0] == tag]


def main(path):
    tree = parse(open(path).read())
    got = {}
    for net in children(children(tree, 'nets')[0], 'net'):
        name = uq(children(net, 'name')[0][1]).lstrip('/')
        for node in children(net, 'node'):
            got[(uq(children(node, 'ref')[0][1]), uq(children(node, 'pin')[0][1]))] = name
    errors = 0
    want = {(p['ref'], pin): net for p in design.PARTS for pin, net in p['nets'].items() if net}
    for key, net in want.items():
        if got.get(key) != net:
            errors += 1
            print('mismatch', key, 'want', net, 'got', got.get(key))
    for key, net in got.items():
        if key not in want and not net.startswith('unconnected-'):
            errors += 1
            print('unexpected', key, net)
    print('%d pins checked, %d errors' % (len(want), errors))
    return errors


if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1]) else 0)
