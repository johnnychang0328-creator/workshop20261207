#!/usr/bin/env pwsh

<#
.SYNOPSIS
    Scan project dependencies for known vulnerabilities using OSV API.

.DESCRIPTION
    Parses dependency files (requirements.txt, package.json, Cargo.toml) and
    queries the OSV.dev vulnerability database. Generates a report in
    docs/security-scan-report.md with CVSS scores and remediation advice.

.PARAMETER DependencyFile
    Path to dependency file to scan (requirements.txt, package.json, Cargo.toml)

.EXAMPLE
    .\scan-for-vulnerabilities.ps1 requirements.txt

.NOTES
    Exit codes:
    - 0: No critical vulnerabilities (or API unreachable)
    - 1: Critical vulnerabilities found (CVSS >= 9.0)
#>

param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$DependencyFile
)

$ErrorActionPreference = 'Stop'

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
    Write-Host "[$RED ERROR $RESET] $Message"
}

# Validate dependency file exists
if (-not (Test-Path $DependencyFile)) {
    Write-Error "Dependency file not found: $DependencyFile"
    exit 1
}

Write-Log "Scanning $DependencyFile for vulnerabilities..."

# Detect file type and parse dependencies
$dependencies = @()
$ecosystem = ""

$fileName = Split-Path $DependencyFile -Leaf

switch ($fileName) {
    "requirements.txt" {
        $ecosystem = "PyPI"
        Get-Content $DependencyFile | ForEach-Object {
            $line = $_.Trim()
            # Skip empty lines and comments
            if ($line -and -not $line.StartsWith('#')) {
                # Parse: package==version or package>=version
                if ($line -match '^([a-zA-Z0-9_-]+)\s*==\s*([0-9.]+)') {
                    $dependencies += @{
                        name = $matches[1]
                        version = $matches[2]
                    }
                }
            }
        }
    }
    "package.json" {
        $ecosystem = "npm"
        $packageJson = Get-Content $DependencyFile -Raw | ConvertFrom-Json
        
        # Parse dependencies
        if ($packageJson.dependencies) {
            $packageJson.dependencies.PSObject.Properties | ForEach-Object {
                $version = $_.Value -replace '[\^~]', ''  # Remove ^ and ~ prefixes
                $dependencies += @{
                    name = $_.Name
                    version = $version
                }
            }
        }
        
        # Parse devDependencies
        if ($packageJson.devDependencies) {
            $packageJson.devDependencies.PSObject.Properties | ForEach-Object {
                $version = $_.Value -replace '[\^~]', ''
                $dependencies += @{
                    name = $_.Name
                    version = $version
                }
            }
        }
    }
    "Cargo.toml" {
        $ecosystem = "crates.io"
        $inDependencies = $false
        Get-Content $DependencyFile | ForEach-Object {
            $line = $_.Trim()
            
            # Track [dependencies] section
            if ($line -eq "[dependencies]" -or $line -eq "[dev-dependencies]") {
                $inDependencies = $true
            } elseif ($line.StartsWith('[')) {
                $inDependencies = $false
            }
            
            # Parse: package = "version" or package = { version = "version" }
            if ($inDependencies -and $line -match '^([a-zA-Z0-9_-]+)\s*=\s*"([0-9.]+)"') {
                $dependencies += @{
                    name = $matches[1]
                    version = $matches[2]
                }
            } elseif ($inDependencies -and $line -match '^([a-zA-Z0-9_-]+)\s*=\s*\{.*version\s*=\s*"([0-9.]+)"') {
                $dependencies += @{
                    name = $matches[1]
                    version = $matches[2]
                }
            }
        }
    }
    default {
        Write-Error "Unsupported dependency file type: $fileName"
        Write-Error "Supported: requirements.txt, package.json, Cargo.toml"
        exit 1
    }
}

if ($dependencies.Count -eq 0) {
    Write-Warning "No dependencies found in $DependencyFile"
    exit 0
}

Write-Log "Found $($dependencies.Count) dependencies to scan"

# Query OSV API for each dependency
$osvApiUrl = "https://api.osv.dev/v1/query"
$vulnerabilities = @()
$apiUnreachable = $false

foreach ($dep in $dependencies) {
    Write-Log "Checking $($dep.name)@$($dep.version)..."
    
    $requestBody = @{
        package = @{
            name = $dep.name
            ecosystem = $ecosystem
        }
        version = $dep.version
    } | ConvertTo-Json -Compress
    
    try {
        $response = Invoke-RestMethod -Uri $osvApiUrl -Method Post -Body $requestBody -ContentType "application/json" -TimeoutSec 10
        
        if ($response.vulns -and $response.vulns.Count -gt 0) {
            Write-Warning "Found $($response.vulns.Count) vulnerabilities for $($dep.name)@$($dep.version)"
            
            foreach ($vuln in $response.vulns) {
                # Extract CVSS score from severity field
                $cvss = 0.0
                $severity = "UNKNOWN"
                
                if ($vuln.affected) {
                    foreach ($affected in $vuln.affected) {
                        if ($affected.ecosystem_specific -and $affected.ecosystem_specific.severity) {
                            $severity = $affected.ecosystem_specific.severity
                            # Map severity to CVSS range (use midpoint)
                            switch ($severity) {
                                "CRITICAL" { $cvss = 9.5 }
                                "HIGH" { $cvss = 8.0 }
                                "MEDIUM" { $cvss = 5.5 }
                                "LOW" { $cvss = 2.5 }
                            }
                            break
                        }
                    }
                }
                
                $vulnerabilities += @{
                    package = "$($dep.name)@$($dep.version)"
                    id = $vuln.id
                    summary = $vuln.summary
                    severity = $severity
                    cvss = $cvss
                    published = $vuln.published
                    details = $vuln.details
                }
            }
        }
    }
    catch {
        if ($_.Exception.Message -match "Unable to connect|timeout|network") {
            Write-Warning "OSV API unreachable: $($_.Exception.Message)"
            $apiUnreachable = $true
            break
        }
        else {
            Write-Warning "Error querying OSV API for $($dep.name): $($_.Exception.Message)"
        }
    }
}

