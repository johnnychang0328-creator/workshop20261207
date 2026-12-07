#!/usr/bin/env pwsh
# Run tests with coverage and validate against threshold
# Auto-detects project type and uses appropriate test runner

param(
    [int]$Threshold = 80,
    [switch]$Help
)

function Show-Help {
    Write-Host @"
Usage: run-tests-with-coverage.ps1 [-Threshold <number>] [-Help]

Runs project tests with coverage analysis and validates against threshold.

Options:
  -Threshold <number>   Minimum coverage percentage required (default: 80)
  -Help                 Show this help message

Auto-detects project type:
  - Python: pytest --cov (requires pytest-cov)
  - TypeScript/JavaScript: jest --coverage
  - Go: go test -cover ./...
  - Rust: cargo tarpaulin

Exit codes:
  0 - Tests pass and coverage meets threshold
  1 - Tests fail or coverage below threshold
  2 - Unable to detect project type or run tests
"@
    exit 0
}

if ($Help) {
    Show-Help
}

# Color output functions
function Write-Success { param([string]$Message) Write-Host "✓ $Message" -ForegroundColor Green }
function Write-Error { param([string]$Message) Write-Host "✗ $Message" -ForegroundColor Red }
function Write-Info { param([string]$Message) Write-Host "ℹ $Message" -ForegroundColor Cyan }

# Detect project type
function Get-ProjectType {
    if (Test-Path "requirements.txt") { return "python" }
    if (Test-Path "pyproject.toml") { return "python" }
    if (Test-Path "package.json") { return "javascript" }
    if (Test-Path "go.mod") { return "go" }
    if (Test-Path "Cargo.toml") { return "rust" }
    return $null
}

# Extract coverage percentage from output
function Extract-Coverage {
    param(
        [string]$Output,
        [string]$ProjectType
    )
    
    switch ($ProjectType) {
        "python" {
            # pytest-cov: "TOTAL ... 94%"
            if ($Output -match "TOTAL\s+\d+\s+\d+\s+(\d+)%") {
                return [int]$Matches[1]
            }
        }
        "javascript" {
            # Jest: "All files | 94.11"
            if ($Output -match "All files\s+\|\s+[\d.]+\s+\|\s+[\d.]+\s+\|\s+[\d.]+\s+\|\s+([\d.]+)") {
                return [math]::Round([double]$Matches[1])
            }
        }
        "go" {
            # go test: "coverage: 91.4% of statements"
            if ($Output -match "coverage:\s+([\d.]+)%") {
                return [math]::Round([double]$Matches[1])
            }
        }
        "rust" {
            # cargo-tarpaulin: "90.00% coverage"
            if ($Output -match "([\d.]+)% coverage") {
                return [math]::Round([double]$Matches[1])
            }
        }
    }
    
    return $null
}

# Main execution
$projectType = Get-ProjectType

if (-not $projectType) {
    Write-Error "Unable to detect project type"
    Write-Info "Supported: Python (requirements.txt/pyproject.toml), JavaScript (package.json), Go (go.mod), Rust (Cargo.toml)"
    exit 2
}

Write-Info "Detected project type: $projectType"
Write-Info "Coverage threshold: $Threshold%"

# Run tests with coverage
$testCommand = $null
$testOutput = $null
$exitCode = 0

try {
    switch ($projectType) {
        "python" {
            Write-Info "Running: pytest --cov --cov-report=term-missing"
            $testOutput = & pytest --cov --cov-report=term-missing 2>&1 | Out-String
            $exitCode = $LASTEXITCODE
        }
        "javascript" {
            Write-Info "Running: npm test -- --coverage --coverage-reporters=text"
            $testOutput = & npm test -- --coverage --coverage-reporters=text 2>&1 | Out-String
            $exitCode = $LASTEXITCODE
        }
        "go" {
            Write-Info "Running: go test -cover ./..."
            $testOutput = & go test -cover ./... 2>&1 | Out-String
            $exitCode = $LASTEXITCODE
        }
        "rust" {
            Write-Info "Running: cargo tarpaulin"
            # Check if cargo-tarpaulin is installed
            $tarpaulinCheck = & cargo tarpaulin --version 2>&1
            if ($LASTEXITCODE -ne 0) {
                Write-Error "cargo-tarpaulin not installed. Install with: cargo install cargo-tarpaulin"
                exit 2
            }
            $testOutput = & cargo tarpaulin 2>&1 | Out-String
            $exitCode = $LASTEXITCODE
        }
    }
}
catch {
    Write-Error "Failed to run test command: $_"
    exit 2
}

# Display test output
Write-Host "`n--- Test Output ---"
Write-Host $testOutput
Write-Host "--- End Test Output ---`n"

# Check if tests passed
if ($exitCode -ne 0) {
    Write-Error "Tests failed with exit code $exitCode"
    exit 1
}

# Extract coverage
$coverage = Extract-Coverage -Output $testOutput -ProjectType $projectType

if ($null -eq $coverage) {
    Write-Error "Unable to extract coverage percentage from test output"
    Write-Info "This might indicate a test runner configuration issue or missing coverage tool"
    exit 2
}

# Display and validate coverage
Write-Host ""
Write-Info "Coverage: $coverage%"

if ($coverage -ge $Threshold) {
    Write-Success "Coverage meets threshold ($coverage% >= $Threshold%)"
    exit 0
}
else {
    Write-Error "Coverage below threshold ($coverage% < $Threshold%)"
    exit 1
}
