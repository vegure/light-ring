#!/bin/sh
# Export documentation and manufacturing files into hardware/fab/.
set -e
cd "$(dirname "$0")"
K=${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
SCH=light-ring.kicad_sch
PCB=light-ring.kicad_pcb
rm -rf fab
mkdir -p fab/gerbers

$K sch erc --severity-all -o fab/erc.rpt $SCH
$K pcb drc --severity-all --schematic-parity -o fab/drc.rpt $PCB
$K sch export pdf -o fab/schematic.pdf $SCH
$K sch export bom --fields 'Reference,Value,Footprint,${QUANTITY},LCSC,${DNP}' \
    --labels 'Designator,Value,Footprint,Qty,LCSC,DNP' \
    --group-by 'Value,Footprint,LCSC,${DNP}' --ref-range-delimiter '' -o fab/bom.csv $SCH
$K pcb export gerbers -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
    -o fab/gerbers/ $PCB
$K pcb export drill --generate-map --map-format gerberx2 -o fab/gerbers/ $PCB
$K pcb export pos --format csv --units mm --side both --exclude-dnp -o fab/positions.csv $PCB
$K pcb export step --force --subst-models -o fab/light-ring.step $PCB
$K pcb render --side top -o fab/render-top.png $PCB
$K pcb render --side bottom -o fab/render-bottom.png $PCB
(cd fab/gerbers && zip -q -X ../light-ring-gerbers.zip ./*)
