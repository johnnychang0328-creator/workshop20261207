# Agent Delegation Test (PowerShell)
# Verify agent configuration consistency across the system

Write-Host "🧪 Testing agent delegation configuration..." -ForegroundColor Cyan
Write-Host ""

# Navigate to project root
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Join-Path $scriptDir "..\..\"
Push-Location $projectRoot

$failed = 0

# Test 1: Check architect.json exists and is valid JSON
Write-Host "Test 1: Architect configuration" -ForegroundColor Cyan
$architectJson = ".kiro\agents\architect.json"

if (-not (Test-Path $architectJson)) {
    Write-Host "❌ architect.json not found" -ForegroundColor Red
    $failed++
}
else {
    try {
        $architectConfig = Get-Content $architectJson | ConvertFrom-Json
        Write-Host "✓ architect.json is valid JSON" -ForegroundColor Green
    }
    catch {
        Write-Host "❌ architect.json is not valid JSON" -ForegroundColor Red
        $failed++
    }
}

Write-Host ""

# Test 2: Extract availableAgents from architect.json
Write-Host "Test 2: Available agents consistency" -ForegroundColor Cyan

try {
    $availableAgents = $architectConfig.availableAgents | Sort-Object
    
    if ($availableAgents) {
        Write-Host "Available agents in architect.json:"
        $availableAgents | ForEach-Object { Write-Host "  $_" }
    }
    else {
        Write-Host "❌ No availableAgents found in architect.json" -ForegroundColor Red
        $failed++
    }
}
catch {
    Write-Host "❌ Could not read availableAgents from architect.json" -ForegroundColor Red
    $failed++
}

Write-Host ""

# Test 3: Find all agent config files
Write-Host "Test 3: Agent config files" -ForegroundColor Cyan
$agentFiles = Get-ChildItem -Path ".kiro\agents\*.json" | 
              Where-Object { $_.Name -ne "architect.json" } |
              ForEach-Object { $_.BaseName } |
              Sort-Object

if ($agentFiles) {
    Write-Host "Agent config files:"
    $agentFiles | ForEach-Object { Write-Host "  $_" }
}
else {
    Write-Host "❌ No agent config files found" -ForegroundColor Red
    $failed++
}

Write-Host ""

# Test 4: Compare lists
Write-Host "Test 4: Consistency check" -ForegroundColor Cyan
$diff = Compare-Object -ReferenceObject $availableAgents -DifferenceObject $agentFiles

if (-not $diff) {
    Write-Host "✓ Agent delegation config is consistent" -ForegroundColor Green
}
else {
    Write-Host "❌ Mismatch between architect.json and agent configs:" -ForegroundColor Red
    foreach ($item in $diff) {
        if ($item.SideIndicator -eq "<=") {
            Write-Host "  In architect.json but no config file: $($item.InputObject)" -ForegroundColor Yellow
        }
        else {
            Write-Host "  Has config file but not in architect.json: $($item.InputObject)" -ForegroundColor Yellow
        }
    }
    $failed++
}

Write-Host ""

# Test 5: Check each agent has system prompt (.md file)
Write-Host "Test 5: Agent system prompts" -ForegroundColor Cyan
$promptMissing = 0

foreach ($agent in $agentFiles) {
    $promptFile = ".kiro\agents\$agent.md"
    if (Test-Path $promptFile) {
        Write-Host "✓ $agent.md exists" -ForegroundColor Green
    }
    else {
        Write-Host "❌ $agent.md missing" -ForegroundColor Red
        $promptMissing++
        $failed++
    }
}

if ($promptMissing -eq 0) {
    Write-Host "✓ All agent system prompts exist" -ForegroundColor Green
}

Write-Host ""

# Test 6: Check orchestration-rules.md references all agents
Write-Host "Test 6: Orchestration rules documentation" -ForegroundColor Cyan
$orchestrationRules = ".kiro\steering\orchestration-rules.md"
$orchestrationMissing = 0

if (Test-Path $orchestrationRules) {
    $orchestrationContent = Get-Content $orchestrationRules -Raw
    
    foreach ($agent in $agentFiles) {
        if ($orchestrationContent -match "role.*$agent|role: $agent") {
            Write-Host "✓ $agent documented in orchestration-rules.md" -ForegroundColor Green
        }
        else {
            Write-Host "❌ $agent missing from orchestration-rules.md" -ForegroundColor Red
            $orchestrationMissing++
            $failed++
        }
    }
    
    if ($orchestrationMissing -eq 0) {
        Write-Host "✓ All agents documented in orchestration-rules.md" -ForegroundColor Green
    }
}
else {
    Write-Host "❌ orchestration-rules.md not found" -ForegroundColor Red
    $failed++
}

Write-Host ""

# Test 7: Check REGISTRY.md consistency
Write-Host "Test 7: Agent registry" -ForegroundColor Cyan
$registryFile = ".kiro\agents\REGISTRY.md"

if (-not (Test-Path $registryFile)) {
    Write-Host "⚠ REGISTRY.md not found (optional)" -ForegroundColor Yellow
}
else {
    $registryContent = Get-Content $registryFile -Raw
    $registryMissing = 0
    
    foreach ($agent in $agentFiles) {
        if ($registryContent -match "(?i)### \d+\.\s+$agent|^### $agent") {
            Write-Host "✓ $agent in REGISTRY.md" -ForegroundColor Green
        }
        else {
            Write-Host "❌ $agent missing from REGISTRY.md" -ForegroundColor Red
            $registryMissing++
            $failed++
        }
    }
    
    if ($registryMissing -eq 0) {
        Write-Host "✓ All agents in REGISTRY.md" -ForegroundColor Green
    }
}

Write-Host ""

# Test 8: Check trustedAgents configuration
Write-Host "Test 8: Trusted agents" -ForegroundColor Cyan

try {
    $trustedAgents = $architectConfig.trustedAgents | Sort-Object
    
    if ($trustedAgents) {
        Write-Host "Trusted agents:"
        $trustedAgents | ForEach-Object { Write-Host "  $_" }
        
        # Check if trustedAgents is a subset of availableAgents
        foreach ($trusted in $trustedAgents) {
            if ($availableAgents -contains $trusted) {
                Write-Host "✓ $trusted is in availableAgents" -ForegroundColor Green
            }
            else {
                Write-Host "❌ $trusted not in availableAgents" -ForegroundColor Red
                $failed++
            }
        }
    }
    else {
        Write-Host "⚠ No trustedAgents configured (all agents can delegate to each other)" -ForegroundColor Yellow
    }
}
catch {
    Write-Host "⚠ Could not read trustedAgents from architect.json" -ForegroundColor Yellow
}

Write-Host ""

# Summary
Write-Host "═══════════════════════════════════" -ForegroundColor Cyan
if ($failed -eq 0) {
    Write-Host "✅ All tests passed" -ForegroundColor Green
    Write-Host "Agent delegation configuration is consistent" -ForegroundColor Green
    Pop-Location
    exit 0
}
else {
    Write-Host "❌ $failed test(s) failed" -ForegroundColor Red
    Write-Host "Fix the issues above before proceeding" -ForegroundColor Yellow
    Pop-Location
    exit 1
}
