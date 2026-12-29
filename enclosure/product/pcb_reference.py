"""Read the mechanical board datum without relying on a live KiCad checkout."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "hardware/lceda/baseline/LightRing-v0.6-KiCad.zip"
# This path is the historical key in the locked manifests, not a file to open.
PCB_KEY = "hardware/light-ring.kicad_pcb"
PCB_SHA256 = "eaf132db668208e9ce3ed95cf598a19e68ff29f5caf6f923bf85ad3267663492"


def reference_pcb():
    """Verify the exact member used by CAD before parsing its geometry."""
    with ZipFile(ARCHIVE) as archive:
        data = archive.read("light-ring.kicad_pcb")
    if sha256(data).hexdigest() != PCB_SHA256:
        raise ValueError(f"Mechanical PCB reference mismatch in {ARCHIVE.name}")
    return data


def source_sha256(name):
    """Resolve the historic PCB key and the three production files consistently."""
    data = reference_pcb() if name == PCB_KEY else (ROOT / name).read_bytes()
    return sha256(data).hexdigest()
