---
inclusion: always
---

# Review Intelligence

## Principle

Learn from review history to improve workflow effectiveness. Aggregate patterns from review cycles to identify recurring issues, predict high-risk areas, and suggest preventive measures through steering doc and skill updates.

## When to Run Analysis

### Minimum Data Requirements

The review analytics script requires sufficient historical data to generate meaningful patterns:

- **Minimum**: 3 completed specs with review cycles
- **Recommended**: 5+ specs across diverse domains (infrastructure, application code, scripts)
- **Optimal**: 10+ specs with at least 2 review cycles each

Running analysis with insufficient data will produce:
```
❌ Insufficient data for pattern analysis
   Specs with reviews: 2
   Minimum required: 3
   
   Run analysis again after completing more specs.
```

### Analysis Schedule

**Initial Period** (first 3 months):
- Run **weekly** to establish baseline patterns
- Focus on high-frequency issues and false positives
- Build initial steering doc suggestions

**Steady State** (after baseline established):
- Run **monthly** for ongoing pattern tracking
- Focus on trend changes and new issue categories
- Refine existing guidance based on effectiveness

**Triggered Analysis** (on-demand):
- After major workflow changes (new steering docs, updated agents)
- After introducing new technology stacks
- When review cycles consistently exceed 2 iterations

## How to Use review-analytics.py

### Command Syntax

```bash
# Basic analysis — outputs to stdout
python3 .kiro/scripts/review-analytics.py

# Generate report to file
python3 .kiro/scripts/review-analytics.py --output docs/review-patterns.md

# Update existing report (overwrites)
python3 .kiro/scripts/review-analytics.py --update

# Analyze specific date range
python3 .kiro/scripts/review-analytics.py --since 2026-07-01 --until 2026-08-01

# Include detailed examples
python3 .kiro/scripts/review-analytics.py --verbose --output docs/review-patterns.md
```

### Flags

| Flag | Description | Default |
|------|-------------|---------|
| `--output <path>` | Write report to file instead of stdout | stdout |
| `--update` | Shorthand for `--output docs/review-patterns.md` | - |
| `--since <YYYY-MM-DD>` | Only analyze specs after this date | All specs |
| `--until <YYYY-MM-DD>` | Only analyze specs before this date | All specs |
| `--verbose` | Include full issue descriptions in examples | Off |
| `--format <json\|md>` | Output format (JSON for programmatic use) | `md` |
| `--min-specs <N>` | Override minimum spec requirement | 3 |

### Output Location

**Default**: `docs/review-patterns.md`

The report is generated as a Markdown document with the following structure:

```
docs/review-patterns.md         # Human-readable analysis report
docs/review-patterns.json       # Machine-readable data (optional, use --format json)
```

Reports are **never** written to `.kiro/specs/` — they are project-level documentation, not spec-specific.

## Interpreting Report Sections

### Section 1: Top 5 Most Common Warnings

**What it shows**: The most frequently flagged warning-level issues across all review cycles.

**Example**:
```markdown
## Top 5 Most Common Warnings

1. **Missing dependency version pins** (8 occurrences across 5 specs)
   - Affected files: requirements.txt (5), package.json (3)
   - Avg cycles to fix: 1.2
   - Recommendation: Update .kiro/steering/dependency-versions.md to emphasize pinning
   
2. **Shell script syntax errors** (5 occurrences across 3 specs)
   - Affected files: hooks/*.sh (3), scripts/*.sh (2)
   - Avg cycles to fix: 1.0
   - Recommendation: Add `bash -n` syntax check to verification steps
```

**How to use**:
- **High occurrence count** (≥5) → pattern worth preventing system-wide
- **High cycles to fix** (≥2) → requires clearer guidance in steering docs
- **Consistent file types** → candidate for new skill or enhanced verification
- **Cross-spec appearance** → indicates gap in current workflow guidance

**Action**: Delegate to maintenance agent to update recommended steering docs.

---

### Section 2: High-Risk Task Categories

**What it shows**: Task categories (Infrastructure, Integration, Scripts, etc.) with highest review failure rates.

