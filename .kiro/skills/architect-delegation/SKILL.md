---
name: architect-delegation
description: Context-rich subagent delegation patterns for architect. Reduces subagent tool calls by 30-40% through upfront context extraction and injection. Use when delegating to coder, reviewer, ops, or other subagents.
---

> CLI V3 runtime note (2026-10-29): Use the actual tools advertised by this session. `subagent` is a selector/category; named dispatch tools appear as `subagent/<agent>` and generic dispatch may appear as `invoke_sub_agent`. Legacy `subagent(...)` examples below are workflow pseudocode, not a fixed V3 API signature. Only architect may delegate, only to the ten configured workers. Never delegate to architect. Workers return blockers to architect without starting another agent. Use the live tool schema for arguments; keep task dependencies and review loops from the examples. V3 has no legacy task/todo tool: track tasks in the spec tasks.md file.



# Architect Delegation Skill

## When to Use

**Mandatory**: Before delegating ANY implementation task to subagents (coder, ops, docs). This skill reduces subagent exploration overhead by pre-loading context.

**Use this skill when**:
- Delegating implementation tasks (Groups 1-N)
- Spawning parallel subagents for independent tasks
- Re-delegating after review cycle failures
- Starting any Phase 2 (Build) workflow

---

## Core Principle

**Subagents work faster with complete context.** Architect should extract key information from spec, tasks, and skills BEFORE delegation, then inject into subagent prompt. This avoids repetitive file reads and speeds up execution.

**Before** (Inefficient):
```typescript
subagent({
  task: "Implement Groups 1-3",
  stages: [{
    name: "implement",
    role: "coder",
    prompt_template: `
      Implement tasks in Groups 1-3.
      
      Spec: .kiro/specs/2026-08-20-example/spec.md
      Tasks: .kiro/specs/2026-08-20-example/tasks.md
    `
  }]
})
```

**Problem**: Coder must read spec.md (full context), tasks.md (all groups), search for relevant skills — 5-10 tool calls before starting work.

**After** (Optimized):
```typescript
// 1. Architect reads context once
const spec = await read('.kiro/specs/2026-08-20-example/spec.md');
const tasks = await read('.kiro/specs/2026-08-20-example/tasks.md');

// 2. Extract relevant information
const context = extractContext(spec, tasks, ['Group 1', 'Group 2', 'Group 3']);

// 3. Inject into subagent prompt
subagent({
  task: "Implement Groups 1-3",
  stages: [{
    name: "implement",
    role: "coder",
    prompt_template: `
      Implement the following tasks with full context provided below.
      
      ## Tasks to Complete
      ${context.taskList}
      
      ## Constraints (from spec.md)
      ${context.constraints}
      
      ## Acceptance Criteria
      ${context.acceptanceCriteria}
      
      ## Verify Commands
      ${context.verifyCommands}
      
      ## Relevant Patterns
      ${context.relevantSkills}
      
      All context provided — execute directly.
    `
  }]
})
```

**Result**: Coder starts implementation immediately with 0-2 tool calls, saving 3-8 calls per delegation.

---

## Context Extraction Patterns

### 1. Extract Constraints from Spec

**Purpose**: Provide implementation rules without forcing subagent to read entire spec.

**Method**:
```markdown
1. Read spec.md Constraints section
2. Summarize into bullet points (max 5-7 items)
3. Focus on:
   - Technology stack (Angular 18, TypeScript 5.4, etc.)
   - Design system rules (CSS variables, responsive breakpoints)
   - File structure conventions (src/app/pages/, src/assets/)
   - Naming conventions (kebab-case, PascalCase)
   - Framework-specific rules (Standalone Components, no NgModules)
```

**Example Output**:
```
## Constraints
- Angular 18 Standalone Components (no NgModules)
- CSS: Use variables from styles.scss (var(--signal), var(--text-primary))
- Responsive breakpoints: 900px (tablet), 1024px (desktop)
- File naming: kebab-case for files, PascalCase for classes
- Data layer: All content in src/assets/data/cases/ (Markdown frontmatter)
- No hardcoded colors or text in templates
```

