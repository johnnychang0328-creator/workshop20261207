#!/usr/bin/env pwsh

<#
.SYNOPSIS
    Hook to scan dependencies for vulnerabilities before file write.

.DESCRIPTION
    Intercepts writes to dependency files (requirements.txt, package.json, etc.)
    and triggers vulnerability scanning using the scan-for-vulnerabilities script.
    Blocks writes if critical vulnerabilities (CVSS >= 9.0) are found.

.NOTES
    Trigger: preToolUse on fs_write
    Exit codes:
    - 0: Allow write (no critical vulnerabilities)
    - 2: Block write (critical vulnerabilities found)
    
    Override flag: --skip-security-scan (logs warning, allows write)
#>

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'

# Read event from stdin
$EVENT = [Console]::In.ReadToEnd()

try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

# ANSI colors for output
$ESC = [char]27
$RED = "$ESC[31m"
$GREEN = "$ESC[32m"
$YELLOW = "$ESC[33m"
$BLUE = "$ESC[34m"
$RESET = "$ESC[0m"

function Write-Log {
    param([string]$Message)
    Write-Host "[$BLUE INFO $RESET] $Message"
}

function Write-Success {
    param([string]$Message)
    Write-Host "[$GREEN OK $RESET] $Message"
}

function Write-Warning {
    param([string]$Message)
    Write-Host "[$YELLOW WARN $RESET] $Message"
}

function Write-Error {
    param([string]$Message)
    [Console]::Error.WriteLine("[$RED ERROR $RESET] $Message")
}

# Dependency files that trigger scanning
$DEPENDENCY_FILES = @(
    'requirements.txt',
    'pyproject.toml',
    'package.json',
    'package-lock.json',
    'Cargo.toml',
    'Cargo.lock',
    'go.mod',
    'go.sum',
    'pom.xml',
    'build.gradle',
    'Gemfile',
    'Gemfile.lock'
)

# Check for override flag
$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$args = $inp.args
if ($args -and $args -contains '--skip-security-scan') {
    Write-Warning "Security scan SKIPPED via --skip-security-scan flag"
    Write-Warning "This override has been logged to .kiro/logs/dependency-scans.log"
    
    # Log the override
    $logDir = ".kiro/logs"
    if (-not (Test-Path $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $logEntry = "$timestamp - OVERRIDE - Security scan skipped by user"
    Add-Content -Path "$logDir/dependency-scans.log" -Value $logEntry
    
    exit 0
}

# Get operations
$ops = $inp.operations
if (-not $ops) { $ops = @($inp) }

$blocked = $false
$scannedFiles = @()

foreach ($op in $ops) {
    $path = $op.path
    
    if (-not $path) { continue }
    
    $fileName = Split-Path $path -Leaf
    
    # Check if this is a dependency file
    if ($DEPENDENCY_FILES -contains $fileName) {
        Write-Log "Detected dependency file write: $fileName"
        
        # Determine the actual file path (may be relative or absolute)
        $fullPath = $path
        if (-not [System.IO.Path]::IsPathRooted($path)) {
            $fullPath = Join-Path (Get-Location) $path
        }
        
        # Check if file exists (for updates) or will exist (for new files)
        # For new files, we can't scan until after write, so we'll skip
        if (-not (Test-Path $fullPath)) {
            Write-Warning "Cannot scan $fileName - file does not exist yet. Will be scanned on next write."
            continue
        }
        
        # Path to scan script
        $scanScript = Join-Path $PSScriptRoot ".." "scripts" "scan-for-vulnerabilities.ps1"
        
        if (-not (Test-Path $scanScript)) {
            Write-Warning "Scan script not found at $scanScript - skipping security scan"
            continue
        }
        
        Write-Log "Running vulnerability scan on $fileName..."
        
        try {
            # Run the scan script
            $output = & $scanScript $fullPath 2>&1
            $exitCode = $LASTEXITCODE
            
            # Display scan output
            $output | ForEach-Object { Write-Host $_ }
            
            if ($exitCode -eq 1) {
                # Critical vulnerabilities found
                Write-Error ""
                Write-Error "🔒 BLOCKED: Critical vulnerabilities detected in $fileName"
                Write-Error "   Fix the vulnerabilities before proceeding."
                Write-Error ""
                Write-Error "To override (NOT RECOMMENDED): use --skip-security-scan flag"
                $blocked = $true
            } elseif ($exitCode -eq 0) {
                Write-Success "No critical vulnerabilities found in $fileName"
            } else {
                Write-Warning "Scan script returned unexpected exit code: $exitCode"
            }
            
            $scannedFiles += $fileName
            
        } catch {
            Write-Warning "Failed to run vulnerability scan: $_"
            Write-Warning "Allowing write to proceed (scan failure should not block work)"
        }
    }
}

# Log the scan
if ($scannedFiles.Count -gt 0) {
    $logDir = ".kiro/logs"
    if (-not (Test-Path $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $fileList = $scannedFiles -join ", "
    $status = if ($blocked) { "BLOCKED" } else { "ALLOWED" }
    $logEntry = "$timestamp - $status - Scanned: $fileList"
    Add-Content -Path "$logDir/dependency-scans.log" -Value $logEntry
}

if ($blocked) {
    exit 2
} else {
    exit 0
}
