# Hook: Lightweight turn index for flywheel analysis.
# Trigger: stop (fires after each assistant response)
# Writes one minimal JSONL entry per turn to ~/.kiro/flywheel-log.jsonl
#
# Purpose: an INDEX of recent assistant turns, not a full transcript.
# Keep entries small (<300 chars preview). Full text lives in session JSONLs.
#
# Pairs with flywheel-correction.sh (userPromptSubmit) — that hook is the
# correction-detection trigger; this hook just records what came before.

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'

$EVENT = [Console]::In.ReadToEnd()

try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$LOG_PATH = Join-Path $env:USERPROFILE ".kiro\flywheel-log.jsonl"
$MAX_LOG_BYTES = 5 * 1024 * 1024  # 5 MB
$PREVIEW_CHARS = 200

$response = $event.assistant_response
if (-not $response -and $event.hook_event_name -eq 'Stop') {
    $response = '[CLI V3 Stop event; response text is not included. Inspect the session transcript.]'
}
$cwd = $event.cwd

if (-not $response -or -not $response.Trim()) { exit 0 }

# Take head and tail previews
$head = $response.Substring(0, [Math]::Min($PREVIEW_CHARS, $response.Length)).Replace("`n", ' ').Trim()
$tail = ''
if ($response.Length -gt ($PREVIEW_CHARS * 2)) {
    $startPos = $response.Length - $PREVIEW_CHARS
    $tail = $response.Substring($startPos).Replace("`n", ' ').Trim()
}

$entry = @{
    ts = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    cwd = $cwd
    session_id = $event.session_id
    len = $response.Length
    head = $head
}

if ($tail) {
    $entry.tail = $tail
}

# Create directory if not exists
$logDir = Split-Path $LOG_PATH
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

# Rotate if log exceeds max size
try {
    if ((Test-Path $LOG_PATH) -and ((Get-Item $LOG_PATH).Length -gt $MAX_LOG_BYTES)) {
        $rotated = "$LOG_PATH.old"
        if (Test-Path $rotated) {
            Remove-Item $rotated -Force
        }
        Rename-Item $LOG_PATH $rotated
    }
} catch {
    # Silent fail on rotation error
}

# Append to log
try {
    $jsonLine = ($entry | ConvertTo-Json -Compress) + "`n"
    Add-Content -Path $LOG_PATH -Value $jsonLine -NoNewline -Encoding UTF8
} catch {
    [Console]::Error.WriteLine("Warning: Failed to write to flywheel log: $_")
}

exit 0
