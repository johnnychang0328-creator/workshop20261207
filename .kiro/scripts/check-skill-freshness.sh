#!/bin/bash
# Skill Freshness Check
# Scan all skills and report which ones need verification

STALE_THRESHOLD=180  # days
AGING_THRESHOLD=150  # days (warning before stale)
CURRENT_DATE=$(date +%s)
REPORT_DATE=$(date +%Y-%m-%d)
REPORT_FILE=".kiro/docs/skill-staleness-report-$(date +%Y-%m).md"

# Color codes
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

echo -e "${CYAN}🔍 Checking skill freshness...${NC}"
echo ""

# Initialize report
cat > "$REPORT_FILE" << EOF
# Skill Freshness Report

**Generated**: $REPORT_DATE  
**Threshold**: Skills verified more than $STALE_THRESHOLD days ago are considered STALE

---

## Summary

EOF

# Counters
FRESH_COUNT=0
AGING_COUNT=0
STALE_COUNT=0
MISSING_COUNT=0
TOTAL_COUNT=0

# Temporary storage for results
FRESH_SKILLS=""
AGING_SKILLS=""
STALE_SKILLS=""
MISSING_SKILLS=""

# Navigate to project root
SCRIPT_DIR="$(dirname "$0")"
PROJECT_ROOT="$SCRIPT_DIR/../.."
cd "$PROJECT_ROOT" || exit 1

# Check each skill
for skill_file in .kiro/skills/*/SKILL.md; do
    if [ ! -f "$skill_file" ]; then
        continue
    fi
    
    ((TOTAL_COUNT++))
    skill_name=$(dirname "$skill_file" | xargs basename)
    
    # Extract "Date verified: YYYY-MM-DD" (with optional leading dash and Markdown bold markers **)
    VERIFIED_DATE=$(grep -i "Date verified" "$skill_file" | sed -E 's/.*\*\*Date[[:space:]]+verified\*\*:[[:space:]]*([0-9]{4}-[0-9]{2}-[0-9]{2}).*/\1/i' | head -1)
    
    if [ -z "$VERIFIED_DATE" ]; then
        echo -e "${RED}⚠ MISSING${NC}: $skill_name has no verification date"
        MISSING_SKILLS="$MISSING_SKILLS- $skill_name (no 'Date verified' field)\n"
        ((MISSING_COUNT++))
        continue
    fi
    
    # Calculate age in days
    if date -d "$VERIFIED_DATE" +%s &>/dev/null; then
        # GNU date (Linux)
        VERIFIED_TS=$(date -d "$VERIFIED_DATE" +%s)
    elif date -j -f "%Y-%m-%d" "$VERIFIED_DATE" +%s &>/dev/null; then
        # BSD date (macOS)
        VERIFIED_TS=$(date -j -f "%Y-%m-%d" "$VERIFIED_DATE" +%s)
    else
        echo -e "${RED}⚠ ERROR${NC}: Invalid date format in $skill_name: $VERIFIED_DATE"
        MISSING_SKILLS="$MISSING_SKILLS- $skill_name (invalid date format: $VERIFIED_DATE)\n"
        ((MISSING_COUNT++))
        continue
    fi
    
    AGE_DAYS=$(( ($CURRENT_DATE - $VERIFIED_TS) / 86400 ))
    
    if [ $AGE_DAYS -gt $STALE_THRESHOLD ]; then
        echo -e "${RED}🔴 STALE${NC} ($AGE_DAYS days): $skill_name"
        STALE_SKILLS="$STALE_SKILLS- **$skill_name**: Last verified $VERIFIED_DATE ($AGE_DAYS days ago)\n"
        STALE_SKILLS="$STALE_SKILLS  - **Action Required**: Cross-check with latest official documentation\n"
        STALE_SKILLS="$STALE_SKILLS  - If patterns are still valid, update 'Date verified' to current date\n"
        STALE_SKILLS="$STALE_SKILLS  - If patterns changed, delegate to maintenance agent to update skill content\n\n"
        ((STALE_COUNT++))
    elif [ $AGE_DAYS -gt $AGING_THRESHOLD ]; then
        echo -e "${YELLOW}🟡 AGING${NC} ($AGE_DAYS days): $skill_name"
        AGING_SKILLS="$AGING_SKILLS- **$skill_name**: Last verified $VERIFIED_DATE ($AGE_DAYS days ago)\n"
        AGING_SKILLS="$AGING_SKILLS  - **Note**: Will be stale in $(($STALE_THRESHOLD - $AGE_DAYS)) days\n\n"
        ((AGING_COUNT++))
    else
        echo -e "${GREEN}🟢 FRESH${NC} ($AGE_DAYS days): $skill_name"
        FRESH_SKILLS="$FRESH_SKILLS- $skill_name: $VERIFIED_DATE ($AGE_DAYS days ago)\n"
        ((FRESH_COUNT++))
    fi
