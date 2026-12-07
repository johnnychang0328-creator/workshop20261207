# Skill Freshness Check (PowerShell)
# Scan all skills and report which ones need verification

param(
    [int]$StaleThreshold = 180,   # days
    [int]$AgingThreshold = 150    # days (warning before stale)
)

$currentDate = Get-Date
$reportDate = Get-Date -Format "yyyy-MM-dd"
$reportMonth = Get-Date -Format "yyyy-MM"
$reportFile = ".kiro\docs\skill-staleness-report-$reportMonth.md"

Write-Host "🔍 Checking skill freshness..." -ForegroundColor Cyan
Write-Host ""

# Navigate to project root
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = (Resolve-Path (Join-Path $scriptDir "..\..\")).Path
Push-Location $projectRoot

# Initialize counters
$freshCount = 0
$agingCount = 0
$staleCount = 0
$missingCount = 0
$totalCount = 0

# Initialize result storage
$freshSkills = @()
$agingSkills = @()
$staleSkills = @()
$missingSkills = @()

# Find all SKILL.md files
$skillDirs = Get-ChildItem -Path ".kiro\skills" -Directory

foreach ($skillDir in $skillDirs) {
    $skillFile = Join-Path $skillDir.FullName "SKILL.md"
    
    if (-not (Test-Path $skillFile)) {
        continue
    }
    
    $totalCount++
    $skillName = $skillDir.Name
    
    # Read file and find Date verified line
    $content = Get-Content $skillFile -Raw
    $verifiedDate = $null
    
    # Try to find "Date verified: YYYY-MM-DD" (with optional leading dash and Markdown bold markers **)
    if ($content -match '(?i)-?\s*\*\*Date\s+verified\*\*:\s*(\d{4}-\d{2}-\d{2})') {
        $verifiedDate = $Matches[1]
    }
    
    if (-not $verifiedDate) {
        Write-Host "⚠ MISSING: $skillName has no verification date" -ForegroundColor Red
        $missingSkills += "- $skillName (no 'Date verified' field)"
        $missingCount++
        continue
    }
    
    try {
        $verifiedDateTime = [datetime]::ParseExact($verifiedDate, 'yyyy-MM-dd', $null)
        $ageDays = ($currentDate - $verifiedDateTime).Days
        
        if ($ageDays -gt $StaleThreshold) {
            Write-Host "🔴 STALE ($ageDays days): $skillName" -ForegroundColor Red
            $staleSkills += @{
                Name = $skillName
                Date = $verifiedDate
                Age = $ageDays
            }
            $staleCount++
        }
        elseif ($ageDays -gt $AgingThreshold) {
            Write-Host "🟡 AGING ($ageDays days): $skillName" -ForegroundColor Yellow
            $agingSkills += @{
                Name = $skillName
                Date = $verifiedDate
                Age = $ageDays
                DaysUntilStale = $StaleThreshold - $ageDays
            }
            $agingCount++
        }
        else {
            Write-Host "🟢 FRESH ($ageDays days): $skillName" -ForegroundColor Green
            $freshSkills += @{
                Name = $skillName
                Date = $verifiedDate
                Age = $ageDays
            }
            $freshCount++
        }
    }
    catch {
        Write-Host "⚠ ERROR: Invalid date format in $skillName : $verifiedDate" -ForegroundColor Red
        $missingSkills += "- $skillName (invalid date format: $verifiedDate)"
        $missingCount++
    }
}

Write-Host ""
Write-Host "Summary:" -ForegroundColor Cyan
Write-Host "  🟢 FRESH: $freshCount skills" -ForegroundColor Green
Write-Host "  🟡 AGING: $agingCount skills" -ForegroundColor Yellow
Write-Host "  🔴 STALE: $staleCount skills" -ForegroundColor Red
Write-Host "  ⚠ MISSING: $missingCount skills" -ForegroundColor Red
Write-Host "  Total: $totalCount skills" -ForegroundColor White

# Generate report
$reportContent = @"
# Skill Freshness Report

**Generated**: $reportDate  
**Threshold**: Skills verified more than $StaleThreshold days ago are considered STALE

---

## Summary

| Status | Count |
|--------|-------|
| 🟢 FRESH (≤ $AgingThreshold days) | $freshCount |
| 🟡 AGING ($AgingThreshold-$StaleThreshold days) | $agingCount |
| 🔴 STALE (> $StaleThreshold days) | $staleCount |
| ⚠ MISSING (no date) | $missingCount |
| **Total** | **$totalCount** |

---

"@

# Add STALE skills section
if ($staleCount -gt 0) {
    $reportContent += "`n## 🔴 STALE Skills (Action Required)`n`n"
    foreach ($skill in $staleSkills) {
        $reportContent += "- **$($skill.Name)**: Last verified $($skill.Date) ($($skill.Age) days ago)`n"
        $reportContent += "  - **Action Required**: Cross-check with latest official documentation`n"
        $reportContent += "  - If patterns are still valid, update 'Date verified' to current date`n"
        $reportContent += "  - If patterns changed, delegate to maintenance agent to update skill content`n`n"
    }
}

# Add AGING skills section
if ($agingCount -gt 0) {
    $reportContent += "`n## 🟡 AGING Skills (Warning)`n`n"
    foreach ($skill in $agingSkills) {
        $reportContent += "- **$($skill.Name)**: Last verified $($skill.Date) ($($skill.Age) days ago)`n"
        $reportContent += "  - **Note**: Will be stale in $($skill.DaysUntilStale) days`n`n"
    }
}

# Add MISSING section
if ($missingCount -gt 0) {
    $reportContent += "`n## ⚠ MISSING Verification Date`n`n"
    foreach ($skill in $missingSkills) {
        $reportContent += "$skill`n"
    }
    $reportContent += "`n"
}

# Add FRESH skills section
if ($freshCount -gt 0) {
    $reportContent += "`n## 🟢 FRESH Skills`n`n"
    foreach ($skill in $freshSkills) {
        $reportContent += "- $($skill.Name): $($skill.Date) ($($skill.Age) days ago)`n"
    }
}

# Add recommendations
$reportContent += @'


---

## Recommendations

### For STALE Skills
1. Query latest official documentation (AWS docs, Context7, official sources)
2. Compare skill patterns against current best practices
3. If patterns changed:
   - Create issue: `issues/YYYY-MM-DD-skill-<name>-update/`
   - Delegate to maintenance agent to update skill content
4. If patterns still valid:
   - Update "Date verified" to current date
   - Mark skill as reviewed

### For AGING Skills
- Schedule review before they become STALE
- Monitor for upcoming SDK/framework version changes

### For MISSING Date Skills
- Add "Date verified: YYYY-MM-DD" to References section
- Verify patterns against current documentation first

---

## Automation

To run this check monthly via Task Scheduler:

```powershell
# Create scheduled task (runs on 1st of each month)
$action = New-ScheduledTaskAction -Execute "PowerShell.exe" -Argument "-File C:\path\to\.kiro\scripts\check-skill-freshness.ps1"
$trigger = New-ScheduledTaskTrigger -Monthly -At 12am -DaysOfMonth 1
Register-ScheduledTask -TaskName "Skill Freshness Check" -Action $action -Trigger $trigger
```

Or integrate into CI/CD pipeline.

'@

# Write report to file
$reportContent | Out-File -FilePath $reportFile -Encoding UTF8

Write-Host ""
Write-Host "✓ Report generated: $reportFile" -ForegroundColor Green

# Exit with appropriate code
if ($staleCount -gt 0 -or $missingCount -gt 0) {
    Write-Host ""
    Write-Host "⚠ Action required: $staleCount stale skills, $missingCount missing dates" -ForegroundColor Yellow
    Pop-Location
    exit 1
}
else {
    Write-Host ""
    Write-Host "✓ All skills are up-to-date" -ForegroundColor Green
    Pop-Location
    exit 0
}
