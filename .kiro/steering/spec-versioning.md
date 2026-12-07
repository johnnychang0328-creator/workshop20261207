---
inclusion: always
---

# Spec Version Management

## Principle

Spec design evolves through implementation. When a spec's core approach changes significantly, version it to preserve the decision history. Versioning prevents "why did we abandon approach A?" questions and enables rollback if a new approach fails.

## When to Create a New Version

### Always Version When

- **Changing core design approach** — switching from Lambda to ECS, microservices to monolith, REST to GraphQL
- **Modifying constraints that affect implementation** — halving budget, extending timeline, changing compliance requirements
- **Refactoring task groups after discovering design flaw** — splitting monolithic tasks, reordering groups, changing parallelization strategy
- **Pivoting technology stack** — switching frameworks, databases, or deployment platforms

### Do NOT Version When

- **Fixing typos or clarifying wording** — cosmetic changes don't need versioning
- **Adding tasks to an existing group** — unless it fundamentally changes the approach
- **Updating decisions.md** — that's its purpose; decisions.md tracks incremental choices, versioning tracks paradigm shifts
- **Adjusting acceptance criteria** — minor refinements to task requirements
- **Correcting references or links** — documentation updates

### Decision Criteria

Ask: "If implementation reveals this change was wrong, would I need to restore the entire previous design?"

- **Yes** → Version (preserve the old approach intact)
- **No** → Document in decisions.md (incremental refinement)

## File Structure

```
.kiro/specs/YYYY-MM-DD-slug/
  spec.md                    # Current version (always the latest)
  spec-v1.md                 # Archived version 1 (if versioned)
  spec-v2.md                 # Archived version 2 (if versioned)
  spec-v3-failed.md          # Failed experiment (if rolled back)
  decisions.md               # Must document version changes
  .spec-version              # Tracks current version number (e.g., "3")
  tasks.md                   # Tasks for current version
  review.md                  # Review cycles for current version
```

**Note**: `tasks.md` versions implicitly with `spec.md` — if you roll back the spec, recreate tasks for the restored version. Old task files are not archived separately.

## Versioning Workflow

### Step 1: Check Current Version

```bash
# Read current version (or create file if first version)
cat .kiro/specs/YYYY-MM-DD-slug/.spec-version
# Output: 2 (or file doesn't exist → assume "1")
```

### Step 2: Archive Current Version

```bash
# Copy spec.md to versioned archive
cp .kiro/specs/YYYY-MM-DD-slug/spec.md \
   .kiro/specs/YYYY-MM-DD-slug/spec-v2.md
```

### Step 3: Update Version File

```bash
# Increment version number
echo "3" > .kiro/specs/YYYY-MM-DD-slug/.spec-version
```

### Step 4: Document Version Change

Add entry to `decisions.md` using the template below:

```markdown
## 2026-08-15 — Spec Version 2 → 3

**Context**: Performance testing revealed Lambda cold starts exceed 5s under load, violating our 2s SLA.

**Previous Approach (v2)**: Lambda functions with provisioned concurrency (10 instances, $200/month baseline cost).

**New Approach (v3)**: ECS Fargate service with ALB (always-warm containers, predictable latency, $150/month baseline).

**Rationale**: 
- Cold start mitigation via provisioned concurrency is expensive and unreliable (still hits cold starts during traffic spikes)
- ECS provides consistent latency (no cold starts) at lower cost
- ALB health checks ensure traffic only routes to ready containers
- Trade-off: Slightly longer deploy time (ECS rolling update vs Lambda instant), acceptable for our release cadence
```

### Step 5: Modify spec.md

Write the new design to `spec.md`. Update all affected sections (Design, Constraints, Risks).

### Step 6: Recreate Tasks (if needed)

If the version change affects task breakdown:
```bash
# Update tasks.md to reflect new approach
# Reference the new spec version in task comments
```

## Rollback Mechanism

If implementation reveals the new version was a mistake:

### Step 1: Restore Previous Version

```bash
# Copy archived version back to spec.md
cp .kiro/specs/YYYY-MM-DD-slug/spec-v2.md \
   .kiro/specs/YYYY-MM-DD-slug/spec.md
```

### Step 2: Downgrade Version File

```bash
# Restore version number
echo "2" > .kiro/specs/YYYY-MM-DD-slug/.spec-version
```

### Step 3: Archive Failed Experiment

```bash
# Preserve failed version for reference (don't delete it)
mv .kiro/specs/YYYY-MM-DD-slug/spec-v3.md \
   .kiro/specs/YYYY-MM-DD-slug/spec-v3-failed.md
```

