# Hook: Detect correction signals in user prompts and log them for flywheel analysis.
# Trigger: userPromptSubmit (fires when user submits a prompt)
# Writes filtered JSONL entries to ~/.kiro/flywheel-corrections.jsonl
#
# Purpose: capture only prompts that LOOK LIKE corrections, redirections, or
# frustration — not every user message. The flywheel prompt reads this file
# to find suspect events, then deep-dives into session JSONLs for full context.

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'

$EVENT = [Console]::In.ReadToEnd()

try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$LOG_PATH = Join-Path $env:USERPROFILE ".kiro\flywheel-corrections.jsonl"
$MAX_LOG_BYTES = 5 * 1024 * 1024
$MAX_PROMPT_CHARS = 500

# Correction signal patterns
$SIGNALS = @(
    @{ label = 'explicit_correction'; pattern = '\b(no|nope),?\s+(i\s+)?(meant|said|wanted|asked)\b' },
    @{ label = 'explicit_correction'; pattern = "\bthat'?s\s+(wrong|not\s+(right|correct|what))\b" },
    @{ label = 'explicit_correction'; pattern = "\b(don'?t|do\s+not)\s+(do|use|run|create|delete|change)\b" },
    @{ label = 'explicit_correction'; pattern = '\bi\s+said\b.*\bnot\b' },
    @{ label = 'explicit_correction'; pattern = '\b(actually|wait),?\s' },
    @{ label = 'redirect'; pattern = '\binstead\s+(of|do|use|try)\b' },
    @{ label = 'redirect'; pattern = '\b(cancel|stop|abort)\s+(that|this)\b' },
    @{ label = 'redirect'; pattern = '\btry\s+again\b' },
    @{ label = 'redirect'; pattern = '\b(start|do)\s+over\b' },
    @{ label = 'repeat'; pattern = '\bi\s+(already|just)\s+(said|told|asked)\b' },
    @{ label = 'repeat'; pattern = '\b(again|once\s+more),?\s+(but|with|please)\b' },
    @{ label = 'repeat'; pattern = '^(why|why\s+(did|are)).{0,80}\?' },
    @{ label = 'quality'; pattern = '\b(too\s+(verbose|long|short|much|many))\b' },
    @{ label = 'quality'; pattern = "\b(stop|don'?t)\s+(making|creating|adding|using)\b" },
    @{ label = 'quality'; pattern = '\byou\s+(forgot|missed|skipped|ignored)\b' },
    @{ label = 'quality'; pattern = '\b(read|check)\s+(the|my|this)\s+\w+\s+(again|first)\b' },
    @{ label = 'tool_redirect'; pattern = '\buse\s+(\w+)\s+(instead|not)\b' },
    @{ label = 'tool_redirect'; pattern = "\b(don'?t|do\s+not)\s+(use|run|call)\b" }
)

$prompt = $event.prompt
$cwd = $event.cwd

if (-not $prompt -or -not $prompt.Trim()) { exit 0 }

# Extract user message
$user_text = $prompt
if ($prompt -match '--- USER MESSAGE BEGIN ---(.*)--- USER MESSAGE END ---') {
    $user_text = $matches[1].Trim()
}

# Skip very long prompts
if ($user_text.Length -gt 2000) { exit 0 }

# Detect correction signals
$matches = @()
foreach ($signal in $SIGNALS) {
    if ($user_text -match $signal.pattern) {
        $matches += $signal.label
    }
}

# Brevity heuristics
$is_terse = $user_text.Trim().Length -lt 60
$is_short_question = $is_terse -and $user_text.Trim().EndsWith('?')

if (-not $matches -and -not $is_terse) {
    # No correction signals
    exit 0
}

if ($is_terse -and -not $matches) {
    $matches += 'terse'
}
if ($is_short_question) {
    $matches += 'short_question'
}

# Dedupe and sort
$matches = $matches | Select-Object -Unique | Sort-Object

$promptPreview = $user_text
if ($promptPreview.Length -gt $MAX_PROMPT_CHARS) {
    $promptPreview = $promptPreview.Substring(0, $MAX_PROMPT_CHARS)
}

$entry = @{
    ts = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    cwd = $cwd
    signals = $matches
    prompt = $promptPreview
    prompt_len = $user_text.Length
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
    # Silent fail
}

# Append to log
try {
    $jsonLine = ($entry | ConvertTo-Json -Compress) + "`n"
    Add-Content -Path $LOG_PATH -Value $jsonLine -NoNewline -Encoding UTF8
} catch {
    [Console]::Error.WriteLine("Warning: Failed to write to flywheel corrections log: $_")
}

exit 0
