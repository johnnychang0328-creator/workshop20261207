---
inclusion: always
date_verified: 2026-10-20
---

# Tool Call Optimization

## Principle

Optimize tool call patterns for efficiency, cost, and speed. Batch operations reduce latency, minimize API costs, and accelerate task completion.

## Core Best Practices

### 1. Batch Operations

**Inefficient**:
```
- read file A
- write file A
- read file B
- write file B
- read file C
- write file C
```
6 sequential calls, higher latency

**Efficient**:
```
- read multiple files in one call (using operations array)
- make all modifications
- write files (batch when possible)
```
2-3 calls, lower cost, faster completion

### 2. Strategic Verification

**Inefficient**:
```
- write code
- run tests
- fix issue
- run tests again
- fix another issue
- run tests again
```
Multiple test runs, slow feedback loop

**Efficient**:
```
- write all code for a feature
- run comprehensive verification once
- fix all issues found
- verify fixes in single pass
```
Fewer verification cycles, faster iteration

**When to verify**:
- After completing a logical unit of work (feature, module, group of related changes)
- After applying multiple fixes from a review cycle
- When task acceptance criteria require it

**Flexibility**: In paid plans, you CAN verify more frequently if debugging complex issues or working on critical paths. Use judgment based on task complexity and risk.

### 3. Precise Editing

**Inefficient**:
```
- read entire 500-line file
- modify 2 lines
- write entire 500-line file back
```

**Efficient**:
```
- use strReplace with specific old/new strings
- only modifies the changed lines
```

Benefits: Lower token usage, clearer intent, less risk of unintended changes.

### 4. Avoid Redundant Reads

**Inefficient**:
```
- read config.yaml
- check property A
- read config.yaml again
- check property B
- read config.yaml again
```

**Efficient**:
```
- read config.yaml once
- store content in context
- perform all checks
```

Context window is large — use it.

### 5. Compilation & Build Commands

**Strategic usage**:
- `dart run build_runner build` — after writing all code-gen annotated files
- `npm run build` — after writing all source files for a feature
- `flutter pub get` — once per pubspec.yaml modification
- `terraform validate` — after writing/modifying all TF files in a group

**Flexible approach**: You CAN run these commands more frequently in paid plans if iterative feedback helps (e.g., debugging complex build errors). Balance between speed and cost.

## Practical Scenarios

### Scenario 1: Multi-File Implementation

**Inefficient** (15+ calls):
```
1. Read model file → write → verify
2. Read provider file → write → verify
3. Read test file → write → verify
4. Run tests → fix → run tests
```

**Efficient** (5-7 calls):
```
1. Read docs/tech.md and relevant files (batch)
2. Write all files (model, provider, test) after planning
3. Run analysis once
4. Fix critical issues if any
5. Run tests once
6. Fix test failures (if needed)
7. Final verification
```

### Scenario 2: Error Correction

**Inefficient** (10+ calls):
```
analyze → read error 1 → fix → analyze → read error 2 → fix → analyze...
```

**Efficient** (3-4 calls):
```
1. Run analysis — capture all errors
2. Read all error locations (batch if needed)
3. Fix all errors in one pass
4. Verify all fixes together
```

### Scenario 3: Test Debugging

**Inefficient**:
```
run test → fail → read code → fix → run test → fail → read code → fix...
```

**Efficient**:
```
run test → analyze ALL failures → read relevant code once → fix ALL issues → run test once
```

## Decision Checklist

Before making a tool call, ask:

- [ ] Can I batch this with other operations?
- [ ] Do I already have this information in context?
- [ ] Can I use strReplace instead of full file rewrite?
- [ ] Is this verification necessary now, or can it wait until I've completed more work?
- [ ] Am I repeating a pattern that could be consolidated?

## Cost Optimization

In paid plans, tool calls have direct cost implications:

- **Batch reads** — 1 call with 5 files vs 5 separate calls
- **Strategic verification** — fewer test/build runs = lower compute cost
- **Precise edits** — strReplace uses fewer tokens than full file rewrites
- **Context reuse** — avoid re-reading files you just read

## Performance Benefits

Beyond cost, optimization improves task completion speed:

- Fewer round-trips = lower latency
- Batch operations are processed in parallel where possible
- Less waiting for verification feedback
- Faster iteration cycles

## Flexibility in Paid Plans

Unlike strict rate limiting, these are **best practices, not hard rules**:

- You CAN verify more frequently when debugging complex issues
- You CAN run builds iteratively when troubleshooting errors
- You CAN read files multiple times if context is unclear
- Use judgment — balance efficiency with task needs

The goal is smart defaults, not rigid constraints.

## Long-Running Commands

Commands expected to run >30s (e.g., `ng test`, `ng build`, `npm install`, `tsc` on large projects) MUST NOT block in a single call with `sleep`:

1. **Redirect to temp file**: Use `Start-Process -FilePath cmd.exe -ArgumentList '/c', '<cmd> > <log> 2>&1' -WindowStyle Hidden` (Windows) or shell redirection on Unix. Start detached/background, save PID.
2. **Poll with short intervals**: Each poll ≤20s (e.g., `Get-Content <log> -Tail 20`). Never sleep >30s in one tool call.
3. **Return summary only**: Extract the summary line (e.g., "Executed N of M ... FAILED") + first 20 failing test names max. Never return full output (160-test files truncate context).
4. **Avoid large file reads**: Do not read whole files >20KB; use `grep` or line ranges instead.
5. **Clean up**: After completion (detected by checking for summary line), delete temp log file.
6. **Windows PID discipline**: Kill only the specific PID you started (never kill by process name like `node` or `chrome`).

**Why**: Long-running commands + large output reads can cause stream timeout/connection stalls. Polling + summary extraction keeps tool calls short and streams healthy.
