# CLI V3: block architect code writes using the JSON event on stdin.
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/hook-input.ps1"
try { $event = ConvertTo-KiroHookEvent ([Console]::In.ReadToEnd() | ConvertFrom-Json) }
catch { [Console]::Error.WriteLine('Invalid hook event'); exit 2 }
$ProductionCodePatterns = @(
    '\.dart$',
    '\.ts$',
    '\.tsx$',
    '\.js$',
    '\.jsx$',
    '\.py$',
    '\.go$',
    '\.rs$',
    '\.java$',
    '\.kt$',
    '\.c$',
    '\.cpp$',
    '\.h$',
    '\.hpp$',
    '\.rb$',
    '\.php$',
    '\.sh$',
    '\.bash$'
)

$TestPatterns = @(
    '_test\.dart$',
    '\.test\.ts$',
    '\.test\.js$',
    'test_.*\.py$',
    '_test\.go$',
    '_test\.rs$',
    '^test/',
    '^tests/',
    '^__tests__/'
)

$IACPatterns = @(
    '\.tf$',
    '\.tfvars$',
    '_stack\.py$',
    'cdk\.json$',
    'Dockerfile',
    'docker-compose\.yml$',
    '\.github/workflows/.*\.yml$'
)

$ConfigPatterns = @(
    'package\.json$',
    'package-lock\.json$',
    'pubspec\.yaml$',
    'pubspec\.lock$',
    'Cargo\.toml$',
    'Cargo\.lock$',
    'go\.mod$',
    'go\.sum$',
    'pom\.xml$',
    'build\.gradle$',
    'requirements\.txt$',
    'pyproject\.toml$',
    '\.env'
)

$AgentSystemPatterns = @(
    '\.kiro/agents/.*\.json$',
    '\.kiro/agents/.*\.md$',
    '\.kiro/hooks/.*\.sh$',
    '\.kiro/hooks/.*\.ps1$',
    '\.kiro/skills/.*/SKILL\.md$',
    '\.kiro/steering/.*\.md$'
)

# Define allowed patterns (architect can write these)
$AllowedPatterns = @(
    '\.kiro/specs/.*/spec\.md$',
    '\.kiro/specs/.*/tasks\.md$',
    '\.kiro/specs/.*/decisions\.md$',
    '\.kiro/specs/.*/prd/.*\.md$',
    '\.kiro/specs/currentspec\.md$',
    'issues/.*/report\.md$',
    'issues/.*/summary\.md$',
    'docs/tech\.md$',
    'docs/fixes/.*\.md$',
    'docs/.*\.md$'
)


foreach ($op in $event.tool_input.ops) {
    if (-not $op.path) { continue }
    $normalized = $op.path -replace '\\', '/'
    if (@($AllowedPatterns | Where-Object { $normalized -match $_ }).Count -gt 0) { continue }
    $forbidden = $ProductionCodePatterns + $TestPatterns + $IACPatterns + $ConfigPatterns + $AgentSystemPatterns + @('\.ps1$', '\.kiro/prompts/agents/.*\.md$')
    if (@($forbidden | Where-Object { $normalized -match $_ }).Count -gt 0) {
        [Console]::Error.WriteLine("ORCHESTRATION VIOLATION: Delegate $($op.path) to coder, ops, or maintenance.")
        exit 2
    }
}
exit 0