### Step 4: Document Rollback

Add entry to `decisions.md`:

```markdown
## 2026-08-20 — Spec Rollback: Version 3 → 2

**Context**: ECS implementation hit blocker — our AWS account has no ECS capacity in us-east-1 due to org-wide quota limits. Resolution requires 2-week approval process.

**Failed Approach (v3)**: ECS Fargate service (blocked by quota).

**Restored Approach (v2)**: Lambda with provisioned concurrency (immediate deployment possible, meets SLA with tuning).

**Rationale**:
- Unblocking deployment is higher priority than cost optimization
- Lambda cold start issue can be mitigated with 15 provisioned instances (increase from 10)
- Cost impact: $300/month vs $200/month baseline, acceptable for Q3 budget
- ECS remains viable for Q4 after quota increase is approved

**Action**: Restored spec-v2.md to spec.md, archived spec-v3.md as spec-v3-failed.md.
```

### Step 5: Recreate Tasks for Restored Version

```bash
# Update tasks.md to match restored spec
# Remove ECS-related tasks, restore Lambda tasks
```

## Integration with Existing Workflow

### Phase 1: Plan (Architect)

When resuming work on a spec:

1. **Check for `.spec-version`**:
   ```bash
   if [ -f .kiro/specs/$SLUG/.spec-version ]; then
       VERSION=$(cat .kiro/specs/$SLUG/.spec-version)
       echo "Working on spec version $VERSION"
   else
       echo "Spec has not been versioned yet (v1 implicit)"
   fi
   ```

2. **Before major design change**:
   - Evaluate: Does this meet "Always Version When" criteria?
   - If yes: Follow Versioning Workflow (Steps 1-6)
   - If no: Document in decisions.md only

### Phase 2: Build (Coder/Ops)

Subagents read `.spec-version` to understand which design they're implementing:

```bash
# In task verification step
VERSION=$(cat .kiro/specs/$SLUG/.spec-version)
echo "Implementing spec version $VERSION"
```

If version changes mid-implementation:
- Architect notifies subagents (via updated tasks.md)
- Subagents re-read spec.md and tasks.md
- In-progress work may need to be discarded if approach changed fundamentally

### Phase 3: Review (Reviewer)

Reviewer references version in findings:

```markdown
## Cycle 1 — 2026-08-15

Reviewing: Groups 1-2 (spec v3)

### Critical

1. ECS Task Definition Missing Health Check
**Location**: infra/ecs_stack.py:42-56
**Issue**: Task definition lacks container health check configuration...
```

This helps track which design version the review applies to.

## Git-Based Version Tags (Optional)

For long-lived specs with many versions, optionally create Git tags:

```bash
# Tag the commit where version 2 was archived
git tag -a specs/auth-api-v2 -m "Auth API spec version 2 (Lambda approach)"
git push origin specs/auth-api-v2

# List all spec version tags
git tag -l "specs/*"
```

**When to use Git tags**:
- Spec has 4+ versions (high churn)
- Need to reference specific versions in other docs/issues
- Want to view diff between versions via Git

**When NOT to use Git tags**:
- Spec is short-lived (most specs have 1-2 versions)
- Version history in decisions.md is sufficient

## Decision Template

When documenting a version change in `decisions.md`, use this template:

```markdown
## [Date] — Spec Version X → Y

**Context**: [Why the change was needed — new information, blocker discovered, constraint changed]

**Previous Approach (vX)**: [What the old design said — summarize in 1-2 sentences]

**New Approach (vY)**: [What the new design says — summarize in 1-2 sentences]

**Rationale**: [Why vY is better than vX — bullet points or paragraphs]
- [Reason 1]
- [Reason 2]
- [Trade-offs accepted]

**Impact**: [What changes in implementation — optional if obvious]
```

### Example (Real World)

```markdown
## 2026-08-12 — Spec Version 1 → 2

**Context**: User feedback revealed that 80% of queries need real-time data (< 1s staleness), not the 5-minute cache we designed for.

**Previous Approach (v1)**: DynamoDB with 5-minute TTL cache, CloudFront CDN, batch updates via EventBridge scheduled rule.

**New Approach (v2)**: DynamoDB Streams + Lambda real-time updates, no cache layer, API Gateway direct integration.

**Rationale**:
- Cache invalidation complexity doesn't justify 5-minute staleness
- Real-time updates via Streams eliminate EventBridge polling overhead
- API Gateway → DynamoDB direct integration reduces latency (no Lambda cold starts for reads)
- Trade-off: Slightly higher read costs (no CDN caching), acceptable given low traffic volume

**Impact**: 
- Remove CloudFront stack (infra/cdn_stack.py)
- Add DynamoDB Streams + Lambda processor (infra/stream_stack.py)
- Simplify API Gateway integration (direct DynamoDB query instead of Lambda proxy)
```

