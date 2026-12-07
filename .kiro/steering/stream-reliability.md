---
inclusion: always
priority: 90
---

# Stream Reliability for Long-Running Workflows

## Principle

Multi-agent workflows may take 15-30 minutes to complete. Kiro CLI 2.19.0 introduces automatic stream recovery mechanisms to ensure reliability during long-running operations. This document defines best practices for designing resilient tasks that work with these mechanisms.

## Kiro 2.19.0 Stream Recovery Features

### Automatic Recovery Mechanisms

| Feature | Default | Project Override | Purpose |
|---------|---------|------------------|---------|
| **Idle Watchdog (Soft)** | 60s | 90s | Warning when no response received |
| **Idle Watchdog (Hard)** | 300s | 360s | Force cancellation if still idle |
| **Stream Timeout** | 60 min | 90 min | Maximum duration for single spec |
| **Auto Retry** | Enabled | - | Retries on throttling/5xx/connection drops |

**Project Configuration**: `.kiro/settings/cli.json`

```json
{
  "api.streamIdleSoftTimeout": 90,
  "api.streamIdleHardTimeout": 360,
  "api.timeout": 5400000
}
```

### How Auto-Recovery Works

1. **Throttling/5xx Errors**: Automatic retry with exponential backoff (2s, 4s, 8s, 16s)
2. **Connection Drops**: Automatic reconnection with state preservation
3. **Idle Detection**: Soft warning at 90s, hard cancellation at 360s (if no response)
4. **Timeout**: After 90 minutes, stream is terminated (prevents infinite hangs)

---

## Task Design Guidelines

### 1. Task Duration Targets

**Recommended task durations**:

| Task Type | Target Duration | Max Duration | Action if Exceeded |
|-----------|----------------|--------------|-------------------|
| **Standard** | 2-5 minutes | 10 minutes | Split task if consistently >10 min |
| **Build/Compile** | 3-8 minutes | 15 minutes | Optimize build config, use incremental builds |
| **Test Suite** | 5-10 minutes | 20 minutes | Parallelize tests, split into unit/integration |
| **Data Migration** | 10-20 minutes | 30 minutes | Add checkpoints, process in batches |

**Why these limits?**
- Tasks <10 min rarely trigger idle watchdog
- Tasks >20 min increase risk of network interruptions
- 90-minute stream timeout is a safety net, not a target

---

### 2. Progress Reporting (Mandatory for Long Tasks)

For any task expected to take **>5 minutes**, the subagent MUST report progress every **2-3 minutes**.

#### Progress Reporting Template

```markdown
## Long-Running Task Progress

**Task**: {task_name}
**Estimated Duration**: {duration}

### Progress Updates

{timestamp} - Starting task...
{timestamp} - Step 1/5 complete (20%)
{timestamp} - Step 2/5 complete (40%)
{timestamp} - Step 3/5 complete (60%)
{timestamp} - Step 4/5 complete (80%)
{timestamp} - Step 5/5 complete (100%)
{timestamp} - Task complete. Total time: {actual_duration}
```

#### Code Example (for subagent implementation)

```python
# Example: Long-running build task
async def long_running_build():
    steps = ["Dependency resolution", "TypeScript compilation", "Asset bundling", "Testing", "Packaging"]
    
    for i, step in enumerate(steps):
        print(f"[Progress] Step {i+1}/{len(steps)}: {step} starting...")
        await execute_step(step)
        print(f"[Progress] Step {i+1}/{len(steps)}: {step} complete ({(i+1)/len(steps)*100:.0f}%)")
    
    print("[Progress] Build complete. Total time: 8m 32s")
```

**Why progress reporting matters**:
- Resets idle watchdog timer (prevents false timeouts)
- Provides user visibility (reduces anxiety during long waits)
- Helps diagnose stalls (if progress stops, we know which step failed)

---

### 3. Checkpointing for Resumability

For tasks **>10 minutes** or involving **stateful operations** (data migration, batch processing), implement checkpointing:

#### Checkpoint Pattern

