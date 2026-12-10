# edrun.ps1 - runs a JSON plan of REAL mouse/keyboard input against EyeDecal inside the test VM.
# The app's read-only test hook (EYEDECAL_TESTHOOK) is used only to read state and widget positions.
# ASCII only on purpose (PowerShell 5.1 reads BOM-less files as the ANSI code page).
param([Parameter(Mandatory = $true)][string]$Plan, [Parameter(Mandatory = $true)][string]$Tag)
$ErrorActionPreference = 'Continue'
$SHARE = '\\vmware-host\Shared Folders\ZBTest\eyedecal'
$LOCAL = 'C:\eyedecal'
$HOOK = Join-Path $LOCAL 'hook'
$APPDIR = Join-Path $LOCAL 'app'
$OUT = Join-Path (Join-Path $SHARE 'out') $Tag
New-Item -ItemType Directory -Force $OUT, $HOOK, (Join-Path $LOCAL 'work') | Out-Null
Get-ChildItem $OUT -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

# ---------- input helper ----------
$src = Join-Path $LOCAL 'EdIn.cs'
Copy-Item (Join-Path $SHARE 'EdIn.cs') $src -Force
$hash = (Get-FileHash $src -Algorithm SHA1).Hash.Substring(0, 10)
$dll = Join-Path $LOCAL ('EdIn_' + $hash + '.dll')
if (-not (Test-Path $dll)) { Add-Type -Path $src -ReferencedAssemblies System.Drawing -OutputAssembly $dll -OutputType Library }
Add-Type -Path $dll
$N = [EdIn.Native]

$log = New-Object System.Collections.Generic.List[object]
$sw = [Diagnostics.Stopwatch]::StartNew()
function L($op, $res, $err) {
    $o = [ordered]@{ i = $script:opIndex; t = [math]::Round($sw.Elapsed.TotalSeconds, 2); op = $op; res = $res }
    if ($err) { $o.err = [string]$err }
    $log.Add([pscustomobject]$o)
}
$script:opIndex = 0
L 'init' ($N::DpiInit()) $null

$planObj = Get-Content $Plan -Raw -Encoding UTF8 | ConvertFrom-Json
$maxSec = 900
if ($planObj.settings -and $planObj.settings.maxSeconds) { $maxSec = [int]$planObj.settings.maxSeconds }
$N::Steps = 10; $N::StepMs = 10; $N::SettleMs = 60; $N::DwellMs = 120
if ($planObj.settings -and $planObj.settings.timing) {
    $t = $planObj.settings.timing
    if ($null -ne $t.steps) { $N::Steps = [int]$t.steps }
    if ($null -ne $t.stepMs) { $N::StepMs = [int]$t.stepMs }
    if ($null -ne $t.settleMs) { $N::SettleMs = [int]$t.settleMs }
    if ($null -ne $t.dwellMs) { $N::DwellMs = [int]$t.dwellMs }
}

# ---------- app process / hook ----------
function Get-App { Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($APPDIR, [StringComparison]::OrdinalIgnoreCase) } | Select-Object -First 1 }
function Get-Main {
    $p = Get-App
    if (-not $p) { return $null }
    $N::TopWindows($p.Id, $true) | Where-Object { $_.Cls -like 'Qt*QWindowIcon' -and ($_.R - $_.L) -gt 400 } | Sort-Object { - (($_.R - $_.L) * ($_.B - $_.T)) } | Select-Object -First 1
}
$script:reqId = 0
function Hook($obj) {
    $script:reqId++
    $id = $script:reqId
    $obj['id'] = $id
    $tmp = Join-Path $HOOK ('req_' + $id + '.tmp')
    $fin = Join-Path $HOOK ('req_' + $id + '.json')
    $resp = Join-Path $HOOK ('resp_' + $id + '.json')
    [IO.File]::WriteAllText($tmp, ($obj | ConvertTo-Json -Depth 8 -Compress), (New-Object Text.UTF8Encoding($false)))
    Move-Item $tmp $fin -Force
    $deadline = [DateTime]::Now.AddSeconds(8)
    while ([DateTime]::Now -lt $deadline) {
        if (Test-Path $resp) {
            try { $txt = [IO.File]::ReadAllText($resp, [Text.Encoding]::UTF8); Remove-Item $resp -Force -ErrorAction SilentlyContinue; return @{ text = $txt; obj = $null } } catch { }
        }
        Start-Sleep -Milliseconds 20
    }
    throw ('hook timeout for ' + $obj.cmd)
}
function HookObj($obj) { $r = Hook $obj; return ($r.text | ConvertFrom-Json) }

