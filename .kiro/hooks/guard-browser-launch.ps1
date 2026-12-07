# Hook: block launching the real, system-installed Chrome or Edge, and code writes that would do so.
# Trigger: preToolUse on execute_bash, execute_pwsh, fs_write, fs_append, str_replace
# Exit 0 = allow, Exit 2 = block (STDERR is returned to the LLM), Exit 1 = event could not be parsed
#
# Rule: .kiro/steering/browser-usage.md. Launching the installed Chrome or Edge triggers the user's
# antivirus software. Use Playwright's bundled browser instead: chromium.launch({ headless: true }), no channel.
#
# Exemptions (by design, so the rule docs and this hook can show the forbidden patterns):
# - Markdown files (*.md) are never checked.
# - Files under .kiro/hooks/ are never checked.
# - .kiro/steering/browser-usage.md is never checked.
# Shell rules also apply to the contents of .ps1, .psm1, .sh, .bash, .bat and .cmd files.
#
# Limits: these are pattern checks, not a sandbox. Obfuscated launches (variables, string building,
# -EncodedCommand) can pass. The steering rule still applies to every agent.
#
# Self-test: .kiro/hooks/guard-browser-launch.tests.ps1

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
. "$PSScriptRoot/hook-input.ps1"
$ErrorActionPreference = 'Stop'

$OPTS = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::Multiline
$BROWSER = '(?:google-chrome(?:-\w+)?|chromium-browser|chrome(?:-\w+)?|msedge(?:-\w+)?)(?:\.exe)?'
$BRANDED = '(?:chrome|chrome-beta|chrome-dev|chrome-canary|msedge|msedge-beta|msedge-dev)'
$SHELL_EXTENSIONS = @('.ps1', '.psm1', '.sh', '.bash', '.bat', '.cmd')
$WHY_LAUNCH = "Launching the installed Chrome or Edge triggers the user's antivirus software."
$WHY_KILL = "Killing browsers by image name can close the user's own browser windows."
$HINT_KILL = 'Kill only a process you started, by PID: Stop-Process -Id <pid>.'

# Shell rules. 'stripped' runs on the command with quoted strings removed, so git messages and echo text do not match.
$SHELL_RULES = @(
    [pscustomobject]@{ view = 'stripped'; desc = 'starts Chrome or Edge from a shell'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:^|[;&|(]|\bcmd(?:\.exe)?\s+/[ck])\s*(?:(?:start|call)\s+(?:""\s*)?|(?:Start-Process|saps|Invoke-Item|ii)\s+(?:-FilePath\s+)?)?&?\s*(?:-FilePath\s+)?[^\s"'';|&(){}]*?' + $BROWSER + '(?=[\s"'';|&)]|$)' }
    [pscustomobject]@{ view = 'raw'; desc = 'starts Chrome or Edge with a quoted path or name'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:^|[;&|(]|\bcmd(?:\.exe)?\s+/[ck]|\b(?:Start-Process|saps|Invoke-Item|ii|start|call)\b)\s*(?:-FilePath\s+|-File\s+)?(?:(?:start|call)\s+)?(?:""|'''')?\s*&?\s*(?:-FilePath\s+)?["''][^"''\r\n]*?\b' + $BROWSER + '["'']' }
    [pscustomobject]@{ view = 'raw'; desc = 'starts Chrome or Edge from an install folder'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:(?:^|[;&|(])\s*&?|\b(?:Start-Process|saps|Invoke-Item|ii|start)\s+)\s*[^"''\r\n;|&]*?\\Application\\(?:chrome|msedge)\.exe\b' }
    [pscustomobject]@{ view = 'raw'; desc = 'opens a URL in the default browser'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\b(?:Start-Process|saps|Invoke-Item|ii|explorer(?:\.exe)?|xdg-open)\b[^|;&\r\n"'']*?["'']?\s*https?://' }
    [pscustomobject]@{ view = 'raw'; desc = 'opens a URL in the default browser with start or open'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:^|[;&|(]|\bcmd(?:\.exe)?\s+/[ck])\s*(?:start|open)\s+(?:""\s*)?["'']?https?://' }
    [pscustomobject]@{ view = 'raw'; desc = 'stops browser processes by image name (Stop-Process)'; reason = $WHY_KILL; hint = $HINT_KILL
        pattern = '\b(?:Stop-Process|spps|kill|killall|pkill)\b[^|;&\r\n]*?\s["'']?(?:chrome|msedge|firefox)(?:\.exe)?["'']?(?=\s|$|[;|&)])' }
    [pscustomobject]@{ view = 'raw'; desc = 'stops browser processes through a pipeline (Get-Process | Stop-Process)'; reason = $WHY_KILL; hint = $HINT_KILL
        pattern = '\bGet-Process\b[^|;&\r\n]*?\s["'']?(?:chrome|msedge|firefox)(?:\.exe)?["'']?\s*\|\s*(?:Stop-Process|spps|kill)\b' }
    [pscustomobject]@{ view = 'raw'; desc = 'kills browser processes by image name (taskkill /im)'; reason = $WHY_KILL; hint = $HINT_KILL
        pattern = '\btaskkill(?:\.exe)?\b[^|;&\r\n]*?\s[/-]im\s+["'']?(?:chrome|msedge|firefox)(?:\.exe)?' }
    [pscustomobject]@{ view = 'raw'; desc = 'starts a browser with --remote-debugging-port'; reason = 'Remote debugging attaches to the installed browser, which is forbidden.'; hint = ''
        pattern = '--remote-debugging-port' }
    [pscustomobject]@{ view = 'raw'; desc = 'starts Chrome or Edge in headless mode from a shell'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:^|[;&|(])\s*["'']?[^\s"'';|&(){}]*?' + $BROWSER + '["'']?\s+[^|;&\r\n]*--headless' }
    [pscustomobject]@{ view = 'raw'; desc = 'uses a branded browser channel (channel: chrome or msedge)'; reason = $WHY_LAUNCH; hint = ''
        pattern = '(?:\bchannel\s*:\s*|--channel[=\s]+)\\?["'']?' + $BRANDED + '\b' }
    [pscustomobject]@{ view = 'raw'; desc = 'sets executablePath to chrome.exe or msedge.exe'; reason = $WHY_LAUNCH; hint = ''
        pattern = 'executablePath\b[^\r\n]*?(?:chrome|msedge)\.exe' }
    [pscustomobject]@{ view = 'raw'; desc = 'installs a branded browser (playwright install chrome or msedge)'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\bplaywright\s+install\b[^|;&\r\n]*?\s(?:chrome|msedge)(?:-\w+)?\b' }
    [pscustomobject]@{ view = 'raw'; desc = 'drives a browser with ChromeDriver, EdgeDriver, GeckoDriver or Selenium'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\b(?:chromedriver|msedgedriver|geckodriver)(?:\.exe)?\b|\bselenium\b' }
)

# File rules, applied to every checked file (not .md, not .kiro/hooks/).
$FILE_RULES = @(
    [pscustomobject]@{ desc = 'uses a branded browser channel (channel: chrome or msedge)'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\bchannel\s*:\s*\\?[''"]' + $BRANDED + '[''"]' }
    [pscustomobject]@{ desc = 'sets executablePath to chrome.exe or msedge.exe'; reason = $WHY_LAUNCH; hint = ''
        pattern = 'executablePath\b[^\r\n]*?(?:chrome|msedge)\.exe' }
    [pscustomobject]@{ desc = 'starts a browser with --remote-debugging-port'; reason = 'Remote debugging attaches to the installed browser, which is forbidden.'; hint = ''
        pattern = '--remote-debugging-port' }
    [pscustomobject]@{ desc = 'drives a browser with ChromeDriver or Selenium'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\bchromedriver\b|(?:\bfrom|\brequire\s*\(|\bimport)\s*\(?\s*[''"]selenium' }
    [pscustomobject]@{ desc = 'starts Chrome or Edge from code'; reason = $WHY_LAUNCH; hint = ''
        pattern = '\b(?:spawn|spawnSync|exec|execSync|execFile|execFileSync|Popen|run|call)\s*\(\s*\[?\s*[''"][^''"\r\n]*?\b(?:chrome|msedge)(?:\.exe)?[''"]' }
)

function Get-ShellViolation([string]$text) {
    if ([string]::IsNullOrEmpty($text)) { return $null }
    $stripped = [regex]::Replace($text, '"[^"\r\n]*"|''[^''\r\n]*''', '""')
    foreach ($r in $SHELL_RULES) {
        $subject = if ($r.view -eq 'stripped') { $stripped } else { $text }
        if ([regex]::IsMatch($subject, $r.pattern, $OPTS)) { return $r }
    }
    return $null
}

