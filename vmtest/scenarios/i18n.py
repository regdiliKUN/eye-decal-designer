"""v2.5 interface languages with real input: View -> 界面语言 switches zh -> en -> ja -> zh through the real menu, the
window reopens in the new language (Save / Discard prompt for a changed design), every panel, menu, dialog and the
F1 help have no cut-off text and no untranslated text, Japanese uses a Japanese UI font, "No" keeps the running
window but the choice is remembered at the next start, and Cancel at the save prompt keeps the design open."""
import os
import re
import sys

from edtest import mm, W, REF_ART

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from eyedecal import i18n  # noqa: E402  (texts only; the app under test is the packaged exe)

TAG = "i18n"
SETTINGS = {"continueOnError": True, "maxSeconds": 1500}
NATIVE = {"zh": "简体中文", "en": "English", "ja": "日本語"}
YES = {"zh": "是", "en": "Yes", "ja": "はい"}
NO = {"zh": "否", "en": "No", "ja": "いいえ"}
DISCARD = {"zh": "丢弃", "en": "Discard", "ja": "変更を破棄"}
CANCEL = {"zh": "取消", "en": "Cancel", "ja": "キャンセル"}
TITLE = {"zh": "眼贴设计器", "en": "EyeDecal Designer", "ja": "アイデカール デザイナー"}
MENUS = ["file", "edit", "object", "view", "help"]


def tx(code, zh):
    return i18n.T_in(code, zh)


def clean(t):
    return re.sub(r"\(&\w\)|&", "", t).strip()


def lang_menu(code):
    return tx(code, "界面语言") + ("" if code == "en" else " (Language)")


def st(n):
    return {"op": "state", "name": n}


def key(k, mods=None, after=350):
    o = {"op": "key", "key": k, "after": after}
    if mods:
        o["mods"] = mods
    return o


def native(path, wait=1800):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, key("ENTER", after=wait)]


def switch(frm, to, answer="yes", save="discard", sfx=""):
    """Real clicks: View -> Language -> <to>; answer the reopen question; answer the save prompt if one shows."""
    o = [{"op": "click", "at": W("menu:view"), "after": 600},
         {"op": "hover", "at": W("popup:" + lang_menu(frm)), "ms": 900},
         {"op": "shot", "name": "langmenu_%s%s" % (frm, sfx)},
         {"op": "click", "at": W("popup:" + NATIVE[to]), "after": 900},
         st("ask_%s_%s%s" % (frm, to, sfx)), {"op": "shot", "name": "ask_%s_%s%s" % (frm, to, sfx)}]
    if answer == "no":
        return o + [{"op": "click", "at": W("dlg:" + NO[frm]), "after": 800}, st("no_%s_%s%s" % (frm, to, sfx)), {"op": "alivepid"}]
    o += [{"op": "click", "at": W("dlg:" + YES[frm]), "after": 900}]
    if save:
        o += [st("save_%s_%s%s" % (frm, to, sfx)), {"op": "shot", "name": "save_%s_%s%s" % (frm, to, sfx)}]
        if save == "cancel":
            return o + [{"op": "click", "at": W("dlg:" + CANCEL[frm]), "after": 900}, st("cancel_%s_%s%s" % (frm, to, sfx)), {"op": "alivepid"}]
        o += [{"op": "click", "at": W("dlg:" + DISCARD[frm]), "after": 600}]
    return o + [{"op": "relaunch"}, st("after_%s" % to)]