function Mods($s) {
    $m = 0
    if (-not $s) { return 0 }
    foreach ($k in ([string]$s).ToLower().Split('+')) { switch ($k) { 'shift' { $m = $m -bor 1 } 'ctrl' { $m = $m -bor 2 } 'alt' { $m = $m -bor 4 } } }
    return $m
}
function ModsDown($m) {
    if ($m -band 2) { $N::Key(0x11, $false); Start-Sleep -Milliseconds 40 }
    if ($m -band 4) { $N::Key(0x12, $false); Start-Sleep -Milliseconds 40 }
    if ($m -band 1) { $N::Key(0x10, $false); Start-Sleep -Milliseconds 40 }
}
function ModsUp($m) {
    if ($m -band 1) { $N::Key(0x10, $true); Start-Sleep -Milliseconds 40 }
    if ($m -band 4) { $N::Key(0x12, $true); Start-Sleep -Milliseconds 40 }
    if ($m -band 2) { $N::Key(0x11, $true); Start-Sleep -Milliseconds 40 }
}
function Get-VK([string]$name) {
    $n = $name.ToUpper()
    $map = @{ 'ESC' = 0x1B; 'ESCAPE' = 0x1B; 'ENTER' = 0x0D; 'RETURN' = 0x0D; 'TAB' = 0x09; 'DELETE' = 0x2E; 'DEL' = 0x2E;
        'BACK' = 0x08; 'BACKSPACE' = 0x08; 'SPACE' = 0x20; 'ALT' = 0x12; 'CTRL' = 0x11; 'SHIFT' = 0x10;
        'LEFT' = 0x25; 'UP' = 0x26; 'RIGHT' = 0x27; 'DOWN' = 0x28; 'HOME' = 0x24; 'END' = 0x23; 'PGUP' = 0x21; 'PGDN' = 0x22;
        'F1' = 0x70; 'F2' = 0x71; 'F3' = 0x72; 'F4' = 0x73; 'F5' = 0x74; 'F6' = 0x75; 'F7' = 0x76; 'F8' = 0x77; 'F9' = 0x78; 'F10' = 0x79; 'F11' = 0x7A; 'F12' = 0x7B;
        'SLASH' = 0xBF; 'QUOTE' = 0xDE; 'PERIOD' = 0xBE; 'COMMA' = 0xBC; 'MINUS' = 0xBD; 'EQUALS' = 0xBB; 'LBRACKET' = 0xDB; 'RBRACKET' = 0xDD; 'SEMICOLON' = 0xBA }
    if ($map.ContainsKey($n)) { return [uint16]$map[$n] }
    if ($n.StartsWith('0X')) { return [uint16][Convert]::ToInt32($n.Substring(2), 16) }
    if ($n.Length -eq 1) { return [uint16][int][char]$n }
    throw ('unknown key ' + $name)
}

# ---------- safety: input only when EyeDecal is in front and the point is over one of its windows ----------
function Assert-Fg {
    $p = Get-App
    if (-not $p) { throw 'EyeDecal is not running' }
    if ($N::ForegroundPid() -ne $p.Id) {
        $main = Get-Main
        if ($main) { $N::Focus($main.Hwnd) | Out-Null }
        if ($N::ForegroundPid() -ne $p.Id) { throw ('foreground is not EyeDecal: ' + $N::InfoOf($N::GetForegroundWindow().ToInt64()).ToString()) }
    }
}
function Assert-Ours($s) {
    $p = Get-App
    $w = $N::InfoOf($N::HwndAt($s[0], $s[1]))
    if (-not $p -or $w.Pid -ne $p.Id) { throw ('point ' + $s[0] + ',' + $s[1] + ' is over a foreign window: ' + $w.ToString()) }
}
function Resolve($targets) {
    $r = HookObj @{ cmd = 'resolve'; targets = @($targets) }
    if ($r.error) { throw ('resolve: ' + $r.error) }
    $pts = @($r.points)
    for ($k = 0; $k -lt $pts.Count; $k++) { if ($null -eq $pts[$k]) { throw ('cannot resolve target ' + ($targets[$k] | ConvertTo-Json -Compress)) } }
    return , $pts
}
function Pt($t) { $p = Resolve @($t); return @([int]$p[0][0], [int]$p[0][1]) }

