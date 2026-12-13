"""File-based read-only test hook. Active only when the environment variable EYEDECAL_TESTHOOK names a folder.

An external runner (real mouse/keyboard input inside a test VM) writes req_<id>.json there and gets resp_<id>.json:
  {"cmd": "state"}                      -> document, selection, tool, undo depth, widget rectangles, dialogs ...
  {"cmd": "resolve", "targets": [...]}  -> physical screen points for {"mm": [x, y]} or {"w": name, "fx", "fy", "dx", "dy"}
  {"cmd": "setup", "maximize": true}    -> window placement only (no document changes)
  {"cmd": "grab", "path": "..."}        -> Qt rendering of the main window to a PNG
  {"cmd": "clip"}                       -> visible texts that do not fit their widget (interface-language layout check)
It never edits the document: every edit in a test must come from real input events."""
import glob
import json
import os
import re

from PySide6.QtCore import QPoint, QPointF, QRect, QTimer, Qt
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
                               QDockWidget, QLineEdit, QMenu, QPushButton, QRadioButton, QSlider, QToolBar, QToolTip,
                               QWidget)


def install(win, folder):
    os.makedirs(folder, exist_ok=True)
    for p in glob.glob(os.path.join(folder, "*.json")) + glob.glob(os.path.join(folder, "*.tmp")):
        try:
            os.remove(p)
        except OSError:
            pass
    win._hook_dir = folder
    t = QTimer(win)
    t.setInterval(60)
    t.timeout.connect(lambda: _poll(win))
    t.start()
    win._hook_timer = t
    with open(os.path.join(folder, "ready.txt"), "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))


def _poll(win):
    d = win._hook_dir
    for p in sorted(glob.glob(os.path.join(d, "req_*.json"))):
        try:
            with open(p, encoding="utf-8-sig") as f:
                req = json.load(f)
        except Exception:
            continue
        try:
            os.remove(p)
        except OSError:
            pass
        try:
            resp = _handle(win, req)
        except Exception as e:  # report, never crash the app under test
            resp = {"error": repr(e)}
        resp["id"] = req.get("id")
        tmp = os.path.join(d, "resp_%s.tmp" % req.get("id"))
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(resp, f, ensure_ascii=False, default=str)
        os.replace(tmp, os.path.join(d, "resp_%s.json" % req.get("id")))


def clipped_texts(win):
    """Visible widget texts wider than the room they have (main window, open dialogs, open menus)."""
    from PySide6.QtWidgets import QGroupBox, QHeaderView, QLabel, QStyle, QStyleOptionButton
    out = []
    tops = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
    for top in tops:
        for c in [top] + top.findChildren(QWidget):
            if not c.isVisible() or c.width() <= 0:
                continue
            fm = c.fontMetrics()
            where = "%s/%s" % (type(top).__name__, c.objectName() or type(c).__name__)
            if isinstance(c, QLabel) and c.text() and not c.pixmap():
                txt = c.text()
                if c.wordWrap():
                    if c.hasHeightForWidth() and c.heightForWidth(c.width()) > c.height() + 2:
                        out.append({"w": where, "text": txt, "need_h": c.heightForWidth(c.width()), "h": c.height()})
                    elif not c.hasHeightForWidth():
                        need = QLabel.heightForWidth(c, c.contentsRect().width())
                        if need > c.contentsRect().height() + 2 and not c.toolTip():
                            out.append({"w": where, "text": txt, "need_h": need, "h": c.height()})
                elif "<" not in txt:
                    need = max(fm.horizontalAdvance(line) for line in txt.split(chr(10)))
                    if need > c.contentsRect().width() + 1:
                        out.append({"w": where, "text": txt, "need": need, "have": c.contentsRect().width()})
            elif isinstance(c, (QCheckBox, QRadioButton)) and c.text():
                if c.sizeHint().width() > c.width() + 1:
                    out.append({"w": where, "text": c.text(), "need": c.sizeHint().width(), "have": c.width()})
            elif isinstance(c, QAbstractButton) and c.text() and not isinstance(c, (QCheckBox, QRadioButton)) and not (
                    hasattr(c, "toolButtonStyle") and c.toolButtonStyle() == Qt.ToolButtonIconOnly and not c.icon().isNull()):
                need = fm.horizontalAdvance(_clean(c.text()) if "&" in c.text() else c.text()) + 6
                if need > c.width() + 1 and len(c.text()) > 1:
                    out.append({"w": where, "text": c.text(), "need": need, "have": c.width()})
            elif isinstance(c, QComboBox) and c.currentText():
                need = fm.horizontalAdvance(c.currentText()) + 6
                have = c.width() - c.style().pixelMetric(QStyle.PM_MenuButtonIndicator, None, c) - 8
                if need > have:
                    out.append({"w": where, "text": c.currentText(), "need": need, "have": have})
            elif isinstance(c, QGroupBox) and c.title():
                if fm.horizontalAdvance(c.title()) + 12 > c.width():
                    out.append({"w": where, "text": c.title(), "need": fm.horizontalAdvance(c.title()) + 12, "have": c.width()})
            elif isinstance(c, QHeaderView) and c.model() is not None and c.orientation() == Qt.Horizontal:
                margin = 2 * c.style().pixelMetric(QStyle.PM_HeaderMargin, None, c)
                for i in range(c.count()):
                    if c.isSectionHidden(i) or c.sectionResizeMode(i) == QHeaderView.ResizeToContents:
                        continue                          # sized from its own text by Qt
                    t = c.model().headerData(i, Qt.Horizontal)
                    if t and fm.horizontalAdvance(str(t)) + margin > c.sectionSize(i):
                        out.append({"w": where, "text": str(t), "need": fm.horizontalAdvance(str(t)) + margin, "have": c.sectionSize(i)})
            elif isinstance(c, QDockWidget) and c.windowTitle():
                if fm.horizontalAdvance(c.windowTitle()) + 50 > c.width():
                    out.append({"w": where, "text": c.windowTitle(), "need": fm.horizontalAdvance(c.windowTitle()) + 50, "have": c.width()})
    return out


def visible_texts(win):
    """Interface texts currently on screen (for checking that a language has no untranslated text)."""
    from PySide6.QtWidgets import QGroupBox, QHeaderView, QLabel
    out = set()
    for a in win.menuBar().actions():
        out.add(a.text())
    for top in [w for w in QApplication.topLevelWidgets() if w.isVisible()]:
        if isinstance(top, QMenu):
            out.update(a.text() for a in top.actions() if a.text())
        out.add(top.windowTitle())
        for c in top.findChildren(QWidget):
            if not c.isVisible():
                continue
            if isinstance(c, QLabel):
                out.add(c.text())
            elif isinstance(c, QAbstractButton):
                out.add(c.text())
                out.add(c.toolTip())
            elif isinstance(c, QComboBox):
                out.update(c.itemText(i) for i in range(c.count()))
            elif isinstance(c, QGroupBox):
                out.add(c.title())
            elif isinstance(c, QDockWidget):
                out.add(c.windowTitle())
            elif isinstance(c, QHeaderView) and c.model() is not None:
                out.update(str(c.model().headerData(i, c.orientation()) or "") for i in range(c.count()))
            elif isinstance(c, QToolBar):
                out.update(a.toolTip() for a in c.actions())
    return sorted(t for t in out if t)


def _clean(t):
    return re.sub(r"\(&\w\)|&", "", t or "").split("\t")[0].strip()


def _dpr(w):
    s = w.screen() if w is not None else None
    return s.devicePixelRatio() if s is not None else 1.0


def _prect(w, r=None):
    """Physical global rectangle [x0, y0, x1, y1] of widget w (or sub-rectangle r in w's coordinates)."""
    if r is None:
        r = w.rect()
    k = _dpr(w)
    tl = w.mapToGlobal(r.topLeft())
    return [round(tl.x() * k), round(tl.y() * k), round((tl.x() + r.width()) * k), round((tl.y() + r.height()) * k)]


def _vis(w):
    return w is not None and w.isVisible() and w.width() > 0 and w.height() > 0


def _dock_of(w):
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QDockWidget):
            return p.objectName()
        p = p.parentWidget()
    return "main"


