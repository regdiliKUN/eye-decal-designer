"""v2.6 with real input: File -> 印前检查 (Ctrl+Shift+K) finds the thin stroke, the export dialog's white-ink options
(choke, translucent) are used and remembered, the white PDF is a /White spot plate on the same page as the colour PDF,
and File -> 导出 -> 试贴整版 A4 writes the colour + White sheet with the sizes typed in its dialog."""
import os
import re
import time

from edtest import mm, W, shapes, WORK, OUT

PROF = r"C:\eyedecal\ref\JapanColor2001Coated.icc"     # the guest Windows has no usable CMYK profile: pick this file

TAG = "v26"
SETTINGS = {"continueOnError": True, "maxSeconds": 600}
_RID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".v26_rid")


def _names(rid):
    g = globals()
    g["SVG"] = WORK + r"\v26_" + rid + ".svg"
    g["PDF"] = WORK + r"\v26_" + rid + ".pdf"
    g["WPDF"] = WORK + r"\v26_" + rid + "_白底.pdf"
    g["SHEET"] = WORK + r"\v26s_" + rid + ".pdf"
    g["WSHEET"] = WORK + r"\v26s_" + rid + "_White专色.pdf"
    g["CPDF"] = WORK + r"\v26c_" + rid + ".pdf"
    g["CWPDF"] = WORK + r"\v26c_" + rid + "_白底.pdf"


_names(open(_RID_FILE).read().strip() if os.path.exists(_RID_FILE) else "000000")


def st(n):
    return {"op": "state", "name": n}


def key(k, mods=None, after=300, repeat=1):
    o = {"op": "key", "key": k, "after": after, "repeat": repeat}
    if mods:
        o["mods"] = mods
    return o


def native(path, wait=1800):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, key("ENTER", after=wait)]


def export_menu(item):
    return [{"op": "click", "at": W("menu:file"), "after": 500}, {"op": "hover", "at": W("popup:导出"), "ms": 800},
            {"op": "click", "at": W("popup:" + item), "after": 900}]


