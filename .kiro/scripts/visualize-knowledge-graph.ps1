#!/usr/bin/env pwsh
# Generates Mermaid knowledge graph from .kiro/ structure

$ErrorActionPreference = 'Stop'

# Color logging functions
function Write-Info($msg) { Write-Host "[INFO] $msg" -ForegroundColor Cyan }
function Write-Success($msg) { Write-Host "[OK] $msg" -ForegroundColor Green }
function Write-Err($msg) { Write-Host "[ERROR] $msg" -ForegroundColor Red }

Write-Info "Scanning knowledge base structure..."

# Initialize collections
$skills = @()
$steering = @()
$issues = @()
$relationships = @()

# 1. Scan .kiro/skills/ for all SKILL.md files
if (Test-Path ".kiro/skills") {
    Get-ChildItem -Path ".kiro/skills" -Directory | ForEach-Object {
        $skillName = $_.Name
        if (Test-Path "$($_.FullName)/SKILL.md") {
            $skills += $skillName
            Write-Info "  Found skill: $skillName"
        }
    }
}

if ($skills.Count -eq 0) {
    Write-Err "No skills found in .kiro/skills/"
    exit 1
}

# 2. Scan .kiro/steering/ for all .md files
if (Test-Path ".kiro/steering") {
    Get-ChildItem -Path ".kiro/steering" -Filter "*.md" | ForEach-Object {
        $docName = $_.Name
        $steering += $docName
        Write-Info "  Found steering doc: $docName"
    }
}

# 3. Scan issues/ for all summary.md files
if (Test-Path "issues") {
    Get-ChildItem -Path "issues" -Directory | ForEach-Object {
        $issueSlug = $_.Name
        if (Test-Path "$($_.FullName)/summary.md") {
            $issues += $issueSlug
            Write-Info "  Found issue: $issueSlug"
        }
    }
}

# 4. Extract relationships

# 4a. Skills referenced in steering docs
foreach ($doc in $steering) {
    $docPath = ".kiro/steering/$doc"
    $content = Get-Content $docPath -Raw
    
    foreach ($skill in $skills) {
        if ($content -match $skill) {
            $relationships += @{
                From = $doc
                To = $skill
                Type = "steering-to-skill"
                Label = "references"
            }
            Write-Info "  Relationship: $doc -> $skill (references)"
        }
    }
}

# 4b. Issues that led to skill updates (check Knowledge Base Updates section)
foreach ($issue in $issues) {
    $summaryPath = "issues/$issue/summary.md"
    if (Test-Path $summaryPath) {
        $content = Get-Content $summaryPath -Raw
        
        # Check for "Knowledge Base Updates" section
        if ($content -match "## Knowledge Base Updates") {
            # Extract skill mentions after this section
            foreach ($skill in $skills) {
                if ($content -match "(?s)## Knowledge Base Updates.*?\.kiro/skills/$skill") {
                    $relationships += @{
                        From = $issue
                        To = $skill
                        Type = "issue-to-skill"
                        Label = "updated"
                    }
                    Write-Info "  Relationship: $issue -> $skill (updated)"
                }
            }
            
            # Extract steering doc mentions
            foreach ($doc in $steering) {
                if ($content -match "(?s)## Knowledge Base Updates.*?\.kiro/steering/$doc") {
                    $relationships += @{
                        From = $issue
                        To = $doc
                        Type = "issue-to-steering"
                        Label = "updated"
                    }
                    Write-Info "  Relationship: $issue -> $doc (updated)"
                }
            }
        }
    }
}

# 4c. Steering docs that reference other steering docs
foreach ($doc in $steering) {
    $docPath = ".kiro/steering/$doc"
    $content = Get-Content $docPath -Raw
    
    foreach ($otherDoc in $steering) {
        if ($doc -ne $otherDoc -and $content -match $otherDoc) {
            $relationships += @{
                From = $doc
                To = $otherDoc
                Type = "steering-to-steering"
                Label = "references"
            }
            Write-Info "  Relationship: $doc -> $otherDoc (references)"
        }
    }
}

# 5. Generate Mermaid flowchart
Write-Info "Generating Mermaid diagram..."

$mermaid = @"
flowchart TB
    %% Node Definitions
    
    subgraph Skills
        direction LR
"@

# Add skill nodes
foreach ($skill in $skills) {
    $nodeId = "skill_$($skill -replace '-', '_')"
    $mermaid += "`n        $nodeId[$skill]:::skillClass"
}

$mermaid += @"

    end
    
    subgraph Steering
        direction LR
"@

# Add steering doc nodes
foreach ($doc in $steering) {
    $nodeId = "steering_$($doc -replace '[.-]', '_')"
    $label = $doc -replace '\.md$', ''
    $mermaid += "`n        $nodeId[$label]:::steeringClass"
}

$mermaid += @"

    end
    
"@

