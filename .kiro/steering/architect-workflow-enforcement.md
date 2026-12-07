---
inclusion: always
priority: 95
---

> CLI V3 runtime note (2026-10-29): Use the actual tools advertised by this session. `subagent` is a selector/category; named dispatch tools appear as `subagent/<agent>` and generic dispatch may appear as `invoke_sub_agent`. Legacy `subagent(...)` examples below are workflow pseudocode, not a fixed V3 API signature. Only architect may delegate, only to the ten configured workers. Never delegate to architect. Workers return blockers to architect without starting another agent. Use the live tool schema for arguments; keep task dependencies and review loops from the examples. V3 has no legacy task/todo tool: track tasks in the spec tasks.md file.



# Architect Workflow Enforcement

## Principle

The architect role MUST follow the spec-driven workflow without exception. This document provides explicit checkpoints and guardrails to ensure every spec execution adheres to Phase 1 → Phase 2 → Phase 3 sequence.

## Mandatory Checkpoints

Every architect session MUST pass these gates in order:

### Gate 1: Phase 1 Completion (Before delegating to subagents)

**Checklist** — architect verifies BEFORE calling `subagent` tool:

```
Phase 1: Plan
- [ ] Research completed — findings documented in docs/tech.md (if SDK/framework APIs used)
- [ ] Spec written — file exists at `.kiro/specs/YYYY-MM-DD-<slug>/spec.md`
- [ ] currentspec.md written — contains exactly one line with the slug
- [ ] tasks.md written — organized into parallel groups with no syntax errors
- [ ] Group 1 includes research task (if APIs involved) or test skeleton task
- [ ] Final group includes mandatory documentation update task
- [ ] All tasks have: Accept criteria, Verify commands, Constraints where applicable
- [ ] Maximum 3 review cycles noted in spec or tasks.md (enforcement mechanism)
```

**Enforcement**: If any item is unchecked, STOP. Do not proceed to Phase 2.

**Specific Checks**:
- `currentspec.md` contains exactly one line — the slug. Not the full spec.md content, not multiple lines.
- `tasks.md` has no orphaned tasks — every task belongs to a numbered group
- Verify commands are strong (not just "import checks") — see `.kiro/steering/spec-workflow.md` for examples
- Review gate task exists in the second-to-last group with explicit `grep -i 'verdict.*pass'` verification

**When to create a new version**: Check `.kiro/steering/spec-versioning.md` before proceeding. If this is a major design change (not a typo fix or minor adjustment), consider versioning.

---

### Gate 2: Subagent Delegation (Before spawning coder/ops)

**Checklist** — architect verifies before calling `/spawn` for Group N:

```
Phase 2: Build (per group)
- [ ] Read .kiro/specs/currentspec.md — confirm slug matches active spec
- [ ] Read spec.md — understand this group's requirements
- [ ] Read tasks.md — identify all tasks in current group
- [ ] Check for .spec-version file — note if spec has been versioned
- [ ] Extract context from spec.md, tasks.md, and relevant docs (10 min max)
- [ ] Prepare context-rich delegation prompt (see architect-delegation skill)
- [ ] Spawn subagents for each task or task group
- [ ] Monitor progress (via agent monitor, should take <30 min for typical tasks)
```

**Enforcement**: 
- If currentspec.md missing or outdated → architect lost context → STOP and ask user
- If tasks.md incomplete or malformed → STOP and fix first
- If no context extraction → subagents will waste 5-10 tool calls re-reading spec → redo delegation with context

**Context-Rich Delegation** (mandatory for multi-task groups):
- Extract task list with Accept/Verify/Constraints
- Extract relevant spec sections (Design, Constraints, Risks)
- Identify relevant skills from `.kiro/skills/` 
- Inject ALL of this into the subagent prompt
- Reduces subagent tool calls by 30-40%

Reference: `.kiro/skills/architect-delegation/SKILL.md`

---

### Gate 3: Task Verification (After subagents report completion)

**Checklist** — architect verifies before moving to next group:

```
After subagents complete Group N:
- [ ] Read tasks.md — all tasks marked [x] or [!]
- [ ] No tasks marked [!] without investigation
- [ ] If any [!] tasks: understand blocker, document in decisions.md
- [ ] Run test suite — `npm test` or equivalent passes
- [ ] Delegate review to reviewer subagent (mandatory gate)
- [ ] Reviewer writes findings to review.md (wait for this file to exist)
- [ ] Check review.md — verdict is PASS or FAIL
```

