"""Interface language: 简体中文 / English / 日本語.

Every user-visible string in the source is written in Chinese and wrapped in T("..."); the Chinese text is the
key and the tables below give English and Japanese. A missing entry falls back to Chinese (tests/test_core.py
checks that every T() literal in the source has both translations).

Language choice: EYEDECAL_LANG (zh/en/ja) > the remembered setting "lang" > the system UI language.
It is fixed at start-up (module-level texts such as the tool list are built on import), so switching
in the menu restarts the window."""
import os

LANGS = [("zh", "简体中文"), ("en", "English"), ("ja", "日本語")]
_lang = None


def lang_from_tags(tags):
    """First supported language among the system's preferred UI languages (BCP-47 tags such as "ja-JP", "zh-Hans-CN")."""
    for t in tags or []:
        t = (t or "").lower()
        if t.startswith("zh"):
            return "zh"                   # Traditional Chinese readers get Simplified Chinese rather than English
        if t.startswith("ja"):
            return "ja"
        if t.startswith("en"):
            return "en"
    return "en"


def system_lang():
    try:
        from PySide6.QtCore import QLocale
        tags = list(QLocale.system().uiLanguages()) or [QLocale.system().name()]
    except Exception:
        tags = []
    return lang_from_tags(tags)


def saved_lang():
    try:
        from . import prefs
        from PySide6.QtCore import QSettings
        v = QSettings(prefs.settings_path(), QSettings.IniFormat).value("lang")
        return v if v in ("zh", "en", "ja") else None
    except Exception:
        return None


def detect():
    env = (os.environ.get("EYEDECAL_LANG") or "").lower()[:2]
    if env in ("zh", "en", "ja"):
        return env
    if os.environ.get("EYEDECAL_TESTHOOK") and not saved_lang():
        return "zh"                     # automated tests were written against the Chinese interface
    return saved_lang() or system_lang()


def lang():
    global _lang
    if _lang is None:
        _lang = detect()
    return _lang


def set_lang(code):
    global _lang
    _lang = code


def T(s):
    l = lang()
    if l == "zh":
        return s
    tr = TEXTS.get(s)
    if not tr:
        return s
    return tr[0] if l == "en" else tr[1]


def T_in(code, s):
    tr = TEXTS.get(s)
    return s if code == "zh" or not tr else tr[0 if code == "en" else 1]


def pick(zh, en, ja):
    """For the few texts that must differ by context (tiny buttons) rather than by key."""
    return {"zh": zh, "en": en, "ja": ja}[lang()]