**Example**:
```markdown
## High-Risk Task Categories

| Task Category | Specs | Fail Rate | Avg Cycles | Common Issues |
|---------------|-------|-----------|------------|---------------|
| Infrastructure | 5 | 60% | 2.4 | IAM ARNs, resource dependencies |
| Integration | 4 | 50% | 2.0 | API contracts, timeouts |
| Scripts | 8 | 38% | 1.5 | Syntax errors, error handling |
| Documentation | 12 | 8% | 1.1 | Stale references, formatting |
```

**How to use**:
- **Fail rate ≥50%** → high-risk category requiring additional guidance
- **Avg cycles ≥2.0** → complexity or unclear requirements
- **Recurring common issues** → specific skill creation opportunities

**Action**:
- **High fail rate + specific issues** → create skill (e.g., `.kiro/skills/aws-iam-policies/SKILL.md`)
- **High cycles + unclear requirements** → enhance spec template or architect guidance
- **Low fail rate** → current workflow effective, no action needed

---

### Section 3: False Positives

**What it shows**: Issues flagged by reviewer that were later determined to be incorrect.

**Example**:
```markdown
## False Positives

### Script Truncation Warnings
- **Occurrences**: 4
- **False Positive Rate**: 50% (2/4)
- **Pattern**: Reviewer flagged "Incomplete Bash script" when script exceeded display limit but was complete
- **Impact**: Wasted 1-2 cycles verifying complete scripts
- **Recommendation**: Update reviewer prompt to verify file length before flagging truncation

### Missing Error Handling Warnings
- **Occurrences**: 4
- **False Positive Rate**: 25% (1/4)
- **Pattern**: Reviewer missed `set -e` at script top, flagged individual commands as lacking error handling
- **Impact**: Minimal (quickly resolved in next cycle)
- **Recommendation**: Update reviewer checklist to check for `set -e` / `set -o pipefail`
```

**How to use**:
- **False positive rate ≥30%** → reviewer prompt needs refinement
- **Wasted cycles** → high priority to fix (directly impacts efficiency)
- **Clear pattern** → specific prompt update recommendation

**Action**: Delegate to maintenance agent to update reviewer prompt (`.kiro/prompts/agents/reviewer.md`).

---

### Section 4: Review Cycle Efficiency

**What it shows**: Distribution of review cycles and predictive indicators for multi-cycle specs.

**Example**:
```markdown
## Review Cycle Efficiency

### Cycle Distribution
- **Single-cycle specs** (PASS on Cycle 1): 25% (3/12)
- **Two-cycle specs** (FAIL → fix → PASS): 58% (7/12)
- **Three-cycle specs**: 17% (2/12)
- **Four+ cycle specs**: 0% (0/12)

### Predictive Indicators
| Indicator | Sample Size | Multi-Cycle Rate | Avg Cycles |
|-----------|-------------|------------------|------------|
| Groups with >10 tasks | 4 specs | 100% | 2.5 |
| New technology stack | 3 specs | 100% | 2.3 |
| Infrastructure-heavy | 5 specs | 80% | 2.2 |
| Refactor (no new features) | 3 specs | 33% | 1.3 |
| All specs | 12 specs | 75% | 2.0 |

### Time to Pass (Cycle 1 → Final PASS)
- **Median**: 2.5 days
- **Mean**: 3.1 days
- **Range**: 1-7 days
```

**How to use**:
- **High multi-cycle rate** → identify root causes (unclear specs, insufficient research, complexity underestimation)
- **Predictive indicators** → architect can adjust task planning based on risk factors
- **Time to pass** → benchmark for spec estimation and resource allocation

**Action**:
- **Consistently >2 cycles** → architect should split large groups or add research tasks
- **New tech stack = 100% multi-cycle** → mandate research task in Group 1 for unfamiliar stacks

---

### Section 5: Steering Doc Suggestions

**What it shows**: Specific steering documents recommended for updates based on detected patterns.