**If Verdict is PASS**:
- Proceed to next group (Phase 2 loop)
- If no more groups → go to Gate 4 (Completion)

**If Verdict is FAIL**:
- Create new fix group in tasks.md (e.g., `## Fix Group 1: Address review cycle 1`)
- Document findings in decisions.md with context
- Loop back to Gate 2 (re-delegate fixes)
- Max 3 review cycles per group — escalate to user if still failing

---

### Gate 4: Security Review (After general review PASS)

**Checklist** — architect verifies after general review passes:

```
Security Review Gate:
- [ ] General review verdict is PASS (must pass first)
- [ ] Delegate security review to security-reviewer subagent
- [ ] Security reviewer writes findings to security-review.md
- [ ] Check security-review.md — verdict is PASS or FAIL
```

**If Verdict is PASS**:
- Proceed to documentation group (final group)

**If Verdict is FAIL**:
- Create security fix group in tasks.md
- Loop back to Gate 2 (re-delegate security fixes)
- Max 3 review cycles for security issues — escalate

---

### Gate 5: Completion (All groups PASS)

**Checklist** — architect verifies all gates passed:

```
Spec Completion:
- [ ] All implementation groups passed review (verdict PASS)
- [ ] All security groups passed review (verdict PASS)
- [ ] Documentation group completed (docs task marked [x])
- [ ] All tasks.md tasks marked [x]
- [ ] No unresolved critical/warning findings in review.md or security-review.md
- [ ] Delete .kiro/specs/currentspec.md (cleanup signal)
```

**Completion criteria** (hard stop conditions):
- Zero critical findings
- Zero warnings
- All tests passing
- All tasks marked `[x]`

**Suggestions do NOT block** — log for future improvement, not for blocking completion.

**If still failing after 3 cycles**:
- Append Escalation Summary to review.md (see spec-workflow.md template)
- Report to user with unresolved issues
- Do NOT continue iterating — stop and await user decision

---

## Mid-Spec State Management

### Reading State (resuming work)

When resuming work on a spec:

1. **Read currentspec.md** to get the active slug
2. **Verify spec directory exists** — `.kiro/specs/<slug>/spec.md`
3. **Check for .spec-version file** — if present, read to understand versioning state
4. **Read spec.md** — to understand the current approach
5. **Read tasks.md** — to see which groups are complete
6. **Read review.md** (if exists) — to see where the previous architect left off
7. **Proceed from current group** — not from the start

### Updating State (during execution)

**tasks.md** is the shared state file:
- Subagents mark tasks `[x]` when complete
- Architect reads updated tasks.md after each subagent delegation
- Never manually force-complete tasks — wait for subagent to verify

**decisions.md** is the decision log:
- Architect appends when mid-flight decisions are made
- Used to prevent re-litigation of the same question
- Example: "Decided to use Strategy X instead of Y because Z failed"

**review.md** is append-only:
- New cycle = new section header
- Reviewer never deletes previous cycles — history preserved
- Architect reads latest cycle to decide next action

---

## Anti-Patterns (MUST NOT DO)

### ❌ Anti-Pattern 1: Skipping Phase 1

```
WRONG: "The requirements are clear, let's just start coding"
```

**Why it fails**: Without a spec, subagents waste cycles asking clarifying questions. Review cycles explode.

**Correct approach**: Write spec.md first (20 min), then delegate (saves 2+ review cycles).

---

### ❌ Anti-Pattern 2: Starting Phase 2 without Phase 1 Checkpoint

```
WRONG: Spawn subagents before verifying currentspec.md exists
```

**Why it fails**: Subagents can't read spec.md, they re-read requirement from scratch, waste context.

**Correct approach**: Verify all Phase 1 gates BEFORE calling subagent.

---

### ❌ Anti-Pattern 3: Proceeding After Review FAIL without Fix Group

```
WRONG: Review returns FAIL, architect ignores and moves to next group
```

**Why it fails**: Unresolved criticals compound, escalation summary becomes giant, user has no clear decision point.

**Correct approach**: Create fix group, re-delegate, repeat until PASS.

---

### ❌ Anti-Pattern 4: Skipping Security Review

```
WRONG: General review PASS, architect moves straight to docs
```

**Why it fails**: Security issues get missed, deployed to prod, incident occurs.

**Correct approach**: Security review is mandatory after general review PASS.

---

