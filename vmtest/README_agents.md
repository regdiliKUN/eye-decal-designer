# EyeDecal real-input VM test framework (for test agents)

App under test: `I:\claude code\eye_decal` (PySide6). Source: `eyedecal\gui.py` (UI), `eyedecal\core.py` (document,
render, export), `eyedecal\icons.py`, `eyedecal\testhook.py` (read-only state hook). User guide: `使用说明.md`.
Document model (millimetres): `doc = {width, height, layers:[{name, visible, locked, opacity(0-100), clip(shape id|None),
shapes:[...]}], references:[{name, path, matrix[6], opacity(0-1), visible, locked}]}`; shape = `{id, name, type:"path"|"ellipse",
paths:[{closed, nodes:[[ax,ay, inx,iny, outx,outy], ...]}] | ellipse:[cx,cy,rx,ry], fill:{type:none|solid|linear|radial, color|stops,vector},
stroke:{color,width,cap,join}|None, opacity(0-100), visible, locked}`.

The app runs inside the ZBTest VM (Windows 10, 200% scaling, Chinese UI). Tests send REAL OS input (SendInput) from
`I:\VMShare\ZBTest\eyedecal\edrun.ps1`. The app's hook only READS state and widget positions; never use it to edit.

## Which VM
Default share `I:\VMShare\ZBTest`. To use another clone (its guest share is still named ZBTest), set
`ED_VMSHARE=I:\VMShare\ZBTest_GF` (for example) before edtest.py / run_all.py, and run `python -X utf8 edtest.py deploy` once
on a fresh clone (copies the app, references and runner to C:\eyedecal). Copy `EdIn.cs`, `edrun.ps1`, `dropsrc.ps1`, `ref\`
into `<share>\eyedecal\` first.

## Writing a scenario
Create `I:\claude code\eye_decal\vmtest\scenarios\<name>.py`:
```python
from edtest import mm, W, shapes, shape, near, REF_ART, REF_PHOTO, WORK
TAG = "<name>"                    # output folder I:\VMShare\ZBTest\eyedecal\out\<TAG>\
SETTINGS = {"continueOnError": True}
def ops(): return [ {"op": "start"}, ..., {"op": "kill"} ]
def check(r, ck):                 # r.s("name") -> state dict of a {"op":"state","name":...}; ck(cond, msg, evidence)
    ...