## Rollback Decision Template

When documenting a rollback in `decisions.md`, use this template:

```markdown
## [Date] — Spec Rollback: Version Y → X

**Context**: [What blocker or failure triggered the rollback]

**Failed Approach (vY)**: [What didn't work and why]

**Restored Approach (vX)**: [What was restored]

**Rationale**: [Why rollback was necessary]
- [Reason 1]
- [Reason 2]

**Action**: [What files were modified — spec-vY.md archived as spec-vY-failed.md, etc.]

**Next Steps**: [If vY approach might be revisited later, note conditions for retry]
```

## Best Practices

### Naming Versions

- **Use sequential integers**: v1, v2, v3 (not semantic versioning — specs aren't releases)
- **Failed versions get "-failed" suffix**: spec-v3-failed.md (preserves history without confusion)
- **No letter suffixes**: v2a, v2b invites complexity (just increment to v3)

### Version Granularity

- **Version the whole spec**: Don't version individual sections (e.g., "Design v2, Constraints v1")
- **Version applies to spec.md only**: tasks.md, review.md, decisions.md are not versioned separately
- **Each version is self-contained**: spec-v2.md should be readable without referencing v1 or v3

### Documentation Discipline

- **decisions.md is mandatory**: Never version without documenting why
- **Explain trade-offs**: Don't just say "v3 is better" — say what you gave up
- **Link to evidence**: If rollback was due to performance data or error logs, reference them

### Communication

- **Notify subagents**: If version changes mid-implementation, update tasks.md with a note at the top
- **Update issue references**: If issues reference a specific version, note that in issue's report.md

## Common Pitfalls

### Pitfall 1: Over-Versioning

**Problem**: Creating v2, v3, v4 for minor wording changes → version inflation, decisions.md becomes noise.

**Detection**: If you're versioning more than once per week, you're over-versioning.

**Fix**: Reserve versioning for major design shifts. Use decisions.md for incremental refinements.

---

### Pitfall 2: Forgetting to Archive

**Problem**: Updating spec.md directly without copying to spec-v1.md first → old design is lost.

**Detection**: Can't answer "what was the v1 design?" without digging through Git history.

**Fix**: Always follow Versioning Workflow steps in order (archive BEFORE modifying).

---

### Pitfall 3: Losing Track of Version Number

**Problem**: .spec-version file out of sync with actual archived files (says "v3" but only spec-v1.md exists).

**Detection**: File count mismatch when listing `spec-v*.md`.

**Fix**: Validate version file on every read:
```bash
CLAIMED_VERSION=$(cat .kiro/specs/$SLUG/.spec-version)
ACTUAL_FILES=$(ls .kiro/specs/$SLUG/spec-v*.md 2>/dev/null | wc -l)
if [ "$ACTUAL_FILES" -ne "$((CLAIMED_VERSION - 1))" ]; then
    echo "WARNING: Version mismatch detected"
fi
```

---

### Pitfall 4: Rollback Without Archiving Failed Version

**Problem**: Restoring v2 by copying spec-v2.md to spec.md, but deleting spec-v3.md → can't reference what failed.

**Detection**: Issue summary says "we tried approach X" but no spec-v3-failed.md exists.

**Fix**: Always rename failed versions with "-failed" suffix (never delete).

---

## Cross-References

- **Version change rationale**: Document in `decisions.md` (see Decision Template above)
- **Review cycle version tracking**: Reviewer includes version in review.md section header
- **Git tags for versions**: Optional, see Git-Based Version Tags section above
- **Workflow integration**: See `.kiro/steering/spec-workflow.md` Phase 1 (architect checks .spec-version before resuming work)

## Summary

Spec versioning is **opt-in** — only use it when core design changes. The workflow is:

1. Archive current spec.md to spec-vN.md
2. Increment .spec-version
3. Document change in decisions.md
4. Modify spec.md with new design

Rollback reverses this: restore spec-vN.md, downgrade .spec-version, archive failed version, document rollback.

Versioning preserves decision history and enables confident experimentation — if v3 fails, v2 is intact and ready to restore.