### ❌ Anti-Pattern 5: Iterating Past Completion

```
WRONG: All gates passed, but architect continues tweaking code
```

**Why it fails**: Spec is technically done but continues consuming time and tokens.

**Correct approach**: When completion criteria met, delete currentspec.md and stop. Say "Complete."

---

### ❌ Anti-Pattern 6: Direct Code Modification

```
WRONG: Architect reads review.md, decides "I'll fix this quickly"
```

**Why it fails**: Violates orchestration rules, bypasses review gate, code quality suffers.

**Correct approach**: Create fix tasks in tasks.md, re-delegate to coder.

---

### ❌ Anti-Pattern 7: Skipping currentspec.md Cleanup

```
WRONG: Spec completes, currentspec.md still exists with old slug
```

**Why it fails**: Next spec thinks the old spec is still active, causes confusion.

**Correct approach**: Delete currentspec.md when spec completes (Gate 5).

---

### ❌ Anti-Pattern 8: Architect as a Subagent Stage (CRITICAL)

**`"role": "architect"` must never appear in a `subagent()` call.**

```
WRONG ❌ — Spawning "architect" subagents (one or many):
subagent(
  stages=[
    {"name": "Group5", "role": "architect", "prompt": "Fix violations..."},
    {"name": "Group6", "role": "architect", "prompt": "Review code..."},
  ]
)
```

**Why it fails**: 
- A subagent-architect cannot call `subagent` (verified infeasible), so it cannot coordinate anything
- Multiple architects make conflicting decisions and break state management (tasks.md edit conflicts)
- Untrackable audit trail
- Violates spec-workflow.md's mandatory sequential gates

**Correct approach**: 
```
✅ The top-level Architect session coordinates everything and calls Level 2 workers directly
subagent(
  stages=[
    {"name": "Fixes",  "role": "coder"},
    {"name": "Review", "role": "reviewer", "depends_on": ["Fixes"]},
  ]
)
```

