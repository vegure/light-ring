#!/bin/sh
# Usage: sh hardware/export.sh [empty-output-directory]
set -eu
if [ "$#" -gt 1 ]; then
    echo "Usage: sh $0 [empty-output-directory]" >&2
    exit 2
fi
here=$(CDPATH= cd "$(dirname "$0")" && pwd)
out=${1:-"$here/fab"}
case "$out" in
    /*) ;;
    *) out="$PWD/$out" ;;
esac
mkdir -p "$out"
contents=$(ls -Aq "$out")
if [ -n "$contents" ]; then
    echo "Output directory $out is not empty. Choose a new directory." >&2
    exit 2
fi

K=${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
SCH="$here/light-ring.kicad_sch"
PCB="$here/light-ring.kicad_pcb"

# Fail before manufacturing export on any reported violation or pin mismatch.
"$K" sch erc --severity-all --exit-code-violations -o "$out/erc.rpt" "$SCH"
"$K" pcb drc --severity-all --exit-code-violations --all-track-errors --schematic-parity \
    --refill-zones -o "$out/drc.rpt" "$PCB"
"$K" sch export netlist -o "$out/light-ring.net" "$SCH"
python3 -B "$here/scripts/check_netlist.py" "$out/light-ring.net"

export_bom() {
    "$K" sch export bom --fields 'Reference,Value,Footprint,${QUANTITY},LCSC,${DNP}' \
        --labels 'Designator,Value,Footprint,Qty,LCSC,DNP' \
        --group-by 'Value,Footprint,LCSC,${DNP}' --ref-range-delimiter '' "$@" "$SCH"
}

"$K" sch export pdf -o "$out/schematic.pdf" "$SCH"
export_bom -o "$out/bom.csv"
export_bom --exclude-dnp -o "$out/bom-assembly.csv"
"$K" pcb export pos --format csv --units mm --side both --exclude-dnp -o "$out/positions.csv" "$PCB"
python3 -B "$here/scripts/check_assembly.py" "$out"

layers=F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts
mkdir "$out/gerbers"
"$K" pcb export gerbers -l "$layers" --no-protel-ext --subtract-soldermask --check-zones \
    -o "$out/gerbers/" "$PCB"
"$K" pcb export drill --excellon-separate-th --generate-map --map-format gerberx2 \
    -o "$out/gerbers/" "$PCB"
"$K" pcb export step --subst-models -o "$out/light-ring.step" "$PCB"
"$K" pcb render --side top -o "$out/render-top.png" "$PCB"
"$K" pcb render --side bottom -o "$out/render-bottom.png" "$PCB"

# Package only production layers and the two drill files, never maps or the job file.
cd "$out/gerbers"
set -- light-ring-PTH.drl light-ring-NPTH.drl
for layer in $(printf '%s' "$layers" | tr '.,' '_ '); do
    set -- "$@" "light-ring-$layer.gbr"
done
zip -q -X -MM ../light-ring-gerbers.zip "$@"