```markdown
## Task with Checkpointing

**Task**: Migrate 10,000 records from old schema to new schema

### Checkpoint Design
- Process in batches of 1,000 records
- After each batch, write checkpoint: `{batch_id: 3, records_processed: 3000}`
- If interrupted, resume from last checkpoint

### Implementation
1. Check for existing checkpoint file
2. If exists, load state and resume
3. If not, start from beginning
4. After each batch:
   - Write checkpoint to disk/database
   - Report progress
5. On completion, delete checkpoint
```

**When checkpointing is NOT needed**:
- Idempotent operations (can safely re-run from start)
- Tasks <10 minutes (low risk of interruption)
- Read-only operations (no state changes)

---

### 4. Splitting Long Tasks

If a task consistently takes >15 minutes, consider splitting:

#### Before (Single Long Task)
```markdown
## Group 2: Implementation
- [ ] Build and test entire application | `npm run build && npm test`
  - **Accept**: All tests pass, build artifacts generated
  - **Verify**: `npm run build && npm test`
  - **Estimated**: 18 minutes
```

**Problem**: 18-minute task is risky (network interruption, idle watchdog triggers)

#### After (Split into Sub-Tasks)
```markdown
## Group 2: Build
- [ ] Build application | `npm run build`
  - **Accept**: Build artifacts in dist/ folder
  - **Verify**: `test -d dist/ && ls dist/ | wc -l` (should be >10 files)
  - **Estimated**: 8 minutes

## Group 3: Test
- [ ] Run test suite | `npm test`
  - **Accept**: All tests pass, coverage ≥80%
  - **Verify**: `npm test 2>&1 | grep "Tests.*passed"`
  - **Estimated**: 10 minutes
```

**Benefits**:
- Each task is <10 minutes (low risk)
- Clear progress (Group 2 done, Group 3 in progress)
- If Group 3 fails, no need to rebuild (Group 2 artifacts preserved)

---

## Monitoring and Diagnostics

### Indicators of Stream Reliability Issues

| Symptom | Possible Cause | Action |
|---------|----------------|--------|
| **Frequent soft watchdog triggers** (>10% of specs) | Tasks not reporting progress | Add progress updates |
| **Hard watchdog cancellations** | Task genuinely stalled (infinite loop, deadlock) | Debug task logic, add timeout |
| **High retry rate** (>5%) | Network instability or API throttling | Check network, contact Kiro support |
| **Specs frequently timeout at 90 min** | Tasks too long or inefficient | Profile tasks, split into smaller chunks |

### Tracking Stream Reliability Metrics

Add these to your weekly spec review:

```markdown
## Stream Reliability Metrics (Week of YYYY-MM-DD)

| Metric | Count | Rate | Status |
|--------|-------|------|--------|
| Total Specs Completed | 12 | - | - |
| Stream Retries | 3 | 2.5% | ✅ (target <5%) |
| Idle Watchdog Soft Triggers | 1 | 8.3% | ✅ (target <10%) |
| Idle Watchdog Hard Cancellations | 0 | 0% | ✅ (target 0%) |
| Specs Timeout (90 min) | 0 | 0% | ✅ (target 0%) |
| Avg Spec Duration | - | 18m | ✅ (target <20 min) |

**Analysis**:
- Retry rate healthy (network stable)
- 1 soft trigger on "Phase 3 Linter Integration" (expected, first-time npm install took 12 min)
- No hard cancellations or timeouts
- Average duration well within limits

**Actions**:
- None required this week
```

---

## Integration with Existing Workflows

### Architect Delegation Updates

When delegating tasks to subagents, include duration estimates and progress reporting requirements:

```python
subagent(
  task="Implement feature X",
  stages=[{
    "name": "implement",
    "role": "coder",
    "prompt_template": """
Task: {task}

**Estimated Duration**: 8-12 minutes

IMPORTANT: Stream Reliability Requirements
- Kiro's stream recovery (2.19.0) will keep connection alive
- If interrupted, you will be automatically retried
- **Provide progress updates every 2-3 minutes**:
  - Example: "Step 1/5 complete: Interface defined"
  - Example: "Step 3/5 complete: Tests written (60%)"
- This prevents idle timeout and improves user visibility

Implementation steps:
1. {step1} (estimated 2 min)
2. {step2} (estimated 3 min)
3. {step3} (estimated 5 min)

Report progress after each major step before continuing.
"""
  }]
)
```

**Reference**: See `.kiro/skills/architect-delegation/SKILL.md` for full template.

---

