# Self-test for guard-browser-launch.ps1. Pipes synthetic hook events into the hook and checks exit codes.
# Run: pwsh -NoProfile -File .kiro/hooks/guard-browser-launch.tests.ps1
# Exit 0 = every case passed, Exit 1 = at least one case failed. Writes nothing to disk.
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$Hook = Join-Path $PSScriptRoot 'guard-browser-launch.ps1'
$cwd = 'd:\AI-DEV-WEB'
$cases = New-Object System.Collections.Generic.List[object]

function Add-Case([string]$id, [int]$expect, [string]$label, [hashtable]$event) {
    $json = $event | ConvertTo-Json -Depth 6 -Compress
    $cases.Add([pscustomobject]@{ id = $id; expect = $expect; label = $label; json = $json })
}
function Add-Shell([string]$id, [int]$expect, [string]$label, [string]$command) {
    Add-Case $id $expect $label @{ tool_name = 'execute_pwsh'; tool_input = @{ command = $command }; cwd = $cwd }
}
function Add-Write([string]$id, [int]$expect, [string]$label, [string]$tool, [string]$path, [string]$content) {
    switch ($tool) {
        'fs_write'    { $ti = @{ ops = @(@{ path = $path; content = $content }) } }
        'fs_append'   { $ti = @{ path = $path; content = $content } }
        'str_replace' { $ti = @{ path = $path; oldStr = 'placeholder'; newStr = $content } }
    }
    Add-Case $id $expect $label @{ tool_name = $tool; tool_input = $ti; cwd = $cwd }
}

# Shell commands that must be blocked (exit 2)
Add-Shell 'S01' 2 'Start-Process chrome' 'Start-Process chrome'
Add-Shell 'S02' 2 'Start-Process "chrome.exe" with quotes' 'Start-Process "chrome.exe" -ArgumentList "--headless"'
Add-Shell 'S03' 2 'call installed chrome.exe by quoted path' '& "C:\Program Files\Google\Chrome\Application\chrome.exe" --headless'
Add-Shell 'S04' 2 'cmd /c start chrome' 'cmd /c start chrome'
Add-Shell 'S05' 2 'cmd /c start with empty title and quoted path' 'cmd /c start "" "C:\Program Files\Google\Chrome\Application\chrome.exe"'
Add-Shell 'S06' 2 'chrome --headless with URL' 'chrome --headless --dump-dom http://localhost:4200/'
Add-Shell 'S07' 2 'msedge.exe with remote debugging port' 'msedge.exe --remote-debugging-port=9222'
Add-Shell 'S08' 2 'Start-Process with http URL (default browser)' 'Start-Process http://localhost:4200/'
Add-Shell 'S09' 2 'start with http URL (default browser)' 'start http://localhost:4200/'
Add-Shell 'S10' 2 'Invoke-Item with https URL' 'Invoke-Item https://example.com'
Add-Shell 'S11' 2 'node -e with channel msedge (escaped quotes)' 'node -e "require(\"playwright\").chromium.launch({ channel: \"msedge\" })"'
Add-Shell 'S12' 2 'Stop-Process by image name' 'Stop-Process -Name chrome -Force'
Add-Shell 'S13' 2 'Get-Process chrome piped to Stop-Process' 'Get-Process chrome | Stop-Process -Force'
Add-Shell 'S14' 2 'taskkill by image name' 'taskkill /im chrome.exe /f'
Add-Shell 'S15' 2 'chromedriver' 'chromedriver --port=9515'
Add-Shell 'S16' 2 'playwright install chrome (branded)' 'npx playwright install chrome'
Add-Shell 'S17' 2 'Edge install path, quoted' '& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"'
Add-Shell 'S18' 2 'Start-Process -FilePath with single quotes' "Start-Process -FilePath 'C:\Program Files\Google\Chrome\Application\chrome.exe'"
Add-Shell 'S19' 2 'nested call operator inside pwsh -c' 'pwsh -c "& ''chrome.exe''"'
Add-Shell 'S20' 2 'unquoted install path after call operator' '& C:\Program Files\Google\Chrome\Application\chrome.exe'

# Shell commands that must be allowed (exit 0), including the harmless cases
Add-Shell 'A01' 0 'Get-Process chrome (read only)' 'Get-Process chrome'
Add-Shell 'A02' 0 'Get-CimInstance read-only query for chrome.exe' 'Get-CimInstance Win32_Process -Filter "Name=''chrome.exe''" | Select-Object ProcessId'
Add-Shell 'A03' 0 'Select-String for the word chrome' 'Select-String -Path .kiro\steering\*.md -Pattern chrome'
Add-Shell 'A04' 0 'grep for the word chrome' 'grep -ril "chrome" docs'
Add-Shell 'A05' 0 'playwright install chromium (bundled)' 'npx playwright install chromium'
Add-Shell 'A06' 0 'playwright test with chromium project, headless' 'npx playwright test --project=chromium --headless'
Add-Shell 'A07' 0 'node run of a verify script with redirect' 'node ai-center-website/scripts/verify-font-scale-layout.mjs > .tmp-verify/out.txt 2>&1'
Add-Shell 'A08' 0 'git commit message mentioning Chrome' 'git commit -m "docs: remove Chrome launch instructions"'
Add-Shell 'A09' 0 'echo text mentioning Chrome' 'echo "Use Playwright, not Chrome"'
Add-Shell 'A10' 0 'Stop-Process by PID' 'Stop-Process -Id 4242 -Force'
Add-Shell 'A11' 0 'taskkill by PID' 'taskkill /pid 4242 /f'
Add-Shell 'A12' 0 'Get-Content of a file named chrome-notes' 'Get-Content chrome-notes.txt'
Add-Shell 'A13' 0 'Start-Process notepad' 'Start-Process notepad.exe'
Add-Shell 'A14' 0 'Get-Item existence check on chrome.exe path' 'Get-Item "C:\Program Files\Google\Chrome\Application\chrome.exe"'
Add-Shell 'A15' 0 'Write-Host string mentioning Start Chrome' 'Write-Host "Start Chrome later"'
Add-Shell 'A16' 0 'Where-Object filter on chrome name' 'Get-Process | Where-Object { $_.ProcessName -eq "chrome" }'
Add-Shell 'A17' 0 'npm run build' 'npm run build'
Add-Shell 'A18' 0 'Invoke-Item on a local file' 'Invoke-Item .\.tmp-verify\out.txt'