# Add issues subgraph if any issues exist
if ($issues.Count -gt 0) {
    $mermaid += @"
    subgraph Issues
        direction LR

"@

    foreach ($issue in $issues) {
        $nodeId = "issue_$($issue -replace '-', '_')"
        $mermaid += "`n        $nodeId(($issue)):::issueClass"
    }

    $mermaid += @"

    end
    
"@
}

# Add relationships
if ($relationships.Count -gt 0) {
    $mermaid += "`n    %% Relationships`n"
    
    foreach ($rel in $relationships) {
        $fromId = switch ($rel.Type) {
            "steering-to-skill" { "steering_$($rel.From -replace '[.-]', '_')" }
            "steering-to-steering" { "steering_$($rel.From -replace '[.-]', '_')" }
            "issue-to-skill" { "issue_$($rel.From -replace '-', '_')" }
            "issue-to-steering" { "issue_$($rel.From -replace '-', '_')" }
        }
        
        $toId = switch ($rel.Type) {
            "steering-to-skill" { "skill_$($rel.To -replace '-', '_')" }
            "steering-to-steering" { "steering_$($rel.To -replace '[.-]', '_')" }
            "issue-to-skill" { "skill_$($rel.To -replace '-', '_')" }
            "issue-to-steering" { "steering_$($rel.To -replace '[.-]', '_')" }
        }
        
        $arrowType = if ($rel.Type -match "^issue-") { "-.->|$($rel.Label)|" } else { "-->|$($rel.Label)|" }
        $mermaid += "`n    $fromId $arrowType $toId"
    }
}

# Add class definitions
$mermaid += @"

    
    %% Class Definitions
    classDef skillClass fill:#e1f5e1,stroke:#4caf50,stroke-width:2px
    classDef steeringClass fill:#e3f2fd,stroke:#2196f3,stroke-width:2px
    classDef issueClass fill:#ffebee,stroke:#f44336,stroke-width:2px
"@

# 6. Write Mermaid file
$mermaidPath = "docs/knowledge-graph.mmd"
New-Item -ItemType Directory -Force -Path "docs" | Out-Null
$mermaid | Out-File -FilePath $mermaidPath -Encoding UTF8 -NoNewline
Write-Success "Generated Mermaid diagram: $mermaidPath"

# 7. Update docs/knowledge-graph.md
$markdownContent = @"
# Knowledge Graph

This document visualizes the relationships between skills, steering docs, and issues in the multi-agent system.

**Last updated**: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')

---

## Legend

- **Skills** (Green rectangles) — Reusable technical patterns and best practices
- **Steering Docs** (Blue rectangles) — Workflow rules and agent behavior guidelines
- **Issues** (Red circles) — Bugs, investigations, and lessons learned

**Relationship Types**:
- Solid arrows (`-->`) — Direct references (steering docs → skills, steering docs → steering docs)
- Dotted arrows (`-.->`) — Lessons learned (issues → skills/steering docs)

---

## Graph

``````mermaid
$mermaid
``````

---

## Statistics

- **Skills**: $($skills.Count)
- **Steering Docs**: $($steering.Count)
- **Issues**: $($issues.Count)
- **Relationships**: $($relationships.Count)

---

## Orphaned Nodes

Orphaned nodes are knowledge artifacts that are not referenced by any other component. These may be candidates for archival or better cross-referencing.

"@

# Check for orphaned skills (not referenced by any steering doc or issue)
$referencedSkills = $relationships | Where-Object { $_.Type -match "skill$" } | Select-Object -ExpandProperty To -Unique
$orphanedSkills = $skills | Where-Object { $_ -notin $referencedSkills }

if ($orphanedSkills.Count -gt 0) {
    $markdownContent += "`n### Orphaned Skills`n`n"
    foreach ($skill in $orphanedSkills) {
        $markdownContent += "- `$skill` — No references found`n"
    }
} else {
    $markdownContent += "`n### Orphaned Skills`n`nNone — all skills are referenced.`n"
}

# Check for orphaned steering docs (not referenced by any other steering doc or issue)
$referencedSteering = $relationships | Where-Object { $_.Type -match "steering$" } | Select-Object -ExpandProperty To -Unique
$orphanedSteering = $steering | Where-Object { $_ -notin $referencedSteering }

if ($orphanedSteering.Count -gt 0) {
    $markdownContent += "`n### Orphaned Steering Docs`n`n"
    foreach ($doc in $orphanedSteering) {
        $markdownContent += "- `$doc` — No references found`n"
    }
} else {
    $markdownContent += "`n### Orphaned Steering Docs`n`nNone — all steering docs are referenced.`n"
}

$markdownPath = "docs/knowledge-graph.md"
$markdownContent | Out-File -FilePath $markdownPath -Encoding UTF8 -NoNewline
Write-Success "Updated knowledge graph documentation: $markdownPath"

Write-Success "Knowledge graph visualization complete!"
Write-Info "View the graph: $markdownPath"