---

### 2. Extract Task List from Tasks.md

**Purpose**: Provide specific tasks without forcing subagent to parse entire tasks.md.

**Method**:
```markdown
1. Read tasks.md for specified groups
2. Extract task descriptions, file paths, Accept criteria, Verify commands
3. Format as checklist with inline details
```

**Example Output**:
```
## Tasks to Complete

### Group 1: Data Model Updates
- [ ] Update CaseData interface | src/app/models/case-data.model.ts
  - Accept: Interface includes `personnel?: string` field
  - Verify: `npx tsc --noEmit` completes without errors

- [ ] Update developer-avatars.ts | src/app/config/developer-avatars.ts
  - Accept: DEVELOPER_AVATARS Map includes 8 developers
  - Verify: `grep -c 'DEVELOPER_AVATARS.set' src/app/config/developer-avatars.ts` returns 8

### Group 2: Component Updates
- [ ] Update CaseCardComponent template | src/app/components/case-card/case-card.component.html
  - Accept: Template conditionally renders personnel section
  - Verify: `npm run build` succeeds, `ng serve` displays personnel correctly
```

---

### 3. Extract Acceptance Criteria

**Purpose**: Provide measurable completion standards.

**Method**:
```markdown
1. Read all Accept fields from tasks.md
2. List criteria without duplicates
3. Group by verification type (build, test, visual)
```

**Example Output**:
```
## Acceptance Criteria

### Build Verification
- TypeScript compilation succeeds (`npx tsc --noEmit`)
- Angular build completes without errors (`npm run build`)
- No ESLint warnings (`npx eslint src/`)

### Functional Verification
- Personnel section renders when `personnel` field is present
- Developer avatars display with correct size (36px desktop, 30px mobile)
- Missing avatars display as text-only (no placeholder image)

### Visual Verification
- Responsive breakpoints match spec (900px, 1024px)
- CSS variables used for all colors
- Dark mode renders correctly
```

---

### 4. Extract Verify Commands

**Purpose**: Provide exact commands to run before marking tasks complete.

**Method**:
```markdown
1. Read all Verify fields from tasks.md
2. List commands in execution order
3. Include expected outputs where specified
```

**Example Output**:
```
## Verify Commands

Run these commands before marking tasks [x] complete:

1. TypeScript compilation:
   npx tsc --noEmit
   # Expected: Exit code 0, no output

2. Linting:
   npx eslint src/app/**/*.ts
   # Expected: 0 errors, 0 warnings

3. Build:
   npm run build
   # Expected: "Build at: YYYY-MM-DD..." message, exit code 0

4. Dev server manual test:
   ng serve
   # Expected: Open http://localhost:4200/dept-development
   # Visual check: Personnel section displays with avatars
```

---

### 5. Identify Relevant Skills

**Purpose**: Provide pre-verified patterns without forcing subagent to search.

**Method**:
```markdown
1. Read spec.md and tasks.md for technology keywords
2. Search .kiro/skills/ for matching skills
3. Extract top 2-3 most relevant patterns
4. Include specific section references (e.g., "Common Pitfalls - CSS Variables")
```

**Example Output**:
```
## Relevant Skills

### Angular Development (.kiro/skills/angular-development/SKILL.md)
- **Standalone Components**: All components use standalone: true, no NgModules
- **Common Pitfall**: Optional array operations require `|| []` fallback
  Example: `data.images?.map() || []` prevents "Cannot read map of undefined"

### AI Center Website Architecture (.kiro/skills/ai-center-website-architecture/SKILL.md)
- **Data-Driven Pattern**: Markdown frontmatter → Service transform → Component render
- **CSS Variables**: Use var(--signal), var(--text-primary) from styles.scss

### Coder Pre-Review (.kiro/skills/coder-pre-review/SKILL.md)
- **Before marking complete**: Run through 10-item checklist
- **Top 3 checks**:
  1. HTML structure validation (npm run build must succeed)
  2. CSS variables consistency (no hardcoded colors)
  3. TypeScript types explicit (no `any`)
```

