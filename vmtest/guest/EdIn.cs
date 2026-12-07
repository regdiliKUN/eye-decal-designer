// EdIn.cs - guest-side input / window helper for driving EyeDecal (copied from AiPen.cs) with real
// (OS-level) mouse and keyboard events. ASCII only on purpose.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace EdIn
{
    public class WinInfo
    {
        public long Hwnd;
        public int Pid;
        public string Cls;
        public string Title;
        public int L, T, R, B;
        public bool Visible;
        public int Depth;
        public override string ToString()
        {
            return string.Format("{0}0x{1:X} cls='{2}' title='{3}' rect=({4},{5})-({6},{7}) {8}x{9} vis={10}",
                new string(' ', Depth * 2), Hwnd, Cls, Title, L, T, R, B, R - L, B - T, Visible ? 1 : 0);
        }
    }

    public static class Native
    {
        [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
        [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }

        [StructLayout(LayoutKind.Sequential)]
        struct MOUSEINPUT { public int dx; public int dy; public uint mouseData; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
        [StructLayout(LayoutKind.Sequential)]
        struct KEYBDINPUT { public ushort wVk; public ushort wScan; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
        [StructLayout(LayoutKind.Sequential)]
        struct HARDWAREINPUT { public uint uMsg; public ushort wParamL; public ushort wParamH; }
        [StructLayout(LayoutKind.Explicit)]
        struct INPUTUNION
        {
            [FieldOffset(0)] public MOUSEINPUT mi;
            [FieldOffset(0)] public KEYBDINPUT ki;
            [FieldOffset(0)] public HARDWAREINPUT hi;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct INPUT { public uint type; public INPUTUNION u; }

        const uint INPUT_MOUSE = 0, INPUT_KEYBOARD = 1;
        const uint MOUSEEVENTF_MOVE = 0x0001, MOUSEEVENTF_LEFTDOWN = 0x0002, MOUSEEVENTF_LEFTUP = 0x0004,
                   MOUSEEVENTF_RIGHTDOWN = 0x0008, MOUSEEVENTF_RIGHTUP = 0x0010,
                   MOUSEEVENTF_VIRTUALDESK = 0x4000, MOUSEEVENTF_ABSOLUTE = 0x8000;
        const uint KEYEVENTF_EXTENDEDKEY = 0x0001, KEYEVENTF_KEYUP = 0x0002, KEYEVENTF_UNICODE = 0x0004;

        public const ushort VK_SHIFT = 0x10, VK_CONTROL = 0x11, VK_MENU = 0x12, VK_ESCAPE = 0x1B,
                            VK_RETURN = 0x0D, VK_TAB = 0x09, VK_DELETE = 0x2E, VK_BACK = 0x08, VK_SPACE = 0x20;

        [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
        [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
        [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
        [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
        [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code, uint mapType);
        [DllImport("user32.dll")] static extern short VkKeyScan(char ch);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder sb, int n);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder sb, int n);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        delegate bool EnumProc(IntPtr h, IntPtr lp);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr lp);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lp);
        [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
        [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
        [DllImport("user32.dll")] static extern IntPtr GetKeyboardLayout(uint threadId);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadKeyboardLayout(string id, uint flags);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr wp, IntPtr lp);
        [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool attach);
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr v);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] static extern uint GetDpiForSystem();
        [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);

        // ---------- timing knobs (ms) ----------
        public static int Steps = 12;      // intermediate moves per drag leg
        public static int StepMs = 8;      // pause per intermediate move
        public static int SettleMs = 45;   // pause around button/key transitions
        public static int NodeGapMs = 90;  // pause after each completed node
        public static int DwellMs = 300;   // hold still at a drag end before Alt / release (CPU preview redraw is slow)

        // make sure the app has processed the final drag position: nudge 1 px and back, then wait
        public static void Dwell(int x, int y)
        {
            // hold still at the point (used before pressing Alt; the split then happens at this point)
            MoveTo(x, y); Thread.Sleep(DwellMs);
        }

        // Illustrator applies each drag position only when the NEXT mouse move arrives; the move right
        // before the button-up is dropped. So after reaching the target send one more (throw-away) move.
        public static void DwellRelease(int x, int y)
        {
            MoveTo(x, y); Thread.Sleep(DwellMs);
            MoveTo(x + 2, y); Thread.Sleep(DwellMs / 2);
        }

        public static string DpiInit()
        {
            bool ok = false;
            try { ok = SetProcessDpiAwarenessContext(new IntPtr(-4)); } catch { }
            if (!ok) { try { ok = SetProcessDPIAware(); } catch { } }
            uint sys = 0; try { sys = GetDpiForSystem(); } catch { }
            return "dpiAwareSet=" + ok + " systemDpi=" + sys + " virt=" + VirtualScreen();
        }

        public static string VirtualScreen()
        {
            return GetSystemMetrics(76) + "," + GetSystemMetrics(77) + "," + GetSystemMetrics(78) + "," + GetSystemMetrics(79);
        }

        public static uint WindowDpi(long h) { try { return GetDpiForWindow(new IntPtr(h)); } catch { return 0; } }

        static void Send(INPUT inp)
        {
            INPUT[] a = new INPUT[] { inp };
            uint n = SendInput(1, a, Marshal.SizeOf(typeof(INPUT)));
            if (n != 1) throw new Exception("SendInput failed, err=" + Marshal.GetLastWin32Error());
        }

        static void Mouse(int dx, int dy, uint flags)
        {
            INPUT i = new INPUT();
            i.type = INPUT_MOUSE;
            i.u.mi.dx = dx; i.u.mi.dy = dy; i.u.mi.dwFlags = flags;
            Send(i);
        }

        public static void Key(ushort vk, bool up)
        {
            INPUT i = new INPUT();
            i.type = INPUT_KEYBOARD;
            i.u.ki.wVk = vk;
            i.u.ki.wScan = (ushort)MapVirtualKey(vk, 0);
            uint f = up ? KEYEVENTF_KEYUP : 0;
            if ((vk >= 0x21 && vk <= 0x28) || vk == 0x2D || vk == 0x2E) f |= KEYEVENTF_EXTENDEDKEY;
            i.u.ki.dwFlags = f;
            Send(i);
        }

        public static void Tap(ushort vk, int holdMs)
        {
            Key(vk, false); Thread.Sleep(holdMs); Key(vk, true);
        }

        // mods: bit 1 = shift, 2 = ctrl, 4 = alt
        public static void Chord(int mods, ushort vk)
        {
            if ((mods & 2) != 0) { Key(VK_CONTROL, false); Thread.Sleep(15); }
            if ((mods & 4) != 0) { Key(VK_MENU, false); Thread.Sleep(15); }
            if ((mods & 1) != 0) { Key(VK_SHIFT, false); Thread.Sleep(15); }
            Tap(vk, 30);
            Thread.Sleep(15);
            if ((mods & 1) != 0) { Key(VK_SHIFT, true); Thread.Sleep(15); }
            if ((mods & 4) != 0) { Key(VK_MENU, true); Thread.Sleep(15); }
            if ((mods & 2) != 0) { Key(VK_CONTROL, true); Thread.Sleep(15); }
        }

        public static void TypeAscii(string s, int gapMs)
        {
            foreach (char ch in s)
            {
                short r = VkKeyScan(ch);
                if (r == -1) throw new Exception("cannot type char " + (int)ch);
                ushort vk = (ushort)(r & 0xFF);
                int sh = (r >> 8) & 0xFF;
                Chord(sh & 7, vk);
                Thread.Sleep(gapMs);
            }
        }

        public static string MoveTo(int x, int y)
        {
            int vx = GetSystemMetrics(76), vy = GetSystemMetrics(77), vw = GetSystemMetrics(78), vh = GetSystemMetrics(79);
            int nx = (int)Math.Round((x - vx) * 65535.0 / Math.Max(1, vw - 1));
            int ny = (int)Math.Round((y - vy) * 65535.0 / Math.Max(1, vh - 1));
            Mouse(nx, ny, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK);
            POINT p; GetCursorPos(out p);
            if (p.X != x || p.Y != y)
            {
                SetCursorPos(x, y);
                POINT q; GetCursorPos(out q);
                return "fix(" + p.X + "," + p.Y + ")->(" + q.X + "," + q.Y + ")";
            }
            return "";
        }

        public static string CursorPos() { POINT p; GetCursorPos(out p); return p.X + "," + p.Y; }

        public static void LeftDown() { Mouse(0, 0, MOUSEEVENTF_LEFTDOWN); }
        public static void LeftUp() { Mouse(0, 0, MOUSEEVENTF_LEFTUP); }

        public static void Glide(int x0, int y0, int x1, int y1)
        {
            int n = Math.Max(1, Steps);
            for (int i = 1; i <= n; i++)
            {
                double t = (double)i / n;
                MoveTo((int)Math.Round(x0 + (x1 - x0) * t), (int)Math.Round(y0 + (y1 - y0) * t));
                Thread.Sleep(StepMs);
            }
        }

        public static void Click(int x, int y)
        {
            MoveTo(x, y); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            LeftUp(); Thread.Sleep(SettleMs);
        }

        public static void DoubleClick(int x, int y)
        {
            MoveTo(x, y); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(30); LeftUp(); Thread.Sleep(60);
            LeftDown(); Thread.Sleep(30); LeftUp(); Thread.Sleep(SettleMs);
        }

        // generic drag with optional modifier held for the whole drag (mods bitmask as Chord)
        public static void Drag(int x0, int y0, int x1, int y1, int mods)
        {
            MoveTo(x0, y0); Thread.Sleep(SettleMs);
            if ((mods & 4) != 0) { Key(VK_MENU, false); Thread.Sleep(SettleMs); }
            if ((mods & 1) != 0) { Key(VK_SHIFT, false); Thread.Sleep(SettleMs); }
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(x0, y0, x1, y1); DwellRelease(x1, y1);
            LeftUp(); Thread.Sleep(SettleMs);
            if ((mods & 1) != 0) { Key(VK_SHIFT, true); Thread.Sleep(SettleMs); }
            if ((mods & 4) != 0) { Key(VK_MENU, true); Thread.Sleep(SettleMs); }
        }

        // drag that detours through (vx,vy) first, so even a 1-2 px correction is a real drag (a short
        // 'drag' under the drag threshold is a click, and an Anchor Point tool click retracts a handle)
        public static void DragVia(int x0, int y0, int vx, int vy, int x1, int y1)
        {
            MoveTo(x0, y0); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(x0, y0, vx, vy); Dwell(vx, vy);
            Glide(vx, vy, x1, y1); DwellRelease(x1, y1);
            LeftUp(); Thread.Sleep(SettleMs);
        }

        // ---------- pen techniques (screen coordinates) ----------
        // corner point: plain click
        public static void PenClick(int ax, int ay)
        {
            Click(ax, ay); Thread.Sleep(NodeGapMs);
        }

        // smooth symmetric point: press at anchor, drag to outgoing handle
        public static void PenDrag(int ax, int ay, int rx, int ry)
        {
            MoveTo(ax, ay); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(ax, ay, rx, ry); DwellRelease(rx, ry);
            LeftUp(); Thread.Sleep(NodeGapMs);
        }

        // asymmetric point in one gesture: press at anchor, drag to mirror of the incoming handle (m),
        // then hold Alt while still dragging to the outgoing handle (r), release mouse, release Alt.
        public static void PenAltMid(int ax, int ay, int mx, int my, int rx, int ry)
        {
            MoveTo(ax, ay); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(ax, ay, mx, my); DwellRelease(mx, my);   // commit M before Alt freezes the in-handle
            Key(VK_MENU, false); Thread.Sleep(SettleMs);
            Glide(mx, my, rx, ry); DwellRelease(rx, ry);
            LeftUp(); Thread.Sleep(SettleMs);
            Key(VK_MENU, true); Thread.Sleep(NodeGapMs);
        }

        // asymmetric point in two gestures: drag to mirror of incoming handle, release; then
        // Alt+drag starting at the anchor itself to the outgoing handle.
        public static void PenAltAnchor(int ax, int ay, int mx, int my, int rx, int ry)
        {
            PenDrag(ax, ay, mx, my);
            Key(VK_MENU, false); Thread.Sleep(SettleMs);
            MoveTo(ax, ay); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(ax, ay, rx, ry); DwellRelease(rx, ry);
            LeftUp(); Thread.Sleep(SettleMs);
            Key(VK_MENU, true); Thread.Sleep(NodeGapMs);
        }

        // asymmetric point in two gestures: drag to mirror of incoming handle, release; then
        // Alt+drag the outgoing handle's end point (m) to r.
        public static void PenAltHandle(int ax, int ay, int mx, int my, int rx, int ry)
        {
            PenDrag(ax, ay, mx, my);
            Key(VK_MENU, false); Thread.Sleep(SettleMs);
            MoveTo(mx, my); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(mx, my, rx, ry); DwellRelease(rx, ry);
            LeftUp(); Thread.Sleep(SettleMs);
            Key(VK_MENU, true); Thread.Sleep(NodeGapMs);
        }

        // incoming handle retracted: click at anchor (corner), then drag from the same anchor to r
        public static void PenClickThenDrag(int ax, int ay, int rx, int ry)
        {
            Click(ax, ay); Thread.Sleep(SettleMs);
            MoveTo(ax, ay); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(ax, ay, rx, ry); DwellRelease(rx, ry);
            LeftUp(); Thread.Sleep(NodeGapMs);
        }

        // outgoing handle retracted: drag to mirror of incoming handle, release, Alt+click the anchor
        public static void PenDragThenAltClick(int ax, int ay, int mx, int my)
        {
            PenDrag(ax, ay, mx, my);
            Key(VK_MENU, false); Thread.Sleep(SettleMs);
            Click(ax, ay);
            Key(VK_MENU, true); Thread.Sleep(NodeGapMs);
        }

        public static bool AnyModifierDown()
        {
            return (GetAsyncKeyState(VK_MENU) & 0x8000) != 0 || (GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0 ||
                   (GetAsyncKeyState(VK_SHIFT) & 0x8000) != 0 || (GetAsyncKeyState(0x01) & 0x8000) != 0;
        }

        public static void ReleaseAll()
        {
            try { LeftUp(); } catch { }
            try { Key(VK_SHIFT, true); Key(VK_CONTROL, true); Key(VK_MENU, true); } catch { }
        }

        // ---------- extras for EyeDecal tests ----------
        const uint MOUSEEVENTF_WHEEL = 0x0800, MOUSEEVENTF_HWHEEL = 0x1000;
        public static void Wheel(int delta, bool horizontal)
        {
            INPUT i = new INPUT();
            i.type = INPUT_MOUSE;
            i.u.mi.mouseData = unchecked((uint)delta);
            i.u.mi.dwFlags = horizontal ? MOUSEEVENTF_HWHEEL : MOUSEEVENTF_WHEEL;
            Send(i);
        }
        public static void RightDown() { Mouse(0, 0, MOUSEEVENTF_RIGHTDOWN); }
        public static void RightUp() { Mouse(0, 0, MOUSEEVENTF_RIGHTUP); }
        public static void RightClick(int x, int y)
        {
            MoveTo(x, y); Thread.Sleep(SettleMs);
            RightDown(); Thread.Sleep(SettleMs);
            RightUp(); Thread.Sleep(SettleMs);
        }
        // plain drag: press, glide, settle on the end point, release there (no extra move)
        public static void CleanDrag(int x0, int y0, int x1, int y1)
        {
            MoveTo(x0, y0); Thread.Sleep(SettleMs);
            LeftDown(); Thread.Sleep(SettleMs);
            Glide(x0, y0, x1, y1);
            MoveTo(x1, y1); Thread.Sleep(DwellMs);
            LeftUp(); Thread.Sleep(SettleMs);
        }
        public static void GlideTo(int x1, int y1)
        {
            POINT p; GetCursorPos(out p);
            Glide(p.X, p.Y, x1, y1);
            MoveTo(x1, y1); Thread.Sleep(DwellMs);
        }
        public static void TypeUnicode(string s, int gapMs)
        {
            foreach (char ch in s)
            {
                INPUT d = new INPUT(); d.type = INPUT_KEYBOARD; d.u.ki.wScan = ch; d.u.ki.dwFlags = KEYEVENTF_UNICODE;
                INPUT u = new INPUT(); u.type = INPUT_KEYBOARD; u.u.ki.wScan = ch; u.u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
                Send(d); Thread.Sleep(10); Send(u); Thread.Sleep(gapMs);
            }
        }
        [StructLayout(LayoutKind.Sequential)] struct CURSORINFO { public int cbSize; public int flags; public IntPtr hCursor; public POINT pt; }
        [StructLayout(LayoutKind.Sequential)] struct ICONINFO { public bool fIcon; public int xHotspot; public int yHotspot; public IntPtr hbmMask; public IntPtr hbmColor; }
        [DllImport("user32.dll")] static extern bool GetCursorInfo(ref CURSORINFO ci);
        [DllImport("user32.dll")] static extern bool GetIconInfo(IntPtr h, out ICONINFO ii);
        [DllImport("user32.dll")] static extern bool DrawIconEx(IntPtr hdc, int x, int y, IntPtr h, int cx, int cy, int step, IntPtr brush, int flags);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
        // screenshot that also paints the mouse cursor (CopyFromScreen leaves it out)
        public static string ShotCursor(string path, int x, int y, int w, int h)
        {
            string cur = "";
            using (Bitmap bmp = new Bitmap(w, h, PixelFormat.Format24bppRgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.CopyFromScreen(x, y, 0, 0, new Size(w, h), CopyPixelOperation.SourceCopy);
                    CURSORINFO ci = new CURSORINFO(); ci.cbSize = Marshal.SizeOf(typeof(CURSORINFO));
                    if (GetCursorInfo(ref ci) && ci.flags == 1)
                    {
                        ICONINFO ii; int hx = 0, hy = 0;
                        if (GetIconInfo(ci.hCursor, out ii)) { hx = ii.xHotspot; hy = ii.yHotspot; if (ii.hbmMask != IntPtr.Zero) DeleteObject(ii.hbmMask); if (ii.hbmColor != IntPtr.Zero) DeleteObject(ii.hbmColor); }
                        IntPtr hdc = g.GetHdc();
                        DrawIconEx(hdc, ci.pt.X - x - hx, ci.pt.Y - y - hy, ci.hCursor, 0, 0, 0, IntPtr.Zero, 3);
                        g.ReleaseHdc(hdc);
                        cur = " cursor=" + ci.hCursor.ToInt64().ToString("X") + " at " + ci.pt.X + "," + ci.pt.Y + " hot " + hx + "," + hy;
                    }
                }
                bmp.Save(path, ImageFormat.Png);
            }
            return path + " " + w + "x" + h + cur;
        }
        public static long CursorHandle()
        {
            CURSORINFO ci = new CURSORINFO(); ci.cbSize = Marshal.SizeOf(typeof(CURSORINFO));
            return GetCursorInfo(ref ci) ? ci.hCursor.ToInt64() : 0;
        }

        // ---------- windows ----------
        static WinInfo Info(IntPtr h, int depth)
        {
            WinInfo w = new WinInfo();
            w.Hwnd = h.ToInt64(); w.Depth = depth;
            StringBuilder sb = new StringBuilder(512);
            GetClassName(h, sb, 512); w.Cls = sb.ToString();
            sb.Clear(); GetWindowText(h, sb, 512); w.Title = sb.ToString();
            RECT r; GetWindowRect(h, out r); w.L = r.Left; w.T = r.Top; w.R = r.Right; w.B = r.Bottom;
            w.Visible = IsWindowVisible(h);
            uint pid; GetWindowThreadProcessId(h, out pid); w.Pid = (int)pid;
            return w;
        }

        public static WinInfo InfoOf(long h) { return Info(new IntPtr(h), 0); }

        public static List<WinInfo> TopWindows(int pid, bool visibleOnly)
        {
            List<WinInfo> list = new List<WinInfo>();
            EnumWindows(delegate (IntPtr h, IntPtr lp)
            {
                WinInfo w = Info(h, 0);
                if ((pid <= 0 || w.Pid == pid) && (!visibleOnly || w.Visible)) list.Add(w);
                return true;
            }, IntPtr.Zero);
            return list;
        }

        public static List<WinInfo> Descendants(long root)
        {
            List<WinInfo> list = new List<WinInfo>();
            IntPtr r = new IntPtr(root);
            EnumChildWindows(r, delegate (IntPtr h, IntPtr lp)
            {
                int d = 0; IntPtr p = h;
                while (p != IntPtr.Zero && p != r && d < 50) { p = GetParent(p); d++; }
                list.Add(Info(h, d));
                return true;
            }, IntPtr.Zero);
            return list;
        }

        public static string WinAt(int x, int y)
        {
            POINT p; p.X = x; p.Y = y;
            IntPtr h = WindowFromPoint(p);
            IntPtr root = GetAncestor(h, 2);
            return Info(h, 0).ToString() + " || root: " + Info(root, 0).ToString();
        }

        public static long RootAt(int x, int y)
        {
            POINT p; p.X = x; p.Y = y;
            return GetAncestor(WindowFromPoint(p), 2).ToInt64();
        }

        public static long HwndAt(int x, int y)
        {
            POINT p; p.X = x; p.Y = y;
            return WindowFromPoint(p).ToInt64();
        }

        public static bool IsSelfOrChild(long h, long ancestor)
        {
            IntPtr p = new IntPtr(h), a = new IntPtr(ancestor);
            for (int i = 0; i < 64 && p != IntPtr.Zero; i++)
            {
                if (p == a) return true;
                p = GetParent(p);
            }
            return false;
        }

        public static int ForegroundPid()
        {
            uint pid; GetWindowThreadProcessId(GetForegroundWindow(), out pid);
            return (int)pid;
        }

        public static bool Focus(long hw)
        {
            IntPtr h = new IntPtr(hw);
            if (IsIconic(h)) ShowWindow(h, 9);
            IntPtr fg = GetForegroundWindow();
            if (fg == h) return true;
            uint fgPid; uint fgThread = GetWindowThreadProcessId(fg, out fgPid);
            uint me = GetCurrentThreadId();
            bool att = false;
            if (fgThread != 0 && fgThread != me) att = AttachThreadInput(me, fgThread, true);
            BringWindowToTop(h);
            SetForegroundWindow(h);
            if (att) AttachThreadInput(me, fgThread, false);
            Thread.Sleep(250);
            return GetForegroundWindow() == h;
        }

        public static string LayoutOf(long hw)
        {
            uint pid; uint tid = GetWindowThreadProcessId(new IntPtr(hw), out pid);
            return GetKeyboardLayout(tid).ToInt64().ToString("X");
        }

        public static string ForceEnUs(long hw)
        {
            IntPtr hkl = LoadKeyboardLayout("00000409", 1);
            PostMessage(new IntPtr(hw), 0x0050, IntPtr.Zero, hkl);
            Thread.Sleep(300);
            return "hkl=" + hkl.ToInt64().ToString("X") + " now=" + LayoutOf(hw);
        }

        // ---------- screenshots ----------
        public static string Shot(string path)
        {
            int vx = GetSystemMetrics(76), vy = GetSystemMetrics(77), vw = GetSystemMetrics(78), vh = GetSystemMetrics(79);
            return ShotRect(path, vx, vy, vw, vh);
        }

        public static string ShotRect(string path, int x, int y, int w, int h)
        {
            using (Bitmap bmp = new Bitmap(w, h, PixelFormat.Format24bppRgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.CopyFromScreen(x, y, 0, 0, new Size(w, h), CopyPixelOperation.SourceCopy);
                }
                bmp.Save(path, ImageFormat.Png);
            }
            return path + " " + w + "x" + h;
        }
    }
}
