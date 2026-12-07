# Hook: Inject git status summary into agent context.
# Trigger: userPromptSubmit
# Outputs one-line git summary to stdout. Silent no-op outside git repos.

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'SilentlyContinue'

# Consume stdin (hook event)
$EVENT = [Console]::In.ReadToEnd()

try {
    $event = $EVENT | ConvertFrom-Json
    $CWD = $event.cwd
} catch {
    exit 0
}

if (-not $CWD) { exit 0 }

Push-Location $CWD 2>$null
if (-not $?) { exit 0 }

# Check if in git repo
git rev-parse --git-dir 2>$null | Out-Null
if (-not $?) {
    Pop-Location
    exit 0
}

$BRANCH = git branch --show-current 2>$null
if (-not $BRANCH) { $BRANCH = "detached" }

$STAGED = (git diff --cached --numstat 2>$null | Measure-Object).Count
$MODIFIED = (git diff --numstat 2>$null | Measure-Object).Count
$UNTRACKED = (git ls-files --others --exclude-standard 2>$null | Measure-Object).Count

$LAST = git log -1 --format='"%s" (%cr)' 2>$null
if (-not $LAST) { $LAST = "no commits" }

Write-Host "[git] branch: $BRANCH | staged:$STAGED modified:$MODIFIED untracked:$UNTRACKED | last: $LAST"

Pop-Location
exit 0