def tour(code):
    """Draw, import a reference and open every panel, menu and dialog; record cut-off and visible texts each time."""
    o = [{"op": "clip", "name": "%s_main" % code}, {"op": "shot", "name": "%s_main" % code},
         {"op": "hover", "at": W("tool:pen"), "ms": 1600}, {"op": "shot", "name": "%s_tooltip" % code, "region": "window"},
         st("%s_hover" % code),
         {"op": "click", "at": W("tool:ellipse"), "after": 300}, st("%s_ellipse_tool" % code),
         {"op": "drag", "from": mm(3, 2), "to": mm(8, 5.5)}, st("%s_drawn" % code),
         {"op": "clip", "name": "%s_shape" % code}, {"op": "shot", "name": "%s_shape" % code},
         {"op": "click", "at": W("tree:L0:c0"), "after": 500}, st("%s_layer" % code), {"op": "clip", "name": "%s_layer" % code},
         {"op": "shot", "name": "%s_layer" % code, "region": "dock:props"},
         key("I", "ctrl", after=300), *native(REF_ART), st("%s_ref" % code),
         {"op": "clip", "name": "%s_ref" % code}, {"op": "shot", "name": "%s_ref" % code}]
    for m in MENUS:
        o += [{"op": "click", "at": W("menu:" + m), "after": 700}, {"op": "clip", "name": "%s_menu_%s" % (code, m)},
              {"op": "shot", "name": "%s_menu_%s" % (code, m)}, key("ESC", after=400)]
    o += [{"op": "click", "at": W("menu:file"), "after": 600}, {"op": "hover", "at": W("popup:" + clean(tx(code, "导出"))), "ms": 900},
          {"op": "clip", "name": "%s_menu_export" % code}, {"op": "shot", "name": "%s_menu_export" % code}, key("ESC"), key("ESC"),
          {"op": "click", "at": W("menu:edit"), "after": 600}, {"op": "hover", "at": W("popup:" + tx(code, "吸管取样大小")), "ms": 900},
          {"op": "clip", "name": "%s_menu_sample" % code}, {"op": "shot", "name": "%s_menu_sample" % code}, key("ESC"), key("ESC"),
          key("F1", after=900), st("%s_help" % code), {"op": "clip", "name": "%s_help" % code}, {"op": "shot", "name": "%s_help" % code},
          key("ENTER", after=500),
          key("E", "ctrl+shift", after=900), st("%s_export" % code), {"op": "clip", "name": "%s_export" % code},
          {"op": "shot", "name": "%s_export" % code}, key("ESC", after=500),
          key("K", "ctrl+shift", after=1800), st("%s_preflight" % code), {"op": "clip", "name": "%s_preflight" % code},
          {"op": "shot", "name": "%s_preflight" % code}, key("ENTER", after=500),
          {"op": "click", "at": W("menu:file"), "after": 600}, {"op": "hover", "at": W("popup:" + clean(tx(code, "导出"))), "ms": 900},
          {"op": "click", "at": W("popup:" + tx(code, "导出试贴整版 A4（彩色 + White 专色 PDF）…")), "after": 900},
          st("%s_sheet" % code), {"op": "clip", "name": "%s_sheet" % code}, {"op": "shot", "name": "%s_sheet" % code}, key("ESC", after=500),
          {"op": "click", "at": W("menu:file"), "after": 600}, {"op": "hover", "at": W("popup:" + clean(tx(code, "导出"))), "ms": 900},
          {"op": "click", "at": W("popup:" + tx(code, "导出为 CMYK PDF（印刷四色，按 ICC 色彩配置转换）…")), "after": 900},
          st("%s_cmyk" % code), {"op": "clip", "name": "%s_cmyk" % code}, {"op": "shot", "name": "%s_cmyk" % code}, key("ESC", after=500),
          {"op": "click", "at": W("menu:file"), "after": 600}, {"op": "click", "at": W("popup:" + tx(code, "文档设置（画板尺寸）…")), "after": 900},
          st("%s_docset" % code), {"op": "clip", "name": "%s_docset" % code}, {"op": "shot", "name": "%s_docset" % code}, key("ESC", after=500),
          key("N", "ctrl", after=900), st("%s_newq" % code), {"op": "shot", "name": "%s_newq" % code},
          {"op": "click", "at": W("dlg:" + DISCARD[code]), "after": 900}, st("%s_new" % code), {"op": "clip", "name": "%s_new" % code},
          {"op": "shot", "name": "%s_new" % code}, {"op": "click", "at": W("dlg:" + CANCEL[code]), "after": 600},
          key("L", after=300), {"op": "drag", "from": mm(4, 2.5), "to": mm(7, 5)}, st("%s_end" % code)]
    return o


def ops():
    return ([{"op": "start"}, st("zh0")] + tour("zh")
            + switch("zh", "en") + tour("en")
            + switch("en", "ja") + tour("ja")
            + switch("ja", "zh", answer="no")
            + quit_discard("ja")
            + [{"op": "start", "keep": True}, st("restart_zh"), {"op": "clip", "name": "restart_zh"},
               key("L", after=300), {"op": "drag", "from": mm(3, 2), "to": mm(6, 5)}, st("zh_dirty")]
            + switch("zh", "en", save="cancel", sfx="_2")
            + quit_discard("zh")
            + [{"op": "start", "keep": True}, st("restart_en"), {"op": "clip", "name": "restart_en"},
               {"op": "shot", "name": "restart_en"}, {"op": "kill"}])