**Example**:
```markdown
## Steering Doc Suggestions

Based on review patterns, consider updating:

### 1. dependency-versions.md
**Pattern**: 8 occurrences of "Missing dependency version pins" across 5 specs
**Current Gap**: Doc defines policy but lacks ecosystem-specific pin syntax
**Suggested Update**: Add explicit "how to pin" code examples for:
- npm: `"express": "4.18.2"` (no `^`)
- pip: `requests==2.31.0` (no `>=`)
- Cargo: `serde = "=1.0.200"` (note `=` prefix)

**Priority**: HIGH (prevents 40% of warning-level issues)

---

### 2. non-interactive.md
**Pattern**: 5 occurrences of "Shell script syntax errors" (undetected until review)
**Current Gap**: Doc defines non-interactive requirements but no pre-commit validation
**Suggested Update**: Add verification checklist:
- Run `bash -n script.sh` before committing
- Add syntax check to Verify steps in tasks.md

**Priority**: MEDIUM (prevents 25% of warning-level issues)

---

### 3. sdk-verification.md
**Pattern**: 3 occurrences of "IAM ARN format errors" in Infrastructure tasks
**Current Gap**: Doc emphasizes verification but lacks ARN format reference
**Suggested Update**: Add ARN format quick reference table:
- S3 bucket: `arn:aws:s3:::bucket-name`
- Lambda: `arn:aws:lambda:region:account-id:function:function-name`
- DynamoDB: `arn:aws:dynamodb:region:account-id:table/table-name`

**Priority**: MEDIUM (prevents 15% of infrastructure-related issues)
```

**How to use**:
- **Priority HIGH** → update immediately (high impact, clear solution)
- **Priority MEDIUM** → schedule update in next maintenance cycle
- **Priority LOW** → nice-to-have improvement, update when convenient

**Action**: Review suggestions, approve relevant updates, then delegate to maintenance agent.

---

### Section 6: Skill Creation Suggestions

**What it shows**: Recommended new skills or skill updates based on recurring issue patterns.

**Example**:
```markdown
## Skill Creation Suggestions

Based on review patterns, consider creating:

### 1. .kiro/skills/aws-iam-policies/SKILL.md (NEW)
**Justification**: 
- 60% fail rate for Infrastructure tasks
- 3 specs had IAM ARN format errors
- No existing skill covers IAM policy authoring

**Recommended Content**:
- **ARN Format Patterns**: Table of common resource ARN formats
- **Common Pitfalls**: Wildcard misuse, missing regions, account ID confusion
- **Verification Commands**: `aws iam simulate-principal-policy` examples
- **Code Examples**: CDK IAM policy statement patterns

**Priority**: HIGH (addresses top infrastructure pain point)

---

### 2. .kiro/skills/shell-scripting/SKILL.md (UPDATE)
**Justification**:
- 5 occurrences of shell script syntax errors
- Existing skill covers logging/error handling but not pre-commit validation

**Recommended Update**:
- Add **Syntax Verification** section to Common Pitfalls
- Include `bash -n`, `shellcheck`, `set -euo pipefail` verification commands
- Add example of Verify step in tasks.md: `bash -n script.sh`

**Priority**: MEDIUM (existing skill needs enhancement)

---

### 3. .kiro/skills/error-handling/SKILL.md (NEW)
**Justification**:
- 4 occurrences of "Missing error handling" (25% false positive rate)
- Patterns inconsistent across languages (Python try/except, shell exit codes, Go error returns)

**Recommended Content**:
- **By Language**: Python, Go, TypeScript, Bash error handling patterns
- **Common Pitfalls**: Silent failures, unchecked error returns, missing finally blocks
- **Verification**: How to test error paths (pytest raises, Go error assertions)

**Priority**: LOW (lower frequency, but cross-cutting concern)
```

**How to use**:
- **Priority HIGH + NEW skill** → create skill immediately (major gap)
- **Priority MEDIUM + UPDATE** → enhance existing skill in next maintenance cycle
- **Priority LOW** → defer until pattern frequency increases

**Action**: Delegate skill creation/update to maintenance agent after approval.

## Integration with Knowledge-Curator

### Periodic Analysis Workflow

The `knowledge-curator` agent runs review analytics as part of its maintenance schedule:

**Weekly Workflow** (first 3 months):
```markdown
1. Run: `python3 .kiro/scripts/review-analytics.py --update`
2. Read: `docs/review-patterns.md`
3. Evaluate:
   - Are any HIGH priority suggestions ready for action?
   - Do false positive patterns need immediate reviewer prompt fixes?
4. Delegate (if approved):
   - Steering doc updates → maintenance agent
   - Skill creation/updates → maintenance agent
5. Document:
   - Record which suggestions were actioned in `docs/knowledge-graph.md`
   - Update "Last Analysis" date in knowledge graph
```

