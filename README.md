**简体中文** | [English](README.en.md) | [日本語](README.ja.md)

# 眼贴设计器 EyeDecal Designer

给手办画眼睛水贴的 Windows 桌面软件：把角色立绘、手办照片当参考图叠在画板下面，用 Illustrator 那样的钢笔描出眼睛，
上色、渐变、描边，然后按真实尺寸（毫米）导出 PNG / PDF / SVG / Illustrator .ai 去打印水贴。

A Windows desktop tool for drawing waterslide eye decals for figures: trace over character art and figure photos with an
Illustrator-style pen, colour with fills, gradients and strokes, and export at real size (mm) to PNG / PDF / SVG / .ai.

![screenshot](docs/screenshot.png)

## 功能

- **多张参考图 + 对照窗**：立绘、手办照片同时导入，叠在画板下面描；另一张放在对照窗里随时对比，可左右翻转对另一只眼
- **钢笔为主**：单击角点、拖出曲线，Alt 拆手柄、Shift 45°；点线段加锚点、点锚点删锚点、点端点接着画；光标提示这一下会做什么
- **直接选择**：多选锚点一起拖、拖手柄、双击切换角点/平滑点
- **自由变换框**（像 Photoshop）：拖边角缩放（Shift 等比、Alt 以中心），角外侧旋转（Shift 15°）；参考图也用同一个框
- **吸管取原色**：默认取参考图原始像素，不受参考图透明度、上面画的形状影响；对照窗里也能吸。吸管只把颜色放进色块，用油漆桶点形状才上色
- **拖拽导入**：图片直接拖进窗口就成为参考图；Ctrl+点击取消选中、Ctrl 临时选择工具，和 Illustrator 一样
- **油漆桶、线性/径向渐变、描边**（粗细、端点、拐角）、形状/图层不透明度、图层剪切
- **不怕崩溃**：每分钟自动保存，异常退出后下次打开可恢复；记住窗口布局、文件夹、导出选项，有“最近打开”
- **界面三语**：简体中文 / English / 日本語，默认跟随系统语言，可在 视图 → 界面语言 里切换（会记住）；英日文工具名按 Illustrator 对应版本的叫法
- **保存为 SVG**：普通矢量图，Illustrator、浏览器都能直接打开，用本软件打开还能接着改
- **交印厂**：印前检查（标出细于 0.10 mm 的线、印不出的白墨、发丝细缝、泡水会掉的小碎块）；白墨版按印厂习惯内缩 0.03 mm、用 White 专色 PDF；一键导出 A4 试贴整版（95/100/105%、左右眼成对、20 mm 标尺）；可导出 CMYK PDF/X-4（按 Japan Color / FOGRA 等 ICC 配置转换，提示会变色的颜色）
- **眉眼套件**（文件 → 眉眼套件）：画面左眼、右眼、左眉、右眉四件存成一个 `.eyeset` 工程；导入已经按脸部展开的四张透明 PNG，单件替换、跨件撤销、按实物头宽统一缩放；整套印前检查（按每档最终毫米查细线、白墨内缩、泡水会掉的小点）并导出 A4 整套试印（原像素无损嵌入的彩色 PDF + 位置一致的 White 专色 PDF）；导出底图给 Photoshop 批改、按图层原位置读回意见；载入同一颗头的摆正 / 装配两个姿势，一份画稿看四个视角，局部展开生成可印的四片并贴回头模核对，导出 ZBrush 交付包。说明见 [眉眼套件使用说明.txt](眉眼套件使用说明.txt)
- **导出**：PNG（DPI、出血、镜像、白底层）、PDF（矢量、真实尺寸）、纯净 SVG、Illustrator 脚本 .jsx；
  本机装了 Illustrator 时可直接生成 .ai（图层、渐变位置、剪切、隐藏都保留，已在 Illustrator 2026 实测）

详细操作见 [使用说明.md](使用说明.md)，软件里按 F1 看全部快捷键。

## 下载

到 [Releases](https://github.com/regdiliKUN/eye-decal-designer/releases) 下载压缩包，解压后双击 `眼贴设计器.exe`，不用装 Python。

## 从源码运行

需要 Python 3.12+、PySide6；导出 .ai 还需要 pywin32 和本机的 Illustrator。

```
pip install PySide6 pywin32
python run.py
```

眉眼套件的展开、印前检查还需要 numpy 和 scipy：`pip install numpy scipy`。

打包：

```
pip install pyinstaller
python -m PyInstaller --noconfirm --windowed --name 眼贴设计器 --icon eyedecal.ico --add-data "eyedecal/template_lagoon.json;eyedecal" run.py
```

命令行导出（不开窗口）：`眼贴设计器.exe --export <文件.svg | template> <输出.png|pdf|svg|jsx|ai> [--mirror]`

## 测试

- `tests/test_core.py`、`tests/test_gui.py`：离屏测试（Qt offscreen，不动真实鼠标）。部分用例会用到作者本机的参考图路径，换机器需要改 `REF`。
- `tests/run_all_set_tests.ps1`：一次跑完原有离屏测试和眉眼套件测试（`test_set_*`、`test_review`、`test_head_*`、`test_unfold`、`test_zb_delivery`）。头模相关的用例需要作者的私有样本，用环境变量 `EYEDECAL_CASE_DIR` 指定，没有时自动跳过。
- `vmtest/`：在 VMware 测试虚拟机里用**真实鼠标键盘**跑的界面测试框架（15 组约 1000 项检查，含完整工作流、全部菜单快捷键、健壮性压力、三种界面语言切换），说明见 `vmtest/README_agents.md`。
  应用里的 `eyedecal/testhook.py` 只在设置了环境变量 `EYEDECAL_TESTHOOK` 时启用，只读状态，不改文档。
- `ai_test/run_ai_test.py`：用本机 Illustrator 打开导出的 .ai，逐项读回并和本软件渲染逐像素对比。

## 许可

AGPL-3.0
