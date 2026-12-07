# Knowledge Base Search Tool (PowerShell)
# Search across steering docs, skills, and internal documentation

param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$Query
)

Write-Host "🔍 Searching knowledge base for: " -ForegroundColor Cyan -NoNewline
Write-Host $Query -ForegroundColor Green
Write-Host ""

# Navigate to project root (assuming script is in .kiro/scripts/)
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Join-Path $scriptDir "../.."
Push-Location $projectRoot

# Function to search and display results
function Search-Directory {
    param(
        [string]$Path,
        [string]$Query,
        [string]$Label,
        [int]$MaxResults = 30
    )
    
    Write-Host $Label -ForegroundColor Cyan
    
    if (Test-Path $Path) {
        $results = Select-String -Path "$Path\*" -Pattern $Query -Recurse -CaseSensitive:$false -Context 0,0 | 
                   Select-Object -First $MaxResults
        
        if ($results) {
            foreach ($result in $results) {
                $relativePath = (Resolve-Path -Relative $result.Path) -replace '\\', '/'
                Write-Host "  $relativePath" -ForegroundColor White -NoNewline
                Write-Host ":" -NoNewline
                Write-Host $result.LineNumber -ForegroundColor Yellow -NoNewline
                Write-Host ": $($result.Line.Trim())" -ForegroundColor White
            }
        } else {
            Write-Host "  No matches found" -ForegroundColor Gray
        }
    } else {
        Write-Host "  Path not found: $Path" -ForegroundColor Red
    }
    
    Write-Host ""
}

# Search steering docs
Search-Directory -Path ".kiro\steering" -Query $Query -Label "📚 Steering Docs:" -MaxResults 30

# Search skills
Search-Directory -Path ".kiro\skills" -Query $Query -Label "💡 Skills:" -MaxResults 30

# Search internal docs
Search-Directory -Path ".kiro\docs" -Query $Query -Label "📖 Internal Docs:" -MaxResults 20

# Search agent configs
$agentMdFiles = Get-ChildItem -Path ".kiro\agents\*.md" -File
if ($agentMdFiles) {
    Write-Host "🤖 Agent Configs:" -ForegroundColor Cyan
    $agentResults = $agentMdFiles | Select-String -Pattern $Query -CaseSensitive:$false | Select-Object -First 20
    
    if ($agentResults) {
        foreach ($result in $agentResults) {
            $relativePath = (Resolve-Path -Relative $result.Path) -replace '\\', '/'
            Write-Host "  $relativePath" -ForegroundColor White -NoNewline
            Write-Host ":" -NoNewline
            Write-Host $result.LineNumber -ForegroundColor Yellow -NoNewline
            Write-Host ": $($result.Line.Trim())" -ForegroundColor White
        }
    } else {
        Write-Host "  No matches found" -ForegroundColor Gray
    }
} else {
    Write-Host "🤖 Agent Configs:" -ForegroundColor Cyan
    Write-Host "  No agent .md files found" -ForegroundColor Gray
}

Write-Host ""
Write-Host "✓ Search complete" -ForegroundColor Green
Write-Host ""
Write-Host "💡 Tip: " -ForegroundColor Yellow -NoNewline
Write-Host "Use quotes for multi-word queries: .\kb-search.ps1 'review gate'" -ForegroundColor White

Pop-Location