def ops():
    rid = time.strftime("%H%M%S")
    open(_RID_FILE, "w").write(rid)
    _names(rid)
    return [
        {"op": "start"}, st("s0"),
        # an iris-sized ellipse with white fill and the default 0.03 mm black stroke (too thin to print)
        key("D"), key("L"), {"op": "drag", "from": mm(3, 1.5), "to": mm(9, 5.5)},
        # a second, half-transparent shape: gets no white ink
        {"op": "drag", "from": mm(1, 5.6), "to": mm(3, 6.6)}, key("3", after=500),
        key("S", "ctrl", after=300), *native(SVG), st("drawn"),
        # ---- preflight from the keyboard shortcut
        key("K", "ctrl+shift", after=2500), st("pf"), {"op": "shot", "name": "preflight", "region": "dlg"},
        {"op": "clip", "name": "pf"},
        {"op": "click", "at": W("dlg:确定"), "after": 600}, st("pf_closed"),
        # ---- PDF export with the white plate, choke 0.05
        *export_menu("导出为 PDF（矢量，真实尺寸）…"), st("exp_dlg"), {"op": "shot", "name": "export_dialog", "region": "dlg"},
        {"op": "clip", "name": "exp"},
        {"op": "click", "at": W("dlgw:QCheckBox:1", 0.1), "after": 300}, st("exp_under_on"),
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:1", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "0.05"},
        {"op": "click", "at": W("dlg:确定"), "after": 300}, *native(PDF, 3500), st("pdf_done"),
        # ---- the dialog remembers the white options
        *export_menu("导出为 PDF（矢量，真实尺寸）…"), st("exp_dlg2"), key("ESC", after=500),
        # ---- CMYK PDF: no profile installed in the guest -> 其他… -> pick the .icc file -> gamut note -> export
        *export_menu("导出为 CMYK PDF（印刷四色，按 ICC 色彩配置转换）…"), st("cmyk_dlg"), {"op": "clip", "name": "cmyk"},
        {"op": "shot", "name": "cmyk_dialog", "region": "dlg"},
        {"op": "click", "at": W("dlg:其他…"), "after": 300}, *native(PROF, 1500), st("cmyk_prof"),
        {"op": "shot", "name": "cmyk_dialog_profile", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 300}, *native(CPDF, 4000), st("cmyk_done"),
        # ---- A4 trial sheet: sizes 90,100 and 2 pairs
        *export_menu("导出试贴整版 A4（彩色 + White 专色 PDF）…"), st("sheet_dlg"), {"op": "shot", "name": "sheet_dialog", "region": "dlg"},
        {"op": "clip", "name": "sheet"},
        {"op": "click", "at": W("dlgw:QLineEdit:0", 0.5)}, key("A", "ctrl"), {"op": "type", "text": "90,100"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:0", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "2"},
        {"op": "click", "at": W("dlg:确定"), "after": 300}, *native(SHEET, 6000), st("sheet_done"),
        {"op": "shot", "name": "after_sheet", "region": "window"},
        {"op": "files", "paths": [PDF, WPDF, SHEET, WSHEET, CPDF, CWPDF]},
        {"op": "copyout", "paths": [PDF, WPDF, SHEET, WSHEET, CPDF, CWPDF]},
        key("S", "ctrl", after=800), key("Q", "ctrl", after=2500), {"op": "alive"},
    ]


def _box(t):
    m = re.search(rb"/MediaBox\s*\[\s*([\d.\s]+)\]", t)
    return [round(float(v), 3) for v in m.group(1).split()] if m else None


def check(r, ck):
    g = r.s
    d = g("drawn")
    ck(d and len(shapes(d)) == 2 and abs(shapes(d)[1].get("opacity", 100) - 30) < 1e-9, "two shapes drawn, the second at 30 %",
       d and [(s["type"], s.get("opacity")) for s in shapes(d)])
    pf = g("pf")
    md = (pf or {}).get("modal") or {}
    txt = " ".join(md.get("texts", []))
    ck(md.get("title") == "印前检查", "Ctrl+Shift+K opens 印前检查", md.get("title"))
    ck("描边只有 0.030 mm" in txt and "不铺白墨" in txt, "preflight lists the thin stroke and the translucent shape", txt[:300])
    c = g("clip_pf") or {}
    ck(not c.get("clipped"), "preflight dialog: no cut-off text", c.get("clipped"))
    ck((g("pf_closed") or {}).get("modal") is None, "确定 closes it", (g("pf_closed") or {}).get("modal"))
    ex = (g("exp_dlg") or {}).get("modal") or {}
    ck("白墨内缩" in " ".join(ex.get("texts", [])), "export dialog shows 白墨内缩", ex.get("texts"))
    c = g("clip_exp") or {}
    ck(not c.get("clipped"), "export dialog: no cut-off text", c.get("clipped"))
    pd = g("pdf_done")
    ck(pd and "已导出" in pd["tip"] and "印前检查" in pd["tip"], "status bar: exported + preflight warnings", pd and pd["tip"])
    eo = (pd or {}).get("prefs", {}).get("export_opts") or {}
    ck(eo.get("under") is True and abs(eo.get("choke", 0) - 0.05) < 1e-9 and eo.get("skip_translucent") is True,
       "export options remembered (white on, choke 0.05)", eo)
    sd = (g("sheet_dlg") or {}).get("modal") or {}
    ck(sd.get("title") == "导出试贴整版 A4", "试贴整版 dialog opens from File -> 导出", sd.get("title"))
    c = g("clip_sheet") or {}
    ck(not c.get("clipped"), "sheet dialog: no cut-off text", c.get("clipped"))
    sh = g("sheet_done")
    ck(sh and "试贴整版（8 个眼贴）" in sh["tip"], "status bar: sheet with 2 sizes x 2 pairs x 2 eyes", sh and sh["tip"])
    # ---- the files themselves (copied out of the guest)
    out = os.path.join(OUT, TAG)
    files = {}
    for p in (PDF, WPDF, SHEET, WSHEET):
        f = os.path.join(out, os.path.basename(p))
        files[p] = open(f, "rb").read() if os.path.exists(f) else b""
    ck(all(files.values()), "all four PDFs written", {os.path.basename(k): len(v) for k, v in files.items()})
    ck(b"/Separation /White" in files[WPDF] and b"/Separation /White" in files[WSHEET], "white PDFs use the /White spot colour",
       [b"/Separation /White" in files[WPDF], b"/Separation /White" in files[WSHEET]])
    ck(_box(files[PDF]) == _box(files[WPDF]) and _box(files[PDF]) is not None, "colour and white PDF pages identical",
       [_box(files[PDF]), _box(files[WPDF])])
    ck(_box(files[SHEET]) == _box(files[WSHEET]) == [0, 0, 595, 842], "sheet plates both A4", [_box(files[SHEET]), _box(files[WSHEET])])
    ck(files[WSHEET].count(b"/CS1 cs 1 scn") == 8, "white sheet has 8 decals", files[WSHEET].count(b"/CS1 cs 1 scn"))
    ck(files[WPDF].count(b"/CS1 cs 1 scn") == 1, "white PDF has the opaque ellipse only (30 % shape left out)",
       files[WPDF].count(b"/CS1 cs 1 scn"))
    # ---- CMYK
    cd = (g("cmyk_dlg") or {}).get("modal") or {}
    ck(cd.get("title") == "导出 CMYK PDF", "CMYK export dialog opens", cd.get("title"))
    c = g("clip_cmyk") or {}
    ck(not c.get("clipped"), "CMYK dialog: no cut-off text", c.get("clipped"))
    cp = " ".join(((g("cmyk_prof") or {}).get("modal") or {}).get("texts", []))
    ck("没找到" not in cp and ("ΔE" in cp or "基本不变" in cp), "after picking the .icc file the gamut note is shown", cp[:200])
    dn = g("cmyk_done")
    ck(dn and "已导出" in dn["tip"] and "v26c_" in dn["tip"], "status bar: CMYK PDF exported", dn and dn["tip"])
    ck(dn and (dn.get("prefs") or {}).get("cmyk_profile", "").lower().endswith("japancolor2001coated.icc"),
       "the chosen profile is remembered", dn and (dn.get("prefs") or {}).get("cmyk_profile"))
    cf = open(os.path.join(out, os.path.basename(CPDF)), "rb").read() if os.path.exists(os.path.join(out, os.path.basename(CPDF))) else b""
    cw = open(os.path.join(out, os.path.basename(CWPDF)), "rb").read() if os.path.exists(os.path.join(out, os.path.basename(CWPDF))) else b""
    ck(b"GTS_PDFX" in cf and b"/OutputIntent" in cf and "Japan Color 2001 Coated".encode("utf-16-be") in cf, "CMYK PDF is PDF/X with the profile embedded", len(cf))
    ck(b"/Separation /White" in cw and _box(cf) == _box(cw) and _box(cf) is not None, "CMYK PDF + White plate on the same page",
       [_box(cf), _box(cw)])