**Monthly Workflow** (steady state):
```markdown
1. Run: `python3 .kiro/scripts/review-analytics.py --update --since <last-analysis-date>`
2. Compare with previous report:
   - Are patterns resolving (lower occurrence counts)?
   - Are new patterns emerging?
3. Evaluate:
   - MEDIUM/LOW priority suggestions accumulated enough to warrant action?
4. Delegate (if approved):
   - Batch steering doc updates
   - Batch skill updates
5. Document:
   - Track pattern evolution in knowledge graph
   - Document effectiveness of previous updates
```

### Delegation Template

When knowledge-curator identifies actionable suggestions:

```markdown
Task: Update steering doc based on review pattern analysis

Reference:
- Report: docs/review-patterns.md (Section 5, Suggestion #1)
- Current doc: .kiro/steering/dependency-versions.md
- Pattern: "Missing dependency version pins" (8 occurrences)

Update Required:
- Add ecosystem-specific pin syntax examples
- Add to "Pinning" section after general explanation

Acceptance Criteria:
- Examples added for npm, pip, Cargo (minimum)
- Cross-reference to check-dependency-pins hook
- Date verified updated to current date

Delegate to: maintenance agent
```

## Manual Approval Requirement

**Critical Rule**: Review analytics generates **suggestions only** — never auto-edits steering docs, skills, or agent configs.

### Approval Workflow

1. **Knowledge-curator reads report** → identifies HIGH priority suggestions
2. **Knowledge-curator summarizes to user**:
   ```
   Review analytics suggests 3 HIGH priority updates:
   1. dependency-versions.md — add pin syntax examples (8 occurrences)
   2. Create aws-iam-policies skill (60% Infrastructure fail rate)
   3. Update reviewer.md prompt — reduce false positives (50% on truncation)
   
   Approve batch update? [Y/n]
   ```
3. **User approves** → knowledge-curator delegates to maintenance agent
4. **User rejects/modifies** → knowledge-curator documents decision in knowledge graph

### Why Manual Approval?

- **Steering docs are workflow contracts** — changes affect all agents, require human judgment
- **Skills encode verified patterns** — quality > quantity, need expert validation
- **False positive patterns may be edge cases** — not all patterns warrant prevention
- **Resource allocation** — user decides when to invest in preventive measures vs. accepting review cycle overhead

**Exception**: No approval needed for updating "Last Analysis" date in reports.

## Common Pitfalls

### Pitfall 1: Running Analysis Too Early

**Problem**: 2 specs analyzed → "Top 5 Warnings" has 2 items, both trivial.

**Detection**: Script warns if `specs_analyzed < min_specs`.

**Best Practice**: Wait until ≥5 specs completed before acting on suggestions.

---

### Pitfall 2: Over-Trusting False Positive Detection

**Problem**: Script flags 50% false positive rate, but sample size is 2 (1 false positive out of 2).

**Detection**: Check "Occurrences" count in False Positives section.

**Best Practice**: Only act on false positive patterns with ≥5 occurrences.

---

### Pitfall 3: Suggestion Fatigue

**Problem**: Report generates 20 MEDIUM priority suggestions → user ignores all.

**Prevention**: Focus on HIGH priority only in first 3 months, batch MEDIUM updates quarterly.

**Best Practice**: Maximum 3 HIGH priority actions per analysis run.

---

### Pitfall 4: Not Tracking Effectiveness

**Problem**: Steering doc updated based on pattern, but pattern recurs in next analysis.

**Detection**: Compare pattern occurrence counts before/after update.

**Best Practice**: Knowledge-curator documents expected reduction ("Should drop from 8 → <3 next month").

## Cross-References

- **Spec format**: See `.kiro/steering/spec-workflow.md` (Review Format section) for review.md structure
- **Analysis script**: See `.kiro/scripts/review-analytics.py` for implementation details
- **Knowledge management**: See `.kiro/steering/knowledge-management.md` for curator vs maintenance boundaries
- **Tech research**: See `docs/tech.md` (Python Text Analysis, Review.md Structure) for parsing patterns

---

**Date verified**: 2026-08-12