```
Run (only the agent that owns the VM step may do this). Shell commands are limited to 10 minutes, so run in two steps:
`cd "I:\claude code\eye_decal\vmtest" && python -X utf8 edtest.py start <module>` (returns at once), then
`python -X utf8 edtest.py collect <module> 540` (Bash timeout 600000) - repeat collect while it prints STILL RUNNING.
collect prints PASS/FAIL lines and writes `I:\VMShare\ZBTest\eyedecal\out\<TAG>\report.json`, `log.json`,
`state_<name>.json`, screenshots `<name>.png`. Module names: smoke, pen, direct, selectbox (TAG "select"), refs, color, layers, files, gaps, v23, keys, robust, workflow, v24, v26 (preflight, white-ink export options, A4 trial sheet), i18n (interface languages zh/en/ja). `python -X utf8 run_all.py <modules...>` runs several serially. `readme_shots.py` renders docs/screenshot.en.png / .ja.png.
The guest screen is 3634x1857 physical (1817x929 logical, 200%); the app starts maximized.

### Targets
- `mm(x, y)` artboard point in mm (default artboard 12 x 7 mm, view is "fit" after start; 1 mm is about 45-55 logical px).
- `W(name, fx=.5, fy=.5, dx=0, dy=0)` point inside a widget rect (dx/dy in PHYSICAL px; screen is 200% so 2 phys px = 1 logical px).
  Widget names (from the hook, only while visible): `tool:select|direct|pen|ellipse|pick|bucket|gradient|hand|zoom`,
  `swatch:fill`, `swatch:stroke`, `swbtn:⇄|默|无`, `menu:file|edit|object|view|help`, `canvas`, `window`, `tree`, `ref_list`,
  `cmp_view`, `cmp_combo`, `p_name`, `p_geo0..3` (X,Y,W,H), `p_fill_type`, `p_fill_btn`, `p_fill_hex`, `p_stops`, `p_angle`,
  `p_stroke_on`, `p_stroke_btn`, `p_stroke_hex`, `p_stroke_w`, `p_cap`, `p_join`, `p_opacity`, `p_opacity_sl`, `l_name`,
  `l_opacity`, `l_clip`, `r_name`, `r_opacity`, `r_lock`, `btn:<dock>:<text>` (docks: layers, refs, props, compare; e.g.
  `btn:layers:新建图层`, `btn:refs:适配画板`, `btn:props:加色标`, `btn:compare:翻转`), `dock:<name>`,
  `tree:L<layer index>` / `tree:S<shape id>` rows and their columns `...:c0..c4` (c3 = 显示 checkbox, c4 = 锁定 checkbox),
  `ref:<i>` / `ref:<i>:check`, `stop:<row>:<col>`, open menu items `popup:<text without &>` (also combo-box popup rows),
  modal Qt dialog `dlg`, its buttons `dlg:<text>` and inputs `dlgw:QLineEdit:0`, `dlgw:QAbstractSpinBox:0`, `dlgw:QCheckBox:0` ...
  Native Windows file dialogs are NOT Qt widgets: when one opens, the file-name box has focus; `type` an ASCII full path and
  press `enter`. Keep paths ASCII under `C:\eyedecal\work\` (variable WORK). Reference images: REF_ART (character art,
  pupil pixel (408,185) is dark #252942), REF_PHOTO (a second eye image).
- Before each mouse op the runner checks EyeDecal is in front and the point is over an EyeDecal window; otherwise the op
  errors (logged) and with continueOnError the plan continues.

### Ops
`start {args?}` (kills old instance, starts maximized, fit view, en-US layout) · `kill` · `state {name}` · `shot {name, region?, cursor?}`
(region = widget name e.g. "canvas"/"window"/"dock:props"; cursor=true paints the mouse cursor) · `grab {name}` (Qt render) ·
`click {at, mods?, double?, right?, after?}` · `drag {from, to, mods?}` · `press {at, right?}` + `glide {to}` + `release {right?}` (compose
gestures, e.g. pen Alt mid-drag: press, glide, keydown alt, glide, release, keyup alt) · `move {at}` · `hover {at, ms}` ·
`key {key, mods?, repeat?, after?}` (key names: A-Z 0-9 ENTER ESC TAB DELETE BACKSPACE SPACE LEFT/RIGHT/UP/DOWN F1-F12 SLASH
LBRACKET RBRACKET EQUALS MINUS COMMA PERIOD; mods "ctrl+shift" etc.) · `keydown/keyup {key}` · `type {text, unicode?}` ·
`wheel {at, delta (120 per notch, negative = down), mods?, repeat?, horizontal?}` · `wait {ms}` · `clip {name}` (hook: cut-off texts + visible texts + UI font -> state `clip_<name>`) · `relaunch` (after View > Language restarts the app: wait for the new process, maximize, focus) · `alivepid` (is the last started process still running) · `files {paths}` (logs sizes) ·
`copyout {paths}` (copies guest files into the out folder) · `windows` (logs top-level windows + foreground) · `releaseall`.
mods bits: shift, ctrl, alt. Timing: settings.timing {steps, stepMs, settleMs, dwellMs}.

### State (r.s(name)) keys
doc, sel, sel_ref, edit_id, node_sel, pen_id, pen_path, tool, temp_prev, cur_layer, undo, redo, dirty, path, style, active_swatch,
title, tip (status bar text), pos, pick_from_ref, outline, art_opacity, white_board, page (props page: 0 shape, 1 layer, 2 reference),
p_title, p_info, cmp_index, cmp_items, cmp_loaded, cmp_flipped, tree [{key, cols, vis, lock, selected, tip}], refs_list, focus
(attribute name of the focused widget, e.g. "view", "p_name", or class), active_window, modal {class,title,buttons,texts} | None,
popup | None, cursor_shape (Qt enum int: 0 Arrow, 2 Cross, 9 SizeAll, 17 OpenHand, 18 ClosedHand, 24 Bitmap = custom icon cursor),
zoom (view scale px/mm), box (selection box [x,y,w,h] mm), view, props {fill_type 0 none/1 solid/2 linear/3 radial, fill_hex,
stroke_on, stroke_hex, stroke_w, opacity, name, geo, angle, stops, l_opacity, l_clip, r_opacity, r_lock, name_enabled},
pick_preview, maximized, widgets.

## Rules
- Never send input to the host desktop. Only the VM runner sends input. Never touch VM_LOCK.txt / VM_QUEUE.md.
- Only one scenario runs in the VM at a time (the workflow serialises the VM step).
- Distinguish TEST bugs (wrong coordinates, timing, wrong expectation) from APP bugs. Fix test bugs in the scenario and
  re-run; report app bugs with evidence (state values, screenshots) — do not edit the app source.
- Screenshots are 3634x1857-ish (physical). To look at one, downscale first (e.g. Pillow thumbnail to <=1600 px wide).

Guest-side runner sources are kept in `vmtest/guest/` (edrun.ps1, EdIn.cs); copy them to the VM share folder `I:\VMShare\ZBTestyedecal\`.