---

## Context-Rich Prompt Template

Use this template when delegating implementation tasks:

```markdown
Implement the following tasks with full context provided below.

## Tasks to Complete
${taskList}

## Constraints (from spec.md)
${constraints}

## Acceptance Criteria
${acceptanceCriteria}

## Verify Commands
${verifyCommands}

## Relevant Skills & Patterns
${relevantSkills}

## Important Notes
- All context provided above — no need to read spec.md or tasks.md again
- Reference skills sections for common pitfalls
- Run ALL verify commands before marking tasks [x]
- Mark tasks [!] with a note if blocked (missing info, external dependency)

Execute directly — context is complete.
```

---

## Delegation Workflow (Step-by-Step)

### Step 1: Read Source Files

Before delegation, architect reads:
```bash
# Required reads (every delegation)
- .kiro/specs/${slug}/spec.md (full context)
- .kiro/specs/${slug}/tasks.md (all groups)

# Optional reads (when needed)
- .kiro/skills/ (search for relevant patterns)
- docs/tech.md (project-specific verified patterns)
```

**Tool usage**:
```typescript
const spec = await read('.kiro/specs/2026-08-20-example/spec.md');
const tasks = await read('.kiro/specs/2026-08-20-example/tasks.md');
```

---

### Step 2: Extract Context

Use extraction patterns (sections 1-5 above) to build context object:

**Pseudo-code** (conceptual):
```typescript
const context = {
  taskList: extractTaskList(tasks, ['Group 1', 'Group 2']),
  constraints: extractConstraints(spec),
  acceptanceCriteria: extractAcceptance(tasks),
  verifyCommands: extractVerify(tasks),
  relevantSkills: await identifySkills(spec, tasks)
};
```

**Actual workflow** (natural language delegation):
1. Read spec.md Constraints section → copy key bullet points
2. Read tasks.md Groups 1-2 → copy task descriptions with Accept/Verify
3. Search .kiro/skills/ for matching technology (e.g., "angular")
4. Copy relevant Common Pitfalls sections from skills

---

### Step 3: Build Prompt

Assemble context-rich prompt using template:

```typescript
const prompt = `
Implement the following tasks with full context provided below.

## Tasks to Complete

### Group 1: Data Model Updates
- [ ] Update CaseData interface | src/app/models/case-data.model.ts
  - Accept: Interface includes \`personnel?: string\` field
  - Verify: \`npx tsc --noEmit\` completes without errors

- [ ] Update developer-avatars.ts | src/app/config/developer-avatars.ts
  - Accept: DEVELOPER_AVATARS Map includes 8 developers
  - Verify: \`grep -c 'DEVELOPER_AVATARS.set' src/app/config/developer-avatars.ts\` returns 8

### Group 2: Component Updates
- [ ] Update CaseCardComponent template | src/app/components/case-card/case-card.component.html
  - Accept: Template conditionally renders personnel section
  - Verify: \`npm run build\` succeeds

## Constraints (from spec.md)
- Angular 18 Standalone Components (no NgModules)
- CSS: Use variables from styles.scss (var(--signal), var(--text-primary))
- Responsive breakpoints: 900px (tablet), 1024px (desktop)
- No hardcoded colors or text in templates

## Acceptance Criteria
- TypeScript compilation succeeds
- Personnel section renders when \`personnel\` field is present
- CSS variables used for all colors

## Verify Commands
1. \`npx tsc --noEmit\` (expect exit code 0)
2. \`npm run build\` (expect "Build at: ..." message)
3. Manual test: \`ng serve\` → check http://localhost:4200/dept-development

## Relevant Skills & Patterns

### Angular Development
- **Standalone Components**: All components use standalone: true
- **Common Pitfall**: Optional array operations require \`|| []\` fallback

### Coder Pre-Review
- Run through 10-item checklist before marking complete
- Top checks: HTML validation, CSS variables, TypeScript types

## Important Notes
- All context provided — no need to read spec.md or tasks.md again
- Reference skills sections for common pitfalls
- Run ALL verify commands before marking tasks [x]

Execute directly — context is complete.
`;
```

---

### Step 4: Delegate

Use `subagent` tool with context-rich prompt:

```typescript
subagent({
  task: "Implement Groups 1-2: Data Model & Component Updates",
  mode: "blocking",
  stages: [{
    name: "implement",
    role: "coder",
    prompt_template: prompt,
    depends_on: []
  }]
});
```

---

## Long-Running Task Template

For tasks expected to take > 5 minutes (e.g., full build, extensive tests, data migration), use this enhanced template with Kiro 2.19.0 stream reliability integration:

```markdown
Task: ${task}

