# Hook: Validate required tools are installed and print versions.
# Trigger: agentSpawn
# Exits non-zero only if critical tools (python3, git) are missing.

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Continue'

# Consume stdin (hook event)
$null = [Console]::In.ReadToEnd()

$MISSING_CRITICAL = 0

function Check-Tool {
    param(
        [string]$name,
        [string]$cmd,
        [bool]$critical = $false
    )
    
    $version = $null
    try {
        $version = (& $cmd.Split(' ')[0] $cmd.Split(' ')[1..100] 2>&1 | Select-Object -First 1)
        Write-Host "[env] $name`: $version"
    } catch {
        Write-Host "[env] $name`: [MISSING]"
        if ($critical) {
            $script:MISSING_CRITICAL = 1
        }
    }
}

Check-Tool "python3" "python --version" $true
Check-Tool "git" "git --version" $true
Check-Tool "node" "node --version" $false
Check-Tool "aws" "aws --version" $false
Check-Tool "docker" "docker --version" $false
Check-Tool "cargo" "cargo --version" $false

exit $MISSING_CRITICAL
