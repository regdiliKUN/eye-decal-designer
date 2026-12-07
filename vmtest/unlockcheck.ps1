Add-Type @"
using System; using System.Runtime.InteropServices;
public static class U {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern IntPtr OpenInputDesktop(uint f, bool i, uint a);
  [DllImport("user32.dll")] public static extern bool CloseDesktop(IntPtr h);
}
"@
$d = [U]::OpenInputDesktop(0, $false, 0x0100)
$ok = $d -ne [IntPtr]::Zero
if ($ok) { [U]::CloseDesktop($d) | Out-Null }
"UNLOCKED=" + $ok + " FG=" + [U]::GetForegroundWindow() + " LogonUI=" + [bool](Get-Process LogonUI -ErrorAction SilentlyContinue)