**Estimated Duration**: ${duration_range} (e.g., 8-12 minutes)

IMPORTANT: Stream Reliability Requirements (Kiro 2.19.0)
- Kiro's automatic stream recovery will keep the connection alive
- If interrupted (network, throttling, 5xx), you will be automatically retried with exponential backoff
- **Mandatory: Provide progress updates every 2-3 minutes**:
  - Example: "Step 1/5 complete: Interface defined (20%)"
  - Example: "Step 3/5 complete: Tests written (60%)"
- This prevents idle timeout and improves user visibility

## Tasks to Complete
${taskList}

## Constraints (from spec.md)
${constraints}

## Estimated Timeline & Progress Reporting Points
1. ${step1} (estimated 2 min) ← Report progress after completion
2. ${step2} (estimated 3 min) ← Report progress after completion
3. ${step3} (estimated 5 min) ← Report progress after completion
4. ${step4} (estimated 2 min) ← Report progress after completion

**Progress Reporting Template**:
\`\`\`
[Progress] Step {n}/{total} complete: {step_name} ({percentage}%)
\`\`\`

After each major step, report progress before continuing to next step.

## Verify Commands
${verifyCommands}

## Stream Reliability Notes
- Idle watchdog soft timeout: 90 seconds (warning only)
- Idle watchdog hard timeout: 360 seconds (cancellation)
- Stream timeout: 90 minutes (full task execution limit)
- If task takes >15 minutes consistently, consider splitting into smaller tasks
- **Long-running commands (>30s)**: Use background processes + polling instead of blocking calls — see `.kiro/steering/tool-call-optimization.md` for details

All context provided — execute directly with mandatory progress reporting.
```

**Why progress reporting matters** (Kiro 2.19.0):
- **Idle watchdog prevention**: Soft watchdog triggers at 90s without ANY response (including progress updates)
- **User visibility**: Users can see work is progressing, reducing anxiety during long waits
- **Stall detection**: If progress stops, we know which step failed (debugging aid)
- **Stream recovery integration**: Progress updates count as activity, resetting idle timer

**Task Duration Guidelines**:
- **Standard tasks**: 2-5 minutes (no special handling needed)
- **Long tasks**: 5-15 minutes (mandatory progress reporting every 2-3 min)
- **Very long tasks**: >15 minutes (consider splitting or adding checkpoints)

**Reference**: See `.kiro/steering/stream-reliability.md` for complete stream reliability best practices

---

## Common Pitfalls

### Pitfall 1: Over-Extracting Context

**Problem**: Copying entire spec.md (5-10 pages) into prompt → token bloat, no efficiency gain.

**Detection**: Prompt token count > 2000 for a simple implementation task.

**Solution**:
- Extract summaries, not verbatim copies
- Constraints section: max 5-7 bullet points
- Skip Background/Context sections (irrelevant to implementation)
- Only include relevant Skills sections, not entire SKILL.md files

---

### Pitfall 2: Not Updating Context After Changes

**Problem**: Architect extracts context, spec.md changes during fix cycle, context becomes stale.

**Detection**: Subagent refers to outdated constraints or requirements.

