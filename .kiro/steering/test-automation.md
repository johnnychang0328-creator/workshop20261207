---
inclusion: always
---

# Test Automation

## Principle

Automated test execution and coverage enforcement reduce review cycles and catch regressions early. Tests must run automatically during development, and coverage thresholds must be enforced before code reaches review.

## Coverage Thresholds

### Default Threshold

**80% line coverage** is the default minimum for all projects. This threshold applies to:
- New code added in a spec
- Modified code in existing modules
- Overall project coverage (when starting from scratch)

### Configurable Per Project

Projects can override the default threshold by creating `.kiro/settings/test-coverage-threshold.txt`:

```
85
```

The file should contain only the integer percentage (no `%` symbol). Valid range: 0-100.

### When to Adjust

- **Increase (85-90%)**: Critical systems (auth, payments, security)
- **Maintain (80%)**: Standard business logic and APIs
- **Decrease (60-70%)**: Legacy projects with low existing coverage (temporary, with plan to increase)
- **Disable (0%)**: Prototype/proof-of-concept code (not recommended for production)

## Hook Behavior

### Trigger Conditions

The `check-test-coverage` hook triggers on:
- **File write** to production code files (excludes test files themselves)
- **Languages detected**: Python (`.py`), TypeScript/JavaScript (`.ts`, `.js`, `.tsx`, `.jsx`), Go (`.go`), Rust (`.rs`)
- **Directories excluded**: `tests/`, `__tests__/`, `test/`, `*_test.go`, `*.test.ts`, `*.test.js`

### Check Logic

1. **Detect project type** — scan for `pytest.ini`, `package.json`, `go.mod`, `Cargo.toml`
2. **Run test suite with coverage** — use appropriate tool (see Test Runner Detection below)
3. **Extract coverage percentage** — parse tool output (terminal or JSON)
4. **Compare to threshold** — read `.kiro/settings/test-coverage-threshold.txt` or use 80%
5. **Block or allow**:
   - Coverage ≥ threshold → **ALLOW** (exit 0)
   - Coverage < threshold → **BLOCK** (exit 1, display coverage report)

### Coverage Report Display

When coverage is below threshold, the hook displays:

```
❌ Test coverage below threshold
   Current:   74.2%
   Required:  80.0%
   Gap:       5.8%

Uncovered lines:
- src/auth.py: lines 42-45, 67
- src/db.py: lines 103-108

Run tests with coverage:
  pytest --cov-report term-missing --cov=myproj tests/
```

### Override Flag (Emergency Use Only)

The hook can be bypassed with `--skip-coverage-check`:

```bash
# In agent context, this would be passed to the write tool
# Not recommended — should only be used for debugging or emergencies
```

**When to use**:
- Hook is malfunctioning (false positive)
- Emergency hotfix (with plan to add tests in follow-up)
- Non-code files mistakenly detected as production code

**Log when used**: Override usage is logged to `.kiro/logs/coverage-check-overrides.log` with timestamp, user, and reason.

## Test Runner Detection

The hook auto-detects the project type and uses the appropriate test runner:

| Project Type | Detection | Test Command | Coverage Extraction |
|--------------|-----------|--------------|---------------------|
| **Python** | `pytest.ini`, `setup.py`, `pyproject.toml` | `pytest --cov-report term --cov-report json-summary --cov=<pkg> tests/` | Parse `TOTAL` line or `coverage-summary.json` → `.total.lines.pct` |
| **TypeScript/JavaScript** | `package.json` with `"jest"` | `npm test -- --coverage --coverageReporters="text" --coverageReporters="json-summary"` | Parse `All files` line or `coverage/coverage-summary.json` → `.total.lines.pct` |
| **Go** | `go.mod` | `go test -cover ./...` | Parse `coverage: X%` from stdout |
| **Rust** | `Cargo.toml` | `cargo tarpaulin --out Json --output-dir ./coverage` | Parse `coverage/tarpaulin-report.json` → `.coverage` |

### Fallback Behavior

