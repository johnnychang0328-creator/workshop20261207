---
inclusion: always
---

# Spec-Driven Workflow

## When to Create a Spec

Create a spec before any non-trivial work — if it touches multiple files, involves architectural choices, or will be delegated to subagents.

## Directory Structure

```
.kiro/specs/currentspec.md  # Tracks current spec slug in use
.kiro/specs/YYYY-MM-DD-<slug>/
  spec.md        # Design decisions, requirements, constraints
  tasks.md       # Parallelized task list for execution
  review.md      # Reviewer findings per cycle
  security-review.md  # Security reviewer findings per cycle
  decisions.md   # Mid-flight decision log
  prd/           # Product requirements documents (when work involves product roadmap decisions)
    <descriptive-title>.md

issues/YYYY-MM-DD-<slug>/
  report.md      # Problem description, reproduction steps, impact, investigation
  summary.md     # Root cause, fix applied, prevention, status
```

Use a date-prefixed kebab-case slug for spec and issue folders. The date is the creation date in `YYYY-MM-DD` format, followed by a short descriptive slug (e.g., `2026-03-04-auth-api`, `2026-02-27-vpc-redesign`). This ensures chronological ordering when listing directories.

## Current Spec Tracking (`currentspec.md`)

`currentspec.md` contains a single line: the slug of the active spec. This is the source of truth for which spec is in progress.

```markdown
2026-03-04-auth-api
```

**Rules:**
- **Write** when creating a new spec (Phase 1, step 2) — set to the new slug
- **Read** at the start of any workflow phase to resolve the active spec path (`specs/<slug>/`)
- **Clear** (delete the file) when the spec is complete (all groups pass review)
- Only one spec is active at a time. Starting a new spec overwrites the previous slug.

## Spec Format (`spec.md`)

```markdown
# <Title>

## Context
Why this work exists. Link to issues, conversations, or prior decisions.

## Decision
What we're doing and why. Include alternatives considered and why they were rejected.

## Constraints
- Budget, timeline, team, technical limitations
- Non-functional requirements (performance, security, compliance)

## Design
Technical approach — interfaces, data models, flows, diagrams as needed.

## Risks
Known unknowns and mitigation strategies.
```

## Task Format (`tasks.md`)

Tasks are organized into parallel groups. All tasks within a group can be executed simultaneously by independent subagents. Groups execute sequentially — group 2 starts only after group 1 is complete.

```markdown
# Tasks: <Title>

Spec: `specs/<slug>/spec.md`

## Group 1: <description>
- [ ] Task description | `path/to/relevant/files`
  - **Packages**: exact package names and versions (e.g., `strands-agents==0.1.x`, not `strands`)
  - **Accept**: measurable completion criteria
  - **Verify**: command(s) the subagent must run before marking complete
  - **Constraints**: explicit "do not" rules or known gotchas

## Group 2: <description>
- [ ] Task description | `path/to/relevant/files`
  - **Accept**: measurable completion criteria
  - **Verify**: command(s) the subagent must run before marking complete
```

### Task Rules

- Each task MUST be self-contained — a subagent should be able to complete it with no knowledge of sibling tasks in the same group
- Each task specifies relevant file paths and clear acceptance criteria
- Every task MUST include an **Accept** field with measurable criteria and a **Verify** field with at least one command to run
- Include **Packages** with exact PyPI/npm names and version constraints when the task involves dependencies
- Include **Constraints** to call out known naming gotchas, common mistakes, or explicit "do not" rules
- Subagents mark tasks `[x]` when complete — only after verification passes
- If a task is blocked or fails, mark it `[!]` and add a note below it
- Keep tasks small enough that one subagent can finish in a single session

### Special Task Template: UI Design

When delegating to `printer` agent for UI design work, use this standardized template:

