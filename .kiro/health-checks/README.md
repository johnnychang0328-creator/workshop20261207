# System Health Check Reports

This directory contains system health check reports generated during routine maintenance and verification cycles.

## Purpose

Health check reports document:
- Component inventory verification (agents, steering docs, skills, hooks)
- Integration consistency checks (configuration alignment, workflow integration, cross-references)
- Issue identification and resolution
- Deployment readiness assessment
- System metrics and trends

## Report Naming Convention

`SYSTEM-HEALTH-CHECK-YYYY-MM-DD.md`

Where `YYYY-MM-DD` is the date the check was performed.

## Report Frequency

| Check Type | Frequency | Purpose |
|------------|-----------|---------|
| **Routine** | Every 90 days | Regular system maintenance and verification |
| **Major Update** | After significant changes | Verify new components integrate correctly |
| **Pre-Deployment** | Before copying to new project | Ensure template is deployment-ready |
| **Skill Expiry** | When skills approach 180 days | Validate or update skill content |

## Current Reports

- `SYSTEM-HEALTH-CHECK-2026-08-10.md` — Comprehensive system verification (1.0.3)
  - Status: ✅ HEALTHY
  - Deployment Ready: YES
  - Issues Found: 1 minor (fixed)
  - Next Check: 2026-11-10

## Integration with CHANGELOG

Each health check generates:
1. **Health Check Report** (this directory) — detailed technical findings
2. **CHANGELOG Entry** (project root) — summary of changes and fixes

The CHANGELOG references health check reports for detailed information.

## Retention Policy

Keep all health check reports indefinitely for historical tracking. Reports provide:
- Trend analysis over time
- Issue recurrence patterns
- Component evolution tracking
- Deployment readiness history

## Usage

### When to Run a Health Check

Run a system health check when:
- 90+ days since last check
- After adding/removing agents
- After major steering doc updates
- Before deploying to a new project
- Skills approaching 180-day expiry

### How to Run

Currently manual process:
1. User requests: "系統自檢" or "System health check"
2. Architect performs comprehensive verification
3. Report generated in this directory
4. CHANGELOG updated with summary

Future: Consider automation via scheduled task or CI/CD integration.

## Report Template

Each report should include:
1. **Executive Summary** — Status, deployment readiness, action required
2. **Component Inventory** — Complete verification of all system parts
3. **Integration Checks** — Configuration consistency, workflow alignment
4. **Issues Found** — Problems discovered with severity and resolution
5. **Recommendations** — Immediate, short-term, medium-term, long-term
6. **Deployment Checklist** — Final go/no-go decision criteria
7. **Appendix** — Metrics, trends, detailed findings

---

**Directory Created**: 2026-08-10  
**Purpose**: Separate health check reports from user documentation  
**Location**: `.kiro/health-checks/`