If project type cannot be detected:
- **Warn** (don't block): "Unable to detect test framework. Skipping coverage check."
- **Log** to `.kiro/logs/coverage-check-warnings.log`
- **Suggest** adding framework detection to the hook

## Reviewer Integration

### Automatic Test Execution

The `reviewer` agent MUST run the test suite as part of every review cycle:

1. **Detect project type** — same logic as hook
2. **Run test suite** — execute the appropriate command (see Test Runner Detection)
3. **Parse results**:
   - Exit code 0 → tests passed
   - Exit code != 0 → tests failed
   - Extract failure messages (file:line) from test output
4. **Check coverage** — extract coverage percentage from tool output
5. **Write findings to `review.md`**:
   - Test failures → **Critical**
   - Coverage drop vs. previous run → **Warning**
   - Coverage below threshold → **Critical**

### Review Checklist (Mandatory)

Every `review.md` MUST include this checklist:

```markdown
### Tests
- [ ] All tests passing
- [ ] Test coverage adequate for changes (≥ 80% or project threshold)
- [ ] No untested critical paths
- [ ] Edge cases covered
```

### Verdict Rules

- **FAIL** if:
  - Any test failures exist
  - Coverage < project threshold
  - Critical paths untested (reviewer judgment)
- **PASS** only if:
  - All tests pass
  - Coverage ≥ threshold
  - Critical paths have tests

## Test-First Workflow Integration

This document complements `.kiro/steering/testing.md` (test-first development principles). Key integration points:

### Phase 1: Plan
- Architect defines acceptance criteria referencing specific test cases
- Tasks include test skeleton creation in Group 1

### Phase 2: Build
- **Before implementation**: Coder writes test skeletons (red phase)
- **During implementation**: Coder makes tests pass (green phase)
- **After implementation**: Hook enforces coverage threshold
- **Review gate**: Reviewer runs full test suite

### Phase 3: Fix
- If coverage drops during fixes, hook blocks and shows gap
- Coder adds tests to cover new branches
- Repeat until coverage ≥ threshold

## Cross-References

- **Testing principles**: See `.kiro/steering/testing.md` for test-first development workflow
- **Tool commands**: See `docs/tech.md` (Test Coverage Tools section) for verified command syntax and output formats
- **Hook implementation**: See `.kiro/hooks/check-test-coverage.ps1` and `.sh` for actual enforcement logic
- **Reviewer prompt**: See `.kiro/prompts/agents/reviewer.md` for test execution instructions

## Common Pitfalls

### Pitfall 1: Testing the Wrong Thing
**Problem**: Tests exist but don't cover critical paths — coverage is high but quality is low.

**Detection**: Reviewer should manually inspect tests for assertions on critical paths, not just trust the percentage.

**Best Practice**: Test acceptance criteria from the spec, not arbitrary code paths.

---

### Pitfall 2: Coverage Drops After Refactor
**Problem**: Refactoring code into smaller modules increases total lines, decreasing coverage percentage even though functionality is unchanged.

**Solution**: Add tests for new modules immediately, or temporarily lower threshold during refactor with plan to restore it.

---

### Pitfall 3: Test Flakiness
**Problem**: Tests pass locally but fail in CI, or vice versa.

**Detection**: Run tests multiple times (`pytest --count=5`) to detect flakiness.

**Prevention**: Avoid time-based waits, use deterministic test data, mock external dependencies.

---

### Pitfall 4: Ignoring Test Failures in Review
**Problem**: Reviewer marks PASS despite test failures, assuming "it's just a test issue."

**Rule**: Test failures are ALWAYS critical. If the test is wrong, fix the test. If the code is wrong, fix the code. Never ignore failures.

---

## Tool Installation

### Python (pytest-cov)
```bash
pip install pytest-cov
```

### TypeScript/JavaScript (Jest)
```bash
npm install --save-dev jest
```

### Go (built-in)
```bash
# No installation needed — go test -cover is built-in
```

### Rust (cargo-tarpaulin)
```bash
cargo install cargo-tarpaulin
```

**Note**: Windows users should use WSL for cargo-tarpaulin (native Windows not supported).

---

## Metrics and Monitoring

### Coverage Trend Tracking

Projects should track coverage over time to detect regressions:

```bash
# Example: Log coverage after each review cycle
echo "$(date +%Y-%m-%d),$(git rev-parse HEAD),$(coverage-percentage)" >> .kiro/metrics/coverage-history.csv
```

### Goal Metrics
- **Green zone**: Coverage ≥ 85% consistently
- **Yellow zone**: Coverage 75-84% (acceptable, but improve)
- **Red zone**: Coverage < 75% (block merge, add tests)

---

## Summary

Test automation enforcement ensures that:
1. **Coverage thresholds are met before review** (hook enforcement)
2. **Tests are run in every review cycle** (reviewer integration)
3. **Test failures block progress** (no ignoring broken tests)
4. **Coverage trends are visible** (tracking over time)

This reduces review cycles, catches regressions early, and maintains code quality without manual oversight.