function Get-FileViolation([string]$path, [string]$content) {
    if ([string]::IsNullOrEmpty($content)) { return $null }
    foreach ($r in $FILE_RULES) {
        if ([regex]::IsMatch($content, $r.pattern, $OPTS)) { return $r }
    }
    $ext = [IO.Path]::GetExtension($path).ToLowerInvariant()
    if ($SHELL_EXTENSIONS -contains $ext) { return Get-ShellViolation $content }
    return $null
}

function Write-Block([string]$subject, $rule) {
    [Console]::Error.WriteLine("BLOCKED: $subject $($rule.desc). $($rule.reason)")
    [Console]::Error.WriteLine("Do this instead: use Playwright's bundled browser with no channel, for example chromium.launch({ headless: true }). Rule: .kiro/steering/browser-usage.md")
    if ($rule.hint) { [Console]::Error.WriteLine($rule.hint) }
    [Console]::Error.WriteLine('Exceptions: only the architect can approve, and only with explicit user consent in this conversation. Record it in decisions.md.')
}

$EVENT = [Console]::In.ReadToEnd()
try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$toolName = [string]$event.tool_name
if ($null -eq $event.tool_input) { exit 0 }

if ($toolName -in @('execute_bash', 'execute_pwsh')) {
    $rule = Get-ShellViolation ([string]$event.tool_input.command)
    if ($rule) { Write-Block 'This command' $rule; exit 2 }
    exit 0
}

if ($toolName -in @('fs_write', 'fs_append', 'str_replace')) {
    try {
        $event = ConvertTo-KiroHookEvent $event
    } catch {
        [Console]::Error.WriteLine("BLOCKED: could not read the file content to check it for browser launches: $_")
        exit 2
    }
    foreach ($op in @($event.tool_input.ops)) {
        $path = [string]$op.path
        $content = [string]$op.content
        if (-not $path -or -not $content) { continue }
        $norm = $path -replace '\\', '/'
        if ($norm -match '(?i)\.md$') { continue }
        if ($norm -match '(?i)(^|/)\.kiro/hooks/') { continue }
        if ($norm -match '(?i)(^|/)\.kiro/steering/browser-usage\.md$') { continue }
        $rule = Get-FileViolation $norm $content
        if ($rule) { Write-Block "This write to $norm" $rule; exit 2 }
    }
    exit 0
}

exit 0