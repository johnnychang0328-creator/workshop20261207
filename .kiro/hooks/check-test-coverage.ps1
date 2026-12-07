# Hook: Enforce test coverage threshold before writing production code files.
# Trigger: preToolUse on fs_write
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'

# Read event from stdin
$EVENT = [Console]::In.ReadToEnd()

# Parse event JSON
try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$ops = $inp.ops
if (-not $ops) { $ops = @($inp) }

# Production code file extensions (languages that need test coverage)
$PROD_EXTENSIONS = @('.py', '.ts', '.js', '.tsx', '.jsx', '.go', '.rs')

# Test file patterns to exclude
$TEST_PATTERNS = @(
    '*/tests/*', '*/test/*', '*/__tests__/*',
    '*_test.go', '*.test.ts', '*.test.js', '*.test.tsx', '*.test.jsx',
    'test_*.py', '*_test.py'
)

function Is-ProductionCode {
    param([string]$path)
    
    # Check if file has production code extension
    $ext = [System.IO.Path]::GetExtension($path)
    if ($PROD_EXTENSIONS -notcontains $ext) {
        return $false
    }
    
    # Normalize path for comparison
    $normPath = $path -replace '\\', '/'
    
    # Check if path matches any test pattern
    foreach ($pattern in $TEST_PATTERNS) {
        $wildcardPattern = $pattern -replace '\*', '*'
        if ($normPath -like $wildcardPattern) {
            return $false
        }
    }
    
    return $true
}

function Find-ProjectRoot {
    param([string]$startPath)
    
    $indicators = @('requirements.txt', 'pyproject.toml', 'package.json', 'go.mod', 'Cargo.toml')
    $dir = [System.IO.Path]::GetDirectoryName($startPath)
    
    # Walk up directory tree looking for project indicators
    while ($dir -and $dir -ne [System.IO.Path]::GetPathRoot($dir)) {
        foreach ($indicator in $indicators) {
            if (Test-Path (Join-Path $dir $indicator)) {
                return $dir
            }
        }
        $dir = Split-Path $dir -Parent
    }
    
    # Fallback: current working directory
    return (Get-Location).Path
}

function Get-CoverageThreshold {
    $thresholdFile = ".kiro/settings/test-coverage-threshold.txt"
    
    if (Test-Path $thresholdFile) {
        try {
            $content = Get-Content $thresholdFile -Raw
            $threshold = [int]($content.Trim())
            if ($threshold -ge 0 -and $threshold -le 100) {
                return $threshold
            }
        }
        catch {
            # Invalid threshold file, use default
        }
    }
    
    return 80  # Default threshold
}

# Check if any operation is writing production code
$prodFiles = @()
foreach ($op in $ops) {
    $opType = $op.type
    if (-not $opType) { $opType = 'write' }
    
    # Only check write/create operations
    if ($opType -ne 'write' -and $opType -ne 'create') {
        continue
    }
    
    $path = $op.path
    if ($path -and (Is-ProductionCode -path $path)) {
        $prodFiles += $path
    }
}

# If no production code files are being written, allow
if ($prodFiles.Count -eq 0) {
    exit 0
}

# Check for override flag (emergency use only)
$skipCheck = $false
if ($inp.PSObject.Properties['skip_coverage_check']) {
    $skipCheck = $inp.skip_coverage_check
}

if ($skipCheck) {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $logDir = ".kiro/logs"
    $logFile = Join-Path $logDir "coverage-check-overrides.log"
    
    # Ensure log directory exists
    if (-not (Test-Path $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }
    
    # Log override usage
    $logEntry = "$timestamp - Coverage check skipped for: $($prodFiles -join ', ')"
    Add-Content -Path $logFile -Value $logEntry
    
    [Console]::Error.WriteLine("⚠️  WARNING: Test coverage check SKIPPED (override flag used)")
    [Console]::Error.WriteLine("   Logged to: $logFile")
    exit 0
}

# Find project root from first production file
$projectRoot = Find-ProjectRoot -startPath $prodFiles[0]
$threshold = Get-CoverageThreshold

# Change to project root to run tests
$originalLocation = Get-Location
try {
    Set-Location $projectRoot
    
    # Check if test runner script exists
    $testRunnerScript = Join-Path $projectRoot ".kiro/scripts/run-tests-with-coverage.ps1"
    if (-not (Test-Path $testRunnerScript)) {
        # Fallback to global .kiro path (for multi-project setups)
        $testRunnerScript = ".kiro/scripts/run-tests-with-coverage.ps1"
        if (-not (Test-Path $testRunnerScript)) {
            [Console]::Error.WriteLine("⚠️  WARNING: Test runner script not found, skipping coverage check")
            [Console]::Error.WriteLine("   Expected: .kiro/scripts/run-tests-with-coverage.ps1")
            exit 0
        }
    }
    
    # Run test runner with coverage
    $testOutput = & pwsh $testRunnerScript -Threshold $threshold 2>&1 | Out-String
    $testExitCode = $LASTEXITCODE
    
    if ($testExitCode -eq 0) {
        # Tests passed and coverage met threshold
        exit 0
    }
    elseif ($testExitCode -eq 2) {
        # Unable to run tests (missing tools, project type detection failed)
        [Console]::Error.WriteLine("⚠️  WARNING: Unable to run test coverage check")
        [Console]::Error.WriteLine($testOutput)
        [Console]::Error.WriteLine("")
        [Console]::Error.WriteLine("Skipping coverage enforcement (test runner failure)")
        exit 0
    }
    else {
        # Tests failed or coverage below threshold - BLOCK
        [Console]::Error.WriteLine("❌ Test coverage check FAILED")
        [Console]::Error.WriteLine("")
        [Console]::Error.WriteLine($testOutput)
        [Console]::Error.WriteLine("")
        [Console]::Error.WriteLine("Production code files being modified:")
        foreach ($file in $prodFiles) {
            [Console]::Error.WriteLine("  - $file")
        }
        [Console]::Error.WriteLine("")
        [Console]::Error.WriteLine("To override (emergency use only): add skip_coverage_check: true to tool input")
        exit 2
    }
}
finally {
    Set-Location $originalLocation
}
