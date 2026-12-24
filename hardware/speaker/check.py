"""Check the MAX98357A board and J12 wiring against host and firmware (KiCad 10)."""

import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CLI = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli") or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
PINS = {
    "LRCLK": "J1.1 U1.14",
    "BCLK": "J1.2 U1.16",
    "DIN": "J1.3 U1.1",
    "EN": "J1.4 R2.1",
    "SD_MODE": "R2.2 R3.1 U1.4",
    "GAIN": "R1.1 U1.2",
    "GND": "J1.5 R3.2 C1.2 C2.2 U1.3 U1.11 U1.15 U1.17",
    "VSYS": "J1.6 R1.2 C1.1 C2.1 U1.7 U1.8",
    "OUTN": "J2.1 U1.10",
    "OUTP": "J2.2 U1.9",
}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def netlist(sch, out):
    xml = out / (sch.stem + ".xml")
    subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch], check=True)
    tree = ET.parse(xml)
    nets = {}
    for net in tree.findall("./nets/net"):
        for node in net.findall("node"):
            pin = node.get("ref") + "." + node.get("pin")
            nets[pin] = net.get("name").lstrip("/")
    values = {c.get("ref"): c.findtext("value") for c in tree.findall("./components/comp")}
    return nets, values


def verify(out):
    sch = HERE / "speaker.kicad_sch"
    flags = ["--severity-all", "--exit-code-violations"]
    subprocess.run([CLI, "sch", "erc", *flags, "-o", out / "erc.rpt", sch], check=True)
    subprocess.run([CLI, "pcb", "drc", *flags, "--all-track-errors", "--schematic-parity",
                    "--refill-zones", "-o", out / "drc.rpt", HERE / "speaker.kicad_pcb"], check=True)
    amp, parts = netlist(sch, out)
    expected = {pin: name for name, group in PINS.items() for pin in group.split()}
    for pin in (5, 6, 12, 13):
        expected[f"U1.{pin}"] = f"unconnected-(U1-NC-Pad{pin})"
    require(amp == expected, f"Unexpected speaker pin(s): {amp.items() ^ expected.items()}")
    with (HERE / "bom.csv").open(newline="") as f:
        bom = {row["Designator"]: row["Value"] for row in csv.DictReader(f)}
    require(bom == {k: v for k, v in parts.items() if k not in {"J1", "J2"}}, "Check speaker BOM")

    host, host_values = netlist(HERE.parent / "light-ring.kicad_sch", out)
    board_h = (HERE.parents[1] / "firmware/main/board.h").read_text()
    for j12, gpio, mcu_pad, resistor, function in [
        (5, 36, 32, "R31", "BCLK"), (6, 37, 33, "R32", "WS"),
        (7, 38, 34, "R33", "DOUT"), (8, 47, 27, "R34", "SD"),
    ]:
        require(host[f"J12.{j12}"] == host[resistor + ".2"] == f"EXP{gpio}" and
                host[f"U6.{mcu_pad}"] == host[resistor + ".1"] == f"EXP{gpio}_M" and
                host_values[resistor] == "100", f"Check host J12.{j12} / {resistor}")
        require(re.search(rf"^#define\s+PIN_SPK_{function}\s+GPIO_NUM_{gpio}\b", board_h, re.M),
                f"Check firmware GPIO for {function}")
    require(host["J12.2"] == "GND" and host["J12.10"] == "VSYS", "Check J12 supply")
    print(f"OK: {len(amp)} speaker pins, {len(bom)} fitted components, host J12 and firmware GPIOs")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
