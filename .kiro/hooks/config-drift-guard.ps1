[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
. "$PSScriptRoot/hook-input.ps1"
# Hook: Block writes to agent config files unless explicitly approved.
# Trigger: preToolUse on fs_write
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)
#
# Protected paths: ~/.kiro/steering/, ~/.kiro/skills/, ~/.kiro/agents/
# To allow config writes, set KIRO_ALLOW_CONFIG_WRITES=1 or run the
# flywheel prompt (which should instruct the user to approve changes).

$ErrorActionPreference = 'Stop'

if ($env:KIRO_ALLOW_CONFIG_WRITES -eq "1") { exit 0 }

$EVENT = [Console]::In.ReadToEnd()

try {
    $event = ConvertTo-KiroHookEvent ($EVENT | ConvertFrom-Json)
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$KIRO_DIR = Join-Path $env:USERPROFILE ".kiro"
$PROTECTED = @(
    (Join-Path $KIRO_DIR "steering"),
    (Join-Path $KIRO_DIR "skills"),
    (Join-Path $KIRO_DIR "agents")
)

if ($event.cwd) {
    foreach ($dir in @('steering', 'skills', 'agents', 'hooks', 'prompts/agents', 'settings')) {
        $PROTECTED += Join-Path $event.cwd ('.kiro/' + $dir)
    }
}
$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$ops = $inp.ops
if (-not $ops) { $ops = @($inp) }

foreach ($op in $ops) {
    $path = $op.path
    if (-not $path) { continue }
    
    if (-not [IO.Path]::IsPathRooted($path) -and $event.cwd) { $path = Join-Path $event.cwd $path }
    $resolved = [System.IO.Path]::GetFullPath($path)
    
    foreach ($protected in $PROTECTED) {
        $protectedPath = [System.IO.Path]::GetFullPath($protected)
        if ($resolved.StartsWith($protectedPath + [System.IO.Path]::DirectorySeparatorChar) -or $resolved -eq $protectedPath) {
            [Console]::Error.WriteLine("BLOCKED: Writing to Kiro configuration files requires explicit approval.")
            [Console]::Error.WriteLine("File: $resolved")
            [Console]::Error.WriteLine("Ask the user to approve this change before proceeding.")
            exit 2
        }
    }
}

exit 0
