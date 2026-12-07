---
inclusion: always
---

# Security Scanning

## Principle

All dependencies MUST be scanned for known vulnerabilities before being added to a project. Critical vulnerabilities (CVSS ≥ 9.0) block dependency addition; high-severity vulnerabilities (CVSS 7.0-8.9) generate warnings requiring explicit acknowledgment. Never add a dependency with known critical vulnerabilities.

## When Scanning Occurs

Scans are triggered automatically when dependency files are modified:

| File Type | Trigger |
|-----------|---------|
| `requirements.txt`, `pyproject.toml` | Python dependencies added/updated |
| `package.json`, `package-lock.json` | npm dependencies added/updated |
| `Cargo.toml`, `Cargo.lock` | Rust dependencies added/updated |
| `go.mod`, `go.sum` | Go module dependencies added/updated |
| `pom.xml`, `build.gradle` | Maven/Gradle dependencies added/updated |
| `Gemfile`, `Gemfile.lock` | Ruby gem dependencies added/updated |

The `scan-dependencies` hook intercepts file writes to these files and runs vulnerability checks before allowing the change.

## Vulnerability Data Sources

### Primary: OSV (Open Source Vulnerabilities)

**API**: https://api.osv.dev/v1/query  
**Authentication**: None required (public API)  
**Rate Limit**: No published limit (best-effort service)

**Query Format**:
```json
{
  "package": {
    "name": "requests",
    "ecosystem": "PyPI"
  },
  "version": "2.6.0"
}
```

**Supported Ecosystems**:
- `PyPI` — Python packages
- `npm` — JavaScript/Node.js packages
- `crates.io` — Rust crates
- `Maven` — Java packages
- `Go` — Go modules
- `RubyGems` — Ruby gems
- `NuGet` — .NET packages

**Response Contains**:
- CVE identifiers
- Vulnerability summary and details
- Affected version ranges
- Fixed versions (if available)
- Severity ratings (when available)

### Fallback: NVD (National Vulnerability Database)

If OSV is unavailable or returns no results, fall back to NVD API:

**API**: https://services.nvd.nist.gov/rest/json/cves/2.0  
**Authentication**: Optional API key (rate limit: 50 requests/30s without key, 100 with key)

**Note**: NVD requires mapping package names to CPE identifiers, which is less reliable than OSV's direct package query.

### Tertiary: GitHub Advisory Database

**API**: https://api.github.com/advisories  
**Authentication**: GitHub token (optional, increases rate limit)

Use as a third confirmation source when critical vulnerabilities are found to cross-validate severity ratings.

## Severity Thresholds

Vulnerabilities are classified by CVSS (Common Vulnerability Scoring System) score:

| Severity | CVSS Range | Action | Hook Behavior |
|----------|------------|--------|---------------|
| **CRITICAL** | 9.0-10.0 | BLOCK | Exit non-zero, prevent file write |
| **HIGH** | 7.0-8.9 | WARN | Display warning, allow with confirmation flag |
| **MEDIUM** | 4.0-6.9 | LOG | Log to scan report, allow write |
| **LOW** | 0.1-3.9 | LOG | Log to scan report, allow write |
| **NONE** | 0.0 | ALLOW | No action |

### CVSS Not Available

If OSV returns a vulnerability without a CVSS score:
- Check `ecosystem_specific.severity` field (if present)
- If severity is "CRITICAL" or "HIGH" → treat as CVSS 9.0 (BLOCK)
- If severity is "MEDIUM" → treat as CVSS 5.0 (LOG)
- If severity is "LOW" or missing → treat as CVSS 2.0 (LOG)

## Hook Behavior

### scan-dependencies.ps1 / .sh

**Trigger**: Before file write to dependency files (via Kiro hooks)

**Process**:
1. Detect which dependency file is being written
2. Parse diff to extract added/modified dependencies
3. For each dependency:
   - Query OSV API with package name and version
   - Parse response for vulnerabilities
   - Calculate maximum CVSS score across all CVEs
4. Generate scan report
5. Apply threshold policy:
   - CRITICAL (CVSS ≥ 9.0) → exit 1 (block write)
   - HIGH (CVSS 7.0-8.9) → display warning, exit 0 if `--allow-high-vulns` flag present
   - MEDIUM/LOW → log, exit 0

**Output**:
```
🔍 Scanning dependencies for vulnerabilities...

❌ CRITICAL vulnerability found in requests==2.6.0:
  CVE-2023-xxxxx (CVSS 9.8)
  Summary: Request Smuggling via Crafted Transfer-Encoding Header
  Fixed in: 2.31.0
  Recommendation: Upgrade to requests==2.31.0

🔒 Dependency write BLOCKED due to critical vulnerabilities.
   To override (not recommended): --allow-critical-vulns
```

**Override Flags**:
- `--allow-high-vulns` — Allow CVSS 7.0-8.9 (still blocks ≥9.0)
- `--allow-critical-vulns` — Allow all vulnerabilities (not recommended, requires explicit user confirmation)

**Configuration** (`.kiro/hooks/scan-dependencies.config.json`):
```json
{
  "block_critical": true,
  "warn_high": true,
  "log_medium": true,
  "timeout_seconds": 30,
  "data_sources": ["osv", "nvd"],
  "scan_report_path": "docs/security-scan-report.md"
}
```

### scan-for-vulnerabilities.ps1 / .sh

**Usage**: Manual scan of all project dependencies (not triggered by hooks)