done

echo ""
echo -e "${CYAN}Summary:${NC}"
echo -e "  ${GREEN}🟢 FRESH${NC}: $FRESH_COUNT skills"
echo -e "  ${YELLOW}🟡 AGING${NC}: $AGING_COUNT skills"
echo -e "  ${RED}🔴 STALE${NC}: $STALE_COUNT skills"
echo -e "  ${RED}⚠ MISSING${NC}: $MISSING_COUNT skills"
echo -e "  Total: $TOTAL_COUNT skills"

# Write summary to report
cat >> "$REPORT_FILE" << EOF
| Status | Count |
|--------|-------|
| 🟢 FRESH (≤ $AGING_THRESHOLD days) | $FRESH_COUNT |
| 🟡 AGING ($AGING_THRESHOLD-$STALE_THRESHOLD days) | $AGING_COUNT |
| 🔴 STALE (> $STALE_THRESHOLD days) | $STALE_COUNT |
| ⚠ MISSING (no date) | $MISSING_COUNT |
| **Total** | **$TOTAL_COUNT** |

---

EOF

# Write detailed results
if [ $STALE_COUNT -gt 0 ]; then
    echo -e "\n## 🔴 STALE Skills (Action Required)\n" >> "$REPORT_FILE"
    echo -e "$STALE_SKILLS" >> "$REPORT_FILE"
fi

if [ $AGING_COUNT -gt 0 ]; then
    echo -e "\n## 🟡 AGING Skills (Warning)\n" >> "$REPORT_FILE"
    echo -e "$AGING_SKILLS" >> "$REPORT_FILE"
fi

if [ $MISSING_COUNT -gt 0 ]; then
    echo -e "\n## ⚠ MISSING Verification Date\n" >> "$REPORT_FILE"
    echo -e "$MISSING_SKILLS" >> "$REPORT_FILE"
fi

if [ $FRESH_COUNT -gt 0 ]; then
    echo -e "\n## 🟢 FRESH Skills\n" >> "$REPORT_FILE"
    echo -e "$FRESH_SKILLS" >> "$REPORT_FILE"
fi

# Write recommendations
cat >> "$REPORT_FILE" << 'EOF'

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

To run this check monthly:

```bash
# Add to crontab (runs on 1st of each month at midnight)
0 0 1 * * cd /path/to/project && ./.kiro/scripts/check-skill-freshness.sh
```

Or integrate into CI/CD pipeline.

EOF

echo ""
echo -e "${GREEN}✓${NC} Report generated: $REPORT_FILE"

# Exit with appropriate code
if [ $STALE_COUNT -gt 0 ] || [ $MISSING_COUNT -gt 0 ]; then
    echo ""
    echo -e "${YELLOW}⚠ Action required${NC}: $STALE_COUNT stale skills, $MISSING_COUNT missing dates"
    exit 1
else
    echo ""
    echo -e "${GREEN}✓ All skills are up-to-date${NC}"
    exit 0
fi