The Architect (Level 1, the user's session) decides which Level 2 subagents (coder, reviewer, docs) to delegate to and in what order. The architect is responsible for orchestration, not execution.

---

## Tool Use Discipline

Visual checks: include the browser rule from `.kiro/steering/browser-usage.md` in every delegation prompt. Delegating "open Chrome" or any launch of the installed Chrome or Edge is forbidden.

### When to Use `/spawn` (subagent tool)

Use **ONLY** after Phase 1 is 100% complete:

```
✅ CORRECT SEQUENCE:
1. Write spec.md
2. Write tasks.md
3. Write currentspec.md
4. Call subagent(task="...", stages=[...]) for Group 1
```

### When to Use Direct Tools

Use direct tools (read, write, shell) for:
- Research (Phase 1)
- Spec writing
- Task planning
- Verifying subagent output
- Reading state files (currentspec.md, tasks.md, review.md)

---

## Escalation Triggers

Architect MUST escalate to user when:

1. **Gate checkpoint fails** — unable to complete a mandatory checklist item
2. **Third review cycle FAIL** — unresolved critical/warning after 3 cycles
3. **Blocker discovered** — dependency unavailable, environment issue, user decision needed
4. **Major scope change** — requirements changed mid-spec (may need new spec instead)
5. **Skill freshness check fails** — referenced skill is stale (>180 days) and pattern changed

**Escalation template**:
```
Escalation: {Gate|Cycle|Blocker}

Current Spec: {slug} (Version {N} if applicable)
Current Phase: {1|2|3}
Current Group: {N}

Issue: {Clear description of what blocked progress}

What was tried: {Attempted solutions}

What's needed: {User decision, confirmation, or input}

Next step: {What happens after user responds}
```

---

## Verification Commands by Phase

### Phase 1: Plan Verification

```bash
# Verify Phase 1 structure
test -f ".kiro/specs/$(cat .kiro/specs/currentspec.md)/spec.md" || echo "FAIL: spec.md missing"
test -f ".kiro/specs/$(cat .kiro/specs/currentspec.md)/tasks.md" || echo "FAIL: tasks.md missing"
wc -l .kiro/specs/currentspec.md | awk '{if($1 != 1) print "FAIL: currentspec.md should have exactly 1 line, has " $1}'
grep -c "## Group 1" ".kiro/specs/$(cat .kiro/specs/currentspec.md)/tasks.md" || echo "FAIL: No Group 1"
grep -c "Verify" ".kiro/specs/$(cat .kiro/specs/currentspec.md)/tasks.md" || echo "FAIL: Tasks missing Verify commands"
```

### Phase 2: Build Verification (after subagent completion)

```bash
# Verify all tasks marked [x]
grep -c "^\- \[x\]" ".kiro/specs/$(cat .kiro/specs/currentspec.md)/tasks.md" | awk '{print "Tasks completed: " $1}'

# Verify review.md exists and has verdict
test -f ".kiro/specs/$(cat .kiro/specs/currentspec.md)/review.md" && grep -i "verdict.*pass" ".kiro/specs/$(cat .kiro/specs/currentspec.md)/review.md" && echo "Review PASS" || echo "Review not found or FAIL"
```

### Phase 3: Fix Verification (if needed)

```bash
# Verify fix group exists in tasks.md
grep -c "## Fix Group" ".kiro/specs/$(cat .kiro/specs/currentspec.md)/tasks.md" || echo "No fix groups yet"
```

### Completion Verification (Gate 5)

```bash
# Verify all gates passed
test ! -f .kiro/specs/currentspec.md && echo "✓ currentspec.md deleted (cleanup done)" || echo "✗ currentspec.md still exists"
grep -c "verdict.*pass" ".kiro/specs/.../review.md" >/dev/null && echo "✓ General review PASS" || echo "✗ Review not PASS"
grep -c "verdict.*pass" ".kiro/specs/.../security-review.md" >/dev/null && echo "✓ Security review PASS" || echo "✗ Security review not PASS"
```

---

## Success Metrics

Track architect enforcement over time:

| Metric | Target | Impact |
|--------|--------|--------|
| **Specs completing in Phase 1 → Phase 2 transition** | 100% follow gate checklist | Prevents incomplete spec delegation |
| **Subagent context completeness** (context injected / spec size) | >90% | Reduces subagent tool calls 30-40% |
| **Review cycles per spec** | ≤2.0 (median) | Spec quality improves |
| **First-group PASS rate** | ≥70% | Spec quality sufficient for immediate delegation |
| **Security review completion rate** | 100% | Zero security surprises after deploy |
| **Specs reaching completion** | 95%+ | Execution discipline |
| **currentspec.md cleanup rate** | 100% | State management health |

---

## Integration with Other Rules

This enforcement doc works with:
- **orchestration-rules.md** — architect never writes code directly
- **spec-workflow.md** — full workflow definitions and templates
- **spec-versioning.md** — when to version a spec
- **stream-reliability.md** — long-running task handling (context: Phase 2 may take 15-30 min per group)

---

## Quick Reference: Gate Checklist Template

Copy and paste this into responses to verify gate readiness:

```
=== PHASE 1: PLAN GATE ===
- [ ] docs/tech.md updated with research (if SDK/framework)
- [ ] spec.md written at .kiro/specs/{slug}/spec.md
- [ ] currentspec.md contains exactly one line: {slug}
- [ ] tasks.md written with Group 1 → Group N
- [ ] All tasks have Accept, Verify, Constraints (where applicable)
- [ ] Final group includes documentation task
- [ ] Ready for Phase 2: YES/NO

=== PHASE 2: BUILD GATE ===
- [ ] currentspec.md read — slug matches active spec
- [ ] Context extracted from spec.md + tasks.md + relevant skills
- [ ] Subagents spawned with context-rich prompts
- [ ] Group {N} tasks delegated and marked [x] or [!]
- [ ] Tests passing
- [ ] Reviewer called — review.md verdict read
- [ ] Ready for next group or Gate 3: YES/NO

=== PHASE 3: FIX GATE (if needed) ===
- [ ] Fix group {N} created in tasks.md
- [ ] Fixes re-delegated to coder
- [ ] Review cycle {N} completed — verdict read
- [ ] Return to Phase 2 or proceed to Gate 4: YES/NO

=== GATE 4: SECURITY REVIEW ===
- [ ] General review PASS verified
- [ ] Security reviewer called — security-review.md verdict read
- [ ] Ready for docs or back to Phase 3: YES/NO

=== GATE 5: COMPLETION ===
- [ ] All groups PASS
- [ ] Zero criticals + zero warnings
- [ ] All tasks [x]
- [ ] currentspec.md deleted
- [ ] Spec complete: YES
```

---

**Date verified**: 2026-09-17  
**Architect Version Enforcement**: Mandatory (no exceptions)  
**Update Frequency**: Quarterly (or when workflow changes)