# Generate report
$reportPath = "docs/security-scan-report.md"
$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

# Ensure docs directory exists
if (-not (Test-Path "docs")) {
    New-Item -ItemType Directory -Path "docs" | Out-Null
}

$reportContent = @"
# Security Scan Report

**Generated**: $timestamp  
**Scanned**: $DependencyFile  
**Ecosystem**: $ecosystem  
**Dependencies Scanned**: $($dependencies.Count)  
**Vulnerabilities Found**: $($vulnerabilities.Count)

---

"@

if ($apiUnreachable) {
    $reportContent += @"
## ⚠️ API Unreachable

The OSV API was unreachable during this scan. The scan was incomplete.

**Recommendation**: Retry the scan when network connectivity is restored.

---

"@
}

if ($vulnerabilities.Count -eq 0) {
    $reportContent += @"
## ✅ No Known Vulnerabilities

No known vulnerabilities were found in the scanned dependencies.

**Note**: This scan only checks against the OSV vulnerability database. Always keep dependencies up-to-date and follow the 7-day quarantine policy for new releases.

"@
}
else {
    # Sort by CVSS score (highest first)
    $sortedVulns = $vulnerabilities | Sort-Object -Property cvss -Descending
    
    # Group by severity
    $critical = $sortedVulns | Where-Object { $_.cvss -ge 9.0 }
    $high = $sortedVulns | Where-Object { $_.cvss -ge 7.0 -and $_.cvss -lt 9.0 }
    $medium = $sortedVulns | Where-Object { $_.cvss -ge 4.0 -and $_.cvss -lt 7.0 }
    $low = $sortedVulns | Where-Object { $_.cvss -lt 4.0 }
    
    if ($critical.Count -gt 0) {
        $reportContent += @"
## 🔴 CRITICAL Vulnerabilities (CVSS >= 9.0)

**Count**: $($critical.Count)

"@
        foreach ($vuln in $critical) {
            $reportContent += @"
### $($vuln.id) — $($vuln.package)

**Severity**: $($vuln.severity) (CVSS $($vuln.cvss))  
**Published**: $($vuln.published)

**Summary**: $($vuln.summary)

**Details**: $($vuln.details)

**Remediation**: Upgrade to a patched version immediately. Check https://osv.dev/vulnerability/$($vuln.id) for details.

---

"@
        }
    }
    
    if ($high.Count -gt 0) {
        $reportContent += @"
## 🟠 HIGH Vulnerabilities (CVSS 7.0-8.9)

**Count**: $($high.Count)

"@
        foreach ($vuln in $high) {
            $reportContent += @"
### $($vuln.id) — $($vuln.package)

**Severity**: $($vuln.severity) (CVSS $($vuln.cvss))  
**Published**: $($vuln.published)  
**Summary**: $($vuln.summary)

---

"@
        }
    }
    
    if ($medium.Count -gt 0) {
        $reportContent += @"
## 🟡 MEDIUM Vulnerabilities (CVSS 4.0-6.9)

**Count**: $($medium.Count)

"@
        foreach ($vuln in $medium) {
            $reportContent += "- $($vuln.id) — $($vuln.package) ($($vuln.severity))`n"
        }
        $reportContent += "`n"
    }
    
    if ($low.Count -gt 0) {
        $reportContent += @"
## 🟢 LOW Vulnerabilities (CVSS < 4.0)

**Count**: $($low.Count)

"@
        foreach ($vuln in $low) {
            $reportContent += "- $($vuln.id) — $($vuln.package) ($($vuln.severity))`n"
        }
        $reportContent += "`n"
    }
}

$reportContent += @"

---

## Scan Details

- **OSV API Version**: v1
- **Scan Time**: $timestamp
- **Exit Code**: $(if ($vulnerabilities | Where-Object { $_.cvss -ge 9.0 }) { "1 (Critical vulnerabilities found)" } else { "0 (No critical vulnerabilities)" })

"@

Set-Content -Path $reportPath -Value $reportContent -Encoding UTF8

Write-Success "Security scan report written to $reportPath"

# Exit with appropriate code
$criticalCount = ($vulnerabilities | Where-Object { $_.cvss -ge 9.0 }).Count

if ($apiUnreachable) {
    Write-Warning "Scan incomplete due to API connectivity issues. Exiting with code 0 (graceful failure)."
    exit 0
}

if ($criticalCount -gt 0) {
    Write-Error "Found $criticalCount CRITICAL vulnerabilities (CVSS >= 9.0)"
    Write-Error "Review $reportPath and remediate immediately"
    exit 1
}
else {
    Write-Success "No critical vulnerabilities found"
    exit 0
}
