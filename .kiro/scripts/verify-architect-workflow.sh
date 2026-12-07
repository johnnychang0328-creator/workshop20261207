#!/bin/bash
# Architect Workflow Enforcement Verification
# Checks if specs follow the 5 mandatory gates defined in architect-workflow-enforcement.md

set -euo pipefail

SPECS_DIR=".kiro/specs"
METRICS_FILE=".kiro/metrics/architect-workflow-health.csv"

# Initialize metrics file if it doesn't exist
mkdir -p "$(dirname "$METRICS_FILE")"
if [ ! -f "$METRICS_FILE" ]; then
    cat > "$METRICS_FILE" << 'EOF'
date,spec_slug,phase_1_pass,phase_2_pass,security_review_pass,completion,status
EOF
fi

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

verify_spec() {
    local spec_slug="$1"
    local spec_dir="$SPECS_DIR/$spec_slug"
    
    echo "🔍 Verifying spec: $spec_slug"
    
    # Gate 1: Phase 1 Completion
    local phase_1_pass=true
    echo "  Gate 1: Phase 1 Completion"
    
    if [ ! -f "$spec_dir/spec.md" ]; then
        echo "    ❌ spec.md missing"
        phase_1_pass=false
    else
        echo "    ✓ spec.md exists"
    fi
    
    if [ ! -f "$spec_dir/tasks.md" ]; then
        echo "    ❌ tasks.md missing"
        phase_1_pass=false
    else
        echo "    ✓ tasks.md exists"
        # Check for Group 1
        if ! grep -q "## Group 1" "$spec_dir/tasks.md"; then
            echo "    ❌ Group 1 missing"
            phase_1_pass=false
        else
            echo "    ✓ Group 1 exists"
        fi
    fi
    
    # Gate 2 & 3: Phase 2 (Build & Task Verification)
    local phase_2_pass=true
    echo "  Gate 2-3: Phase 2 Build & Verification"
    
    if [ ! -f "$spec_dir/review.md" ]; then
        echo "    ⚠️  review.md not yet written (spec may be in progress)"
        phase_2_pass=false
    else
        if grep -qi "verdict.*pass" "$spec_dir/review.md"; then
            echo "    ✓ review.md verdict: PASS"
        else
            echo "    ❌ review.md verdict: NOT PASS"
            phase_2_pass=false
        fi
    fi
    
    # Gate 4: Security Review
    local security_review_pass=true
    echo "  Gate 4: Security Review"
    
    if [ ! -f "$spec_dir/security-review.md" ]; then
        echo "    ⚠️  security-review.md not yet written"
        security_review_pass=false
    else
        if grep -qi "verdict.*pass" "$spec_dir/security-review.md"; then
            echo "    ✓ security-review.md verdict: PASS"
        else
            echo "    ❌ security-review.md verdict: NOT PASS"
            security_review_pass=false
        fi
    fi
    
    # Gate 5: Completion
    local completion_pass=true
    echo "  Gate 5: Completion"
    
    # Check if all tasks are marked [x]
    local total_tasks
    local completed_tasks
    
    if [ -f "$spec_dir/tasks.md" ]; then
        total_tasks=$(grep -c "^\- \[" "$spec_dir/tasks.md" || true)
        completed_tasks=$(grep -c "^\- \[x\]" "$spec_dir/tasks.md" || true)
        
        if [ "$total_tasks" -eq "$completed_tasks" ] && [ "$total_tasks" -gt 0 ]; then
            echo "    ✓ All tasks marked [x] ($completed_tasks/$total_tasks)"
        else
            echo "    ⚠️  Tasks: $completed_tasks/$total_tasks marked [x]"
            completion_pass=false
        fi
    fi
    
    # Determine overall status
    local overall_status="IN_PROGRESS"
    if [ "$phase_1_pass" = true ] && [ "$phase_2_pass" = true ] && [ "$security_review_pass" = true ] && [ "$completion_pass" = true ]; then
        overall_status="COMPLETE"
    elif [ "$phase_1_pass" = true ] && [ "$phase_2_pass" = true ] && [ "$security_review_pass" = true ]; then
        overall_status="NEAR_COMPLETION"
    elif [ "$phase_1_pass" = true ] && [ "$phase_2_pass" = true ]; then
        overall_status="IN_SECURITY_REVIEW"
    elif [ "$phase_1_pass" = true ]; then
        overall_status="IN_PHASE_2"
    fi
    
    echo "  Status: $overall_status"
    
    # Log to metrics
    local date_now
    date_now=$(date -u +"%Y-%m-%d %H:%M:%S")
    echo "$date_now,$spec_slug,$phase_1_pass,$phase_2_pass,$security_review_pass,$completion_pass,$overall_status" >> "$METRICS_FILE"
}

# Main
echo "═══════════════════════════════════════════════════════════════"
echo "Architect Workflow Enforcement Verification"
echo "═══════════════════════════════════════════════════════════════"

if [ ! -d "$SPECS_DIR" ]; then
    echo "❌ $SPECS_DIR not found"
    exit 1
fi

# Check for active spec
if [ -f ".kiro/specs/currentspec.md" ]; then
    active_slug=$(cat .kiro/specs/currentspec.md)
    echo "📌 Active spec (currentspec.md): $active_slug"
    echo ""
    verify_spec "$active_slug"
else
    echo "⚠️  No active spec (currentspec.md not found)"
fi

# Check all completed specs
echo ""
echo "═══════════════════════════════════════════════════════════════"
echo "All Completed Specs (Sample)"
echo "═══════════════════════════════════════════════════════════════"

completed_count=0
for spec_dir in "$SPECS_DIR"/*-*/; do
    if [ "$completed_count" -ge 5 ]; then
        echo "... (showing first 5 completed specs)"
        break
    fi
    
    spec_slug=$(basename "$spec_dir")
    
    # Only check completed specs (those not in currentspec.md)
    if [ -f ".kiro/specs/currentspec.md" ]; then
        current=$(cat .kiro/specs/currentspec.md)
        if [ "$spec_slug" = "$current" ]; then
            continue
        fi
    fi
    
    if [ -f "$spec_dir/tasks.md" ]; then
        total_tasks=$(grep -c "^\- \[" "$spec_dir/tasks.md" || true)
        completed_tasks=$(grep -c "^\- \[x\]" "$spec_dir/tasks.md" || true)
        
        if [ "$total_tasks" -eq "$completed_tasks" ] && [ "$total_tasks" -gt 0 ]; then
            echo "✓ $spec_slug (all tasks complete)"
            ((completed_count++))
        fi
    fi
done

echo ""
echo "═══════════════════════════════════════════════════════════════"
echo "Metrics Summary (Last 10 Entries)"
echo "═══════════════════════════════════════════════════════════════"

if [ -f "$METRICS_FILE" ]; then
    tail -10 "$METRICS_FILE"
fi

echo ""
echo "✅ Verification complete. See $METRICS_FILE for full history."
