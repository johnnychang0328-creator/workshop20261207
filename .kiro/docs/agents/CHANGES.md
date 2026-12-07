# Agent System Change Log

Records all changes to agent configurations, skills, steering docs, and hooks.

## 2026-10-20 — JSON Trailing Comma Repair (Ops One-Off Exception)

**Incident**: Cycle 3 edits removed flywheel logging `stop` entries from agent configs but left trailing commas in `hooks` array closers (challenger, docs, knowledge-curator, maintenance lines 65/50/68/69). JSON parser rejected files, blocking agent spawn.

**Resolution**: Ops agent removed 4 trailing commas via precise `strReplace` edits. All 11 agent configs verified with strict `json.load()` parser. Agents now spawn successfully.

**Exception**: Repair performed by ops because maintenance agent was unloadable (invalid JSON) — one-off override of maintenance-owns-agent-configs rule.

**Prevention Rule**: Verify agent JSON with strict parser (`python json.load`) after every edit; require raw parser output in review evidence.

## 2026-10-20 — Context Overflow & Hook Guard Mitigation

**Why**: Agent sessions repeatedly failed with `ContextWindowOverflow` after ~45-50K input tokens, causing connection drops. Root causes identified: (1) all 19 steering files (~169 KB, ~45-50K tokens) loaded by every agent via glob pattern, (2) safety hooks referenced `.sh` files but only `.ps1` versions exist (guards silently skipped), (3) MCP servers used `@latest` unpinned versions with insufficient timeout.

**Changes**:

1. **Per-agent steering allow-lists** (all agent `.json` files):
   - Replaced `resources: ["file://.kiro/steering/**/*.md"]` with explicit file entries
   - architect: 13 steering files (99.5 KB / ~26K tokens)
   - coder: 8 steering files (20.6 KB / ~5K tokens)
   - reviewer: 5 steering files (38.0 KB / ~10K tokens)
   - security-reviewer: 4 steering files (37.4 KB / ~10K tokens)
   - ops: 9 steering files (22.9 KB / ~6K tokens)
   - docs: 3 steering files (29.7 KB / ~8K tokens)
   - maintenance: 5 steering files (19.6 KB / ~5K tokens)
   - knowledge-curator: 3 steering files (29.2 KB / ~8K tokens)
   - Other workers: 2-7 steering files each (<10 KB each)

2. **Hook path corrections** (all agent `.json` files):
   - Changed all `.kiro/hooks/*.sh` references to `.ps1` (8 hooks: validate-environment, git-context, flywheel-log, flywheel-correction, check-secrets, check-dependency-pins, config-drift-guard, guard-destructive-commands)
   - Smoke-tested critical hooks with bounded timeout — no hangs detected
   - maintenance.json resources: `file://.kiro/hooks/**/*.sh` → `.ps1`

3. **MCP server stability** (all agent JSONs):
   - Increased `awslabs.aws-iac-mcp-server` timeout: 20000 → 60000 ms (architect, coder, ops)
   - Pinned all MCP versions to verified releases ≥7 days old (per dependency-versions.md):
     - `@upstash/context7-mcp@4.3.0` (released 2026-10-09) in all 9 agents
     - `awslabs.aws-iac-mcp-server@1.0.26` (released 2026-09-08) in architect, coder, ops
     - `awslabs.document-loader-mcp-server@1.0.23` (released 2026-09-22) in architect, printer
   - Verified: `npm view @upstash/context7-mcp@4.3.0 version` ✓

**Files changed**: 11 agent JSON files (backups at `.kiro/archive/2026-10-20-connection-fix/agents/`)

**Cycle 2 (2026-10-20, 14:30Z)**: Security finding W-1 resolved — flywheel hooks architect-only. Removed flywheel-log.ps1 from `stop` hooks in 8 worker agents (coder, reviewer, security-reviewer, challenger, ops, docs, maintenance, knowledge-curator). Architect retains both flywheel-correction.ps1 (userPromptSubmit) and flywheel-log.ps1 (stop). Side effect: ~5 entries in C:\Users\hp\.kiro\flywheel-log.jsonl from 05:50–05:55Z window may include worker turns; file not modified per safety rules.

---

## 2026-10-06 — Removed Frontend Agent; Architect Is the Top-Level Agent

**Why**: Verified that an Architect running as a subagent cannot use the `subagent` tool, so the Frontend → Architect → Workers chain could never delegate to workers. Architect must be the user's direct session.

