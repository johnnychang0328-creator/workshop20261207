#!/usr/bin/env bash
# Generates Mermaid knowledge graph from .kiro/ structure

set -euo pipefail

# Color logging functions
info() { echo -e "\033[36m[INFO]\033[0m $*"; }
ok() { echo -e "\033[32m[OK]\033[0m $*"; }
err() { echo -e "\033[31m[ERROR]\033[0m $*" >&2; }

info "Scanning knowledge base structure..."

# Initialize arrays
declare -a skills=()
declare -a steering=()
declare -a issues=()
declare -a relationships=()

# 1. Scan .kiro/skills/ for all SKILL.md files
if [ -d ".kiro/skills" ]; then
    while IFS= read -r -d '' skill_dir; do
        skill_name=$(basename "$skill_dir")
        if [ -f "$skill_dir/SKILL.md" ]; then
            skills+=("$skill_name")
            info "  Found skill: $skill_name"
        fi
    done < <(find .kiro/skills -mindepth 1 -maxdepth 1 -type d -print0 | sort -z)
fi

if [ ${#skills[@]} -eq 0 ]; then
    err "No skills found in .kiro/skills/"
    exit 1
fi

# 2. Scan .kiro/steering/ for all .md files
if [ -d ".kiro/steering" ]; then
    while IFS= read -r -d '' md_file; do
        doc_name=$(basename "$md_file")
        steering+=("$doc_name")
        info "  Found steering doc: $doc_name"
    done < <(find .kiro/steering -maxdepth 1 -name "*.md" -type f -print0 | sort -z)
fi

# 3. Scan issues/ for all summary.md files
if [ -d "issues" ]; then
    while IFS= read -r -d '' issue_dir; do
        issue_slug=$(basename "$issue_dir")
        if [ -f "$issue_dir/summary.md" ]; then
            issues+=("$issue_slug")
            info "  Found issue: $issue_slug"
        fi
    done < <(find issues -mindepth 1 -maxdepth 1 -type d -print0 | sort -z)
fi

# 4. Extract relationships

# 4a. Skills referenced in steering docs
for doc in "${steering[@]}"; do
    doc_path=".kiro/steering/$doc"
    content=$(<"$doc_path")
    
    for skill in "${skills[@]}"; do
        if grep -q "$skill" "$doc_path" 2>/dev/null; then
            relationships+=("steering-to-skill|$doc|$skill|references")
            info "  Relationship: $doc -> $skill (references)"
        fi
    done
done

# 4b. Issues that led to skill updates (check Knowledge Base Updates section)
for issue in "${issues[@]}"; do
    summary_path="issues/$issue/summary.md"
    if [ -f "$summary_path" ]; then
        content=$(<"$summary_path")
        
        # Check for "Knowledge Base Updates" section
        if grep -q "## Knowledge Base Updates" "$summary_path"; then
            # Extract skill mentions after this section
            for skill in "${skills[@]}"; do
                if grep -Pzo "(?s)## Knowledge Base Updates.*?\.kiro/skills/$skill" "$summary_path" >/dev/null 2>&1 || \
                   awk '/## Knowledge Base Updates/,0' "$summary_path" | grep -q "\.kiro/skills/$skill"; then
                    relationships+=("issue-to-skill|$issue|$skill|updated")
                    info "  Relationship: $issue -> $skill (updated)"
                fi
            done
            
            # Extract steering doc mentions
            for doc in "${steering[@]}"; do
                if grep -Pzo "(?s)## Knowledge Base Updates.*?\.kiro/steering/$doc" "$summary_path" >/dev/null 2>&1 || \
                   awk '/## Knowledge Base Updates/,0' "$summary_path" | grep -q "\.kiro/steering/$doc"; then
                    relationships+=("issue-to-steering|$issue|$doc|updated")
                    info "  Relationship: $issue -> $doc (updated)"
                fi
            done
        fi
    fi
done

# 4c. Steering docs that reference other steering docs
for doc in "${steering[@]}"; do
    doc_path=".kiro/steering/$doc"
    
    for other_doc in "${steering[@]}"; do
        if [ "$doc" != "$other_doc" ] && grep -q "$other_doc" "$doc_path" 2>/dev/null; then
            relationships+=("steering-to-steering|$doc|$other_doc|references")
            info "  Relationship: $doc -> $other_doc (references)"
        fi
    done
done

# 5. Generate Mermaid flowchart
info "Generating Mermaid diagram..."

mermaid="flowchart TB
    %% Node Definitions
    
    subgraph Skills
        direction LR"

# Add skill nodes
for skill in "${skills[@]}"; do
    node_id="skill_${skill//-/_}"
    mermaid+="
        ${node_id}[$skill]:::skillClass"
done

mermaid+="
    end
    
    subgraph Steering
        direction LR"

# Add steering doc nodes
for doc in "${steering[@]}"; do
    node_id="steering_${doc//[.-]/_}"
    label="${doc%.md}"
    mermaid+="
        ${node_id}[$label]:::steeringClass"
done

mermaid+="
    end
    "

# Add issues subgraph if any issues exist
if [ ${#issues[@]} -gt 0 ]; then
    mermaid+="
    subgraph Issues
        direction LR
"

    for issue in "${issues[@]}"; do
        node_id="issue_${issue//-/_}"
        mermaid+="
        ${node_id}(($issue)):::issueClass"
    done

    mermaid+="
    end
    "
fi

# Add relationships
if [ ${#relationships[@]} -gt 0 ]; then
    mermaid+="
    %% Relationships"
    
    for rel in "${relationships[@]}"; do
        IFS='|' read -r rel_type from to label <<< "$rel"
        
        case "$rel_type" in
            steering-to-skill)
                from_id="steering_${from//[.-]/_}"
                to_id="skill_${to//-/_}"
                ;;
            steering-to-steering)
                from_id="steering_${from//[.-]/_}"
                to_id="steering_${to//[.-]/_}"
                ;;
            issue-to-skill)
                from_id="issue_${from//-/_}"
                to_id="skill_${to//-/_}"
                ;;
            issue-to-steering)
                from_id="issue_${from//-/_}"
                to_id="steering_${to//[.-]/_}"
                ;;
        esac
        
        if [[ "$rel_type" == issue-* ]]; then
            arrow_type="-.->|$label|"
        else
            arrow_type="-->|$label|"
        fi
        
        mermaid+="
    $from_id $arrow_type $to_id"
    done
fi

# Add class definitions
mermaid+="
    
    %% Class Definitions
    classDef skillClass fill:#e1f5e1,stroke:#4caf50,stroke-width:2px
    classDef steeringClass fill:#e3f2fd,stroke:#2196f3,stroke-width:2px
    classDef issueClass fill:#ffebee,stroke:#f44336,stroke-width:2px"

# 6. Write Mermaid file
mermaid_path="docs/knowledge-graph.mmd"
mkdir -p docs
echo "$mermaid" > "$mermaid_path"
ok "Generated Mermaid diagram: $mermaid_path"

# 7. Update docs/knowledge-graph.md
current_time=$(date '+%Y-%m-%d %H:%M:%S')
markdown_content="# Knowledge Graph

This document visualizes the relationships between skills, steering docs, and issues in the multi-agent system.

**Last updated**: $current_time

---

## Legend

- **Skills** (Green rectangles) — Reusable technical patterns and best practices
- **Steering Docs** (Blue rectangles) — Workflow rules and agent behavior guidelines
- **Issues** (Red circles) — Bugs, investigations, and lessons learned

**Relationship Types**:
- Solid arrows (\`-->\`) — Direct references (steering docs → skills, steering docs → steering docs)
- Dotted arrows (\`-.->>\`) — Lessons learned (issues → skills/steering docs)

---

## Graph

\`\`\`mermaid
$mermaid
\`\`\`

---

## Statistics

- **Skills**: ${#skills[@]}
- **Steering Docs**: ${#steering[@]}
- **Issues**: ${#issues[@]}
- **Relationships**: ${#relationships[@]}

---

## Orphaned Nodes

Orphaned nodes are knowledge artifacts that are not referenced by any other component. These may be candidates for archival or better cross-referencing.

"

# Check for orphaned skills (not referenced by any steering doc or issue)
declare -a referenced_skills=()
for rel in "${relationships[@]}"; do
    IFS='|' read -r rel_type from to label <<< "$rel"
    if [[ "$rel_type" == *-skill ]]; then
        referenced_skills+=("$to")
    fi
done

# Remove duplicates
referenced_skills=($(printf '%s\n' "${referenced_skills[@]}" | sort -u))

declare -a orphaned_skills=()
for skill in "${skills[@]}"; do
    if [[ ! " ${referenced_skills[@]} " =~ " ${skill} " ]]; then
        orphaned_skills+=("$skill")
    fi
done

if [ ${#orphaned_skills[@]} -gt 0 ]; then
    markdown_content+="
### Orphaned Skills

"
    for skill in "${orphaned_skills[@]}"; do
        markdown_content+="- \`$skill\` — No references found
"
    done
else
    markdown_content+="
### Orphaned Skills

None — all skills are referenced.
"
fi

# Check for orphaned steering docs
declare -a referenced_steering=()
for rel in "${relationships[@]}"; do
    IFS='|' read -r rel_type from to label <<< "$rel"
    if [[ "$rel_type" == *-steering ]]; then
        referenced_steering+=("$to")
    fi
done

referenced_steering=($(printf '%s\n' "${referenced_steering[@]}" | sort -u))

declare -a orphaned_steering=()
for doc in "${steering[@]}"; do
    if [[ ! " ${referenced_steering[@]} " =~ " ${doc} " ]]; then
        orphaned_steering+=("$doc")
    fi
done

if [ ${#orphaned_steering[@]} -gt 0 ]; then
    markdown_content+="
### Orphaned Steering Docs

"
    for doc in "${orphaned_steering[@]}"; do
        markdown_content+="- \`$doc\` — No references found
"
    done
else
    markdown_content+="
### Orphaned Steering Docs

None — all steering docs are referenced.
"
fi

markdown_path="docs/knowledge-graph.md"
echo "$markdown_content" > "$markdown_path"
ok "Updated knowledge graph documentation: $markdown_path"

ok "Knowledge graph visualization complete!"
info "View the graph: $markdown_path"