# key (Chinese) : (English, Japanese).  Tool names follow Illustrator / Photoshop wording.
TEXTS = {
    "眼贴设计器": ("EyeDecal Designer", "アイデカール デザイナー"),
    # ---- tools
    "选择": ("Selection", "選択"),
    "直接选择": ("Direct Selection", "ダイレクト選択"),
    "钢笔": ("Pen", "ペン"),
    "椭圆": ("Ellipse", "楕円形"),
    "吸管": ("Eyedropper", "スポイト"),
    "油漆桶": ("Paint Bucket", "塗りつぶし"),
    "渐变": ("Gradient", "グラデーション"),
    "抓手": ("Hand", "手のひら"),
    "缩放": ("Zoom", "ズーム"),
    "%s工具（%s）": ("%s Tool (%s)", "%sツール（%s）"),
    "移动/缩放/旋转：拖框内移动；拖边或角缩放（Shift 等比，Alt 以中心）；鼠标移到四角外侧旋转（Shift 每次 15°）。空白处拖动框选，Shift+点击加选，Ctrl+点击选参考图，Esc 取消选择。":
        ("Move / scale / rotate: drag inside the box to move; drag an edge or corner to scale (Shift keeps proportions, Alt from the center); move just outside a corner to rotate (Shift snaps to 15°). Drag on empty space to marquee-select, Shift+click to add, Ctrl+click to select a reference, Esc to deselect.",
         "移動・拡大縮小・回転：枠の内側をドラッグで移動、辺や角をドラッグで拡大縮小（Shift で縦横比固定、Alt で中心から）、角の外側にカーソルを置いて回転（Shift で 15° 刻み）。何もない所をドラッグで範囲選択、Shift+クリックで追加選択、Ctrl+クリックで参考画像を選択、Esc で選択解除。"),
    "改锚点：点或框选锚点（Shift 加选），拖动一起移动；拖平滑点的手柄另一侧跟着转，按住 Alt 单独拖；双击锚点切换角点/平滑点；Delete 删锚点；方向键微移。":
        ("Edit anchor points: click or marquee anchors (Shift to add) and drag to move them together; dragging a smooth point's handle turns the other side too, hold Alt to drag one side alone; double-click an anchor to toggle corner / smooth; Delete removes anchors; arrow keys nudge.",
         "アンカーポイントの編集：クリックまたは範囲選択（Shift で追加）してドラッグで一緒に移動。スムーズポイントのハンドルは反対側も連動し、Alt を押すと片側だけ動かせます。アンカーをダブルクリックでコーナー／スムーズ切り替え、Delete で削除、矢印キーで微調整。"),
    "单击加角点，拖动拉出曲线（拖动时按 Alt 只动出向手柄，Shift 约束 45°）；点回起点闭合，回车/Esc 结束；Ctrl+Z 或退格撤上一个点。选中路径后：点线段加锚点，点锚点删锚点，点开放端点接着画；按住 Ctrl 临时直接选择。":
        ("Click for a corner point, drag to pull out a curve (Alt while dragging moves only the outgoing handle, Shift constrains to 45°); click the start point to close, Enter / Esc to finish; Ctrl+Z or Backspace removes the last point. With a path selected: click a segment to add an anchor, click an anchor to delete it, click an open end to continue drawing; hold Ctrl for a temporary Direct Selection.",
         "クリックでコーナーポイント、ドラッグで曲線（ドラッグ中に Alt で出る側のハンドルだけ、Shift で 45° 固定）。始点をクリックで閉じ、Enter／Esc で終了、Ctrl+Z か Backspace で直前の点を取り消し。パス選択中：線分をクリックでアンカー追加、アンカーをクリックで削除、開いた端点をクリックで続けて描画。Ctrl を押している間はダイレクト選択。"),
    "拖出椭圆：Shift 正圆，Alt 从中心画。": ("Drag out an ellipse: Shift for a circle, Alt to draw from the center.",
                                    "ドラッグで楕円：Shift で正円、Alt で中心から描画。"),
    "点一下取色，颜色只放进当前色块（填色或描边），不改任何形状；用油漆桶（K）点形状上色。默认取参考图原色（不受透明度、上层图形影响）。其他工具里按住 Alt 点击也能临时吸色；对照窗里也能吸。":
        ("Click to sample a color; it only goes into the active swatch (fill or stroke) and changes no shape — use the Paint Bucket (K) to color a shape. By default it samples the reference's original color (ignoring opacity and artwork on top). Alt+click samples from any other tool too, and it works in the Compare panel.",
         "クリックで色を取り、現在のカラー（塗りまたは線）にだけ入れます。形は変えません。形に色を付けるには塗りつぶし（K）でクリック。初期設定では参考画像の元の色を取ります（不透明度や上のアートワークの影響なし）。他のツールでも Alt+クリックで一時的にスポイトになり、比較パネルでも使えます。"),
    "点形状：填当前填色；Shift+点：上当前描边。": ("Click a shape to apply the current fill; Shift+click to apply the current stroke.",
                                   "形をクリックで現在の塗りを適用、Shift+クリックで現在の線を適用。"),
    "在形状上拖出渐变：线性是起点→终点，径向是圆心→外圈（填色类型选“径向渐变”时）。Shift 约束 45°。":
        ("Drag across a shape to set its gradient: linear goes start → end, radial goes center → outer edge (when the fill type is Radial Gradient). Shift constrains to 45°.",
         "形の上をドラッグしてグラデーションを設定：線形は始点→終点、円形は中心→外周（塗りの種類が「円形グラデーション」のとき）。Shift で 45° 固定。"),
    "拖动画面；任何工具下按住空格也能临时拖动。": ("Drag to pan the view; hold Space with any tool to pan temporarily.",
                                   "ドラッグで表示を移動。どのツールでも Space を押している間は一時的に移動できます。"),
    "按住左右拖动连续缩放（右放大、左缩小）；单击放大，Alt+单击或右键单击缩小。任何工具下滚轮都能缩放，Shift+滚轮左右滚动，Ctrl+0 适合窗口。":
        ("Drag left / right to zoom continuously (right zooms in, left zooms out); click to zoom in, Alt+click or right-click to zoom out. The mouse wheel zooms with any tool, Shift+wheel scrolls sideways, Ctrl+0 fits the window.",
         "左右にドラッグで連続ズーム（右で拡大、左で縮小）。クリックで拡大、Alt+クリックか右クリックで縮小。どのツールでもホイールでズーム、Shift+ホイールで左右スクロール、Ctrl+0 でウィンドウに合わせる。"),
    # ---- eyedropper / swatches
    "吸管：": ("Eyedropper: ", "スポイト："),
    "吸管：%s（%s）": ("Eyedropper: %s (%s)", "スポイト：%s（%s）"),
    "从对照窗吸到 %s（原图颜色）": ("Sampled %s from the Compare panel (original color)", "比較パネルから %s を取得（元画像の色）"),
    "填色/描边：单击切换当前（前面的是当前），双击选颜色。X 交换，D 默认，/ 设为无。":
        ("Fill / Stroke: click to make one active (the front one is active), double-click to pick a color. X swaps, D resets to default, / sets None.",
         "塗り／線：クリックで切り替え（手前が現在のカラー）、ダブルクリックで色を選択。X で入れ替え、D で初期設定、/ でなし。"),
    "参考图“%s”原色": ("original color of reference \"%s\"", "参考画像「%s」の元の色"),
    "画面": ("canvas", "画面"),
    "屏幕上看到的颜色": ("color as seen on screen", "画面上の見た目の色"),
    "吸到 %s（%s），已放进%s色块；用油漆桶（K）点形状填上": ("Sampled %s (%s) into the %s swatch; click a shape with the Paint Bucket (K) to apply it",
                                              "%s を取得（%s）、%sのカラーに入れました。塗りつぶし（K）で形をクリックして適用"),
    "选择颜色": ("Select Color", "カラーを選択"),
    "色块已改；用油漆桶（K）点形状上色，或直接画新形状": ("Swatch changed; click a shape with the Paint Bucket (K), or just draw a new shape",
                                       "カラーを変更しました。塗りつぶし（K）で形をクリックするか、新しい形を描いてください"),
    "色标颜色": ("Color Stop", "分岐点のカラー"),
    "吸管取样：%s": ("Eyedropper sample size: %s", "スポイトのサンプル範囲：%s"),
    "单个像素": ("Point sample", "指定ポイント"),
    "3×3 平均": ("3 × 3 average", "3 × 3 ピクセルの平均"),
    "5×5 平均": ("5 × 5 average", "5 × 5 ピクセルの平均"),
    "3×3 平均（默认）": ("3 × 3 average (default)", "3 × 3 ピクセルの平均（初期設定）"),
    "5×5 平均（照片有噪点时）": ("5 × 5 average (for noisy photos)", "5 × 5 ピクセルの平均（ノイズの多い写真向け）"),
    "交换填色和描边（X）": ("Swap Fill and Stroke (X)", "塗りと線を入れ替え（X）"),
    "默认：白填色、黑描边（D）": ("Default: white fill, black stroke (D)", "初期設定：白の塗り、黒の線（D）"),
    "当前色块设为无（/）": ("Set the active swatch to None (/)", "現在のカラーをなしに（/）"),
    # ---- dialogs
    "新建": ("New Document", "新規ドキュメント"),
    "空白画板（导入参考图后用钢笔、椭圆自己画）": ("Blank artboard (import references, then draw with the Pen and Ellipse)",
                                   "空のアートボード（参考画像を読み込んでペンや楕円形で描く）"),
    "示例：Lagoon 眼睛（4 个图层，可改，主要用来试功能）": ("Sample: Lagoon eye (4 editable layers, mainly for trying things out)",
                                          "サンプル：Lagoon の目（編集できる 4 レイヤー、機能のお試し用）"),
    "画板宽度": ("Artboard width", "アートボードの幅"),
    "画板高度": ("Artboard height", "アートボードの高さ"),
    "导出 ": ("Export ", "書き出し "),
    "成品尺寸：%.2f × %.2f mm（在 文件 → 文档设置 里改）": ("Output size: %.2f × %.2f mm (change it in File → Document Setup)",
                                            "仕上がりサイズ：%.2f × %.2f mm（ファイル → ドキュメント設定 で変更）"),
    "镜像（反贴 / 背印）": ("Mirror (reverse application / back print)", "反転（裏貼り／裏刷り）"),
    "另外输出白底层（文件名加 _白底）": ("Also write a white underlay layer (file name + _underlay)", "白押さえレイヤーも書き出す（ファイル名に _白押さえ）"),
    "分辨率 DPI": ("Resolution (DPI)", "解像度 (DPI)"),
    "出血": ("Bleed", "裁ち落とし"),
    "文档设置": ("Document Setup", "ドキュメント設定"),
    "图形和参考图按宽度比例一起缩放": ("Scale artwork and references with the width", "アートワークと参考画像を幅に合わせて拡大縮小"),
    # ---- autosave / recent
    "自动保存于 %s": ("Autosaved at %s", "%s に自動保存"),
    "未保存的新文件": ("an unsaved new file", "未保存の新規ファイル"),
    "上次眼贴设计器没有正常退出。\n找到自动保存的设计（%s，%s）。\n要恢复吗？":
        ("EyeDecal Designer did not exit normally last time.\nAn autosaved design was found (%s, %s).\nRestore it?",
         "前回 アイデカール デザイナー が正常に終了しませんでした。\n自動保存されたデザインがあります（%s、%s）。\n復元しますか？"),
    "已恢复自动保存的设计（%s）；记得保存": ("Restored the autosaved design (%s) — remember to save", "自動保存されたデザインを復元しました（%s）。保存を忘れずに"),
    "恢复失败：%s": ("Could not restore: %s", "復元できませんでした：%s"),
    "（没有）": ("(none)", "（なし）"),
    "清空列表": ("Clear List", "リストを消去"),
    "文件已经不在了，已从最近列表里去掉：\n": ("The file no longer exists and was removed from the recent list:\n",
                                "ファイルが見つからないため、最近使用したファイルから削除しました：\n"),
    "参考图不透明度 %d%%": ("Reference opacity %d%%", "参考画像の不透明度 %d%%"),
    "形状不透明度 %d%%": ("Shape opacity %d%%", "形の不透明度 %d%%"),
    # ---- menus
    "文件(&F)": ("&File", "ファイル(&F)"),
    "新建…": ("New…", "新規…"),
    "打开…": ("Open…", "開く…"),
    "最近打开": ("Open Recent", "最近使用したファイルを開く"),
    "保存": ("Save", "保存"),
    "另存为…（SVG / PNG / PDF）": ("Save As… (SVG / PNG / PDF)", "別名で保存…（SVG / PNG / PDF）"),
    "导入参考图…（可多选：立绘、模型照片）": ("Import References… (multiple: artwork, model photos)", "参考画像を読み込み…（複数可：立ち絵、模型写真）"),
    "导出": ("Export", "書き出し"),
    "导出为 PNG 图片…": ("Export as PNG Image…", "PNG 画像として書き出し…"),
    "导出为 PDF（矢量，真实尺寸）…": ("Export as PDF (vector, actual size)…", "PDF として書き出し（ベクター、実寸）…"),
    "导出为 SVG（纯净矢量）…": ("Export as SVG (plain vector)…", "SVG として書き出し（純粋なベクター）…"),
    "导出为 Illustrator .ai（需本机装 Illustrator）…": ("Export as Illustrator .ai (needs Illustrator installed)…",
                                                "Illustrator .ai として書き出し（Illustrator が必要）…"),
    "导出 Illustrator 脚本 .jsx…": ("Export Illustrator Script .jsx…", "Illustrator スクリプト .jsx を書き出し…"),
    "文档设置（画板尺寸）…": ("Document Setup (artboard size)…", "ドキュメント設定（アートボードサイズ）…"),
    "退出": ("Exit", "終了"),
    "编辑(&E)": ("&Edit", "編集(&E)"),
    "撤销": ("Undo", "取り消し"),
    "重做": ("Redo", "やり直し"),
    "剪切": ("Cut", "カット"),
    "复制": ("Copy", "コピー"),
    "粘贴": ("Paste", "ペースト"),
    "原位粘贴": ("Paste in Place", "同じ位置にペースト"),
    "删除": ("Delete", "削除"),
    "全选": ("Select All", "すべてを選択"),
    "取消选择": ("Deselect", "選択を解除"),
    "吸管取参考图原色（关掉则取屏幕上看到的颜色）": ("Eyedropper Samples Reference Original Color (off = color as seen on screen)",
                                     "スポイトで参考画像の元の色を取得（オフ＝画面上の見た目の色）"),
    "吸管取样大小": ("Eyedropper Sample Size", "スポイトのサンプル範囲"),
    "对象(&O)": ("&Object", "オブジェクト(&O)"),
    "水平翻转": ("Flip Horizontal", "水平方向に反転"),
    "垂直翻转": ("Flip Vertical", "垂直方向に反転"),
    "缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）": ("Scale Strokes When Scaling (off by default: traced line widths stay the same)",
                                         "拡大縮小時に線幅も拡大縮小（初期設定はオフ：トレースの線幅を保つ）"),
    "置于顶层": ("Bring to Front", "最前面へ"),
    "前移一层": ("Bring Forward", "前面へ"),
    "后移一层": ("Send Backward", "背面へ"),
    "置于底层": ("Send to Back", "最背面へ"),
    "移到图层": ("Move to Layer", "レイヤーへ移動"),
    "视图(&V)": ("&View", "表示(&V)"),
    "适合窗口": ("Fit in Window", "ウィンドウに合わせる"),
    "实际大小": ("Actual Size", "100% 表示"),
    "放大": ("Zoom In", "ズームイン"),
    "缩小": ("Zoom Out", "ズームアウト"),
    "轮廓模式（只看线条，描摹不挡参考图）": ("Outline Mode (lines only, keeps references visible while tracing)",
                                "アウトライン表示（線だけ表示、トレース中も参考画像が見える）"),
    "图稿半透明（描摹用，不影响导出）": ("Semi-transparent Artwork (for tracing, does not affect export)",
                              "アートワークを半透明に（トレース用、書き出しには影響なし）"),
    "画板白底": ("White Artboard", "アートボードを白に"),
    "帮助(&H)": ("&Help", "ヘルプ(&H)"),
    "工具和快捷键": ("Tools and Shortcuts", "ツールとショートカット"),
    "交换填色描边": ("Swap Fill and Stroke", "塗りと線を入れ替え"),
    "默认颜色": ("Default Fill and Stroke", "初期設定の塗りと線"),
    "设为无": ("None", "なし"),
    "工具": ("Tools", "ツール"),
    # ---- layers panel
    "图层": ("Layers", "レイヤー"),
    "名称": ("Name", "名前"),
    "类型": ("Type", "種類"),
    "不透明": ("Opacity", "不透明度"),
    "显": ("Vis", "表示"),
    "锁": ("Lock", "ロック"),
    "图形都是矢量（路径、开放路径、椭圆），导出 PDF / SVG / AI 时保持矢量": ("All artwork is vector (paths, open paths, ellipses) and stays vector in PDF / SVG / AI exports",
                                                       "アートワークはすべてベクター（パス、オープンパス、楕円形）で、PDF / SVG / AI 書き出しでもベクターのまま"),
    "显示": ("Visible", "表示"),
    "锁定": ("Locked", "ロック"),
    "新建图层": ("New Layer", "新規レイヤー"),
    "在当前图层上面新建图层": ("Create a new layer above the current one", "現在のレイヤーの上に新規レイヤーを作成"),
    "删除选中的形状或图层": ("Delete the selected shapes or layer", "選択した形またはレイヤーを削除"),
    "上移": ("Up", "上へ"),
    "选中形状上移一层；选中图层时整层上移": ("Move the selected shapes up one step; with a layer selected, move the whole layer up",
                                "選択した形を 1 つ上へ。レイヤーを選択しているときはレイヤーごと上へ"),
    "下移": ("Down", "下へ"),
    "选中形状下移一层；选中图层时整层下移": ("Move the selected shapes down one step; with a layer selected, move the whole layer down",
                                "選択した形を 1 つ下へ。レイヤーを選択しているときはレイヤーごと下へ"),
    "右键形状可“移到图层”。双击名称可改名。": ("Right-click a shape for “Move to Layer”. Double-click a name to rename.",
                                 "形を右クリックで「レイヤーへ移動」。名前をダブルクリックで名前変更。"),
    "（剪切到 %s）": (" (clipped to %s)", "（クリップ：%s）"),
    "图层·%d": ("Layer · %d", "レイヤー・%d"),
    "矢量椭圆": ("Ellipse", "楕円形"),
    "矢量路径": ("Path", "パス"),
    "矢量线": ("Open path", "オープンパス"),
    "图层：%s": ("Layer: %s", "レイヤー：%s"),
    "删除图层": ("Delete Layer", "レイヤーを削除"),
    "图层 %d": ("Layer %d", "レイヤー %d"),
    "至少要保留一个图层。": ("At least one layer must remain.", "レイヤーは少なくとも 1 つ必要です。"),
    "删除图层“%s”和里面的 %d 个形状？": ("Delete layer “%s” and the %d shapes on it?", "レイヤー「%s」と中の %d 個の形を削除しますか？"),
    # ---- properties panel
    "属性": ("Properties", "プロパティ"),
    "宽": ("W", "W"),
    "高": ("H", "H"),
    "（毫米）": (" (mm)", "（mm）"),
    "位置尺寸 mm": ("Position / size (mm)", "位置・サイズ (mm)"),
    "填色": ("Fill", "塗り"),
    "无": ("None", "なし"),
    "纯色": ("Solid color", "単色"),
    "线性渐变": ("Linear gradient", "線形グラデーション"),
    "径向渐变": ("Radial gradient", "円形グラデーション"),
    "颜色": ("Color", "カラー"),
    "位置 %": ("Location %", "位置 %"),
    "色标": ("Color stops", "分岐点"),
    "加色标": ("Add stop", "分岐点を追加"),
    "删色标": ("Delete stop", "分岐点を削除"),
    "反向": ("Reverse", "反転"),
    "线性角度": ("Linear angle", "線形の角度"),
    "描边": ("Stroke", "線"),
    "有描边": ("Stroke on", "線あり"),
    "粗细": ("Weight", "線幅"),
    "平头": ("Butt cap", "線端なし"),
    "圆头": ("Round cap", "丸型線端"),
    "方头": ("Projecting cap", "突出線端"),
    "端点": ("Cap", "線端"),
    "尖角": ("Miter join", "マイター結合"),
    "圆角": ("Round join", "ラウンド結合"),
    "斜角": ("Bevel join", "ベベル結合"),
    "拐角": ("Corner", "角の形状"),
    "不透明度": ("Opacity", "不透明度"),
    "图层名": ("Layer name", "レイヤー名"),
    "图层不透明度": ("Layer opacity", "レイヤーの不透明度"),
    "剪切到": ("Clip to", "クリップ"),
    "剪切：本图层只显示在所选形状里面（比如虹膜只露出眼白范围）。": ("Clip: this layer shows only inside the chosen shape (e.g. the iris only inside the white of the eye).",
                                             "クリップ：このレイヤーは選んだ形の内側だけに表示されます（例：虹彩を白目の範囲だけに）。"),
    "（不剪切）": ("(no clipping)", "（クリップなし）"),
    "%s。%s": ("%s. %s", "%s。%s"),
    "矢量对象：导出 PDF / SVG / AI 时保持矢量。": ("Vector object: stays vector in PDF / SVG / AI exports.", "ベクターオブジェクト：PDF / SVG / AI 書き出しでもベクターのまま。"),
    "%d 个形状，不透明度 %d%%。新画的形状会放进这个图层。": ("%d shapes, opacity %d%%. New shapes go on this layer.", "形 %d 個、不透明度 %d%%。新しく描いた形はこのレイヤーに入ります。"),
    "选中 %d 个形状": ("%d shapes selected", "%d 個の形を選択中"),
    "只有你改动的那一项会作用到全部选中的形状。": ("Only the setting you change is applied to all selected shapes. ", "変更した項目だけが選択中のすべての形に適用されます。"),
    "新形状的默认外观（当前图层：%s）": ("Default appearance for new shapes (current layer: %s)", "新しい形の初期設定（現在のレイヤー：%s）"),
    "没选中形状时，这里改的是之后用钢笔、椭圆画出来的颜色和描边。默认无填色 + 细黑描边，方便描摹；画完用油漆桶（K）上色。":
        ("With nothing selected, these settings set the fill and stroke of shapes you draw next with the Pen or Ellipse. The default is no fill plus a thin black stroke for tracing; color shapes afterwards with the Paint Bucket (K).",
         "何も選択していないときは、これからペンや楕円形で描く形の塗りと線を設定します。初期設定は塗りなし＋細い黒線でトレース向き。描いた後に塗りつぶし（K）で色を付けます。"),
    # ---- references / compare
    "参考图": ("References", "参考画像"),
    "导入…": ("Import…", "読み込み…"),
    "适配画板": ("Fit Artboard", "アートボードに合わせる"),
    "勾选=显示。点列表里的参考图（或在画布上 Ctrl+点击）选中它，再用选择工具的外框移动、缩放、旋转；方向键微移。":
        ("Checked = visible. Click a reference in the list (or Ctrl+click it on the canvas) to select it, then move, scale or rotate it with the Selection tool's box; arrow keys nudge.",
         "チェック＝表示。リストの参考画像をクリック（またはキャンバスで Ctrl+クリック）して選択し、選択ツールの枠で移動・拡大縮小・回転。矢印キーで微調整。"),
    "对照窗": ("Compare", "比較"),
    "翻转": ("Flip", "反転"),
    "左右翻转对照图（对照另一只眼）": ("Flip the compare image horizontally (for the other eye)", "比較画像を左右反転（もう片方の目用）"),
    "滚轮缩放、拖动平移；Alt+点击取原图颜色": ("Wheel zooms, drag pans; Alt+click samples the original color", "ホイールでズーム、ドラッグで移動。Alt+クリックで元の色を取得"),
    "单独显示一张参考图（比如立绘），在画布上描模型照片时随时对照。滚轮缩放、拖动平移；吸管工具或按住 Alt 点这里取原图颜色。":
        ("Shows one reference on its own (e.g. the character artwork) to compare with while you trace a model photo on the canvas. Wheel zooms, drag pans; click here with the Eyedropper or Alt+click to sample the original color.",
         "参考画像を 1 枚だけ表示（例：立ち絵）し、キャンバスで模型写真をトレースしながら見比べます。ホイールでズーム、ドラッグで移動。スポイトか Alt+クリックで元の色を取得。"),
    "锁定（画布上不能再选中、拖动）": ("Locked (cannot be selected or dragged on the canvas)", "ロック（キャンバス上で選択・移動できない）"),
    "文件": ("File", "ファイル"),
    "在对照窗里显示": ("Show in Compare", "比較パネルに表示"),
    "（不显示）": ("(none)", "（表示しない）"),
    "  [锁定]": ("  [locked]", "  [ロック]"),
    "参考图：%s": ("Reference: %s", "参考画像：%s"),
    "位图 %d×%d 像素，只用于对照描摹，不会被导出。": ("Bitmap %d × %d px, for tracing only — never exported.", "ビットマップ %d×%d px。トレース用で、書き出されません。"),
    "参考图文件找不到了。": ("The reference file can no longer be found.", "参考画像ファイルが見つかりません。"),
    "拖入了 %d 张参考图": ("Dropped in %d references", "参考画像を %d 枚ドロップしました"),
    "导入参考图（可多选：立绘、模型照片…）": ("Import References (multiple: artwork, model photos…)", "参考画像を読み込み（複数可：立ち絵、模型写真…）"),
    "图片 (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.svg)": ("Images (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.svg)",
                                                               "画像 (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.svg)"),
    "读不了这张图：": ("Cannot read this image: ", "この画像を読み込めません："),
    "参考图文件找不到，无法适配。": ("The reference file cannot be found, so it cannot be fitted.", "参考画像ファイルが見つからないため、合わせられません。"),
    "这些参考图找不到了（被移动或删除）：\n": ("These references can no longer be found (moved or deleted):\n", "次の参考画像が見つかりません（移動または削除されました）：\n"),
    # ---- canvas status
    "未命名": ("Untitled", "名称未設定"),
    "缩放 %.0f%%": ("Zoom %.0f%%", "ズーム %.0f%%"),
    "删除了一个锚点": ("Deleted an anchor point", "アンカーポイントを削除しました"),
    "加了一个锚点": ("Added an anchor point", "アンカーポイントを追加しました"),
    "接着画这条开放路径": ("Continuing this open path", "このオープンパスの続きを描画"),
    "当前图层隐藏或锁定了，换一个图层再画。": ("The current layer is hidden or locked; pick another layer to draw on.", "現在のレイヤーは非表示またはロックされています。別のレイヤーで描いてください。"),
    "当前图层隐藏或锁定了，换一个图层再粘贴。": ("The current layer is hidden or locked; pick another layer to paste into.", "現在のレイヤーは非表示またはロックされています。別のレイヤーにペーストしてください。"),
    # ---- files
    "当前文件有改动，要先保存吗？": ("The current file has changes. Save them first?", "現在のファイルは変更されています。先に保存しますか？"),
    "打开": ("Open", "開く"),
    "眼贴设计 SVG (*.svg);;旧版设计文件 (*.json);;所有文件 (*.*)": ("EyeDecal SVG (*.svg);;Old design files (*.json);;All files (*.*)",
                                                     "アイデカール SVG (*.svg);;旧形式のデザイン (*.json);;すべてのファイル (*.*)"),
    "这个 SVG 不是眼贴设计器保存的，没有可编辑数据。\n要把它作为参考图导入到当前文件吗？": ("This SVG was not saved by EyeDecal Designer and has no editable data.\nImport it into the current file as a reference?",
                                                         "この SVG は アイデカール デザイナー で保存されたものではなく、編集データがありません。\n参考画像として現在のファイルに読み込みますか？"),
    "打开失败：%s": ("Could not open: %s", "開けませんでした：%s"),
    "眼贴.svg": ("eye-decal.svg", "アイデカール.svg"),
    "眼贴": ("eye-decal", "アイデカール"),
    "眼贴设计 SVG：普通矢量图，能直接看图，也能用本软件再打开编辑 (*.svg)": ("EyeDecal SVG: a normal vector image that any viewer opens and this app can edit again (*.svg)",
                                                        "アイデカール SVG：普通のベクター画像。そのまま見られ、このソフトで再編集もできる (*.svg)"),
    "PNG 图片（只导出图片，不能再编辑）(*.png)": ("PNG image (picture only, cannot be edited again) (*.png)", "PNG 画像（画像のみ、再編集不可）(*.png)"),
    "PDF（矢量，真实尺寸）(*.pdf)": ("PDF (vector, actual size) (*.pdf)", "PDF（ベクター、実寸）(*.pdf)"),
    "已导出图片：%s。要能再编辑，请另存为 SVG。": ("Exported image: %s. To keep it editable, Save As SVG.", "画像を書き出しました：%s。再編集するには SVG で保存してください。"),
    "已导出为 %s：\n%s\n\n这种文件不能再编辑；要保留可编辑的设计，请再“另存为 SVG”。": ("Exported as %s:\n%s\n\nThis file cannot be edited again; to keep an editable design, also use “Save As” SVG.",
                                                            "%s として書き出しました：\n%s\n\nこのファイルは再編集できません。編集できるデザインを残すには「別名で保存」で SVG も保存してください。"),
    "保存失败：%s": ("Could not save: %s", "保存できませんでした：%s"),
    "已保存：%s（SVG 矢量图，Illustrator、浏览器都能打开）": ("Saved: %s (SVG vector image — opens in Illustrator and browsers)", "保存しました：%s（SVG ベクター画像。Illustrator やブラウザーで開けます）"),
    "PNG 图片 (*.png)": ("PNG image (*.png)", "PNG 画像 (*.png)"),
    "Illustrator 脚本 (*.jsx)": ("Illustrator script (*.jsx)", "Illustrator スクリプト (*.jsx)"),
    "_导出": ("_export", "_書き出し"),
    "导出失败：%s": ("Export failed: %s", "書き出しできませんでした：%s"),
    "已导出：": ("Exported: ", "書き出しました："),
    "；": ("; ", "；"),
    "_白底.png": ("_underlay.png", "_白押さえ.png"),
    "_白底.pdf": ("_underlay.pdf", "_白押さえ.pdf"),
    # ---- help (F1)
    "%s（%s）：%s": ("%s (%s): %s", "%s（%s）：%s"),
    "X 交换填色描边；D 默认颜色；/ 当前色块设为无": ("X swap fill and stroke; D default colors; / set the active swatch to None",
                                     "X 塗りと線を入れ替え、D 初期設定の色、/ 現在のカラーをなしに"),
    "Ctrl+Z 撤销（钢笔画到一半时撤上一个点），Ctrl+Y 重做；Ctrl+C/V 复制粘贴，Ctrl+Shift+V 原位粘贴；Delete 删除":
        ("Ctrl+Z undo (removes the last point while drawing with the Pen), Ctrl+Y redo; Ctrl+C/V copy and paste, Ctrl+Shift+V paste in place; Delete deletes",
         "Ctrl+Z 取り消し（ペンで描画中は直前の点を取り消し）、Ctrl+Y やり直し。Ctrl+C/V コピー＆ペースト、Ctrl+Shift+V 同じ位置にペースト。Delete 削除"),
    "方向键微移 0.01 mm，Shift+方向键 0.1 mm；Ctrl+] / Ctrl+[ 前移/后移一层；Esc 取消选择":
        ("Arrow keys nudge 0.01 mm, Shift+arrow 0.1 mm; Ctrl+] / Ctrl+[ bring forward / send backward; Esc deselects",
         "矢印キーで 0.01 mm 移動、Shift+矢印キーで 0.1 mm。Ctrl+] / Ctrl+[ 前面へ／背面へ。Esc 選択を解除"),
    "Ctrl+0 适合窗口；Ctrl+1 实际大小；滚轮缩放，Shift+滚轮左右滚动；空格或中键拖动画面":
        ("Ctrl+0 fit in window; Ctrl+1 actual size; wheel zooms, Shift+wheel scrolls sideways; Space or middle button drags the view",
         "Ctrl+0 ウィンドウに合わせる、Ctrl+1 100% 表示。ホイールでズーム、Shift+ホイールで左右スクロール。Space か中ボタンのドラッグで表示を移動"),
    "视图 → 轮廓模式（Ctrl+Shift+Y）/ 图稿半透明：描摹时不挡参考图":
        ("View → Outline Mode (Ctrl+Shift+Y) / Semi-transparent Artwork: keep references visible while tracing",
         "表示 → アウトライン表示（Ctrl+Shift+Y）／アートワークを半透明に：トレース中も参考画像が見える"),
    "Ctrl+S 保存为 SVG（普通矢量图，可再编辑）；另存为可直接选 PNG / PDF；文件 → 导出 还有 SVG / AI":
        ("Ctrl+S saves as SVG (a normal vector image you can edit again); Save As can also pick PNG / PDF; File → Export also offers SVG / AI",
         "Ctrl+S で SVG 保存（普通のベクター画像、再編集可）。別名で保存では PNG / PDF も選べます。ファイル → 書き出し では SVG / AI も"),
    # ---- language menu
    "界面语言": ("Language", "表示言語"),
    "界面语言已切换，需要重新打开窗口才生效。现在重新打开吗？\n（当前文件会先提示保存）": (
        "The interface language changes after the window reopens. Reopen it now?\n(You will be asked to save the current file first.)",
        "表示言語はウィンドウを開き直すと切り替わります。今すぐ開き直しますか？\n（現在のファイルは先に保存の確認があります）"),
    # ---- core.py
    "图层 1": ("Layer 1", "レイヤー 1"),
    "路径 %d": ("Path %d", "パス %d"),
    "椭圆 %d": ("Ellipse %d", "楕円形 %d"),
    "，%d 段": (", %d subpaths", "、%d サブパス"),
    "矢量路径 · %d 个锚点 · %s%s": ("Vector path · %d anchors · %s%s", "ベクターパス・アンカー %d 個・%s%s"),
    "闭合": ("closed", "クローズ"),
    "开放": ("open", "オープン"),
    "无填色": ("no fill", "塗りなし"),
    "纯色 %s": ("solid %s", "単色 %s"),
    "线性渐变 %d 色标": ("linear gradient, %d stops", "線形グラデーション 分岐点 %d"),
    "径向渐变 %d 色标": ("radial gradient, %d stops", "円形グラデーション 分岐点 %d"),
    "描边 %s %.3g mm": ("stroke %s %.3g mm", "線 %s %.3g mm"),
    "无描边": ("no stroke", "線なし"),
    "%s · %s · %s · 不透明度 %d%%": ("%s · %s · %s · opacity %d%%", "%s · %s · %s · 不透明度 %d%%"),
    "写不了文件：": ("Cannot write file: ", "ファイルを書き込めません："),
    "这个 SVG 不是眼贴设计器保存的（没有可编辑数据）。": ("This SVG was not saved by EyeDecal Designer (it has no editable data).",
                                       "この SVG は アイデカール デザイナー で保存されたものではありません（編集データなし）。"),
    "不认识的文件格式": ("Unknown file format", "不明なファイル形式"),
    "Illustrator 脚本没有完成：%s": ("The Illustrator script did not finish: %s", "Illustrator スクリプトが完了しませんでした：%s"),
    "这台电脑上没有可用的 Illustrator（没有注册 Illustrator.Application）。可以改用导出 SVG 或 PDF，再用 Illustrator 打开。":
        ("No usable Illustrator on this computer (Illustrator.Application is not registered). Export SVG or PDF instead and open that in Illustrator.",
         "このコンピューターで使える Illustrator がありません（Illustrator.Application が未登録）。SVG か PDF で書き出して Illustrator で開いてください。"),
    "Illustrator 没有响应（%s）。请把 Illustrator 关掉，或在它里面关掉弹出的对话框后再导出一次。":
        ("Illustrator is not responding (%s). Close Illustrator, or close any dialog open in it, then export again.",
         "Illustrator が応答しません（%s）。Illustrator を終了するか、表示中のダイアログを閉じてからもう一度書き出してください。"),
    # ---- prepress.py / preflight, A4 trial sheet, White plate
    "_White专色": ("_White-spot", "_White特色"),
    "_试贴整版": ("_trial-sheet", "_試し貼りシート"),
    "“%s”不透明度低于 50%%，下面不铺白墨（印出来是透明色，透出模型底色）。": (
        "\u201c%s\u201d is below 50%% opacity: no white ink under it (it prints as a transparent tint over the model).",
        "「%s」は不透明度 50%% 未満のため下に白インクを敷きません（透明色で印刷され、下地の色が透けます）。"),
    "“%s”有一部分在画板外，导出时会被裁掉。": ("Part of \u201c%s\u201d is outside the artboard and will be cut off on export.",
                                    "「%s」の一部がアートボードの外にあり、書き出し時に切れます。"),
    "“%s”的描边只有 %.3f mm，细于 %.2f mm，印出来容易断。": (
        "The stroke of \u201c%s\u201d is only %.3f mm, thinner than %.2f mm; it may print broken.",
        "「%s」の線幅は %.3f mm で %.2f mm より細く、印刷でかすれやすいです。"),
    "\u3000印前检查：%d 条警告（文件 → 印前检查 看位置）": ("  Preflight: %d warnings (File > Preflight shows where)",
                                              "　プリフライト：警告 %d 件（ファイル → プリフライト で位置を確認）"),
    "一张 A4 上排几档大小（每档几对：这只眼 + 另一只眼），带 20 mm 标尺。同时输出彩色 PDF 和位置完全一致的 White 专色 PDF。打印时选“实际大小 / 100%”。": (
        "Lays out several sizes on one A4 page (each size: some pairs of this eye + the other eye) with a 20 mm ruler. "
        "Writes a colour PDF and a White spot-colour PDF in exactly the same positions. Print at \"Actual size / 100%\".",
        "A4 1 枚に複数のサイズを並べます（各サイズ数ペア：この目＋もう片方の目）。20 mm スケール付き。カラー PDF と、"
        "位置が完全に一致する White 特色 PDF を同時に書き出します。印刷は「実際のサイズ / 100%」で。"),
    "不透明度低于 50% 的形状下面不铺白墨": ("No white ink under shapes below 50% opacity", "不透明度 50% 未満のシェイプの下には白インクを敷かない"),
    "印前检查": ("Preflight", "プリフライト"),
    "印前检查…（细线、碎块、白墨）": ("Preflight… (thin lines, crumbs, white ink)", "プリフライト…（細線・小片・白インク）"),
    "另一只眼用水平镜像": ("Other eye = horizontal mirror", "もう片方の目は左右反転"),
    "大小档（%，逗号隔开）": ("Sizes (%, comma separated)", "サイズ（%、カンマ区切り）"),
    "导出试贴整版 A4": ("Export A4 trial sheet", "A4 試し貼りシートを書き出し"),
    "导出试贴整版 A4（彩色 + White 专色 PDF）…": ("Export A4 trial sheet (colour + White spot PDF)…",
                                       "A4 試し貼りシートを書き出し（カラー＋White 特色 PDF）…"),
    "已导出试贴整版（%d 个眼贴）：": ("Exported the trial sheet (%d decals): ", "試し貼りシートを書き出しました（デカール %d 個）："),
    "有 %.3f mm² 的彩色线条细于 %.2f mm（预览里标红），印刷容易断线或缺墨。": (
        "%.3f mm² of colour is thinner than %.2f mm (red in the preview); it may print broken or faint.",
        "%.3f mm² のカラーが %.2f mm より細く（プレビューの赤）、途切れたりかすれたりしやすいです。"),
    "有 %.3f mm² 的白墨细于 %.2f mm（预览里标蓝），这些地方白墨大多印不出来，颜色会偏透。": (
        "%.3f mm² of white ink is thinner than %.2f mm (blue in the preview); white rarely prints there, so the colour looks see-through.",
        "%.3f mm² の白インクが %.2f mm より細く（プレビューの青）、白がほぼ乗らないため色が透けます。"),
    "有 %d 个独立小碎块面积小于 %.2f mm²（预览里画橙圈），泡水揭膜时容易掉。": (
        "%d separate crumbs are smaller than %.2f mm² (orange circles); they tend to come off when the decal is soaked.",
        "%d 個の独立した小片が %.2f mm² 未満です（オレンジの円）。水に浸けて剥がすときに取れやすいです。"),
    "标准：彩色线条 ≥ 0.10 mm，白墨 ≥ 0.15 mm，独立小块 ≥ 0.02 mm²。红 = 彩色太细，蓝 = 白墨太细，黄 = 细缝，橙圈 = 小碎块。": (
        "Limits: colour lines ≥ 0.10 mm, white ink ≥ 0.15 mm, separate pieces ≥ 0.02 mm². Red = colour too thin, "
        "blue = white too thin, yellow = narrow gaps, orange circle = crumbs.",
        "基準：カラーの線 ≥ 0.10 mm、白インク ≥ 0.15 mm、独立した小片 ≥ 0.02 mm²。赤＝カラーが細い、青＝白が細い、"
        "黄＝狭いすき間、オレンジの円＝小片。"),
    "每档几对": ("Pairs per size", "サイズごとのペア数"),
    "没有发现问题。": ("No problems found.", "問題は見つかりませんでした。"),
    "画板上没有可见的形状，导出会是空白。": ("There are no visible shapes on the artboard; the export would be blank.",
                                "アートボードに表示中のシェイプがないため、書き出しは空白になります。"),
    "白墨内缩": ("White choke", "白インクの縮小"),
    "白墨比彩色往里缩一点，套印有偏差时边上不露白（印厂常用 0.03–0.05 mm）": (
        "Shrinks the white a little inside the colour so slight misregistration shows no white rim (printers use 0.03–0.05 mm)",
        "白をカラーより少し内側に縮め、見当ずれで縁に白が出ないようにします（印刷所では 0.03〜0.05 mm が一般的）"),
    "白墨没有内缩，套印稍有偏差就会在边上露白边（建议 0.03–0.05 mm）。": (
        "The white is not choked: any misregistration shows a white rim (0.03–0.05 mm recommended).",
        "白インクが縮小されていないため、少しの見当ずれで縁に白が出ます（0.03〜0.05 mm 推奨）。"),
    "白底 PDF 用 White 专色（印厂 RIP 直接认作白墨版）": ("The white PDF uses the spot colour \"White\" (the printer's RIP takes it as the white plate)",
                                           "白版 PDF は特色「White」を使用（印刷所の RIP がそのまま白版として扱います）"),
    "形状之间有极窄的缝（窄于 0.03 mm，共 %.3f mm²，预览里标黄），印出来是白线或糊成一片。让上面的形状盖过下面一点。": (
        "There are gaps narrower than 0.03 mm between shapes (%.3f mm², yellow in the preview); they print as white lines or "
        "fill in. Let the upper shape overlap the lower one a little.",
        "シェイプ間に 0.03 mm より狭いすき間があります（計 %.3f mm²、プレビューの黄）。白い線になるか潰れます。"
        "上のシェイプを下に少し重ねてください。"),
    "Ctrl+Shift+K 印前检查（细线、碎块、细缝）；文件 → 导出 → 试贴整版 A4（彩色 + White 专色 PDF，95/100/105%）": (
        "Ctrl+Shift+K preflight (thin lines, crumbs, gaps); File > Export > A4 trial sheet (colour + White spot PDF, 95/100/105%)",
        "Ctrl+Shift+K プリフライト（細線・小片・すき間）；ファイル → 書き出し → A4 試し貼りシート（カラー＋White 特色 PDF、95/100/105%）"),
    "白墨版是空的：所有形状都比 %.2f mm 还细（内缩后没剩下），白底文件会是空白。细线下面本来就铺不上白墨；要白底就把形状画粗，或把“白墨内缩”调小。": (
        "The white plate is empty: every shape is thinner than %.2f mm (nothing is left after the choke), so the white file will be blank. "
        "Thin lines cannot carry white ink anyway; draw the shapes thicker or lower the white choke if you need white.",
        "白版が空です：すべてのシェイプが %.2f mm より細く（縮小後に何も残らない）、白押さえファイルは空白になります。"
        "細い線にはもともと白インクが乗りません。白が必要ならシェイプを太くするか「白インクの縮小」を小さくしてください。"),
    # ---- CMYK export (v2.6.1)
    "ICC 色彩配置 (*.icc *.icm)": ("ICC colour profiles (*.icc *.icm)", "ICC カラープロファイル (*.icc *.icm)"),
    "RGB（印厂自己转色）": ("RGB (printer converts)", "RGB（変換は印刷所）"),
    "、": (", ", "、"),
    "其他…": ("Other…", "その他…"),
    "印刷色彩配置": ("Print colour profile", "印刷用プロファイル"),
    "导出 CMYK PDF": ("Export CMYK PDF", "CMYK PDF を書き出し"),
    "导出为 CMYK PDF（印刷四色，按 ICC 色彩配置转换）…": ("Export as CMYK PDF (process colours, converted with an ICC profile)…",
                                               "CMYK PDF で書き出し（プロセス 4 色、ICC プロファイルで変換）…"),
    "彩色版": ("Colour plate", "カラー版"),
    "所有颜色都在这个印刷色域里，转 CMYK 后基本不变。": ("Every colour is inside this printing gamut and barely changes in CMYK.",
                                       "すべての色がこの印刷色域内にあり、CMYK にしてもほぼ変わりません。"),
    "打不开色彩配置文件：%s": ("Cannot open the colour profile: %s", "カラープロファイルを開けません：%s"),
    "请先选一个 CMYK 色彩配置文件（问印厂要，或用 Japan Color 2001 Coated）。": (
        "Choose a CMYK colour profile first (ask the printer, or use Japan Color 2001 Coated).",
        "先に CMYK カラープロファイルを選んでください（印刷所に確認するか、Japan Color 2001 Coated を使用）。"),
    "这不是可用的 CMYK 色彩配置文件（ICC v2/v4 印刷配置，如 Japan Color 2001 Coated）：%s": (
        "This is not a usable CMYK colour profile (an ICC v2/v4 print profile such as Japan Color 2001 Coated): %s",
        "使用できる CMYK カラープロファイルではありません（Japan Color 2001 Coated などの ICC v2/v4 印刷用）：%s"),
    "这些颜色转 CMYK 后会变（左 = 屏幕，右 = 印出来大致的样子，ΔE 越大变得越多）：": (
        "These colours change in CMYK (left = screen, right = roughly how it prints; the bigger ΔE, the bigger the change):",
        "次の色は CMYK で変わります（左＝画面、右＝印刷のおおよその見え方。ΔE が大きいほど変化が大きい）："),
    "这台电脑上没找到 CMYK 色彩配置文件，请点“其他…”选印厂给的 .icc 文件。": (
        "No CMYK colour profile was found on this computer; click \"Other…\" and choose the .icc file from your printer.",
        "このコンピューターに CMYK カラープロファイルが見つかりません。「その他…」で印刷所の .icc ファイルを選んでください。"),
    "选印厂给的 .icc / .icm 色彩配置文件": ("Choose the .icc / .icm profile your printer gave you", "印刷所の .icc / .icm プロファイルを選択"),
    "选择 CMYK 色彩配置文件": ("Choose a CMYK colour profile", "CMYK カラープロファイルを選択"),
    "（还有 %d 个）": (" (%d more)", "（ほか %d 色）"),
}