**Changes**:
- Archived (not deleted — no git history in this repo) to `.kiro/archive/2026-10-06-remove-frontend-agent/`: `agents/frontend.{json,md}`, `skills/frontend-delegation/`, `hooks/guard-spec-writes.ps1`, `logs/frontend-escalations.md`
- `steering/orchestration-rules.md`: rewritten Scope / hierarchy / authority matrix for 2 levels (Architect L1 → Workers L2); added task routing table
- `steering/architect-workflow-enforcement.md`: Anti-Pattern 8 now "Architect as a subagent stage"
- `agents/architect.{json,md}`: top-level role, `canBeDelegatedByAgents: []`
- `agents/{challenger,coder,docs,knowledge-curator,maintenance,ops,printer,reviewer,security-reviewer}.json`: "Level 3" → "Level 2", escalate to Architect
- `agents/REGISTRY.md`, `README.md`: updated hierarchy / agent guide
- Entry point is set by `.kiro/settings/cli.json` → `chat.defaultAgent: "architect"` (already configured)

---

## 2026-08-05 — Issue Knowledge Retention System

Enhanced docs and maintenance agents with systematic knowledge capture from bug fixes.

**Changes**:
- docs agent now evaluates issues for Lessons Learned and flags knowledge base updates
- maintenance agent processes knowledge base update requests from issue summaries
- Steering docs updated: issue-tracking.md, spec-workflow.md
- Spec: 2026-08-05-issue-knowledge-retention

---

## 2026-07-31 — Added Maintenance Agent

**What Changed**
- Created new `maintenance` agent
- Added `maintenance.json` and `maintenance.md` configuration files
- Updated `architect.json` to include `maintenance` in available and trusted subagents

**Why**
- Need dedicated agent for managing agent system infrastructure
- Separates system maintenance concerns from architecture/implementation work
- Enables controlled evolution of agent configurations, skills, and steering docs

**Details**

**New Agent: maintenance**
- **Role**: Agent system maintenance specialist
- **Model**: claude-sonnet-4.5 (requires complex reasoning for system design decisions)
- **MCP Servers**: 
  - aws-knowledge-mcp-server (for AWS tool research)
  - context7 (for framework/library patterns in skills)
  - deepwiki (for GitHub-based skill research)
- **Hooks**:
  - agentSpawn: validate-environment.sh
  - userPromptSubmit: git-context.sh
  - preToolUse: check-secrets.sh only (can modify agent configs with oversight)
  - stop: flywheel-log.sh
- **Resources**: Extended to include all agent system files
  - `file://.kiro/agents/**/*.{json,md}` — agent configurations and prompts
  - `file://.kiro/skills/**/*.md` — skill definitions
  - `file://.kiro/hooks/**/*.sh` — hook scripts
  - Plus standard steering docs and skills

**Responsibilities**
1. Agent configuration management (add/modify/remove agents)
2. Model selection and updates
3. Skills management (add/update skill patterns)
4. Steering document evolution
5. Hook management
6. System health monitoring
7. Documentation (agent registry, change log)

**Design Decisions**

*Model Selection*
- Chose Sonnet 4.5 over Haiku 4.5
- Rationale: System design decisions require complex reasoning and impact analysis
- Cost justified by infrequent usage (maintenance is episodic, not continuous)

*Hook Configuration*
- Minimal hooks (secrets check only for preToolUse)
- Rationale: Maintenance agent needs write access to agent configs
- config-drift-guard intentionally excluded — maintenance agent IS the drift manager
- User approval still required for breaking changes (enforced via prompt, not hook)

*MCP Server Selection*
- Included documentation tools (context7, deepwiki) for skill research
- Included AWS knowledge for researching tool capabilities
- Excluded document-loader (not needed for agent maintenance)
- Excluded aws-iac-mcp-server (agent maintenance is not infrastructure deployment)

*No Subagent Delegation*
- Maintenance agent does not delegate to other agents
- Rationale: Meta-operations should be centralized, not distributed
- Prevents circular dependencies (maintenance agent maintaining itself via subagents)

**Impact Assessment**
- No breaking changes to existing workflows
- Existing agents continue to operate unchanged
- Architect can now delegate agent system maintenance tasks
- Agent count increased to 7

**Validation Results**
```
Summary: 7/7 agents valid
[OK] All agents configured correctly
```

**Rollback Instructions**
If this change needs to be reverted:
1. Delete `.kiro/agents/maintenance.json`
2. Delete `.kiro/prompts/agents/maintenance.md`
3. Edit `.kiro/agents/architect.json` — remove `"maintenance"` from `availableAgents` and `trustedAgents`

**Future Considerations**
- Consider splitting maintenance into "agent-ops" (routine tasks, Haiku) and "agent-architect" (design decisions, Sonnet) if usage patterns emerge
- May need dedicated skill for agent system patterns as maintenance knowledge accumulates
- May want telemetry on maintenance agent usage to track system evolution velocity

---

## 2026-07-31 — Added Flutter Development Skill

**What Changed**
- Created new `flutter-development` skill
- Added `SKILL.md` with comprehensive Flutter/Dart patterns

**Why**
- Support upcoming Flutter 2048 game development project
- Provide verified API patterns for Flutter 3.x and Riverpod 3.0
- Enable coder agent to work with Flutter-specific patterns

**Details**