def widgets(win):
    out = {}

    def add(k, w, r=None):
        if _vis(w):
            out[k] = _prect(w, r)

    tb = win.findChild(QToolBar, "tools")
    for k, a in win.tool_actions.items():
        add("tool:" + k, tb.widgetForAction(a))
    sw = win.swatches
    add("swatches", sw)
    add("swatch:fill", sw, QRect(5, 5, 15, 15))           # visible corner of the fill square
    add("swatch:stroke", sw, QRect(43, 43, 14, 14))       # visible corner of the stroke square
    for b in tb.findChildren(QAbstractButton):
        if b.property("swkey") in ("⇄", "默", "无"):        # keys stay the same in every interface language
            add("swbtn:" + b.property("swkey"), b)
    mb = win.menuBar()
    keys = ["file", "edit", "object", "view", "help"]
    for i, a in enumerate(mb.actions()):
        if i < len(keys):
            add("menu:" + keys[i], mb, mb.actionGeometry(a))
    for name in ("tree", "ref_list", "cmp_view", "cmp_combo", "p_name", "p_fill_type", "p_fill_btn", "p_fill_hex", "p_stops",
                 "p_angle", "p_stroke_on", "p_stroke_btn", "p_stroke_hex", "p_stroke_w", "p_cap", "p_join", "p_opacity",
                 "p_opacity_sl", "l_name", "l_opacity", "l_clip", "r_name", "r_opacity", "r_lock", "stack"):
        add(name, getattr(win, name, None))
    for i, s in enumerate(win.p_geo):
        add("p_geo%d" % i, s)
    add("canvas", win.view.viewport())
    add("window", win)
    for b in win.findChildren(QPushButton):
        if _vis(b) and b.text():
            add("btn:%s:%s" % (_dock_of(b), b.text()), b)
    for d in win.findChildren(QDockWidget):
        if _vis(d):
            add("dock:" + d.objectName(), d)
    # layer tree rows and their columns
    tv = win.tree
    hd = tv.header()
    for i in range(tv.topLevelItemCount()):
        top = tv.topLevelItem(i)
        items = [top] + [top.child(j) for j in range(top.childCount())]
        for it in items:
            kind, v = it.data(0, Qt.UserRole)
            key = ("tree:L%d" % v) if kind == "layer" else ("tree:S%d" % v)
            r = tv.visualItemRect(it)
            if r.isValid() and r.height() > 0:
                add(key, tv.viewport(), r)
                for c in range(5):
                    add("%s:c%d" % (key, c), tv.viewport(), QRect(hd.sectionViewportPosition(c), r.y(), hd.sectionSize(c), r.height()))
    for i in range(win.ref_list.count()):
        r = win.ref_list.visualItemRect(win.ref_list.item(i))
        if r.isValid() and r.height() > 0:
            add("ref:%d" % i, win.ref_list.viewport(), r)
            add("ref:%d:check" % i, win.ref_list.viewport(), QRect(r.x() + 2, r.y(), 18, r.height()))
    st = win.p_stops
    for r in range(st.rowCount()):
        for c in range(st.columnCount()):
            add("stop:%d:%d" % (r, c), st.viewport(), st.visualRect(st.model().index(r, c)))
    # open popup (menu or combo list) and modal dialog
    pw = QApplication.activePopupWidget()
    if pw is not None:
        if isinstance(pw, QMenu):
            for a in pw.actions():
                if a.text() and a.isVisible():
                    add("popup:" + _clean(a.text()), pw, pw.actionGeometry(a))
        for v in pw.findChildren(QAbstractItemView):
            m = v.model()
            for r in range(m.rowCount()):
                ix = m.index(r, 0)
                add("popup:" + str(m.data(ix)), v.viewport(), v.visualRect(ix))
    md = QApplication.activeModalWidget()
    if md is not None and md is not win:
        add("dlg", md)
        for i, w in enumerate(md.findChildren(QAbstractButton)):
            if _vis(w):
                add("dlg:" + _clean(w.text()), w)
        for cls in (QLineEdit, QAbstractSpinBox, QComboBox, QCheckBox, QRadioButton, QSlider):
            for i, w in enumerate(x for x in md.findChildren(cls) if _vis(x)):
                add("dlgw:%s:%d" % (cls.__name__, i), w)
    return out


