# dropsrc.ps1 - a small top-most window that starts a real OLE file drag (like Explorer) when the mouse is pressed on it.
param([string]$Path, [int]$X, [int]$Y, [int]$W = 400, [int]$H = 260)
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class DpiX { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
"@
[DpiX]::SetProcessDPIAware() | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object System.Windows.Forms.Form
$f.Text = 'EyeDecalDropSource'
$f.TopMost = $true
$f.StartPosition = 'Manual'
$f.Location = New-Object System.Drawing.Point($X, $Y)
$f.Size = New-Object System.Drawing.Size($W, $H)
$f.BackColor = [System.Drawing.Color]::FromArgb(255, 230, 200)
$lab = New-Object System.Windows.Forms.Label
$lab.Text = 'drag: ' + [IO.Path]::GetFileName($Path)
$lab.Dock = 'Fill'
$lab.TextAlign = 'MiddleCenter'
$f.Controls.Add($lab)
$start = {
    $d = New-Object System.Windows.Forms.DataObject
    $c = New-Object System.Collections.Specialized.StringCollection
    [void]$c.Add($Path)
    $d.SetFileDropList($c)
    [void]$lab.DoDragDrop($d, [System.Windows.Forms.DragDropEffects]::Copy)
}
$lab.Add_MouseDown($start)
[System.Windows.Forms.Application]::Run($f)
