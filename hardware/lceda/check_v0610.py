#!/usr/bin/env python3
"""只读核对 v0.6.10 嘉立创源文件及 pins.csv。不能代替专业版 ERC、DRC 和实物确认。"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

PROJECT = 'LightRing-v0.6.10'
RENAME = {'FSR_BIAS': 'RT2_BIAS', 'FSR_ADC': 'RT2_ADC'}
RT = {('RT2', '1'): 'RT2_BIAS', ('RT2', '2'): 'RT2_ADC'}
HOLES = {'H1': 2.2, 'H2': 2.2, 'H3': 2.2, 'H4': 2.2, 'J1': .65, 'U7': .50}
DNP = set('C5 C25 C30 C31 D2 Q4 R5 U10 U11'.split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def insert(table, key, value):
    require(key not in table, f'重复记录 {key}')
    table[key] = value


def only(items, where):
    values = list(items)
    require(len(values) == 1, f'{where} 应有一项，实际 {len(values)}')
    return values[0]


def load(path):
    """按 DOCHEAD 切分；相同的图元 ID 可以在不同文档中重复。"""
    docs = defaultdict(dict)
    text = path.read_text(encoding='utf-8-sig')
    require('FSR' not in text, f'{path.name} 残留 FSR')
    doc = None
    for line in text.split('|\n'):
        if not line:
            continue
        header, raw = line.split('||', 1)
        if not raw:  # 已删除图元的占位记录
            continue
        h, item = json.loads(header), json.loads(raw)
        kind = h['type']
        if kind == 'DOCHEAD':
            doc = defaultdict(dict)
            insert(docs[item['docType']], item['uuid'], doc)
        elif kind == 'ATTR':
            insert(doc['attrs'].setdefault(item['parentId'], {}), item['key'], item['value'])
        elif kind in {'COMPONENT', 'META', 'INSTANCE_ATTR', 'PIN', 'WIRE', 'PAD', 'PAD_NET',
                      'LINE', 'ARC', 'VIA', 'STRING', 'LAYER', 'LAYER_PHYS'}:
            insert(doc[kind], h['id'], item)
    return docs


def expected(path):
    nets, counts = {}, Counter()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            key = row['Reference'], row['Pin']
            name = row['KiCadNet']
            require(row['NoConnect'] in ('False', 'True'), f'{key} NC 状态不明')
            insert(nets, key, '' if row['NoConnect'] == 'True' else RENAME.get(name, name))
            counts[key] = int(row['PhysicalPads'])
    require((len(nets), sum(counts.values()), sum(not n for n in nets.values())) ==
            (870, 883, 24), '基线引脚数、焊盘数或 NC 数异常')
    return nets, counts


def connected(edges, where):
    """本工程的电气分支均在导线端点分段。检查单组内是否存在断开的片段。"""
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    require(adj, f'{where} 缺少线段')
    seen, todo = set(), [next(iter(adj))]
    while todo:
        node = todo.pop()
        if node not in seen:
            seen.add(node)
            todo.extend(adj[node] - seen)
    require(len(seen) == len(adj), f'{where} 存在断线')
    return seen


def sch_wires(page):
    by_group, at = defaultdict(list), defaultdict(set)
    for line in page['LINE'].values():
        pair = [tuple(round(line[end + axis], 5) for axis in 'XY') for end in ('start', 'end')]
        by_group[line['lineGroup']].append(pair)
    require(by_group.keys() == page['WIRE'].keys(), '原理图导线组与线段不匹配')
    for group, edges in by_group.items():
        for point in connected(edges, group):
            at[point].add(group)
    return at


def symbol_pins(symbol, component):
    angle = math.radians(component['rotation'])
    c, s = math.cos(angle), math.sin(angle)
    for pin_id, pin in symbol['PIN'].items():
        x = pin['x'] * c - pin['y'] * s
        y = pin['x'] * s + pin['y'] * c
        point = (round(component['x'] + (-x if component['isMirror'] else x), 5),
                 round(component['y'] + y, 5))
        yield pin_id, symbol['attrs'][pin_id], point


def sheets(project):
    """首页层次符号的端口名映射到实际导线名，例如 MIC_WS → I2S_WS。"""
    base = project / 'sch'
    root = load(base / 'light-ring/light-ring.esch2')
    page = only(root['SCH_PAGE'].values(), '首页')
    at = sch_wires(page)
    blocks = {}
    for cid, comp in page['COMPONENT'].items():
        a = page['attrs'][cid]
        if not (a.get('Designator') or '').startswith('CBB'):
            continue
        rename = {}
        for _, pin, xy in symbol_pins(root['SYMBOL'][a['Symbol']], comp):
            group = only(at[xy], f"首页 {a['Name']} {xy}")
            port = pin['Pin Name']
            insert(rename, port, page['attrs'].get(group, {}).get('NET', port))
        insert(blocks, a['Name'], (cid, rename))
    files = list(base.glob('*/*.esch2'))
    require(len(files) == 10 and len(blocks) == len(root['INSTANCE']) == 9, '应有首页及九个子页')
    for path in sorted(files):
        if path.stem == 'light-ring':
            continue
        cid, rename = blocks.pop(path.stem)
        docs = load(path)
        uid, page = only(docs['SCH_PAGE'].items(), path.stem)
        instance = only((d for k, d in root['INSTANCE'].items()
                         if k.endswith(f'~{cid}_${uid}')), path.stem)
        yield path.stem, docs, page, instance['INSTANCE_ATTR'], rename
    require(not blocks, '首页存在未找到的子页')


def schematic(project, nets):
    parts, actual, groups, labels = {}, {}, {}, set()
    for title, docs, page, instances, rename in sheets(project):
        at = sch_wires(page)
        attrs = page['attrs']
        for cid, comp in page['COMPONENT'].items():
            a = attrs[cid].copy()
            ref = a.get('Designator') or ''
            if not ref or ref.startswith('#'):
                if a.get('Name') in RT.values():
                    group = only(at[round(comp['x'], 5), round(comp['y'], 5)], f'{title} {cid} 标签')
                    dev = docs['DEVICE'][a['Device']]['META']['META']['attributes']
                    require(attrs[group]['NET'] == a['Name'] == dev['Name']
                            and dev['Symbol'] == a['Symbol'], f'{title} {cid} 标签不符')
                    labels.add((title, group))
                continue
            require(instances[cid] == {'Designator': ref}, f'{ref} 首页实例不匹配')
            require(a['Unique ID'] == comp['attrs']['Unique ID'], f'{ref} 原理图 ID 不匹配')
            device = docs['DEVICE'][a['Device']]['META']['META']['attributes']
            require(device['Symbol'] == a['Symbol'], f'{ref} 符号不匹配')
            a['Footprint'] = a.get('Footprint') or device['Footprint']
            fp = docs['FOOTPRINT'][a['Footprint']]
            require('META' in fp, f'{ref} 缺少封装')
            if ref == 'RT2':
                spec = {'Manufacturer': 'SEMITEC', 'Manufacturer Part': '104NT-4-R025H42G',
                        'Add into BOM': 'yes', 'Convert to PCB': 'no', 'Value': '100k B4267'}
                for key, value in spec.items():
                    require(device[key] == a[key] == value, f'RT2 {key} 不符')
                require(title == 'light-ring-sensors' and a.get('DNP') != 'yes'
                        and device['Footprint'] == a['Footprint']
                        and sorted(p['num'] for p in fp['PAD'].values()) == ['1', '2'],
                        'RT2 手装器件配置不符')
            insert(parts, ref, (title, a))
            for pid, pin, pos in symbol_pins(docs['SYMBOL'][a['Symbol']], comp):
                key = ref, pin['Pin Number']
                nc = attrs.get(f'{cid}-{pid}', {}).get('NO_CONNECT') == 'yes'
                if nc:
                    require(not at[pos], f'{key} NC 上存在导线')
                    net = ''
                else:
                    group = only(at[pos], f'{key} 原理图端点 {pos}')
                    name = attrs[group]['NET']
                    net = rename.get(name, name)
                    groups[key] = title, group
                require(net == nets[key], f'{key} 原理图 {net!r} 应为 {nets[key]!r}')
                insert(actual, key, net)
    require(actual == nets, f'原理图缺脚 {nets.keys() - actual.keys()}')
    required = {groups[key] for key in [('R43', '2'), ('J6', '1'), ('J7', '1'), ('U6', '9')]}
    require(labels == required and len(labels) == 4, 'RT2 跨页或分支标签异常')
    require(parts['R43'][1]['Value'] == '18k 1%' and parts['R28'][1]['Value'] == '10k',
            'RT2 分压电阻不符')
    for i, ref in [('1', 'J6'), ('2', 'J7')]:
        require(groups['RT2', i] == groups[ref, '1'], f'RT2.{i} 未直接接到 {ref}')
    return parts


def board_config(board):
    layers = {json.loads(k)[1]: v['layerType'] for k, v in board['LAYER'].items() if v['use']}
    copper = {k: v for k, v in layers.items() if v in {'TOP', 'BOTTOM', 'SIGNAL', 'PLANE'}}
    require(copper == {1: 'TOP', 15: 'SIGNAL', 16: 'SIGNAL', 2: 'BOTTOM'}, 'PCB 不是目标四层')
    stack = sorted((v['zIndex'], json.loads(k)[1], v['material']) for k, v in board['LAYER_PHYS'].items())
    require([k for z, k, _ in stack if 4 <= z <= 10] == [1, 361, 15, 362, 16, 363, 2]
            and [m for _, _, m in stack if m] == ['3313', 'FR4', '3313'], '四层叠构不符')
    mark = only((v for v in board['STRING'].values() if v['text'] == 'RT2'), 'RT2 丝印')
    require(layers[mark['layerId']] == 'BOT_SILK' and not mark['mirror']
            and math.dist((mark['x']*.0254, mark['y']*.0254), (76.7, -116.42)) < .15,
            'RT2 丝印方向或位置不符')
    require(not board['PAD'], 'PCB 存在独立焊盘')


def pcb_routes(board, sites):
    """仅检查 RT2 两条网络的线端、跨层过孔和目标焊盘。此板这几颗均为背面 0°。"""
    for net in RT.values():
        edges = []
        for line in board['LINE'].values():
            if line['netName'] == net:
                edges.append([(line['layerId'], round(line[p+'X'], 4), round(line[p+'Y'], 4))
                              for p in ('start', 'end')])
        for via in board['VIA'].values():
            if via['netName'] == net:
                xy = round(via['centerX'], 4), round(via['centerY'], 4)
                edges.extend([((1, *xy), (layer, *xy)) for layer in (2, 15, 16)])
        points = connected(edges, net)
        for ref, xy in sites[net]:
            require(any(layer == 2 and math.dist(xy, (x, y))*.0254 < .05
                        for layer, x, y in points), f'{ref} 的 {net} 未到焊盘')


def pcb(project, parts, nets, counts):
    docs = load(only((project / 'pcb').glob('*.epcb2'), '板文件'))
    board = only(docs['PCB'].values(), 'PCB')
    board_config(board)
    parts.pop('RT2')
    require(len(parts) == len(board['COMPONENT']) == 290, 'PCB 应有 290 个位置')
    ids, dnp, pads, sites = set(), set(), {}, defaultdict(list)
    holes, actual = Counter(), Counter()
    for cid, comp in board['COMPONENT'].items():
        a = board['attrs'][cid]
        ref = a['Designator']
        title, sch = parts.pop(ref)
        uid = comp['attrs']['Unique ID']
        require(uid == sch['Unique ID'] and uid not in ids and comp['attrs']['Reuse Block'] == title,
                f'{ref} 页或唯一 ID 不符')
        ids.add(uid)
        dev = docs['DEVICE'][a['Device']]['META']['META']['attributes']
        require(dev['Symbol'] == sch['Symbol'] in docs['SYMBOL'], f'{ref} 板端器件绑定不符')
        for key in ('Device', 'Footprint', 'Name', 'Value', 'Manufacturer', 'Manufacturer Part',
                    'LCSC', 'Add into BOM', 'DNP'):
            require(a.get(key) == sch.get(key), f'{ref} 图板 {key} 不同')
        if a.get('DNP') == 'yes':
            dnp.add(ref)
        if ref in ('J6', 'J7'):
            require(a['DNP'] == a['Add into BOM'] == 'no'
                    and a['Value'] == ('RT2_1' if ref == 'J6' else 'RT2_2'), f'{ref} 手焊信息不符')
        for pid, pad in docs['FOOTPRINT'][a['Footprint']]['PAD'].items():
            num = pad['num']
            if not num:
                require(not pad['plated'] and abs(pad['hole']['width']*.0254 - HOLES[ref]) < .001,
                        f'{ref} 非镀孔不符')
                holes[ref] += 1
            else:
                actual[ref, num] += 1
            net = nets[ref, num] if num else ''
            insert(pads, (cid, num, pid), (ref, net))
            if net in RT.values():
                require(comp['layerId'] == 2 and comp['angle'] == 0, f'{ref} 位置方向改变')
                xy = comp['x'] + pad['centerX'], comp['y'] - pad['centerY']
                sites[net].append((ref, xy))
    require(actual == counts and holes == Counter('H1 H2 H3 H4 J1 J1 U7'.split()), '实体焊盘或机械孔不符')
    require(dnp == DNP and sum(a.get('Add into BOM') == 'yes' for a in board['attrs'].values()) == 250,
            'DNP 或板上 BOM 数量不符')
    for key, obj in board['PAD_NET'].items():
        kind, cid, num, pid = json.loads(key)
        ref, expected_net = pads.pop((cid, num, pid))
        require(kind == 'PAD_NET' and obj['padNet'] == expected_net,
                f"{ref}.{num} PCB {obj['padNet']!r} 应为 {expected_net!r}")
    require(not pads, f'焊盘缺少绑定 {list(pads)[:3]}')
    routed = {v['netName'] for k in ('LINE', 'VIA', 'ARC') for v in board[k].values()}
    require(routed <= set(nets.values()) - {''}, 'PCB 走线出现无效网络')
    pcb_routes(board, sites)


def check(base):
    project = base / PROJECT
    info = json.loads((project / (PROJECT + '.eprj3')).read_text(encoding='utf-8'))
    require(info['name'] == PROJECT, '工程名不符')
    nets, counts = expected(base / 'baseline/pins.csv')
    parts = schematic(project, {**nets, **RT})
    pcb(project, parts, nets, counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path, nargs='?', default=Path(__file__).resolve().parent,
                        help='包含工程及 baseline 的目录，默认脚本所在目录')
    try:
        check(parser.parse_args().base)
    except (OSError, KeyError, TypeError, ValueError, IndexError) as error:
        parser.exit(1, f'核对失败（缺失键或约束不符） {error}\n')
    print('通过  10 页 / 872 脚，四层板 290 位 / 870 脚（含 24 NC）/ 883 编号焊盘 + 7 NPTH。')
    print('RT2 原理图 BOM 与手装、J6/J7 网络和背面丝印通过。仍须在专业版执行 ERC 和 DRC。')