def _wname(w):
    if w is None:
        return None
    win = QApplication.activeWindow()
    for k, v in vars(win).items() if win is not None else []:
        if v is w:
            return k
    return type(w).__name__ + ("#" + w.objectName() if w.objectName() else "")


def _popup_info():
    pw = QApplication.activePopupWidget()
    if pw is None:
        return None
    info = {"class": type(pw).__name__}
    if isinstance(pw, QMenu):
        info["items"] = [_clean(a.text()) for a in pw.actions() if a.text()]
    return info


def _modal_info():
    md = QApplication.activeModalWidget()
    if md is None:
        return None
    info = {"class": type(md).__name__, "title": md.windowTitle(), "buttons": [_clean(b.text()) for b in md.findChildren(QAbstractButton) if _vis(b)]}
    texts = []
    for lab in md.findChildren(QLabel_cls()):
        if _vis(lab) and lab.text():
            texts.append(lab.text())
    info["texts"] = texts
    return info


def QLabel_cls():
    from PySide6.QtWidgets import QLabel
    return QLabel


def state(win):
    v = win.view
    t = v.viewportTransform()
    tree = []
    for i in range(win.tree.topLevelItemCount()):
        top = win.tree.topLevelItem(i)
        for it in [top] + [top.child(j) for j in range(top.childCount())]:
            tree.append({"key": list(it.data(0, Qt.UserRole)), "cols": [it.text(c) for c in range(5)],
                         "vis": it.checkState(3) == Qt.Checked, "lock": it.checkState(4) == Qt.Checked,
                         "selected": it.isSelected(), "tip": it.toolTip(0)})
    box = win.selection_box()
    fw = QApplication.focusWidget()
    cur = v.viewport().cursor()
    return {
        "doc": win.doc, "sel": win.sel, "sel_ref": win.sel_ref, "edit_id": win._edit_id,
        "node_sel": sorted([list(k) for k in win.node_sel]), "pen_id": win.pen_id, "pen_path": win.pen_path,
        "tool": win.tool, "temp_prev": win.temp_prev, "cur_layer": win.cur_layer,
        "undo": len(win.undo_stack), "redo": len(win.redo_stack), "dirty": win.dirty, "path": win.path,
        "style": win.style, "active_swatch": win.active_swatch, "title": win.windowTitle(),
        "tip": win.st_tip.text(), "pos": win.st_pos.text(), "pick_from_ref": win.pick_from_ref,
        "outline": win.outline_mode, "art_opacity": win.art_opacity, "white_board": win.white_board,
        "page": win.stack.currentIndex(), "p_title": win.p_title.text(), "p_info": win.p_info.text(),
        "cmp_index": win.cmp_combo.currentIndex(), "cmp_items": [win.cmp_combo.itemText(i) for i in range(win.cmp_combo.count())],
        "cmp_loaded": not win.cmp_view.image.isNull(), "cmp_flipped": win.cmp_view.flipped,
        "tree": tree, "refs_list": [win.ref_list.item(i).text() for i in range(win.ref_list.count())],
        "focus": _wname(fw), "active_window": QApplication.activeWindow().windowTitle() if QApplication.activeWindow() else None,
        "modal": _modal_info(), "popup": _popup_info(), "cursor_shape": int(cur.shape().value) if hasattr(cur.shape(), "value") else int(cur.shape()),
        "zoom": v.scale_px(), "box": [box.x(), box.y(), box.width(), box.height()] if box is not None else None,
        "view": {"vp": _prect(v.viewport()), "m": [t.m11(), t.m12(), t.m21(), t.m22(), t.dx(), t.dy()], "dpr": _dpr(v)},
        "props": {"fill_type": win.p_fill_type.currentIndex(), "fill_hex": win.p_fill_hex.text(), "stroke_on": win.p_stroke_on.isChecked(),
                  "stroke_hex": win.p_stroke_hex.text(), "stroke_w": win.p_stroke_w.value(), "opacity": win.p_opacity.value(),
                  "name": win.p_name.text(), "geo": [s.value() for s in win.p_geo], "angle": win.p_angle.value(),
                  "stops": [[win.p_stops.item(r, c).text() if win.p_stops.item(r, c) else "" for c in range(2)] for r in range(win.p_stops.rowCount())],
                  "l_opacity": win.l_opacity.value(), "l_clip": win.l_clip.currentText(), "r_opacity": win.r_opacity.value(),
                  "r_lock": win.r_lock.isChecked(), "name_enabled": win.p_name.isEnabled()},
        "pick_preview": [win.pick_preview[0].x(), win.pick_preview[0].y(), win.pick_preview[1].name() if win.pick_preview[1] else None]
        if win.pick_preview else None,
        "maximized": win.isMaximized(),
        "prefs": {"sample_r": getattr(win, "sample_r", None), "pick_from_ref": win.prefs.get_bool("pick_from_ref", True),
                  "scale_strokes": win.prefs.get_bool("scale_strokes", False), "recent": win.prefs.recent(),
                  "last_dir": win.prefs.get("last_dir"), "export_opts": win.prefs.get_json("export_opts", {}),
                  "cmyk_profile": win.prefs.get("cmyk_profile", ""),
                  "autosave_exists": os.path.exists(win.autosave.svg), "geometry_saved": win.prefs.get("geometry") is not None},
        "tooltip": QToolTip.text() if QToolTip.isVisible() else None,
        "status_message": win.statusBar().currentMessage(),
        "widgets": widgets(win),
    }


