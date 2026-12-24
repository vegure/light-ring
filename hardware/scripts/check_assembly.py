"""Cross-check KiCad BOM and placement CSVs before packaging the board."""
import csv
from pathlib import Path
import sys


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, strict=True))


def expand_bom(rows, name):
    parts = {}
    for row in rows:
        refs = [r.strip() for r in row['Designator'].split(',')]
        if len(refs) != int(row['Qty']):
            raise ValueError(f"{name} quantity mismatch for {row['Designator']}")
        for ref in refs:
            if not ref or ref in parts:
                raise ValueError(f'{name} empty or duplicate reference {ref!r}')
            parts[ref] = row
    return parts


def check(folder):
    full = expand_bom(read_csv(folder / 'bom.csv'), 'bom.csv')
    rows = read_csv(folder / 'bom-assembly.csv')
    fitted = expand_bom(rows, 'bom-assembly.csv')
    # KiCad localizes the DNP marker. Only an empty field denotes a fitted part.
    expected = {ref: row for ref, row in full.items() if not row['DNP'].strip()}
    if 'J1' not in fitted or full.keys() & {f'J{i}' for i in range(2, 13)}:
        raise ValueError('BOM must include J1 and exclude the bare J2–J12 pads')
    if fitted.keys() != expected.keys():
        raise ValueError(f'BOM reference mismatch {sorted(fitted.keys() ^ expected.keys())}')

    placed = {}
    for row in read_csv(folder / 'positions.csv'):
        ref = row['Ref'].strip()
        if not ref or ref in placed:
            raise ValueError(f'positions.csv empty or duplicate reference {ref!r}')
        placed[ref] = (row['Val'], row['Package'])
    if fitted.keys() != placed.keys():
        raise ValueError(f'Placement reference mismatch {sorted(fitted.keys() ^ placed.keys())}')
    for ref, row in fitted.items():
        for field in ('Value', 'Footprint', 'LCSC', 'DNP'):
            if row[field] != expected[ref][field]:
                raise ValueError(f'{ref} {field} differs between BOMs')
        if placed[ref] != (row['Value'], row['Footprint'].split(':')[-1]):
            raise ValueError(f'{ref} placement value or package differs from BOM')

    missing = [row for row in rows if not row['LCSC'].strip()]
    with (folder / 'bom-unassigned.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(missing)
    count = sum(int(row['Qty']) for row in missing)
    print(f'{len(fitted)} placements matched, {len(full) - len(fitted)} DNP, '
          f'{len(missing)} groups ({count} parts) missing LCSC codes in bom-unassigned.csv')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: check_assembly.py OUTPUT_DIRECTORY')
    try:
        check(Path(sys.argv[1]))
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        sys.exit(f'Assembly check failed: {exc}')