### Review Cycle Escalation Updates

When a spec reaches 3 review cycles and fails, include stream reliability diagnostics in the escalation summary:

```markdown
## Escalation Summary: {spec-slug}

**Status**: FAIL after 3 cycles
**Total Duration**: 45 minutes

### Unresolved Critical Issues
1. {issue description}
2. {issue description}

### Stream Reliability Diagnostics
- Stream retries during this spec: 2 (within normal range)
- Idle watchdog soft triggers: 0 (no issues)
- Idle watchdog hard cancellations: 0 (no issues)
- Total execution time: 45 minutes (within 90-min limit)

**Diagnosis**: ✅ No stream reliability issues detected

### Recommendation
- Option 1: Simplify spec requirements
- Option 2: Split into 2 specs
- Option 3: Manual review with user

**Next Step**: Await user decision
```

**Template Location**: `.kiro/steering/spec-workflow.md` (Phase 3: Fix section)

---

## Common Pitfalls

### Pitfall 1: Not Reporting Progress in Long Tasks

**Problem**: Task takes 12 minutes, no progress updates → idle watchdog soft trigger at 90s → user sees warning.

**Solution**: Add progress updates every 2-3 minutes.

```python
# BAD: Silent long task
def build_project():
    run("npm run build")  # Takes 12 min, no output

# GOOD: Progress-reporting long task
def build_project():
    print("[Progress] Starting build...")
    run("npm run build:deps")  # 3 min
    print("[Progress] Dependencies built (25%)")
    run("npm run build:app")   # 5 min
    print("[Progress] Application built (75%)")
    run("npm run build:assets") # 4 min
    print("[Progress] Build complete (100%)")
```

---

### Pitfall 2: Setting Timeout Too Long as a Workaround

**Problem**: Task keeps timing out → increase timeout to 120 minutes → task still hangs.

**Solution**: Debug the task, don't just extend the timeout.

**Root causes of task hangs**:
- Infinite loop in code
- Waiting for user input (violates non-interactive principle)
- Deadlock in parallel operations
- External service not responding

**Correct approach**:
1. Add timeout to the task itself (not just stream timeout)
2. Add logging to identify where task stalls
3. Add progress updates to narrow down bottleneck
4. Fix the task logic, not the timeout

---

### Pitfall 3: Ignoring Idle Watchdog Soft Triggers

**Problem**: Soft watchdog triggers every week, but no action taken → eventually becomes hard cancellation.

**Solution**: Treat soft triggers as early warnings, investigate immediately.

**Investigation checklist**:
- [ ] Which task triggered the soft watchdog?
- [ ] Does that task report progress?
- [ ] What was the actual task duration?
- [ ] Was it a one-time issue or recurring?
- [ ] Does the task need to be split?

---

### Pitfall 4: Assuming 90 Minutes is the Target

**Problem**: Architect designs specs that take 80 minutes → "within limit, no problem".

**Reality**: 90 minutes is a **safety net**, not a **target**.

**Best practice**:
- Target: 15-20 minutes per spec (most specs)
- Maximum: 30 minutes (complex specs)
- 90 minutes: Only for exceptional cases (data migration, infrastructure bootstrap)

If specs consistently take >30 minutes, split them or optimize the workflow.

---

## Success Criteria

Phase 6 is considered successful when:

- [ ] Stream retry rate <5% (across all specs)
- [ ] Idle watchdog soft triggers <10% (across all specs)
- [ ] Idle watchdog hard cancellations = 0%
- [ ] Specs timeout at 90 min = 0%
- [ ] Average spec duration <20 minutes
- [ ] No spec-related interruptions due to network/API issues

**Tracking**: Update weekly in `.kiro/specs/multiagent-optimization-plan.md` Section 5.1

---

## References

- **Kiro CLI 2.19.0 Release Notes**: Stream recovery features documentation
- **Related Skills**: `.kiro/skills/architect-delegation/SKILL.md` (long-running task template)
- **Related Steering Docs**: 
  - `.kiro/steering/spec-workflow.md` (escalation summary template)
  - `.kiro/steering/orchestration-rules.md` (delegation patterns)

---

**Date verified**: 2026-09-11  
**Kiro CLI Version**: 2.19.0+  
**Phase**: Multi-Agent Optimization Phase 6
