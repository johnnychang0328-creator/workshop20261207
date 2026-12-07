# Kiro Multi-Agent System Scripts

This directory contains utility scripts for testing, validating, and maintaining the multi-agent system.

## Available Scripts

### Testing & Validation

#### `test-tool-call-optimization.ps1` / `.sh` (NEW)
**Purpose**: Simulates and measures tool call optimization patterns  
**When to Use**: 
- Understand efficiency gains from batch operations, strategic verification, and context reuse
- Validate that optimization guidelines in `tool-call-optimization.md` provide real benefits
- Demonstrate cost and performance improvements in paid plans

**What It Tests**:
1. **Batch Operations** — Sequential vs batch file operations (80% fewer calls, 73% faster)
2. **Strategic Verification** — Frequent vs strategic test runs (67% fewer calls, 59% faster)
3. **Precise Editing** — Full file rewrite vs strReplace (99.6% token reduction)
4. **Context Reuse** — Redundant reads vs read-once (80% fewer calls, 80% faster)
5. **Real-World Workflow** — Multi-file implementation patterns (60% fewer calls, 37% faster)

**Run**:
```powershell
# Windows
.\.kiro\scripts\test-tool-call-optimization.ps1

# Linux/Mac
bash .kiro/scripts/test-tool-call-optimization.sh
```

**Expected Output**: Simulated tool calls with latency, efficiency metrics, and cost/performance benefits summary.

---

#### `test-agent-delegation.ps1` / `.sh`
**Purpose**: Validates agent delegation and orchestration rules  
**When to Use**: After modifying agent configs or orchestration rules

**Run**:
```powershell
# Windows
.\.kiro\scripts\test-agent-delegation.ps1

# Linux/Mac
bash .kiro/scripts/test-agent-delegation.sh
```

---

#### `test-orchestration-guard.ps1`
**Purpose**: Tests orchestration safety guards (architect cannot write production code)  
**When to Use**: Verify that orchestration-rules.md constraints are enforced

**Run**:
```powershell
.\.kiro\scripts\test-orchestration-guard.ps1
```

---

#### `check-skill-freshness.ps1` / `.sh`
**Purpose**: Scans all skills for staleness (> 180 days since "Date verified")  
**When to Use**: Periodic maintenance (monthly) to identify skills needing updates

**Run**:
```powershell
# Windows
.\.kiro\scripts\check-skill-freshness.ps1

# Linux/Mac
bash .kiro/scripts/check-skill-freshness.sh
```

**Output**: Lists skills as FRESH (≤ 180 days) or STALE (> 180 days) with age in days.

---

### Knowledge Base

#### `kb-search.ps1` / `.sh`
**Purpose**: Search knowledge base for guidance, skills, or steering docs  
**When to Use**: Quick lookup without spawning full agent session

**Run**:
```powershell
# Windows
.\.kiro\scripts\kb-search.ps1 "search query"

# Linux/Mac
bash .kiro/scripts/kb-search.sh "search query"
```

**See**: `KB-SEARCH-GUIDE.md` for detailed usage patterns and examples.

---

### Setup

#### `enable-hooks.ps1` / `.sh`
**Purpose**: Enable pre-commit hooks for the multi-agent system  
**When to Use**: Initial setup or after cloning repository

**Run**:
```powershell
# Windows
.\.kiro\scripts\enable-hooks.ps1

# Linux/Mac
bash .kiro/scripts/enable-hooks.sh
```

---

## Script Conventions

- **PowerShell scripts** (`.ps1`) — Windows-compatible, ANSI color output
- **Shell scripts** (`.sh`) — Linux/Mac-compatible, ANSI color output
- **Exit codes** — 0 = success, non-zero = failure
- **Colors** — Green (✓ success), Yellow (⚠ warning), Red (✗ error), Blue (→ info)

## Adding New Scripts

When adding a new script:

1. Create both `.ps1` (Windows) and `.sh` (Linux/Mac) versions when feasible
2. Use ANSI colors for clear output (follow existing patterns)
3. Include help text and error handling
4. Update this README with script purpose and usage
5. Test on target platforms before committing

## Dependencies

Most scripts require:
- **PowerShell** — Windows 10+ or PowerShell Core 7+ (cross-platform)
- **Bash** — macOS/Linux standard shell
- **bc** (Linux/Mac only) — For shell script arithmetic

No external package managers or languages required beyond system defaults.
