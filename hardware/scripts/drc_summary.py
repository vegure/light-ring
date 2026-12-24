"""Print a KiCad DRC report as one line per violation, in design coordinates (mm, y up)."""
import collections
import re
import sys

text = open(sys.argv[1]).read()
skip = set(sys.argv[2:])
count = collections.Counter()
for block in re.split(r'\n(?=\[)', text):
    m = re.match(r'\[(\w+)\]', block)
    if not m:
        continue
    count[m[1]] += 1
    if m[1] in skip:
        continue
    lines = block.strip().split('\n')
    items = [re.sub(r'^\s*@\(([\d.]+) mm, ([\d.]+) mm\): ',
                    lambda g: '(%.1f,%.1f) ' % (float(g[1]) - 100, 100 - float(g[2])), x)
             for x in lines[1:] if '@(' in x]
    print(m[1], '|', ' | '.join(items))
print(dict(count))
