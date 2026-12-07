---
inclusion: always
---

# Knowledge Management Responsibilities

This document clarifies the division of responsibilities between **maintenance** and **knowledge-curator** agents to prevent overlap and ensure clear delegation.

## Core Principle

Knowledge management is split into two domains:
1. **Content correctness** (maintenance) — ensuring technical patterns are accurate
2. **Content organization** (knowledge-curator) — ensuring knowledge is discoverable and current

## Responsibility Matrix

| Activity | maintenance | knowledge-curator | Rationale |
|----------|-------------|-------------------|-----------|
| **Add technical pattern to skill** | ✓ | - | Content expertise |
| **Update skill with new SDK pattern** | ✓ | - | Technical correctness |
| **Merge duplicate skills** | - | ✓ | Structural organization |
| **Archive outdated skill** | - | ✓ | Lifecycle management |
| **Update "Date verified" in skill** | ✓ | ✓ | Both check freshness |
| **Add workflow rule to steering doc** | ✓ | - | Process expertise |
| **Merge duplicate steering docs** | - | ✓ | Structural organization |
| **Update FAQ** | - | ✓ | User-facing curation |
| **Extract best practice from issue** | - | ✓ | Pattern aggregation |
| **Build knowledge graph** | - | ✓ | Global view |
| **Add agent config** | ✓ | - | System configuration |
| **Update agent model** | ✓ | - | System configuration |
| **Manage hooks** | ✓ | - | System configuration |

## Detailed Boundaries

### maintenance Agent

**Scope**: Agent system infrastructure and technical pattern correctness

**Responsibilities**:
1. **Agent Configuration**
   - Add/modify agent JSON configs
   - Update agent prompts
   - Model selection and updates
   - Hook management

2. **Skills Content** (technical patterns)
   - Add new pitfalls from issue lessons learned
   - Update code examples with correct SDK usage
   - Add verification commands
   - Update "Date verified" when patterns are validated

3. **Steering Docs** (workflow rules)
   - Add new workflow rules
   - Update process constraints
   - Clarify agent behavior expectations
   - Document new workflow phases

**What maintenance does NOT do**:
- Merge duplicate skills or docs
- Archive outdated knowledge
- Maintain FAQ
- Build knowledge graph
- Extract best practices for aggregation

**Delegation trigger**: When architect needs agent system changes or skill content updates from issues

---

### knowledge-curator Agent

**Scope**: Knowledge base organization and lifecycle management

**Responsibilities**:
1. **Merge Duplicates**
   - Identify redundant docs/skills/steering files
   - Reconcile conflicts
   - Update cross-references
   - Archive merged content

2. **Remove Stale Knowledge**
   - Scan for outdated skills (> 180 days)
   - Verify staleness with official docs
   - Archive (not delete) obsolete content
   - Update "Date verified" after freshness checks

3. **Update FAQ**
   - Extract repeated questions from architect conversations
   - Draft Q&A entries with reference links
   - Organize by category
   - Update when underlying docs change

4. **Update Best Practices**
   - Aggregate patterns from multiple issue summaries
   - Extract high-impact lessons learned
   - Create best practices documentation
   - Cross-link to related guidance

5. **Maintain Knowledge Graph**
   - Map relationships between artifacts
   - Update cross-references
   - Run staleness reports
   - Identify orphaned or unused content

**What knowledge-curator does NOT do**:
- Modify agent configs
- Write new technical patterns (only aggregate existing ones)
- Change workflow rules (only organize documentation of them)
- Manage hooks or model selections

**Delegation trigger**: Periodic maintenance (weekly/monthly/quarterly) or when architect needs knowledge base cleanup

---

## Workflow Examples

### Example 1: Issue with Lessons Learned

**Scenario**: Review cycle finds critical bug, docs agent creates issue summary with Lessons Learned and Knowledge Base Updates checklist.

**Delegation**:
1. Architect delegates to **maintenance** to update skill content:
   ```
   Task: Update skill agentcore-patterns with new pitfall from issue
   ```
   - Maintenance reads issue summary
   - Extracts technical pattern
   - Adds to skill's Common Pitfalls section
   - Marks checklist item [x]

2. Later (periodic), **knowledge-curator** runs weekly scan:
   - Detects new issue summaries with lessons learned
   - Checks if pattern should be in FAQ or best practices
   - Updates FAQ if repeated question
   - Updates best practices if high-impact pattern

**Result**: Maintenance ensures skill is technically correct, knowledge-curator ensures it's discoverable.

---

### Example 2: Outdated Skill Detected

**Scenario**: Skill "docker-build" has "Date verified: 2025-12-01" (248 days old, > 180 day threshold)

**Delegation**:
1. **Knowledge-curator** runs monthly staleness scan:
   - Flags skill as stale
   - Checks official Docker docs for changes
   - Determines if patterns are still valid

2. If patterns changed:
   - Knowledge-curator archives old version
   - Notifies architect: "Skill X is stale, needs content update"
   - Architect delegates to **maintenance** to update technical patterns

3. If patterns still valid:
   - Knowledge-curator updates "Date verified: 2026-08-06"
   - Marks skill as reviewed

**Result**: Knowledge-curator monitors health, maintenance fixes content.

---

### Example 3: Duplicate Skills Found

**Scenario**: Two skills exist: `aws-lambda-patterns` and `lambda-best-practices` with 70% overlap

**Delegation**:
- Architect (or periodic scan) delegates to **knowledge-curator**:
  ```
  Task: Merge duplicate Lambda skills
  ```
  - Knowledge-curator analyzes both skills
  - Chooses canonical source (most complete)
  - Merges unique sections from the other
  - Updates all cross-references to point to canonical
  - Archives the merged-in skill

**Result**: Knowledge base has one authoritative Lambda skill.

---

## Decision Framework

When architect receives a knowledge-related request, ask:

**Is this about technical correctness?**
- Does it require verifying SDK signatures?
- Does it involve updating code examples?
- Does it require understanding tool commands?
→ Delegate to **maintenance**

**Is this about organization/structure?**
- Does it involve merging duplicates?
- Does it require archiving old content?
- Does it involve building cross-references?
→ Delegate to **knowledge-curator**

**Is this about agent system config?**
- Does it involve agent JSON files?
- Does it involve hooks or models?
→ Delegate to **maintenance**

**Is this about user-facing curation?**
- Does it involve FAQ maintenance?
- Does it involve aggregating best practices?
→ Delegate to **knowledge-curator**

---

## Overlap Resolution

If both agents could handle a task:

| Task | Assign To | Reasoning |
|------|-----------|-----------|
| Update "Date verified" in skill | maintenance | If validating technical correctness |
| Update "Date verified" in skill | knowledge-curator | If only checking age during staleness scan |
| Add new pitfall to skill | maintenance | Requires technical expertise |
| Remove pitfall from skill (now obsolete) | knowledge-curator | Lifecycle management |
| Update steering doc with new rule | maintenance | Process expertise |
| Merge two steering docs | knowledge-curator | Structural change |

---

## Summary

**maintenance** = Agent system infrastructure + Technical pattern correctness  
**knowledge-curator** = Knowledge base organization + Lifecycle management

Both are meta-operations, but maintenance focuses on **what's correct** while knowledge-curator focuses on **what's discoverable**.