def quit_discard(code):
    """Normal exit (Ctrl+Q, Discard): no autosave is left behind, so the next start does not offer a recovery."""
    return [key("Q", "ctrl", after=900), st("quit_%s" % code), {"op": "click", "at": W("dlg:" + DISCARD[code]), "after": 2500},
            {"op": "alive"}]


# ---------------------------------------------------------------- checks
CJK = re.compile("[一-鿿]")
KANA = re.compile("[぀-ヿ]")


def untranslated(code, texts, allow=()):
    """Visible texts that are Chinese keys whose translation differs (i.e. left in Chinese)."""
    bad = []
    for t in texts:
        if t in allow:
            continue
        if t in i18n.TEXTS and tx(code, t) != t:
            bad.append(t)
        elif code == "en" and CJK.search(t):
            bad.append(t)
    return bad


def check(r, ck):
    s = r.s
    ck(not r.errors, "no runner errors", [(e.get("i"), e.get("op"), e.get("err")) for e in r.errors][:8])
    z = s("zh0") or {}
    ck(TITLE["zh"] in (z.get("title") or ""), "starts in Chinese under the test hook", z.get("title"))

    for code in ("zh", "en", "ja"):
        a = s("after_" + code) if code != "zh" else z
        if code != "zh":
            ck(a is not None and TITLE[code] in (a.get("title") or ""), "%s: the window reopened in %s" % (code, NATIVE[code]),
               a and a.get("title"))
        clips = sorted(n for n in r.states if n.startswith("clip_%s_" % code))
        ck(len(clips) >= 14, "%s: %d layout checks recorded" % (code, len(clips)), clips)
        allbad, allun = [], []
        for n in clips:
            c = s(n) or {}
            allbad += [(n[5:], b.get("text", "")[:40], b.get("need", b.get("need_h")), b.get("have", b.get("h"))) for b in c.get("clipped", [])]
            allun += [(n[5:], t[:40]) for t in untranslated(code, c.get("texts", []))]
        ck(not allbad, "%s: no cut-off text in panels, menus, dialogs, help" % code, allbad[:10])
        ck(not allun, "%s: no untranslated text on screen" % code, allun[:10])
        main = s("clip_%s_main" % code) or {}
        if code == "ja":
            ck(main.get("font", [""])[0] in ("Yu Gothic UI", "Meiryo UI", "Meiryo"), "ja: Japanese UI font (on a Chinese system)", main.get("font"))
        if code == "zh":
            ck("Microsoft YaHei" in (main.get("font", [""])[0]), "zh: system Chinese UI font kept", main.get("font"))
        d = s("%s_drawn" % code) or {}
        ck(d.get("tool") == "ellipse" and len([1 for L in d.get("doc", {}).get("layers", []) for _ in L["shapes"]]) >= 1,
           "%s: drawing an ellipse with the mouse works" % code, d.get("tool"))
        tip = (s("%s_ellipse_tool" % code) or {}).get("tip") or ""
        ck(tip.startswith(tx(code, "拖出椭圆：Shift 正圆，Alt 从中心画。")[:12]), "%s: status bar shows the tool hint in %s" % (code, NATIVE[code]), tip[:60])
        if code != "zh":
            ck(not CJK.search(tip) or code == "ja", "%s: status hint has no Chinese" % code, tip[:60])
        lay = s("%s_layer" % code) or {}
        ck(lay.get("page") == 1, "%s: layer properties page" % code, lay.get("page"))
        ref = s("%s_ref" % code) or {}
        ck(len(ref.get("doc", {}).get("references", [])) >= 1, "%s: reference imported through the file dialog" % code,
           len(ref.get("doc", {}).get("references", [])))
        h = (s("%s_help" % code) or {}).get("modal") or {}
        ck(h and h.get("title") == tx(code, "工具和快捷键") and any(tx(code, "%s工具（%s）") % (tx(code, "钢笔"), "P") in t or
           (tx(code, "钢笔") + " (P)") in t or (tx(code, "钢笔") + "（P）") in t for t in h.get("texts", [])),
           "%s: F1 help in %s" % (code, NATIVE[code]), h.get("title"))
        e = (s("%s_export" % code) or {}).get("modal") or {}
        ck(e and e.get("title", "").startswith(tx(code, "导出 ")) and any(tx(code, "出血") == b or tx(code, "出血") in b for b in e.get("texts", [])),
           "%s: export dialog in %s" % (code, NATIVE[code]), (e.get("title"), e.get("texts")))
        dset = (s("%s_docset" % code) or {}).get("modal") or {}
        ck(dset.get("title") == tx(code, "文档设置"), "%s: document setup dialog" % code, dset.get("title"))
        nq = (s("%s_newq" % code) or {}).get("modal") or {}
        ck(DISCARD[code] in [clean(b) for b in nq.get("buttons", [])] and tx(code, "当前文件有改动，要先保存吗？") in " ".join(nq.get("texts", [])),
           "%s: save question and Qt buttons in %s" % (code, NATIVE[code]), (nq.get("buttons"), nq.get("texts")))
        nd = (s("%s_new" % code) or {}).get("modal") or {}
        ck(nd.get("title") == tx(code, "新建") and CANCEL[code] in [clean(b) for b in nd.get("buttons", [])],
           "%s: New dialog (OK / %s)" % (code, CANCEL[code]), (nd.get("title"), nd.get("buttons")))

    for frm, to in (("zh", "en"), ("en", "ja")):
        q = (s("ask_%s_%s" % (frm, to)) or {}).get("modal") or {}
        body = " ".join(q.get("texts", []))
        ck(i18n.T_in(to, "界面语言已切换，需要重新打开窗口才生效。现在重新打开吗？\n（当前文件会先提示保存）").split("\n")[0] in body
           and i18n.T_in(frm, "界面语言已切换，需要重新打开窗口才生效。现在重新打开吗？\n（当前文件会先提示保存）").split("\n")[0] in body,
           "%s -> %s: question shown in both languages" % (frm, to), body[:120])
        sv = (s("save_%s_%s" % (frm, to)) or {}).get("modal") or {}
        ck(DISCARD[frm] in [clean(b) for b in sv.get("buttons", [])], "%s -> %s: changed design asks to save first" % (frm, to), sv.get("buttons"))
    rl = [e for e in r.log if e.get("op") == "relaunch"]
    ck(len(rl) == 2 and all(not e.get("err") for e in rl), "two relaunches (zh->en, en->ja) found the new window", [(e.get("res"), e.get("err")) for e in rl])

    no = s("no_ja_zh") or {}
    ck(TITLE["ja"] in (no.get("title") or "") and no.get("modal") is None, "ja -> zh, answer No: window stays open in Japanese", no.get("title"))
    alive = [e for e in r.log if e.get("op") == "alivepid"]
    ck(alive and (alive[0].get("res") or {}).get("alive") is True, "answer No: same process still running", alive[:1])
    rz = s("restart_zh") or {}
    ck(TITLE["zh"] in (rz.get("title") or ""), "after answering No, the next start uses the remembered Chinese", rz.get("title"))
    ck(not (s("clip_restart_zh") or {}).get("clipped"), "zh after restart: no cut-off text", (s("clip_restart_zh") or {}).get("clipped"))
    cz = s("cancel_zh_en_2") or {}
    ck(cz.get("dirty") is True and TITLE["zh"] in (cz.get("title") or "") and cz.get("modal") is None
       and len(alive) >= 2 and (alive[1].get("res") or {}).get("alive") is True,
       "Cancel at the save prompt keeps the changed design open", (cz.get("dirty"), cz.get("title")))
    sv2 = (s("save_zh_en_2") or {}).get("modal") or {}
    ck(CANCEL["zh"] in sv2.get("buttons", []), "second zh -> en: save prompt offers Cancel", sv2.get("buttons"))
    for q in ("ja", "zh"):
        qm = (s("quit_" + q) or {}).get("modal") or {}
        ck(DISCARD[q] in qm.get("buttons", []), "%s: Ctrl+Q with changes asks to save (%s)" % (q, NATIVE[q]), qm.get("buttons"))
    al = [e for e in r.log if e.get("op") == "alive"]
    ck(len(al) == 2 and all(not (e.get("res") or {}).get("running") for e in al), "Discard at exit closes the program", [e.get("res") for e in al])
    ck(not (s("clip_restart_en") or {}).get("clipped") and not untranslated("en", (s("clip_restart_en") or {}).get("texts", [])),
       "en after restart: no cut-off or untranslated text", (s("clip_restart_en") or {}).get("clipped"))
    re_ = s("restart_en") or {}
    ck(TITLE["en"] in (re_.get("title") or ""), "the language chosen before Cancel is used at the next start", re_.get("title"))