```markdown
## Group 1: UI Design & Mockup Generation
- [ ] Generate UI design prototypes for {feature_name} | `examples/designs/{category}/{date}/`
  - **Accept**: 
    - examples/designs/{category}/{date}/ folder contains all required prototypes and design documentation
    - {concept_count} HTML concept prototypes (each >200 lines, self-contained with embedded CSS)
    - design-notes.md (>100 lines, includes design decisions and accessibility checks)
    - All prototypes support light/dark theme switching (data-theme="light|dark")
    - All prototypes use realistic content (no Lorem Ipsum placeholder text)
  - **Verify**: 
    - `ls examples/designs/{category}/{date}/*.html 2>/dev/null | wc -l` returns {concept_count}
    - `wc -l examples/designs/{category}/{date}/concept-a-light.html` returns >200
    - `test -f examples/designs/{category}/{date}/design-notes.md && echo "PASS" || echo "FAIL"`
    - `grep -c "無障礙性檢查\|Accessibility" examples/designs/{category}/{date}/design-notes.md` ≥1
    - `grep -c "data-theme" examples/designs/{category}/{date}/concept-a-light.html` ≥1
    - `grep -c "var(--" examples/designs/{category}/{date}/concept-a-light.html` ≥5 (CSS variables used)
  - **Constraints**: 
    - Printer MUST execute Self-Verification commands (see `.kiro/prompts/agents/printer.md`) before reporting completion
    - If any verification fails, report partial completion with specific failures (do NOT claim full completion)
    - Use CSS variables (e.g., `var(--signal)`, `var(--text-primary)`) for colors, NOT hardcoded hex values
    - Include Tabler Icons CDN (`https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/2.47.0/iconfont/tabler-icons.min.css`) if icons are required
    - All mockups must show realistic content that reflects actual use cases
    - Each concept should explore a distinct visual direction (avoid variations of the same theme)
  - **Design Requirements** (from spec.md):
    - {specific_design_goals} — copy from spec.md Design section
    - {color_palette_requirements} — e.g., "Use warm tones, avoid tech-heavy blues"
    - {accessibility_requirements} — e.g., "WCAG AA contrast ratios (4.5:1 text, 3:1 UI)"
    - {responsive_breakpoints} — e.g., "Desktop (1024px+), Mobile (375px)"
```

**Example Usage**:

```markdown
## Group 1: UI Design & Mockup Generation
- [ ] Generate UI design prototypes for Hero section redesign | `.kiro/specs/2026-09-15-hero-redesign/designs/`
  - **Accept**: 
    - designs/ folder contains all required prototypes and design documentation
    - 3 HTML concept prototypes (each >200 lines)
    - design-notes.md (>100 lines)
    - All prototypes support data-theme="light|dark"
  - **Verify**: 
    - `ls designs/concepts/*.html | wc -l` returns 3
    - `wc -l designs/concepts/concept-a.html` >200
    - `test -f designs/design-notes.md`
    - `grep -c "無障礙性檢查" designs/design-notes.md` ≥1
    - `grep -c "data-theme" designs/concepts/concept-a.html` ≥1
    - `grep -c "var(--" designs/concepts/concept-a.html` ≥5
  - **Constraints**: 
    - Printer MUST run Self-Verification before reporting completion
    - Use CSS variables for colors
    - Include Tabler Icons CDN
    - No Lorem Ipsum text
  - **Design Requirements**:
    - Reduce "AI feel", enhance medical professionalism
    - Use warm color palette (avoid tech-heavy purple/blue gradients)
    - WCAG AA contrast (4.5:1 text minimum)
    - Responsive: Desktop (1024px+), Mobile (375px)
```

**When to use this template**:
- Spec includes UI/UX requirements or visual design goals
- User has requested visual mockups or design exploration
- Implementation requires precise layout, color, and typography specifications

**When NOT to use this template**:
- Backend-only tasks (APIs, services, databases)
- Data model changes (interfaces, types)
- Bug fixes without visual design changes
- Infrastructure/DevOps tasks

### Group Ordering

The default task group ordering is:

1. Research group (mandatory Group 1)
2. Implementation groups (one or more)
3. **Review gate** — all implementation groups must pass review before proceeding
4. Documentation group (mandatory final group)

**Deploys are out-of-band by default.** Most projects deploy via a CI/CD pipeline that runs after the spec is merged — the pipeline is not part of the spec's task list, and the spec finishes at the documentation group.

**In-spec deploy groups are the exception, not the rule.** Only include a deploy group when the spec itself must perform a deploy to be considered done — e.g., bootstrapping new infrastructure before a pipeline exists, or one-off migrations that don't fit the pipeline. A deploy group is any group whose tasks include `deploy.sh`, `cdk deploy`, infrastructure provisioning, or production-affecting operations.

When a spec does include an in-spec deploy group, the ordering is:

1. Research group
2. Implementation groups
3. **Review gate** — must issue PASS before deploy runs
4. Deploy/verification group
5. Documentation group (still the final group)

Documentation is always the final group regardless of whether a deploy group is present.

### Verification Requirements by Technology

**Verify** commands must actually validate the output, not just check that files parse or import:

| Technology | Weak (don't use) | Strong (use this) |
|-----------|-------------------|-------------------|
| CDK | `python3 -c "from stack import MyStack"` | `cdk synth StackName 2>&1` |
| CloudFormation | `cat template.yaml` | `aws cloudformation validate-template --template-body file://template.yaml` |
| Terraform | `terraform fmt` | `terraform validate` |
| Docker | `cat Dockerfile` | `docker build --check .` |
| Python | `python3 -c "import module"` | `python3 -m pytest tests/ -v` |
| TypeScript | `cat src/index.ts` | `npx tsc --noEmit` |
| Angular (with linting) | `ng build` | `npm run lint && npm run lint:styles && ng build` |

Import checks only prove a file parses — they do NOT validate that constructs, resources, or configurations are correct. Always use the tool's own validation command.

### Dependency Research

Every spec that introduces or relies on SDK/framework APIs MUST include a research step before implementation tasks.

**Group 1 must include a documentation research task** that:
1. Looks up current API docs for each key dependency (AWS docs, Context7, official docs)
2. Verifies constructor signatures, handler conventions, and import paths
3. Writes findings to the project's `docs/tech.md`
4. Implementation tasks in later groups reference `docs/tech.md` — not assumed APIs

**Mandatory Group 1 task template:**

```markdown
- [ ] Research and document SDK/framework APIs | `docs/tech.md`
  - **Accept**: `docs/tech.md` contains verified import paths, constructor signatures, and usage patterns for all key dependencies in this spec
  - **Verify**: Each documented pattern has a source citation (doc URL or `inspect.signature()` output)
  - **Constraints**: Implementation tasks MUST reference `docs/tech.md` — do not write code against unverified APIs
```

**Additional requirements for alpha/preview packages:**
- Pin exact versions in the spec (no ranges)
- Run `inspect.signature()` or equivalent to verify actual API surface
- Flag in spec Constraints section which deps are alpha vs stable

### Mandatory Review Gate

Every spec MUST include a review gate after all implementation groups complete. The orchestrator delegates to the `reviewer` subagent to inspect all implementation work.

- **Default (no in-spec deploy group):** the review gate is the second-to-last group, immediately before documentation.
- **Spec includes an in-spec deploy group (rare — see Group Ordering):** the review gate runs before deploy (research → implementation → review gate → deploy → documentation).

**Mandatory review gate task template:**

```markdown
## Group N: Review gate
- [ ] Code review of all implementation groups | `.kiro/specs/<slug>/review.md`
  - **Accept**: Reviewer has written findings to `review.md` with verdict PASS. Zero critical findings, zero warnings.
  - **Verify**: `grep -i 'verdict.*pass' .kiro/specs/<slug>/review.md`
  - **Constraints**: 
    - Do NOT proceed to the next group until this passes
    - Maximum 3 review cycles allowed per group
    - If verdict FAIL after Cycle 3, generate escalation summary before stopping
    - Escalation summary format (append to review.md):
      ```markdown
      ## Escalation Summary (Cycle 3 FAIL)
      
      **Unresolved Critical/Warning Issues**:
      - [Issue 1]: Description and recommended action
      - [Issue 2]: Description and recommended action
      
      **Pattern Analysis**: Root cause of persistent failures across cycles
      
      **Stream Reliability Diagnostics (Kiro 2.19.0)**:
      - Stream retries during this spec: {count} (target: <5% of API calls)
      - Idle watchdog soft triggers: {count} (target: <10% of specs)
      - Idle watchdog hard cancellations: {count} (target: 0)
      - Total execution time: {duration} (limit: 90 minutes)
      
      **Stream Diagnosis**:
      - [ ] ✅ Normal (retries <2, no hard cancellations)
      - [ ] ⚠️ Possible task bottleneck (hard cancellation occurred)
      - [ ] ⚠️ Network instability (retries >5)
      - [ ] ⚠️ Task design issue (execution time >30 minutes)
      
      **Recommended Actions**:
      1. [Action for architect/user - address unresolved issues]
      2. [If stream issues detected] Consider splitting long-running tasks
      3. [If network issues] Verify network stability, retry after resolution
      
      **Next Steps**: Awaiting user decision — proceed with fixes, rollback spec, or escalate.
      
      **Reference**: See `.kiro/steering/stream-reliability.md` for task design best practices
      ```
    - Architect is responsible for reviewing escalation summary and deciding next action
```

### Mandatory Final Group: Documentation Update

The last group in every `tasks.md` MUST include a documentation update task. Documentation written against finished, reviewed code is accurate documentation. Delegate this task to the `docs` subagent.

**Mandatory final group task template:**

```markdown
## Group N: Documentation update
- [ ] Update documentation for spec changes | `README.md`, `docs/`
  - **Accept**: README and relevant docs reflect all changes made in this spec — no stale references, no missing features
  - **Verify**: `grep -r 'TODO\|FIXME\|PLACEHOLDER' README.md docs/ || true` returns no spec-related placeholders
  - **Constraints**: Do not document features that were descoped or marked `[!]` in earlier groups

- [ ] Document issues with lessons learned (if applicable) | `issues/`
  - **Accept**: If review cycles found critical/warning issues requiring fixes, those issues have summary.md with Lessons Learned (if pattern is worth preventing)
  - **Verify**: Check that issue summaries created during this spec include Lessons Learned when appropriate
  - **Constraints**: 
    - Not every bug needs Lessons Learned — only patterns worth system-wide prevention
    - Include Knowledge Base Updates checklist if Lessons Learned exist
    - Architect will delegate KB updates to knowledge-curator agent when checklist is present
```

What to update (check each):
- **README.md** — if user-facing behavior, CLI commands, config, dependencies, or folder structure changed
- **Architecture docs** — if services, data flows, or integration patterns changed
- **Inline docstrings** — if public function/class signatures changed
- **Runbooks** — if operational procedures or deployment steps changed

### Parallelization Guidelines

When structuring groups, maximize parallelism:
- **Test skeletons go in early groups** — define expected behavior before implementation
- Implementation tasks reference the tests they must make pass
- Tasks with no shared file writes go in the same group
- Tasks that produce outputs consumed by later tasks go in earlier groups
- Infrastructure before application code
- Shared libraries/interfaces before consumers
- Tests can often parallel with implementation if interfaces are defined first

## Review Format (`review.md`)

The reviewer writes findings here. Each review cycle gets its own section.

```markdown
# Review: <Title>

## Cycle 1 — <date>
Reviewing: Group 1 tasks

### Critical
- [file:line] Description of issue and recommended fix

### Warning
- [file:line] Description of issue and recommended fix

### Suggestion
- [file:line] Description of improvement

### Tests
- [ ] All tests passing
- [ ] Test coverage adequate for changes

### Dependencies & Skills
- [ ] Dependency versions pinned (no ^ or >=)
- [ ] Dependencies released ≥7 days ago
- [ ] Skills referenced are up-to-date (verified within 180 days)
- [ ] No deprecated APIs used

### Verdict: PASS | FAIL
```

Verdict is **FAIL** if any Critical or Warning findings exist, or tests are not passing. Otherwise **PASS**.

## Security Review Format (`security-review.md`)

The security reviewer writes findings here. The security review happens after the general review passes. Each cycle gets its own section.

```markdown
# Security Review: <Title>

## Cycle 1 — <date>
Reviewing: Groups 1-N

### Critical
- [file:line] Description of vulnerability and remediation

### Warning
- [file:line] Description of risk and recommended mitigation

### Suggestion
- [file:line] Description of hardening opportunity

### Verdict: PASS | FAIL
```

Verdict is **FAIL** if any Critical or Warning security findings exist. Otherwise **PASS**.

## Decisions Log (`decisions.md`)

Records decisions made during implementation that aren't significant enough for the spec but need to be tracked. Prevents the same question from being re-asked across cycles.

```markdown
# Decisions: <Title>

## <date> — <short description>
**Context**: What prompted the decision
**Decision**: What was decided
**Rationale**: Why
```

## Product Requirements Document (`prd.md`)

Create a PRD when the work involves a product roadmap decision — new features, feature changes, deprecations, or anything that affects what the product does for users. Not needed for purely technical/infrastructure work with no user-facing impact.

- **Location**: `prd/<descriptive-title>.md` within the spec folder
- **File naming**: Use a descriptive kebab-case title (e.g., `prd/user-auth-sso-support.md`)

```markdown
# PRD: <Title>

## Problem Statement
What user problem or opportunity this addresses.

## Goals
- Measurable outcomes this work should achieve

## Non-Goals
- What this work explicitly does NOT cover

## User Stories
- As a [persona], I want [action] so that [outcome]

## Requirements
### Must Have
- [requirement]

### Should Have
- [requirement]

### Won't Have (this iteration)
- [requirement]

## Success Metrics
How we measure whether this achieved its goals.

## Open Questions
Unresolved product decisions that need stakeholder input.
```

## Issues (`issues/`)

Issues track bugs, problems, and investigations. They live at the project root in `issues/YYYY-MM-DD-<slug>/`.

### Issue Report (`report.md`)

```markdown
# Issue: <Title>

## Summary
One-line description of the problem.

## Impact
Who/what is affected and severity.

## Reproduction
Steps to reproduce, environment details, relevant logs.

## Investigation
What was checked, what was ruled out, root cause analysis.
```

### Issue Summary (`summary.md`)

Written after the issue is resolved.

```markdown
# Resolution: <Title>

## Root Cause
What caused the issue.

## Fix Applied
What was changed and where.

## Prevention
What prevents recurrence (tests, monitoring, guardrails).

## Status
RESOLVED | MITIGATED | WONT_FIX
```

## Development Loop

### Phase 1: Plan
1. **Research** — gather context, explore codebase, check docs
2. **SDK/Framework research** — for each dependency, look up current API docs using AWS documentation search and Context7. Write verified patterns, import paths, and constructor signatures to the project's `docs/tech.md`
3. **Spec** — write `spec.md` with decisions and design (reference `docs/tech.md` for API contracts), then write the slug to `.kiro/specs/currentspec.md`
4. **UI Design (if applicable)** — if spec includes UI/UX requirements, delegate to `printer` agent to generate visual mockups
   - printer reads UI requirements and constraints from `spec.md`
   - printer generates `designs/` folder with mockups (desktop + mobile), design-notes.md, and flow diagrams
   - architect reviews mockups, requests refinements if needed (max 2 iterations)
   - mockups finalized before task planning
   - Skip this step if spec has no UI requirements
5. **Plan** — create `tasks.md` with parallelized groups

### Phase 2: Build (per group)
1. **Read `.kiro/specs/currentspec.md`** to resolve the active spec slug and path
2. **Delegate via `/spawn`** — use `/spawn` to launch group tasks to `coder` and/or `ops` agents in parallel. Each spawned agent runs independently with its own context.
3. **Verify completion** — confirm all tasks in the group are `[x]`
4. **Run tests** — execute the test suite, confirm all tests pass
5. **Review (mandatory gate)** — delegate to `reviewer`, who writes findings to `review.md`. Do NOT proceed to the next group until the review verdict is PASS. This step is not optional — skipping review is a workflow violation.
6. **Security review (mandatory gate)** — after the general review passes, delegate to `security-reviewer`, who writes findings to `security-review.md`. Do NOT proceed until both reviews pass.

> ⚠️ **ANTI-PATTERN — DO NOT PARALLELIZE REVIEW GATES**
>
> Review (step 5), security review (step 6), and documentation are SEQUENTIAL gates, not parallel tasks.
> The correct order is: review → wait for PASS → security review → wait for PASS → next group.
> NEVER launch review, security-review, and documentation subagents simultaneously.
> This is the most common workflow violation. Speed does not justify skipping gates.

### Phase 3: Fix (if needed)
1. **Read `.kiro/specs/currentspec.md`** to resolve the active spec
2. **Evaluate reviews** — read `review.md` and `security-review.md` for the current cycle
3. **If FAIL** — create fix tasks as a new group in `tasks.md` (e.g., `## Fix Group 1: Address review cycle 1`), then go to step 1 of Phase 2
4. **If PASS** — proceed to next group (back to Phase 2 step 1) or finish
5. **On completion** (all groups pass) — delete `.kiro/specs/currentspec.md`

### Completion Criteria

The loop stops when ALL of the following are true:
- **Zero critical findings** in the latest review cycle
- **Zero warnings** in the latest review cycle
- **Zero critical findings** in the latest security review cycle
- **Zero warnings** in the latest security review cycle
- **All tests passing**
- **All tasks marked `[x]`**

Suggestions do NOT block completion — log them for future improvement.

### Loop Safeguards
- Maximum 3 review cycles per group. If still failing after 3, escalate to the user with a summary of unresolved criticals.
- Log each decision made during fixes in `decisions.md` to prevent re-litigation.