def _named_widget(win, name):
    if name.startswith("p_geo") and name[5:].isdigit():
        return win.p_geo[int(name[5:])]
    if name.startswith("stop:"):
        return win.p_stops
    if name.startswith("btn:"):
        parts = name.split(":", 2)
        for b in win.findChildren(QPushButton):
            if b.text() == parts[-1] and _dock_of(b) == parts[1]:
                return b
        return None
    w = getattr(win, name, None)
    return w if hasattr(w, "isVisible") else None


def _ensure_visible(win, name):
    """Scroll the properties panel so a control the runner is about to click is on screen (like a user would)."""
    sa = getattr(win, "props_scroll", None)
    w = _named_widget(win, name)
    if sa is not None and w is not None and sa.isAncestorOf(w):
        sa.ensureWidgetVisible(w, 8, 8)
        QApplication.processEvents()


def resolve(win, targets):
    v = win.view
    vp = v.viewport()
    k = _dpr(vp)
    g = vp.mapToGlobal(QPoint(0, 0))
    wmap = None
    for tg in targets:
        if "w" in tg:
            _ensure_visible(win, tg["w"])
    out = []
    for tg in targets:
        if "mm" in tg:
            p = v.viewportTransform().map(QPointF(tg["mm"][0], tg["mm"][1]))
            x, y = (g.x() + p.x()) * k, (g.y() + p.y()) * k
        elif "w" in tg:
            if wmap is None:
                wmap = widgets(win)
            r = wmap.get(tg["w"])
            if r is None:
                out.append(None)
                continue
            x = r[0] + (r[2] - r[0]) * tg.get("fx", 0.5) + tg.get("dx", 0)
            y = r[1] + (r[3] - r[1]) * tg.get("fy", 0.5) + tg.get("dy", 0)
        else:
            x, y = tg["px"]
        if tg.get("even", True):
            x, y = 2 * round(x / 2), 2 * round(y / 2)
        out.append([int(round(x)), int(round(y))])
    return out


def _handle(win, req):
    cmd = req.get("cmd")
    if cmd == "state":
        return {"state": state(win)}
    if cmd == "resolve":
        return {"points": resolve(win, req.get("targets", []))}
    if cmd == "setup":
        if req.get("maximize"):
            win.showMaximized()
        if req.get("geometry"):
            win.showNormal()
            win.setGeometry(*req["geometry"])
        win.raise_()
        win.activateWindow()
        if req.get("fit"):
            win.fit_view()
        return {"ok": True}
    if cmd == "grab":
        win.grab().save(req["path"])
        return {"ok": True}
    if cmd == "clip":
        return {"clipped": clipped_texts(win), "texts": visible_texts(win), "font": QApplication.font().families(),
                "font_px": QApplication.font().pointSizeF()}
    if cmd == "ping":
        return {"ok": True}
    return {"error": "unknown cmd %s" % cmd}