# File writes that must be blocked (exit 2)
Add-Write 'F01' 2 'fs_write: channel chrome in a .mjs file' 'fs_write' 'scripts/__guard_test__/a.mjs' "await chromium.launch({ channel: 'chrome', headless: true });"
Add-Write 'F02' 2 'fs_append: channel msedge in a .ts file' 'fs_append' 'scripts/__guard_test__/b.ts' 'use: { channel: "msedge" }'
Add-Write 'F03' 2 'str_replace: executablePath to chrome.exe' 'str_replace' 'scripts/__guard_test__/c.js' "executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'"
Add-Write 'F04' 2 'fs_write: --remote-debugging-port in a .py file' 'fs_write' 'scripts/__guard_test__/d.py' "subprocess.Popen(['chrome', '--remote-debugging-port=9222'])"
Add-Write 'F05' 2 'fs_write: Start-Process chrome in a .ps1 file' 'fs_write' 'scripts/__guard_test__/e.ps1' "Start-Process chrome 'http://localhost:4200/'"
Add-Write 'F06' 2 'fs_write: chrome --headless in a .sh file' 'fs_write' 'scripts/__guard_test__/f.sh' 'chrome --headless --screenshot=x.png http://localhost:4200/'
Add-Write 'F07' 2 'fs_append: selenium import in a .ts file' 'fs_append' 'scripts/__guard_test__/g.ts' "import { Builder } from 'selenium-webdriver';"
Add-Write 'F08' 2 'str_replace: spawn chrome from code' 'str_replace' 'scripts/__guard_test__/h.mjs' "spawn('chrome', ['--headless'])"
Add-Write 'F09' 2 'fs_write: puppeteer launch with channel chrome' 'fs_write' 'scripts/__guard_test__/i.mjs' "puppeteer.launch({ channel: 'chrome' })"

# File writes that must be allowed (exit 0)
Add-Write 'FA01' 0 'fs_write: bundled chromium launch in .mjs' 'fs_write' 'scripts/__guard_test__/ok.mjs' 'const browser = await chromium.launch({ headless: true });'
Add-Write 'FA02' 0 'fs_write: channel chrome in a Markdown note (exempt)' 'fs_write' 'docs/__guard_test__/note.md' "chromium.launch({ channel: 'chrome' }) is forbidden"
Add-Write 'FA03' 0 'fs_write: the steering rule doc (exempt)' 'fs_write' '.kiro/steering/browser-usage.md' "chromium.launch({ channel: 'chrome' })"
Add-Write 'FA04' 0 'fs_write: a file under .kiro/hooks (exempt)' 'fs_write' '.kiro/hooks/__guard_test__.ps1' 'Start-Process chrome'
Add-Write 'FA05' 0 'fs_write: read-only Get-Process chrome in a .ps1 file' 'fs_write' 'scripts/__guard_test__/read.ps1' 'Get-Process chrome'
Add-Write 'FA06' 0 'fs_append: Stop-Process by PID in a .ps1 file' 'fs_append' 'scripts/__guard_test__/stop.ps1' 'Stop-Process -Id 4242'

# Event shape edge cases
Add-Case 'E01' 0 'execute_pwsh event without tool_input' @{ tool_name = 'execute_pwsh'; cwd = $cwd }
Add-Case 'E02' 0 'unrelated tool (read)' @{ tool_name = 'read'; tool_input = @{ path = 'x.txt' }; cwd = $cwd }

$pass = 0
$fail = 0
Write-Output ('{0,-5} {1,-6} {2,-6} {3,-6} {4}' -f 'ID', 'RESULT', 'EXPECT', 'ACTUAL', 'CASE')
foreach ($c in $cases) {
    $lines = $c.json | & pwsh -NoLogo -NoProfile -NonInteractive -File $Hook 2>&1
    $code = $LASTEXITCODE
    $ok = ($code -eq $c.expect)
    if ($ok) { $pass++ } else { $fail++ }
    Write-Output ('{0,-5} {1,-6} {2,-6} {3,-6} {4}' -f $c.id, ($(if ($ok) { 'PASS' } else { 'FAIL' })), $c.expect, $code, $c.label)
    if (-not $ok) { Write-Output ('      output: ' + ((@($lines) | ForEach-Object { "$_" }) -join ' ')) }
}

# Invalid JSON is a parse error (exit 1), checked separately because it is not a hook event
$raw = 'not json' | & pwsh -NoLogo -NoProfile -NonInteractive -File $Hook 2>&1
$code = $LASTEXITCODE
$ok = ($code -eq 1)
if ($ok) { $pass++ } else { $fail++ }
Write-Output ('{0,-5} {1,-6} {2,-6} {3,-6} {4}' -f 'E03', ($(if ($ok) { 'PASS' } else { 'FAIL' })), 1, $code, 'invalid JSON on stdin')

Write-Output "Summary: $pass passed, $fail failed, $($pass + $fail) total"
if ($fail -gt 0) { exit 1 }
exit 0