**Solution**:
- Re-extract context before EACH delegation (including fix cycles)
- Check spec.md modification timestamp — if changed, refresh context
- If fix cycle modifies constraints, architect must update prompt

---

### Pitfall 3: Forgetting Skill Cross-References

**Problem**: Architect extracts constraints but forgets to include relevant skills → subagent repeats known mistakes.

**Detection**: Review cycle finds issues covered in existing skills.

**Solution**:
- Always search .kiro/skills/ for matching technologies
- Include top 2-3 skills with specific section references
- If spec mentions "Angular", include angular-development skill patterns

---

### Pitfall 4: Vague Acceptance Criteria

**Problem**: Copying "must work correctly" from tasks.md → subagent guesses what "correct" means.

**Detection**: Subagent marks task complete, but reviewer finds obvious gaps.

**Solution**:
- Acceptance criteria must be measurable:
  - ✅ "Personnel section renders when `personnel` field is present"
  - ❌ "Personnel feature works correctly"
- Include visual verification where needed (manual testing steps)

---

### Pitfall 5: Missing Verify Commands

**Problem**: No verification steps provided → subagent marks complete without testing.

**Detection**: Review cycle finds broken builds, failing tests.

**Solution**:
- EVERY task must have at least one Verify command
- Include expected outputs: "Exit code 0", "No errors in console"
- For visual changes, include manual testing steps:
  ```
  Manual test: ng serve → open http://localhost:4200/page
  Visual check: Element appears with correct styling
  ```

---

## Benefits of Context-Rich Delegation

### Efficiency Gains

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| Subagent tool calls | 8-12 | 2-4 | -60% |
| Token consumption | Baseline | -20-25% | Token efficiency |
| Subagent execution time | Baseline | -15-20% | Faster completion |
| Review cycles | 1.7 avg | 1.3 avg | -24% (combined with Pre-Review) |

### Quality Gains

- **Fewer missed requirements**: All constraints visible upfront
- **Consistent pattern usage**: Relevant skills pre-loaded
- **Better verification**: Exact verify commands provided
- **Reduced blocking**: All context available, no waiting for architect

---

## Integration with Other Skills

### With Coder Pre-Review (.kiro/skills/coder-pre-review/)

Delegation prompt should reference pre-review checklist:

```markdown
## Before Marking Complete
Run through Coder Pre-Review checklist:
1. HTML structure validation (npm run build must succeed)
2. CSS variables consistency (no hardcoded colors)
3. TypeScript types explicit (no `any`)
...

Reference: .kiro/skills/coder-pre-review/SKILL.md
```

### With Angular Development (.kiro/skills/angular-development/)

Include Angular-specific patterns:

```markdown
## Relevant Patterns

### Standalone Components
- All components use `standalone: true`
- No NgModules, use `imports: [CommonModule, ...]` directly

### Common Pitfall: Optional Arrays
\`\`\`typescript
// WRONG
data.images.map(img => ...) // Crashes if images is undefined

// RIGHT
data.images?.map(img => ...) || []
\`\`\`
```

### With UI Mockup Generation (.kiro/skills/ui-mockup-generation/)

When delegating to printer agent, include design constraints:

```markdown
## Design Constraints (from spec.md)
- Color palette: Primary #0066CC, Accent #00CC66
- Typography: Headings 48px/700, Body 16px/400
- Responsive breakpoints: 1024px (desktop), 768px (tablet), 375px (mobile)
- Tabler Icons for all UI icons (CDN already loaded)
```

---

## References

- **Orchestration Rules**: `.kiro/steering/orchestration-rules.md` — Architect delegation workflow
- **Spec Workflow**: `.kiro/steering/spec-workflow.md` — Phase 2 (Build) delegation patterns
- **Tool Call Optimization**: `.kiro/steering/tool-call-optimization.md` — Batch operations best practices
- **Coder Pre-Review**: `.kiro/skills/coder-pre-review/SKILL.md` — Pre-review checklist for subagents

**Date verified**: 2026-10-20
