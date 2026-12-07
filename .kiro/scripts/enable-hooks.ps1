# Enable hooks for Windows platforms
# Windows hooks (.ps1) are already enabled by default
# This script provides information and validation

Write-Host "🔍 Detecting platform..." -ForegroundColor Cyan

if ($IsWindows -or $env:OS -match "Windows") {
    Write-Host "✅ Windows detected" -ForegroundColor Green
    Write-Host ""
    
    # Navigate to hooks directory
    $hooksDir = Join-Path $PSScriptRoot "..\hooks"
    Push-Location $hooksDir
    
    # Count active hooks
    $ps1Hooks = Get-ChildItem -Filter "*.ps1" | Where-Object { $_.Name -notlike "*.disabled" }
    $disabledSh = Get-ChildItem -Filter "*.sh.disabled"
    
    Write-Host "📊 Hook Status:" -ForegroundColor Cyan
    Write-Host "   Active PowerShell hooks: $($ps1Hooks.Count)" -ForegroundColor Green
    Write-Host "   Disabled shell hooks:    $($disabledSh.Count)" -ForegroundColor Gray
    Write-Host ""
    
    Write-Host "✅ PowerShell hooks are already enabled" -ForegroundColor Green
    Write-Host ""
    Write-Host "Active hooks:" -ForegroundColor Cyan
    foreach ($hook in $ps1Hooks) {
        Write-Host "  ✓ $($hook.Name)" -ForegroundColor White
    }
    
    Write-Host ""
    Write-Host "💡 No action needed for Windows platform" -ForegroundColor Yellow
    
    Pop-Location
} else {
    Write-Host "⚠️ Non-Windows platform detected" -ForegroundColor Yellow
    Write-Host "   Please use enable-hooks.sh instead:" -ForegroundColor Yellow
    Write-Host "   ./scripts/enable-hooks.sh" -ForegroundColor White
    exit 1
}
