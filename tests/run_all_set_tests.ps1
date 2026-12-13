# Runs the original regression tests and all eye/brow set tests, each in its own process.
# Usage:  .\tests\run_all_set_tests.ps1 [-Case '<第八版样本目录>'] [-Out <log folder>]
param([string]$Case = '', [string]$Out = '')
$ErrorActionPreference = 'Continue'
$Dev = Split-Path -Parent $PSScriptRoot
$Py = 'C:\Python314\python.exe'
if (-not $Out) { $Out = Join-Path $Dev '开发记录\测试日志' }
New-Item -ItemType Directory -Force $Out | Out-Null
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
$env:EYEDECAL_LANG = 'zh'
$env:EYEDECAL_TESTHOOK = Join-Path $env:TEMP ('eyedecal_hook_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
if ($Case) {
    $env:EYEDECAL_CASE_DIR = $Case
    $env:EYEDECAL_V8_DIR = Join-Path $Case 'outputs\第八版_PS修订\水贴'
}
Set-Location -LiteralPath $Dev
$tests = 'test_core', 'test_gui', 'test_set_project', 'test_set_print', 'test_set_gui', 'test_review',
         'test_head_fit', 'test_unfold', 'test_zb_delivery', 'test_head_project'
$summary = @()
foreach ($t in $tests) {
    $log = Join-Path $Out ($t + '.txt')
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & $Py -B -X utf8 ".\tests\$t.py" *> $log
    $code = $LASTEXITCODE
    $pass = (Select-String -Path $log -Pattern '^PASS' | Measure-Object).Count
    $fail = (Select-String -Path $log -Pattern '^FAIL ' | Measure-Object).Count
    $summary += '{0,-20} exit {1}  PASS {2,3}  FAIL {3,2}  {4,5:N0} s' -f $t, $code, $pass, $fail, $sw.Elapsed.TotalSeconds
}
$summary | Set-Content (Join-Path $Out 'summary.txt') -Encoding utf8
$summary