```bash
# Scan all dependencies in current project
.kiro/scripts/scan-for-vulnerabilities.sh

# Scan specific dependency file
.kiro/scripts/scan-for-vulnerabilities.sh requirements.txt

# Generate JSON report
.kiro/scripts/scan-for-vulnerabilities.sh --format json --output scan.json
```

**Output Format** (Markdown):
```markdown
# Security Scan Report

**Scan Date**: 2026-08-12 09:00:00  
**Dependencies Scanned**: 42  
**Vulnerabilities Found**: 3 (1 HIGH, 2 MEDIUM)

## Critical Vulnerabilities
None found.

## High Vulnerabilities

### requests==2.6.0
- **CVE-2023-xxxxx** (CVSS 9.8)
  - Summary: Request Smuggling via Crafted Transfer-Encoding Header
  - Fixed in: 2.31.0
  - Recommendation: Upgrade to requests==2.31.0

## Medium Vulnerabilities
(list of CVSS 4.0-6.9 vulnerabilities)

## Low Vulnerabilities
(list of CVSS < 4.0 vulnerabilities)
```

## Security-Reviewer Integration

The `security-reviewer` agent MUST check for unresolved vulnerabilities during every review cycle.

**Review Checklist Addition**:
```markdown
### Dependencies & Vulnerabilities
- [ ] Security scan report reviewed (`docs/security-scan-report.md`)
- [ ] No unresolved CRITICAL vulnerabilities (CVSS ≥ 9.0)
- [ ] HIGH vulnerabilities (CVSS 7.0-8.9) acknowledged with mitigation plan
- [ ] All dependencies comply with 7-day quarantine policy
```

**Verdict Rules**:
- Verdict is **FAIL** if any CRITICAL vulnerabilities are present
- Verdict is **FAIL** if HIGH vulnerabilities exist without documented mitigation plan
- Verdict is **PASS** with suggestions if only MEDIUM/LOW vulnerabilities exist

**Mitigation Plan Template** (required for HIGH vulnerabilities):
```markdown
### Mitigation Plan for [CVE-ID]
- **Vulnerability**: [description]
- **Affected Dependency**: [package@version]
- **Risk Assessment**: [why this doesn't affect our usage]
- **Timeline**: [when we'll upgrade or remove this dependency]
- **Temporary Measures**: [what we're doing in the meantime]
```

## Scan Report Format

All scan results are written to `docs/security-scan-report.md` (configurable path).

**Template**:
```markdown
# Security Scan Report

**Scan Date**: [ISO 8601 timestamp]  
**Dependencies Scanned**: [count]  
**Vulnerabilities Found**: [count by severity]  
**Scan Duration**: [seconds]  
**Data Sources**: OSV, NVD (fallback)

---

## Summary

- 🔴 CRITICAL (CVSS ≥ 9.0): [count]
- 🟠 HIGH (CVSS 7.0-8.9): [count]
- 🟡 MEDIUM (CVSS 4.0-6.9): [count]
- 🟢 LOW (CVSS < 4.0): [count]

---

## Critical Vulnerabilities
[List of CVSS ≥ 9.0 vulnerabilities with details]

## High Vulnerabilities
[List of CVSS 7.0-8.9 vulnerabilities with details]

## Medium Vulnerabilities
[List of CVSS 4.0-6.9 vulnerabilities with details]

## Low Vulnerabilities
[List of CVSS < 4.0 vulnerabilities with details]

---

## Scan Metadata
- **OSV API Status**: [success/failed/timeout]
- **NVD API Status**: [not_used/success/failed]
- **Packages Queried**: [list of package@version]
- **Packages with No Vulnerabilities**: [count]
```

## Exception Handling

### API Unavailability

If OSV API is unreachable (timeout, 5xx error):
1. Try NVD fallback (if configured)
2. If all sources fail: **ALLOW write with warning**
3. Log degraded scan to report

**Rationale**: Dependency updates should not be blocked by external service outages. The 7-day quarantine policy provides a safety net.

### Parsing Failures

If a dependency file cannot be parsed:
- Exit with clear error message (do not allow write)
- Suggest manual review before retrying

### Network Restrictions

For environments with no internet access:
- Provide `--offline` flag to skip scanning
- Require manual security review in review cycle
- Document offline mode in project README

## Best Practices

### For Coder/Ops Agents
- Always add new dependencies via explicit `pip install`, `npm install`, etc. (never manual edits)
- Run `scan-for-vulnerabilities` manually before committing dependency changes
- Document why a HIGH vulnerability is acceptable (if overriding)

### For Security-Reviewer Agent
- Read `docs/security-scan-report.md` at the start of every review cycle
- Cross-reference CVEs against project usage to assess actual risk
- Escalate unresolved CRITICAL vulnerabilities to user immediately

### For Architect Agent
- Include security scan as acceptance criteria in dependency-related tasks
- Flag preview/alpha packages for manual security review
- Consider vulnerability history when choosing between alternative packages

## Updating Security Policies

Security thresholds and policies can be adjusted per-project by modifying `.kiro/hooks/scan-dependencies.config.json`.

**Do NOT lower the CRITICAL threshold** (CVSS ≥ 9.0 always blocks) without explicit user approval and documented justification.

## References

- **OSV API Documentation**: https://google.github.io/osv.dev/api/
- **CVSS Specification**: https://www.first.org/cvss/specification-document
- **NVD API Documentation**: https://nvd.nist.gov/developers/vulnerabilities
- **GitHub Advisory Database**: https://github.com/advisories

---

**Date verified**: 2026-08-12
