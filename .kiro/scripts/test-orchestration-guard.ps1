# test-orchestration-guard.ps1
# Test script to verify the orchestration guard hook works correctly

Write-Host "🧪 Testing Orchestration Guard Hook" -ForegroundColor Cyan
Write-Host ""

$TestsPassed = 0
$TestsFailed = 0

function Test-HookBlocks {
    param(
        [string]$FilePath,
        [string]$TestName,
        [bool]$ShouldBlock
    )
    
    $ToolParams = @{
        path = $FilePath
        content = "test content"
    } | ConvertTo-Json -Compress
    
    Write-Host "Testing: $TestName" -NoNewline
    
    try {
        & .\.kiro\hooks\guard-code-writes.ps1 -ToolName "fs_write" -ToolParams $ToolParams 2>$null
        $ExitCode = $LASTEXITCODE
        
        if ($ShouldBlock) {
            if ($ExitCode -ne 0) {
                Write-Host " ✅ PASS (blocked as expected)" -ForegroundColor Green
                $script:TestsPassed++
            } else {
                Write-Host " ❌ FAIL (should have blocked)" -ForegroundColor Red
                $script:TestsFailed++
            }
        } else {
            if ($ExitCode -eq 0) {
                Write-Host " ✅ PASS (allowed as expected)" -ForegroundColor Green
                $script:TestsPassed++
            } else {
                Write-Host " ❌ FAIL (should have allowed)" -ForegroundColor Red
                $script:TestsFailed++
            }
        }
    } catch {
        Write-Host " ❌ ERROR: $_" -ForegroundColor Red
        $script:TestsFailed++
    }
}

Write-Host "📋 Testing files that SHOULD be blocked..." -ForegroundColor Yellow
Write-Host ""

# Production code
Test-HookBlocks "lib/main.dart" "Dart production code" $true
Test-HookBlocks "src/index.ts" "TypeScript code" $true
Test-HookBlocks "main.py" "Python code" $true
Test-HookBlocks "main.go" "Go code" $true
Test-HookBlocks "main.rs" "Rust code" $true

# Test files
Test-HookBlocks "test/widget_test.dart" "Dart test file" $true
Test-HookBlocks "src/index.test.ts" "TypeScript test file" $true
Test-HookBlocks "test_main.py" "Python test file" $true

# Infrastructure
Test-HookBlocks "infra/main.tf" "Terraform file" $true
Test-HookBlocks "lib/stacks/app_stack.py" "CDK stack" $true
Test-HookBlocks "Dockerfile" "Dockerfile" $true
Test-HookBlocks "docker-compose.yml" "Docker Compose" $true

# Configuration
Test-HookBlocks "package.json" "package.json" $true
Test-HookBlocks "pubspec.yaml" "pubspec.yaml" $true
Test-HookBlocks "Cargo.toml" "Cargo.toml" $true
Test-HookBlocks ".env" ".env file" $true

# Agent system
Test-HookBlocks ".kiro/agents/architect.json" "Agent config" $true
Test-HookBlocks ".kiro/hooks/my-hook.sh" "Hook script" $true
Test-HookBlocks ".kiro/skills/my-skill/SKILL.md" "Skill file" $true
Test-HookBlocks ".kiro/steering/my-rule.md" "Steering doc" $true

Write-Host ""
Write-Host "📋 Testing files that SHOULD be allowed..." -ForegroundColor Yellow
Write-Host ""

# Spec files
Test-HookBlocks ".kiro/specs/2026-08-04-feature/spec.md" "Spec file" $false
Test-HookBlocks ".kiro/specs/2026-08-04-feature/tasks.md" "Tasks file" $false
Test-HookBlocks ".kiro/specs/2026-08-04-feature/decisions.md" "Decisions file" $false
Test-HookBlocks ".kiro/specs/currentspec.md" "Current spec" $false

# Issue files
Test-HookBlocks "issues/2026-08-04-bug/report.md" "Issue report" $false
Test-HookBlocks "issues/2026-08-04-bug/summary.md" "Issue summary" $false

# Documentation
Test-HookBlocks "docs/tech.md" "Tech docs" $false
Test-HookBlocks "docs/fixes/fix-layout.md" "Fix docs" $false
Test-HookBlocks "docs/architecture.md" "Architecture docs" $false
Test-HookBlocks "README.md" "README" $false

Write-Host ""
Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
Write-Host "📊 Test Results:" -ForegroundColor Cyan
Write-Host "   Passed: $TestsPassed ✅" -ForegroundColor Green
Write-Host "   Failed: $TestsFailed ❌" -ForegroundColor $(if ($TestsFailed -gt 0) { "Red" } else { "Green" })
Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""

if ($TestsFailed -eq 0) {
    Write-Host "🎉 All tests passed! Orchestration guard is working correctly." -ForegroundColor Green
    exit 0
} else {
    Write-Host "⚠️  Some tests failed. Please review the hook implementation." -ForegroundColor Red
    exit 1
}
