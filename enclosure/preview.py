# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh", "numpy<2.3", "scipy"]
# ///
"""渲染预览图到 enclosure/preview/。先运行 coupons.py，再运行：uv run enclosure/preview.py"""

import tempfile
from pathlib import Path

import cadquery as cq
import vtkmodules.all as vtk
import coupons as c

HERE = Path(__file__).parent
BLUE, ORANGE, GREY = (0.45, 0.65, 0.85), (0.95, 0.6, 0.2), (0.35, 0.35, 0.4)


def actor(path, color, offset=(0, 0, 0)):
    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(path))
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(reader.GetOutputPort())
    normals.SetFeatureAngle(30)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    a = vtk.vtkActor()
    a.SetMapper(mapper)
    a.SetPosition(*offset)
    a.GetProperty().SetColor(*color)
    return a


def label(text, pos, size=20):
    t = vtk.vtkBillboardTextActor3D()
    t.SetInput(text)
    t.SetPosition(*pos)
    p = t.GetTextProperty()
    p.SetFontSize(size)
    p.SetColor(0, 0, 0)
    p.SetJustificationToCentered()
    return t


def render(name, actors, direction, up=(0, 0, 1), size=(1600, 1000), zoom=1.3):
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    for a in actors:
        ren.AddActor(a)
    cam = ren.GetActiveCamera()
    cam.ParallelProjectionOn()
    cam.SetPosition(*direction)
    cam.SetFocalPoint(0, 0, 0)
    cam.SetViewUp(*up)
    ren.ResetCamera()
    cam.Zoom(zoom)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetSize(*size)
    win.AddRenderer(ren)
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(HERE / "preview" / f"{name}.png"))
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()


def parts_overview(name, rows, dx, dy):
    actors = []
    for j, row in enumerate(rows):
        for i, path in enumerate(row):
            x = (i - (len(row) - 1) / 2) * dx
            y = ((len(rows) - 1) / 2 - j) * dy
            actors.append(actor(path, BLUE, (x, y, 0)))
            actors.append(label(path.stem, (x, y - dy * 0.45, 8), 18))
    render(name, actors, (0, -250, 300), up=(0, 0, 1))


def section(name, parts, tmp):
    """沿 y=0 剖开后从正侧面看。"""
    actors = []
    slab = c.box(200, 0.02, 100, z0=-50)
    for i, (part, color) in enumerate(parts):
        path = Path(tmp) / f"{name}{i}.stl"
        cq.exporters.export(part.intersect(slab), str(path), tolerance=0.01)
        actors.append(actor(path, color))
        actors[-1].GetProperty().LightingOff()
    render(name, actors, (0, -300, 0), size=(1600, 600))


def main():
    (HERE / "preview").mkdir(exist_ok=True)
    stl = HERE / "stl"
    d, b = stl / "diffuser", stl / "button"
    parts_overview("diffuser_parts", [[d / "base.stl"], sorted(d.glob("spacer*.stl")), sorted(d.glob("plate*.stl"))], 85, 45)
    parts_overview("button_parts", [[b / "base.stl"], sorted(b.glob("cover*.stl")), sorted(b.glob("cap*.stl"))], 44, 50)

    strip = c.box(c.SLOT_L + 30, c.STRIP_W, c.STRIP_PCB_T, z0=-c.STRIP_PCB_T - c.STRIP_LED_H)
    for k in range(-4, 4):
        strip = strip.union(c.box(2.0, 2.0, c.STRIP_LED_H, cx=(k + 0.5) * 6.25, z0=-c.STRIP_LED_H))
    with tempfile.TemporaryDirectory() as tmp:
        section("diffuser_section", [
            (c.diffuser_base(), GREY),
            (strip, ORANGE),
            (c.diffuser_spacer(5.0), (0.6, 0.6, 0.6)),
            (c.diffuser_plate(1.5).translate((0, 0, 5.0)), BLUE),
        ], tmp)
        section("button_section", [
            (c.button_base(), GREY),
            (c.switch_dummy(), ORANGE),
            (c.button_cover(0.3), BLUE),
            (c.button_cap(0.0, 3), (0.4, 0.75, 0.45)),
        ], tmp)


if __name__ == "__main__":
    main()