**New Skill: flutter-development**
- **Location**: `.kiro/skills/flutter-development/SKILL.md`
- **Size**: 676 lines of verified patterns
- **Coverage**:
  - Flutter project setup and structure
  - Riverpod 3.0 state management (with code generation)
  - Flutter gestures (swipe detection, tap, long press)
  - Flutter animations (implicit and explicit)
  - SharedPreferences local storage (including JSON patterns)
  - Dart 3.x features (records, pattern matching, null safety)
  - Testing patterns (unit, widget, Riverpod, SharedPreferences mock)
  - Flutter CLI commands reference
  - Common pitfalls and best practices

**Content Structure**
1. **When to Use** — Clear guidance on skill applicability
2. **Project Setup** — Flutter create commands and pubspec.yaml patterns
3. **Riverpod 3.0** — @riverpod annotation, providers, AsyncValue handling
4. **Gestures** — Complete swipe detection implementation
5. **Animations** — Both implicit (AnimatedContainer) and explicit (AnimationController)
6. **Local Storage** — SharedPreferences with JSON serialization patterns
7. **Dart 3.x** — Records, pattern matching, null safety
8. **Testing** — Unit, widget, provider, and mock patterns
9. **Commands** — Complete Flutter CLI reference
10. **Pitfalls** — Common mistakes and how to avoid them

**Design Decisions**

*Based on Flutter Development Skill Pattern*
- Focused on Riverpod 3.0 (2026 best practice, not older Provider/BLoC)
- Included code generation patterns (`riverpod_annotation`, `build_runner`)
- Emphasized async handling with `AsyncValue`
- Provided complete working examples, not just API signatures
- Included anti-patterns section to prevent common mistakes

*Verification Sources*
- Official Flutter documentation (flutter.dev)
- Riverpod 3.0 documentation (riverpod.dev)
- pub.dev package documentation
- Based on research from LogRocket article on Flutter game leaderboards
- Aligned with existing docs/tech.md preliminary patterns

**Impact Assessment**
- No breaking changes to existing workflows
- Existing agents gain Flutter development capability
- Coder agent can now reference verified Flutter patterns
- Complements existing skills (no overlap with AWS/Docker/Git skills)

**Validation Results**
```bash
# Verify skill file exists and is readable
ls .kiro/skills/flutter-development/SKILL.md
# Output: .kiro/skills/flutter-development/SKILL.md

# Count total skills
ls .kiro/skills/*/SKILL.md | wc -l
# Output: 8 (was 7, now 8)
```

**Rollback Instructions**
If this change needs to be reverted:
1. Delete `.kiro/skills/flutter-development/` directory
2. Verify skill count returns to 7: `ls .kiro/skills/*/SKILL.md | wc -l`

**Related Files**
- Complements `docs/tech.md` (Flutter API patterns for this specific project)
- Supports `.kiro/specs/2026-07-31-flutter-2048-game/spec.md` (Flutter 2048 game spec)

**Resource Loading**
- All agents with `skill://.kiro/skills/**/SKILL.md` resource pattern automatically load this skill
- Confirmed agents: architect, coder, reviewer, security-reviewer, docs, ops, maintenance

**Usage Recommendation**
- Coder agent: Reference this skill when implementing Flutter components
- Reviewer agent: Use patterns to verify Flutter best practices
- Architect agent: Reference when designing Flutter architectures

---

## 2026-07-31 — Fixed Architect Subagent Configuration

**What Changed**
- Fixed `toolsSettings` key in `architect.json`
- Changed from `"subagent"` to `"crew"`

**Why**
- Subagent tool was being cancelled due to incorrect configuration key
- Documentation specifies `crew` as the correct key for subagent/agent_crew tool settings
- `subagent` is the tool name, but `crew` is the configuration key

**Details**

**Before**:
```json
"toolsSettings": {
  "subagent": {
    "availableAgents": [...],
    "trustedAgents": [...]
  }
}
```

**After**:
```json
"toolsSettings": {
  "crew": {
    "availableAgents": [...],
    "trustedAgents": [...]
  }
}
```

**Source**: [Subagent Tool Documentation](../tools/subagent.md)
- Configuration key: `crew` (with `agent_crew` as legacy alias)
- Tool names: `subagent` (canonical), `agent_crew`, `use_subagent` (legacy)

**Impact Assessment**
- Fixes subagent spawning capability for architect
- Enables proper delegation to coder, reviewer, security-reviewer, ops, docs, maintenance
- No breaking changes (was broken before, now fixed)

**Validation**
```bash
python -c "import json; config = json.load(open('.kiro/agents/architect.json', encoding='utf-8')); print('toolsSettings keys:', list(config['toolsSettings'].keys()))"
# Output: toolsSettings keys: ['crew']
```

**Related Issue**
- Flutter 2048 project: subagent tool was being cancelled
- Root cause: incorrect configuration key prevented tool from working

---
