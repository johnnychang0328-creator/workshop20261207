# Skill Freshness Report

**Generated**: 2026-08-10  
**Threshold**: Skills verified more than 180 days ago are considered STALE

---

## Summary

| Status | Count |
|--------|-------|
| ? FRESH (??150 days) | 7 |
| ? AGING (150-180 days) | 0 |
| ? STALE (> 180 days) | 0 |
| ??MISSING (no date) | 0 |
| **Total** | **7** |

---

## ? FRESH Skills

- agentcore-patterns: 2026-08-06 (4 days ago)
- aws-cli: 2026-08-06 (4 days ago)
- cloudwatch-dashboards: 2026-08-06 (4 days ago)
- docker-build: 2026-08-06 (4 days ago)
- documentation: 2026-08-06 (4 days ago)
- git-workflow: 2026-08-06 (4 days ago)
- shell-scripting: 2026-08-06 (4 days ago)


---

## Recommendations

### For STALE Skills
1. Query latest official documentation (AWS docs, Context7, official sources)
2. Compare skill patterns against current best practices
3. If patterns changed:
   - Create issue: `issues/YYYY-MM-DD-skill-<name>-update/`
   - Delegate to maintenance agent to update skill content
4. If patterns still valid:
   - Update "Date verified" to current date
   - Mark skill as reviewed

### For AGING Skills
- Schedule review before they become STALE
- Monitor for upcoming SDK/framework version changes

### For MISSING Date Skills
- Add "Date verified: YYYY-MM-DD" to References section
- Verify patterns against current documentation first

---

## Automation

To run this check monthly via Task Scheduler:

```powershell
# Create scheduled task (runs on 1st of each month)
$action = New-ScheduledTaskAction -Execute "PowerShell.exe" -Argument "-File C:\path\to\.kiro\scripts\check-skill-freshness.ps1"
$trigger = New-ScheduledTaskTrigger -Monthly -At 12am -DaysOfMonth 1
Register-ScheduledTask -TaskName "Skill Freshness Check" -Action $action -Trigger $trigger
```

Or integrate into CI/CD pipeline.

