[简体中文](README.md) | **English** | [日本語](README.ja.md)

# EyeDecal Designer

A Windows desktop tool for drawing waterslide eye decals for figures: put character art and figure photos under the artboard as reference images, trace the eyes with an Illustrator-style pen,
colour them with fills, gradients and strokes, then export at real size (mm) to PNG / PDF / SVG / Illustrator .ai for printing decals.

> **Interface language:** Simplified Chinese / English / Japanese (since v2.5). It follows the system language by default; switch it under **View → Language** (remembered). Tool names follow the English Illustrator (Pen Tool, Direct Selection Tool…).

![screenshot](docs/screenshot.en.png)

## Features

- **Multiple reference images + comparison window**: import character art and figure photos together and trace over them under the artboard; keep another one in the comparison window for side-by-side checks, and flip it horizontally for the other eye
- **Pen first**: click for corner points, drag for curves, Alt to break handles, Shift for 45°; click a segment to add an anchor, click an anchor to delete it, click an end point to continue drawing; the cursor shows what the next click will do
- **Direct selection**: drag several selected anchors together, drag handles, double-click to toggle corner/smooth points
- **Free transform box** (like Photoshop): drag edges/corners to scale (Shift proportional, Alt from centre), outside a corner to rotate (Shift 15°); reference images use the same box
- **Eyedropper picks the original colour**: by default it picks the reference image's original pixels, unaffected by the reference opacity or shapes drawn on top; it works in the comparison window too. The eyedropper only puts the colour into the swatch; click a shape with the paint bucket to apply it
- **Drag-and-drop import**: drag an image into the window and it becomes a reference image; Ctrl+click to deselect, hold Ctrl for a temporary selection tool, just like Illustrator
- **Paint bucket, linear/radial gradients, strokes** (weight, caps, joins), shape/layer opacity, layer clipping
- **Crash-safe**: auto-saves every minute and offers recovery on the next start after an abnormal exit; remembers window layout, folders and export options, with "Recent files"
- **Three interface languages**: Simplified Chinese / English / Japanese, following the system language; switch under View → Language
- **Save as SVG**: ordinary vector files that Illustrator and browsers open directly, and that this program can open and keep editing
- **Ready for the printer**: preflight (marks lines under 0.10 mm, white ink too thin to print, hairline gaps, crumbs that come off in water); the white plate is choked 0.03 mm and written as a White spot-colour PDF; one-click A4 trial sheet (95/100/105 %, left/right pairs, 20 mm ruler); CMYK PDF/X-4 export through an ICC profile (Japan Color, FOGRA…) with a list of colours that will shift
- **Export**: PNG (DPI, bleed, mirror, white underlayer), PDF (vector, real size), clean SVG, Illustrator script .jsx;
  with Illustrator installed it can generate .ai directly (layers, gradient positions, clipping and hidden items are kept; tested in Illustrator 2026)

See the [User Guide](使用说明.en.md) for detailed operation; press F1 in the program for all shortcuts.

## Download

Download the archive from [Releases](https://github.com/regdiliKUN/eye-decal-designer/releases), unzip it and double-click `眼贴设计器.exe`; no Python needed.

## Run from source

Requires Python 3.12+ and PySide6; exporting .ai also needs pywin32 and a local Illustrator.

```
pip install PySide6 pywin32
python run.py
```

Packaging:

```
pip install pyinstaller
python -m PyInstaller --noconfirm --windowed --name 眼贴设计器 --icon eyedecal.ico --add-data "eyedecal/template_lagoon.json;eyedecal" run.py
```

Command-line export (no window): `眼贴设计器.exe --export <file.svg | template> <output.png|pdf|svg|jsx|ai> [--mirror]`

## Tests

- `tests/test_core.py`, `tests/test_gui.py`: off-screen tests (Qt offscreen, no real mouse). Some cases use reference image paths on the author's machine; change `REF` on another machine.
- `vmtest/`: a UI test framework run with a **real mouse and keyboard** in a VMware test VM (15 groups, about 1000 checks, including full workflows, all menu shortcuts, robustness stress tests and switching between the three interface languages); see `vmtest/README_agents.md`.
  The app's `eyedecal/testhook.py` is enabled only when the environment variable `EYEDECAL_TESTHOOK` is set; it is read-only and does not change documents.
- `ai_test/run_ai_test.py`: opens the exported .ai in a local Illustrator, reads it back item by item and compares it pixel by pixel with this program's rendering.

## License

AGPL-3.0