function Shot([string]$name, $region, [bool]$withCursor) {
    $path = Join-Path $OUT ($name + '.png')
    $x = 0; $y = 0; $w = $N::GetSystemMetrics(0); $h = $N::GetSystemMetrics(1)
    if ($region) {
        $r = HookObj @{ cmd = 'state' }
        $rect = $r.state.widgets.$region
        if (-not $rect) { throw ('no widget rect ' + $region) }
        $x = [int]$rect[0]; $y = [int]$rect[1]; $w = [int]$rect[2] - $x; $h = [int]$rect[3] - $y
    }
    $tmp = Join-Path $LOCAL ('work\shot_' + $name + '.png')
    if ($withCursor) { $res = $N::ShotCursor($tmp, $x, $y, $w, $h) } else { $res = $N::ShotRect($tmp, $x, $y, $w, $h) }
    Copy-Item $tmp $path -Force
    Remove-Item $tmp -ErrorAction SilentlyContinue
    return ($path + ' <- ' + $res)
}

# ---------- ops ----------
$stop = $false
foreach ($op in $planObj.ops) {
    $script:opIndex++
    if ($stop) { break }
    if ($sw.Elapsed.TotalSeconds -gt $maxSec) { L 'deadline' ('stopped before op ' + $script:opIndex) $null; break }
    $name = [string]$op.op
    try {
        switch ($name) {
            'note' { L 'note' $op.text $null }
            'wait' { Start-Sleep -Milliseconds ([int]$op.ms); L 'wait' $op.ms $null }
            'start' {
                Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($APPDIR, [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { try { $_.Kill(); $_.WaitForExit(5000) | Out-Null } catch { } }
                if ($op.keep) {
                    # restart with the same settings / autosaves (tests of persistence and crash recovery)
                    Get-ChildItem $HOOK -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne 'settings.ini' } | Remove-Item -Force -ErrorAction SilentlyContinue
                } else {
                    Get-ChildItem $HOOK -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
                }
                if ($op.autosave_sec) { $env:EYEDECAL_AUTOSAVE_SEC = [string]$op.autosave_sec } else { Remove-Item Env:\EYEDECAL_AUTOSAVE_SEC -ErrorAction SilentlyContinue }
                $exe = Get-ChildItem $APPDIR -Filter '*.exe' | Select-Object -First 1
                if (-not $exe) { throw ('no exe in ' + $APPDIR) }
                $env:EYEDECAL_TESTHOOK = $HOOK
                $argl = @()
                if ($op.args) { $argl = @($op.args | ForEach-Object { '"' + [string]$_ + '"' }) }
                if ($argl.Count -gt 0) { $p = Start-Process $exe.FullName -ArgumentList $argl -PassThru } else { $p = Start-Process $exe.FullName -PassThru }
                $ready = Join-Path $HOOK 'ready.txt'
                $deadline = [DateTime]::Now.AddSeconds(45)
                while (-not (Test-Path $ready) -and [DateTime]::Now -lt $deadline) { Start-Sleep -Milliseconds 200 }
                if (-not (Test-Path $ready)) { throw 'app did not start (no hook ready.txt)' }
                Start-Sleep -Milliseconds 600
                $null = HookObj @{ cmd = 'setup'; maximize = $true; fit = $true }
                Start-Sleep -Milliseconds 700
                $main = Get-Main
                $ok = $false; $lay = ''; $fix = ''
                if ($main) { $ok = $N::Focus($main.Hwnd); $lay = $N::LayoutOf($main.Hwnd); if ($lay -notmatch '0409$') { $fix = $N::ForceEnUs($main.Hwnd) } }
                $null = HookObj @{ cmd = 'setup'; fit = $true }
                $script:lastPid = $p.Id
                L 'start' ([ordered]@{ pid = $p.Id; exe = $exe.Name; focus = $ok; layout = $lay; fix = $fix; main = $(if ($main) { $main.ToString() } else { $null }) }) $null
            }
            'relaunch' {
                # the app restarted itself (View > Language): wait for the old process to exit and the new one to answer
                $old = $script:lastPid
                $deadline = [DateTime]::Now.AddSeconds(60)
                $np = $null
                while ([DateTime]::Now -lt $deadline) {
                    $alive = Get-Process -Id $old -ErrorAction SilentlyContinue
                    $np = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($APPDIR, [StringComparison]::OrdinalIgnoreCase) -and $_.Id -ne $old } | Select-Object -First 1
                    if (-not $alive -and $np) { try { $null = HookObj @{ cmd = 'ping' }; break } catch { } }
                    Start-Sleep -Milliseconds 300
                }
                if (-not $np -or (Get-Process -Id $old -ErrorAction SilentlyContinue)) { throw ('no relaunched instance (old pid ' + $old + ')') }
                $script:lastPid = $np.Id
                Start-Sleep -Milliseconds 800
                $null = HookObj @{ cmd = 'setup'; maximize = $true; fit = $true }
                Start-Sleep -Milliseconds 700
                $main = Get-Main
                $ok = $false
                if ($main) { $ok = $N::Focus($main.Hwnd); if ($N::LayoutOf($main.Hwnd) -notmatch '0409$') { $null = $N::ForceEnUs($main.Hwnd) } }
                $null = HookObj @{ cmd = 'setup'; fit = $true }
                L 'relaunch' ([ordered]@{ old = $old; pid = $np.Id; focus = $ok; args = $np.CommandLine }) $null
            }
            'alivepid' { $a = [bool](Get-Process -Id $script:lastPid -ErrorAction SilentlyContinue); L 'alivepid' ([ordered]@{ pid = $script:lastPid; alive = $a }) $null }
            'clip' {
                $r = Hook @{ cmd = 'clip' }
                [IO.File]::WriteAllText((Join-Path $OUT ('state_clip_' + [string]$op.name + '.json')), $r.text, (New-Object Text.UTF8Encoding($false)))
                L 'clip' $op.name $null
            }
            'setup' { $r = Hook @{ cmd = 'setup'; maximize = [bool]$op.maximize; fit = [bool]$op.fit }; L 'setup' $r.text $null }
            'focus' { $main = Get-Main; $ok = $false; if ($main) { $ok = $N::Focus($main.Hwnd) }; L 'focus' $ok $null }
            'state' {
                $r = Hook @{ cmd = 'state' }
                [IO.File]::WriteAllText((Join-Path $OUT ('state_' + [string]$op.name + '.json')), $r.text, (New-Object Text.UTF8Encoding($false)))
                L 'state' $op.name $null
            }
            'grab' { $p = Join-Path $OUT ([string]$op.name + '_qt.png'); $null = HookObj @{ cmd = 'grab'; path = $p }; L 'grab' $p $null }
            'shot' { L 'shot' (Shot ([string]$op.name) $op.region ([bool]$op.cursor)) $null }
            'move' { Assert-Fg; $s = Pt $op.at; Assert-Ours $s; $fx = $N::MoveTo($s[0], $s[1]); Start-Sleep -Milliseconds ([int]$(if ($op.after) { $op.after } else { 150 })); L 'move' ([ordered]@{ s = $s; fix = $fx }) $null }
            'hover' {
                Assert-Fg; $s = Pt $op.at; Assert-Ours $s
                $s2 = @(($s[0] + 6), ($s[1] + 4)); $N::MoveTo($s2[0], $s2[1]) | Out-Null; Start-Sleep -Milliseconds 60
                $N::MoveTo($s[0], $s[1]) | Out-Null; Start-Sleep -Milliseconds ([int]$(if ($op.ms) { $op.ms } else { 300 }))
                L 'hover' ([ordered]@{ s = $s; cursor = ('{0:X}' -f $N::CursorHandle()) }) $null
            }
            'click' {
                Assert-Fg
                $s = Pt $op.at; Assert-Ours $s
                $m = Mods $op.mods
                ModsDown $m
                if ($op.right) { $N::RightClick($s[0], $s[1]) } elseif ($op.double) { $N::DoubleClick($s[0], $s[1]) } else { $N::Click($s[0], $s[1]) }
                ModsUp $m
                Start-Sleep -Milliseconds ([int]$(if ($null -ne $op.after) { $op.after } else { 200 }))
                L 'click' ([ordered]@{ s = $s; mods = $m; double = [bool]$op.double; right = [bool]$op.right }) $null
            }
            'drag' {
                Assert-Fg
                $pts = Resolve @($op.from, $op.to)
                $s0 = @([int]$pts[0][0], [int]$pts[0][1]); $s1 = @([int]$pts[1][0], [int]$pts[1][1])
                Assert-Ours $s0; Assert-Ours $s1
                $m = Mods $op.mods
                ModsDown $m
                $N::CleanDrag($s0[0], $s0[1], $s1[0], $s1[1])
                ModsUp $m
                Start-Sleep -Milliseconds ([int]$(if ($null -ne $op.after) { $op.after } else { 200 }))
                L 'drag' ([ordered]@{ from = $s0; to = $s1; mods = $m }) $null
            }
            'press' {
                Assert-Fg; $s = Pt $op.at; Assert-Ours $s
                $N::MoveTo($s[0], $s[1]) | Out-Null; Start-Sleep -Milliseconds $N::SettleMs
                if ($op.right) { $N::RightDown() } else { $N::LeftDown() }
                Start-Sleep -Milliseconds $N::SettleMs
                L 'press' $s $null
            }
            'glide' { $s = Pt $op.to; Assert-Ours $s; $N::GlideTo($s[0], $s[1]); L 'glide' $s $null }
            'release' { if ($op.right) { $N::RightUp() } else { $N::LeftUp() }; Start-Sleep -Milliseconds ([int]$(if ($null -ne $op.after) { $op.after } else { 200 })); L 'release' '' $null }
            'keydown' { Assert-Fg; $N::Key((Get-VK ([string]$op.key)), $false); Start-Sleep -Milliseconds 80; L 'keydown' $op.key $null }
            'keyup' { $N::Key((Get-VK ([string]$op.key)), $true); Start-Sleep -Milliseconds 80; L 'keyup' $op.key $null }
            'key' {
                Assert-Fg
                $vk = Get-VK ([string]$op.key)
                $m = Mods $op.mods
                $rep = 1; if ($null -ne $op.repeat) { $rep = [int]$op.repeat }
                for ($k = 0; $k -lt $rep; $k++) { $N::Chord($m, $vk); Start-Sleep -Milliseconds 120 }
                Start-Sleep -Milliseconds ([int]$(if ($null -ne $op.after) { $op.after } else { 250 }))
                L 'key' ([string]$op.key + ' mods=' + $m + ' x' + $rep) $null
            }
            'type' {
                Assert-Fg
                $g = 30; if ($null -ne $op.gap) { $g = [int]$op.gap }
                if ($op.unicode) { $N::TypeUnicode([string]$op.text, $g) } else { $N::TypeAscii([string]$op.text, $g) }
                Start-Sleep -Milliseconds ([int]$(if ($null -ne $op.after) { $op.after } else { 200 }))
                L 'type' $op.text $null
            }
            'wheel' {
                Assert-Fg; $s = Pt $op.at; Assert-Ours $s
                $N::MoveTo($s[0], $s[1]) | Out-Null; Start-Sleep -Milliseconds 80
                $m = Mods $op.mods
                ModsDown $m
                $rep = 1; if ($null -ne $op.repeat) { $rep = [int]$op.repeat }
                for ($k = 0; $k -lt $rep; $k++) { $N::Wheel([int]$op.delta, [bool]$op.horizontal); Start-Sleep -Milliseconds 80 }
                ModsUp $m
                Start-Sleep -Milliseconds 250
                L 'wheel' ([ordered]@{ s = $s; delta = $op.delta; mods = $m; repeat = $rep }) $null
            }
            'kill' {
                Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($APPDIR, [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { try { $_.Kill(); $_.WaitForExit(5000) | Out-Null } catch { } }
                L 'kill' '' $null
            }
            'files' {
                $rows = @()
                foreach ($f in @($op.paths)) { if (Test-Path $f) { $i = Get-Item $f; $rows += ($f + ' ' + $i.Length) } else { $rows += ($f + ' MISSING') } }
                L 'files' $rows $null
            }
            'copyout' {
                foreach ($f in @($op.paths)) { if (Test-Path $f) { Copy-Item $f $OUT -Force } }
                L 'copyout' $op.paths $null
            }
            'windows' {
                $p = Get-App
                $rows = @()
                if ($p) { $rows = @($N::TopWindows($p.Id, $true) | ForEach-Object { $_.ToString() }) }
                $rows += ('FG: ' + $N::InfoOf($N::GetForegroundWindow().ToInt64()).ToString())
                L 'windows' $rows $null
            }
            'dropsource' {
                Copy-Item (Join-Path $SHARE 'dropsrc.ps1') (Join-Path $LOCAL 'dropsrc.ps1') -Force
                $script:dropProc = Start-Process powershell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', (Join-Path $LOCAL 'dropsrc.ps1'), '-Path', ('"' + [string]$op.path + '"'), '-X', [int]$op.x, '-Y', [int]$op.y, '-W', [int]$op.w, '-H', [int]$op.h) -PassThru
                $found = $null
                $deadline = [DateTime]::Now.AddSeconds(20)
                while (-not $found -and [DateTime]::Now -lt $deadline) {
                    Start-Sleep -Milliseconds 300
                    $found = $N::TopWindows($script:dropProc.Id, $true) | Where-Object { $_.Title -eq 'EyeDecalDropSource' } | Select-Object -First 1
                }
                if (-not $found) { throw 'drop source window did not appear' }
                L 'dropsource' $found.ToString() $null
            }
            'dragfrom' {
                # real OLE drag from the drop-source window (a foreign window by design) onto EyeDecal
                $s0 = @([int]$op.from.px[0], [int]$op.from.px[1])
                $w0 = $N::InfoOf($N::RootAt($s0[0], $s0[1]))
                if ($w0.Title -ne 'EyeDecalDropSource') { throw ('drag start is not over the drop source: ' + $w0.ToString()) }
                $s1 = Pt $op.to
                Assert-Ours $s1
                $N::MoveTo($s0[0], $s0[1]) | Out-Null; Start-Sleep -Milliseconds 200
                $N::LeftDown(); Start-Sleep -Milliseconds 300
                $N::Steps = 30; $N::StepMs = 40
                $N::GlideTo($s1[0], $s1[1]); Start-Sleep -Milliseconds 600
                $N::MoveTo($s1[0] + 4, $s1[1] + 2) | Out-Null; Start-Sleep -Milliseconds 400
                $N::LeftUp(); Start-Sleep -Milliseconds 1500
                $N::Steps = 10; $N::StepMs = 10
                L 'dragfrom' ([ordered]@{ from = $s0; to = $s1 }) $null
            }
            'writefile' {
                $f = [string]$op.path
                if (-not $f.StartsWith('C:\eyedecal\work\', [StringComparison]::OrdinalIgnoreCase)) { throw ('writefile outside the work folder: ' + $f) }
                [IO.File]::WriteAllText($f, [string]$op.text, (New-Object Text.UTF8Encoding($false)))
                L 'writefile' $f $null
            }
            'copyfile' {
                $t = [string]$op.to
                if (-not $t.StartsWith('C:\eyedecal\work\', [StringComparison]::OrdinalIgnoreCase)) { throw ('copyfile outside the work folder: ' + $t) }
                Copy-Item ([string]$op.from) $t -Force
                L 'copyfile' $t $null
            }
            'deletefile' {
                $f = [string]$op.path
                if (-not $f.StartsWith('C:\eyedecal\work\', [StringComparison]::OrdinalIgnoreCase)) { throw ('deletefile outside the work folder: ' + $f) }
                Remove-Item $f -Force -ErrorAction SilentlyContinue
                L 'deletefile' $f $null
            }
            'alive' {
                $p = Get-App
                L 'alive' ([ordered]@{ running = [bool]$p; responding = $(if ($p) { $p.Responding } else { $false }) }) $null
            }
            'killdropsource' { if ($script:dropProc) { try { $script:dropProc.Kill() } catch { } }; L 'killdropsource' '' $null }
            'releaseall' { $N::ReleaseAll(); L 'releaseall' '' $null }
            default { throw ('unknown op ' + $name) }
        }
    } catch {
        L $name $null $_.Exception.Message
        $N::ReleaseAll()
        if ($op.critical -or -not ($planObj.settings -and $planObj.settings.continueOnError)) { $stop = $true }
    }
}
$N::ReleaseAll()
$doc = [ordered]@{ tag = $Tag; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); log = $log }
[IO.File]::WriteAllText((Join-Path $OUT 'log.json'), ($doc | ConvertTo-Json -Depth 8), (New-Object Text.UTF8Encoding($false)))
$errs = @($log | Where-Object { $_.err })
Write-Output ('PLAN ' + $Tag + ' done in ' + [math]::Round($sw.Elapsed.TotalSeconds, 1) + 's, ops=' + $log.Count + ', errors=' + $errs.Count)
foreach ($e in $errs) { Write-Output ('  ERR #' + $e.i + ' ' + $e.op + ': ' + $e.err) }
